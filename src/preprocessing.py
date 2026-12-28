"""Frame preprocessing helpers. Currently: global camera-motion detection.

Large global image shifts (camera knocked / hand-held shake) look like water-area
changes to the detector, so they must not be interpreted as real water change.
Limits: slow drift is NOT detected, and very uniform scenes give low correlation
response, in which case no motion is declared.
"""
from typing import Optional, Tuple

try:
    import cv2
except ImportError:
    cv2 = None
import numpy as np
from portable_vision import reduced_gray, phase_shift


class MotionDetector:
    def __init__(self, scale: float = 0.25, max_shift_px: float = 4.0, min_response: float = 0.05):
        self.scale, self.max_shift_px, self.min_response = scale, max_shift_px, min_response
        self._prev: Optional[np.ndarray] = None
        self._win: Optional[np.ndarray] = None
        self.reliable = False

    def reset(self) -> None:
        self._prev = None
        self.reliable = False

    def update(self, frame_bgr: np.ndarray) -> Tuple[float, bool]:
        """Return (shift in full-resolution pixels, camera_moved)."""
        if cv2 is None:
            small = reduced_gray(frame_bgr,self.scale)
            prev,self._prev = self._prev,small
            if prev is None or prev.shape!=small.shape:
                self.reliable=False
                return 0.,False
            dx,dy,response=phase_shift(prev,small)
            shift=float(np.hypot(dx,dy))/self.scale
            self.reliable=bool(response>=self.min_response)
            return shift,bool(self.reliable and shift>self.max_shift_px)
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, None, fx=self.scale, fy=self.scale,
                           interpolation=cv2.INTER_AREA).astype(np.float32)
        if self._win is None or self._win.shape != small.shape:
            self._win = cv2.createHanningWindow((small.shape[1], small.shape[0]), cv2.CV_32F)
        prev, self._prev = self._prev, small
        if prev is None or prev.shape != small.shape:
            self.reliable=False
            return 0.0, False
        (dx, dy), response = cv2.phaseCorrelate(prev, small, self._win)
        shift = float(np.hypot(dx, dy)) / self.scale
        self.reliable=bool(response>=self.min_response and small.std()>0.3)
        moved = bool(response >= self.min_response and shift > self.max_shift_px)
        return shift, moved
