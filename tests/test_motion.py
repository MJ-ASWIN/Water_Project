import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

try:
    import cv2
except ImportError:
    cv2=None
import numpy as np

from preprocessing import MotionDetector


def _texture(seed=0):
    rng = np.random.default_rng(seed)
    if cv2 is None:
        from scipy.ndimage import gaussian_filter
        g=gaussian_filter(rng.integers(0,255,(240,320)).astype(np.float32),2.0).astype(np.uint8)
        return np.repeat(g[...,None],3,axis=2)
    g = cv2.GaussianBlur(rng.integers(0, 255, (240, 320)).astype(np.uint8), (0, 0), 2.0)
    return cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)


def test_static_camera_not_flagged():
    d = MotionDetector(scale=0.5, max_shift_px=4.0)
    f = _texture()
    d.update(f)
    shift, moved = d.update(f.copy())
    assert shift < 1.0 and not moved


def test_large_shift_flagged():
    d = MotionDetector(scale=0.5, max_shift_px=4.0)
    f = _texture()
    d.update(f)
    shift, moved = d.update(np.roll(f, 16, axis=1))
    assert moved and 12 < shift < 20


def test_small_shift_not_flagged():
    d = MotionDetector(scale=0.5, max_shift_px=4.0)
    f = _texture()
    d.update(f)
    _, moved = d.update(np.roll(f, 2, axis=1))
    assert not moved
