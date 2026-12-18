"""Downloads the MediaPipe models on first run and keeps them in the user cache."""

from __future__ import annotations

import os
import sys
import urllib.request
from pathlib import Path

_BASE = "https://storage.googleapis.com/mediapipe-models"
MODELS = {
    "fast": (
        "selfie_segmenter_landscape.tflite",
        f"{_BASE}/image_segmenter/selfie_segmenter_landscape/float16/latest/selfie_segmenter_landscape.tflite",
    ),
    "segmenter": (
        "selfie_multiclass_256x256.tflite",
        f"{_BASE}/image_segmenter/selfie_multiclass_256x256/float32/latest/selfie_multiclass_256x256.tflite",
    ),
    "hands": (
        "hand_landmarker.task",
        f"{_BASE}/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task",
    ),
}


def cache_dir() -> Path:
    override = os.environ.get("POOFCAM_CACHE")
    if override:
        return Path(override)
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "poofcam"
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "poofcam" / "cache"
    return Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "poofcam"


def model_path(name: str, log=print) -> Path:
    """Return the local path of a model, downloading it the first time."""
    filename, url = MODELS[name]
    path = cache_dir() / filename
    if path.exists() and path.stat().st_size > 100_000:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    log(f"Downloading {filename} (first run only)...")
    tmp = path.with_suffix(path.suffix + ".part")
    try:
        with urllib.request.urlopen(url, timeout=60) as resp, open(tmp, "wb") as out:
            while True:
                chunk = resp.read(1 << 16)
                if not chunk:
                    break
                out.write(chunk)
        tmp.replace(path)
    except Exception as exc:  # network errors, disk errors
        tmp.unlink(missing_ok=True)
        raise RuntimeError(
            f"Could not download {filename}. Cord Camera needs internet access the first time it runs.\n"
            f"  URL: {url}\n  Error: {exc}"
        ) from exc
    return path
