import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import math

import numpy as np
import pytest

from evaluation import coverage_errors, segmentation_metrics


def test_perfect_prediction():
    roi = np.full((10, 10), 255, np.uint8)
    gt = np.zeros((10, 10), np.uint8); gt[:5] = 255
    m = segmentation_metrics(gt.copy(), gt, roi)
    assert m["precision"] == m["recall"] == m["f1"] == m["iou"] == 1.0
    assert m["fpr"] == 0.0 and m["fnr"] == 0.0


def test_known_confusion():
    roi = np.full((2, 4), 255, np.uint8)
    gt = np.array([[255, 255, 0, 0], [0, 0, 0, 0]], np.uint8)
    pr = np.array([[255, 0, 255, 0], [0, 0, 0, 0]], np.uint8)
    m = segmentation_metrics(pr, gt, roi)
    assert (m["tp"], m["fp"], m["fn"], m["tn"]) == (1, 1, 1, 5)
    assert m["precision"] == 0.5 and m["recall"] == 0.5
    assert m["iou"] == pytest.approx(1 / 3) and m["fpr"] == pytest.approx(1 / 6)


def test_only_roi_pixels_count():
    roi = np.zeros((4, 4), np.uint8); roi[:2] = 255
    gt = np.zeros((4, 4), np.uint8)
    pr = np.full((4, 4), 255, np.uint8)
    m = segmentation_metrics(pr, gt, roi)
    assert m["fp"] == 8 and m["tn"] == 0


def test_undefined_metrics_are_nan():
    z = np.zeros((4, 4), np.uint8)
    m = segmentation_metrics(z, z, np.full((4, 4), 255, np.uint8))
    assert math.isnan(m["precision"]) and math.isnan(m["recall"])


def test_coverage_errors():
    e = coverage_errors([0.1, 0.3], [0.2, 0.2])
    assert e["mae"] == pytest.approx(0.1) and e["rmse"] == pytest.approx(0.1) and e["n"] == 2
    assert coverage_errors([], [])["n"] == 0
