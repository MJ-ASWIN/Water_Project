import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np

from configuration import DEFAULTS
from coverage_estimator import estimate_coverage
from roi_manager import build_roi_mask
from water_detection import detect_candidate_water


def _road(h=240, w=320, seed=0):
    rng = np.random.default_rng(seed)
    base = rng.integers(90, 130, (h, w, 1)).astype(np.uint8)       # textured asphalt
    return np.repeat(base, 3, axis=2)


def test_dry_textured_road_has_low_coverage():
    frame = _road()
    roi = build_roi_mask([[0, 0], [1, 0], [1, 1], [0, 1]], 320, 240)
    res = detect_candidate_water(frame, roi, DEFAULTS["detection"])
    assert estimate_coverage(res.mask, roi)["fraction"] < 0.05


def test_smooth_bright_patch_is_detected():
    frame = _road()
    frame[100:180, 100:220] = 200                                   # smooth bright "puddle"
    roi = build_roi_mask([[0, 0], [1, 0], [1, 1], [0, 1]], 320, 240)
    res = detect_candidate_water(frame, roi, DEFAULTS["detection"])
    frac = estimate_coverage(res.mask, roi)["fraction"]
    expected = (80 * 120) / (240 * 320)
    assert 0.5 * expected < frac < 1.3 * expected


def test_empty_roi_gives_zero_quality():
    frame = _road()
    roi = np.zeros((240, 320), np.uint8)
    res = detect_candidate_water(frame, roi, DEFAULTS["detection"])
    assert res.quality == 0.0 and res.candidate_px == 0


def test_locked_reference_survives_majority_wet_roi():
    frame = _road()
    frame[60:240, :] = 200                                          # water covers ~75% of the frame
    roi = build_roi_mask([[0, 0], [1, 0], [1, 1], [0, 1]], 320, 240)
    params = dict(DEFAULTS["detection"], v_ref=110.0)               # dry-road brightness locked
    res = detect_candidate_water(frame, roi, params)
    frac = estimate_coverage(res.mask, roi)["fraction"]
    assert 0.65 < frac < 0.85
