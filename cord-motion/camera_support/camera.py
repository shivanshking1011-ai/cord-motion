"""Camera capture on a background thread, plus camera discovery."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from dataclasses import dataclass

import cv2
import numpy as np

# Cameras we must never read from: they are virtual outputs (reading our own
# output back would feed the picture into itself).
_VIRTUAL_HINTS = ("obs virtual", "virtual camera", "poofcam", "snap camera", "mmhmm")


@dataclass
class CameraInfo:
    index: int
    name: str
    virtual: bool = False


def _backend() -> int:
    if sys.platform == "darwin":
        return cv2.CAP_AVFOUNDATION
    if sys.platform == "win32":
        return cv2.CAP_DSHOW
    return cv2.CAP_ANY


def list_cameras() -> list[CameraInfo]:
    """Best-effort list of cameras with the index OpenCV will use for each.

    On macOS, OpenCV sorts capture devices by their unique ID, so we read the
    names and IDs from system_profiler and sort the same way. Windows uses
    FFmpeg's DirectShow enumeration when available.
    """
    if sys.platform == "win32":
        import re
        try:
            listing = subprocess.run(
                ["ffmpeg", "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                capture_output=True, encoding="utf-8", errors="replace", timeout=5,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            names = re.findall(r'"(.+?)" \(video\)', listing.stderr)
            return [CameraInfo(i, name, any(h in name.lower() for h in _VIRTUAL_HINTS))
                    for i, name in enumerate(names)]
        except (OSError, subprocess.TimeoutExpired):
            return []
    if sys.platform == "darwin":
        try:
            out = subprocess.run(
                ["system_profiler", "SPCameraDataType", "-json"],
                capture_output=True, text=True, timeout=8,
            ).stdout
            items = json.loads(out).get("SPCameraDataType", [])
            cams = sorted(
                ((c.get("spcamera_unique-id", ""), c.get("_name", "Camera")) for c in items),
                key=lambda p: p[0],
            )
            return [
                CameraInfo(i, name, any(h in name.lower() for h in _VIRTUAL_HINTS))
                for i, (_, name) in enumerate(cams)
            ]
        except Exception:
            pass
    return []


def default_camera(cams: list[CameraInfo]) -> int:
    """Pick the first real camera, preferring a built-in one over a phone."""
    real = [c for c in cams if not c.virtual]
    if not real:
        return 0
    for c in real:
        n = c.name.lower()
        if any(h in n for h in ("facetime", "built-in", "integrated", "hp wide vision")):
            return c.index
    for c in real:
        if "iphone" not in c.name.lower():
            return c.index
    return real[0].index


def camera_permission() -> str | None:
    """macOS: has the app that launched us been allowed to use the camera?

    Returns "ask" (macOS has not asked yet, or its question is still on screen),
    "denied", "ok", or None when it cannot be told (other systems).
    """
    if sys.platform != "darwin":
        return None
    try:
        import ctypes
        import ctypes.util
        objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
        ctypes.cdll.LoadLibrary("/System/Library/Frameworks/AVFoundation.framework/AVFoundation")
        objc.objc_getClass.restype = ctypes.c_void_p
        objc.objc_getClass.argtypes = [ctypes.c_char_p]
        objc.sel_registerName.restype = ctypes.c_void_p
        objc.sel_registerName.argtypes = [ctypes.c_char_p]

        def send(restype, *argtypes):
            return ctypes.CFUNCTYPE(restype, ctypes.c_void_p, ctypes.c_void_p, *argtypes)(("objc_msgSend", objc))

        video = send(ctypes.c_void_p, ctypes.c_char_p)(
            objc.objc_getClass(b"NSString"), objc.sel_registerName(b"stringWithUTF8String:"), b"vide")
        status = send(ctypes.c_long, ctypes.c_void_p)(
            objc.objc_getClass(b"AVCaptureDevice"), objc.sel_registerName(b"authorizationStatusForMediaType:"), video)
        return {0: "ask", 1: "denied", 2: "denied", 3: "ok"}.get(int(status))
    except Exception:
        return None


class Camera:
    """Reads frames on a thread and always hands out the most recent one."""

    def __init__(self, source: int | str = 0, width: int = 1280, height: int = 720, fps: int = 30):
        self.source = source
        self.is_file = isinstance(source, str)
        self.width, self.height, self.fps = width, height, fps
        self._cap: cv2.VideoCapture | None = None
        self._lock = threading.Lock()
        self._frame: np.ndarray | None = None
        self._seq = 0
        self._stamp = 0.0
        self._running = False
        self._thread: threading.Thread | None = None
        self.error: str | None = None

    def open(self) -> bool:
        if self.is_file:
            cap = cv2.VideoCapture(self.source)
        else:
            cap = cv2.VideoCapture(int(self.source), _backend())
            if cap.isOpened():
                if sys.platform == "win32":
                    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
                cap.set(cv2.CAP_PROP_FPS, self.fps)
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        if not cap.isOpened():
            self.error = (
                f"Could not open {'video file' if self.is_file else 'camera'} {self.source!r}."
                + ("" if self.is_file else " Is another app using it, or is camera access blocked?")
            )
            return False
        ok, frame = cap.read()
        if not ok or frame is None:
            cap.release()
            self.error = f"{'Video file' if self.is_file else 'Camera'} {self.source!r} opened but returned no picture."
            return False
        self._cap = cap
        if self.is_file:
            self.fps = int(round(cap.get(cv2.CAP_PROP_FPS) or 30)) or 30
        self._store(self._fit(frame))
        return True

    def _fit(self, frame: np.ndarray) -> np.ndarray:
        """Centre-crop and scale to the requested size."""
        h, w = frame.shape[:2]
        if (w, h) == (self.width, self.height):
            return frame
        target = self.width / self.height
        if w / h > target:
            nw = int(round(h * target))
            x0 = (w - nw) // 2
            frame = frame[:, x0:x0 + nw]
        else:
            nh = int(round(w / target))
            y0 = (h - nh) // 2
            frame = frame[y0:y0 + nh]
        interp = cv2.INTER_AREA if frame.shape[1] > self.width else cv2.INTER_LINEAR
        return cv2.resize(frame, (self.width, self.height), interpolation=interp)

    def _store(self, frame: np.ndarray) -> None:
        with self._lock:
            self._frame = frame
            self._seq += 1
            self._stamp = time.perf_counter()

    def start(self) -> None:
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="poofcam-camera", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        period = 1.0 / max(self.fps, 1)
        nxt = time.perf_counter()
        fails = 0
        while self._running and self._cap is not None:
            ok, frame = self._cap.read()
            if not ok or frame is None:
                if self.is_file:
                    self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                fails += 1
                if fails > 60:
                    self.error = "The camera stopped sending pictures."
                    break
                time.sleep(0.02)
                continue
            fails = 0
            self._store(self._fit(frame))
            if self.is_file:  # play files at their own speed
                nxt += period
                delay = nxt - time.perf_counter()
                if delay > 0:
                    time.sleep(delay)
                else:
                    nxt = time.perf_counter()

    def latest(self) -> tuple[np.ndarray | None, int, float]:
        with self._lock:
            return self._frame, self._seq, self._stamp

    def stop(self) -> None:
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=1.5)
        if self._cap is not None:
            self._cap.release()
            self._cap = None
