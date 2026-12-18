# Cord Motion for Windows

Install Python 3.12 for Windows with Tk support. Open PowerShell in this folder and run:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Double-click **Cord Motion.cmd**. The preview starts paused. To try gestures with Windows input disabled, run the practice command below.

```powershell
& ".\Cord Motion.cmd" --practice
```

| Gesture | Action |
| --- | --- |
| Hold a V sign with index and middle fingers for a second | Start |
| Point with just your index finger, thumb away | Move across the primary screen |
| Point first, briefly touch index to thumb, open again | Left click |
| Pinch for just under half a second, move your hand, release | Drag and drop, including the preview itself |
| Hold index and middle fingers together, then raise or lower your hand | Scroll. Hold to continue, fold the middle finger to stop. |
| Show both open palms and move them apart or together | Zoom in or out in apps supporting Ctrl + wheel |
| Sweep an open palm right or left | Next or previous track in the active media player |
| Hold an open palm still for 1.35 seconds | Minimize the focused window |
| Make a fist for about a second | Pause |

Lower your hand between palm gestures. F8 toggles control even when another window has focus. Quit closes the controller and releases the camera. If tracking drops during a drag, the app releases the mouse button.

**Gestures** expands the guide. The optional close-tab switch replaces minimize with Ctrl+W for Chrome, Edge, Firefox, Brave, Opera and Vivaldi. This can close your last browser window. It starts off every time. Keep the intended window focused before raising a palm.

The app processes the webcam locally. The hand model downloads on first use. Camera capture and model download support are adapted from [PoofCam](https://github.com/Ravi-paribrajak/Poofcam) under its [included license](camera_support/LICENSE). No microphone or recording is used.

## Floating preview and desktop feedback

The preview shrinks when you activate control. Click the three dots to expand or collapse it. Drag its header or camera image to move it. The X exits, and F8 pauses from other windows.

A cyan ring and dotted trail follow pointing. A pinch turns the ring orange. A click or drop sends out a ripple. Two open palms show a green line between the hands. The top-center indicator displays actions and the progress of timed holds. Practice mode shows the same feedback without injecting mouse or keyboard input.

The preview and pointer graphics are local desktop overlays. They can appear in full-display recordings. They are independent of the Cord Camera virtual webcam.


## Small movements

The four cyan corners in the preview map to the four corners of the desktop. Move your index fingertip between them. You can still point beyond those marks while the camera sees your hand. Amber marks indicate a brief estimate during a tracking gap. Bring your fingers back into view before pinching or making other gestures. The pointer stops if tracking is lost, and a drag releases automatically.

## Studio view

Press F9 or click Studio for a larger 480 × 270 camera tile with bigger action text. The size stays selected when gestures start. F9 switches back. Use the three dots for panel controls and the X to exit. F8 pauses control. Lower the V sign before starting again after a manual pause.

For a screen recording, capture the display so the pointer trail, action banner, and preview are all included. Practice mode shows the same visuals without sending Windows input. The app does not start a recording or upload anything.
