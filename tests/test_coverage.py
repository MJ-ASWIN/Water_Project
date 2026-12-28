import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np

from coverage_estimator import estimate_coverage


def test_half_coverage():
    roi = np.full((10, 10), 255, np.uint8)
    mask = np.zeros_like(roi)
    mask[:5] = 255
    assert estimate_coverage(mask, roi)["fraction"] == 0.5


def test_empty_roi_is_invalid():
    assert estimate_coverage(np.zeros((4, 4), np.uint8), np.zeros((4, 4), np.uint8)) is None


def test_mask_outside_roi_ignored():
    roi = np.zeros((10, 10), np.uint8)
    roi[:5] = 255
    mask = np.full((10, 10), 255, np.uint8)
    assert estimate_coverage(mask, roi)["fraction"] == 1.0


def test_shape_mismatch_is_invalid():
    assert estimate_coverage(np.zeros((4, 4), np.uint8), np.zeros((5, 5), np.uint8)) is None
