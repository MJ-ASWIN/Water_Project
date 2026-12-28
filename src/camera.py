"""Camera / video-file capture with failure handling and automatic re-open."""
import time
from typing import Optional, Tuple, Union

import cv2
import numpy as np


class Camera:
    def __init__(self, source: Union[int, str], width: Optional[int] = None,
                 height: Optional[int] = None, reopen_s: float = 2.0, max_fail: int = 30):
        self.source = source
        self.is_file = isinstance(source, str)
        self.width, self.height = width, height
        self.reopen_s, self.max_fail = reopen_s, max_fail
        self.fail_streak = 0
        self.ended = False                   # True when a video FILE finishes
        self._cap = None
        self._last_open_try = 0.0
        self.fps = 30.0

    def open(self) -> bool:
        self._last_open_try = time.monotonic()
        self.release()
        cap = cv2.VideoCapture(self.source)
        if not cap.isOpened():
            return False
        if not self.is_file:
            if self.width:
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            if self.height:
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        fps = cap.get(cv2.CAP_PROP_FPS)
        if fps and fps > 1:
            self.fps = float(fps)
        self._cap, self.fail_streak = cap, 0
        return True

    @property
    def healthy(self) -> bool:
        return self._cap is not None and self.fail_streak < self.max_fail

    def read(self) -> Tuple[bool, Optional[np.ndarray]]:
        if self._cap is None:
            if not self.is_file and time.monotonic() - self._last_open_try > self.reopen_s:
                self.open()
            self.fail_streak += 1
            return False, None
        ok, frame = self._cap.read()
        if ok and frame is not None:
            self.fail_streak = 0
            return True, frame
        if self.is_file:
            self.ended = True
            return False, None
        self.fail_streak += 1
        if self.fail_streak >= self.max_fail and \
                time.monotonic() - self._last_open_try > self.reopen_s:
            self.open()                      # try to recover an unplugged camera
        return False, None

    def release(self) -> None:
        if self._cap is not None:
            self._cap.release()
        self._cap = None
