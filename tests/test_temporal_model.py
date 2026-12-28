import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import math

import numpy as np
import pytest

from temporal_model import PredictionTracker, TemporalPredictor, baseline_prediction


def _ramp(p, slope, start=0.1, n=40, dt=0.1, sigma=0.02):
    for i in range(n):
        p.add(i * dt, start + slope * i * dt, sigma)


def test_baseline_formula():
    assert baseline_prediction(0.3, 0.2, 1.0, 2.0) == pytest.approx(0.5)
    assert baseline_prediction(0.9, 0.5, 1.0, 5.0) == 1.0          # clipped
    assert baseline_prediction(0.3, 0.2, 0.0, 2.0) == 0.3          # dt = 0 -> persistence


def test_ramp_slope_and_prediction():
    p = TemporalPredictor(horizon_s=3.0)
    _ramp(p, 0.02)
    r = p.predict()
    assert r.reliable
    assert r.slope_per_s == pytest.approx(0.02, abs=1e-3)
    last = 0.1 + 0.02 * 3.9
    assert r.predicted == pytest.approx(last + 0.02 * 3.0, abs=5e-3)
    assert r.horizon_s == 3.0


def test_flat_signal_has_zero_slope():
    p = TemporalPredictor()
    _ramp(p, 0.0, start=0.3)
    r = p.predict()
    assert abs(r.slope_per_s) < 1e-6 and r.predicted == pytest.approx(0.3, abs=1e-6)


def test_prediction_clipped_to_valid_range_and_slope_limited():
    p = TemporalPredictor(max_slope_per_s=0.2, horizon_s=5.0)
    _ramp(p, 0.5, start=0.2, n=12, dt=0.1)       # very steep rise
    r = p.predict()
    assert r.slope_per_s == pytest.approx(0.2)
    assert 0.0 <= r.predicted <= 1.0


def test_insufficient_history_unreliable():
    p = TemporalPredictor(min_points=6)
    for i in range(3):
        p.add(i * 0.1, 0.2, 0.02)
    r = p.predict()
    assert not r.reliable and r.reason == "insufficient history"
    assert TemporalPredictor().predict().reliable is False


def test_time_gap_resets_history():
    p = TemporalPredictor(max_gap_s=2.0)
    _ramp(p, 0.02, n=20)
    p.add(100.0, 0.5, 0.02)
    assert len(p) == 1


def test_invalid_and_non_monotonic_input_ignored():
    p = TemporalPredictor()
    p.add(0.0, 0.2, 0.02)
    p.add(float("nan"), 0.2, 0.02)
    p.add(0.5, float("inf"), 0.02)
    p.add(0.0, 0.3, 0.02)
    assert len(p) == 1


def test_reset_clears():
    p = TemporalPredictor()
    _ramp(p, 0.02)
    p.reset("camera motion")
    assert len(p) == 0 and p.last_reset_reason == "camera motion"


def test_predictive_std_grows_with_horizon():
    rng = np.random.default_rng(3)
    p = TemporalPredictor(fit_window_s=5.0)
    for i in range(50):
        p.add(i * 0.1, 0.3 + rng.normal(0, 0.02), 0.02)
    assert p.predict(5.0).pred_std > p.predict(1.0).pred_std


def test_tracker_errors():
    tr = PredictionTracker()
    tr.add(0.0, 1.0, 0.5)
    tr.add(0.5, 1.0, 0.7)
    tr.observe(0.9, 0.4)                          # nothing due yet
    assert tr.n == 0
    tr.observe(1.0, 0.4)                          # first prediction due
    assert tr.n == 1 and tr.mae() == pytest.approx(0.1)
    tr.observe(1.6, 0.5)
    assert tr.n == 2 and tr.rmse() == pytest.approx(math.sqrt((0.01 + 0.04) / 2))
