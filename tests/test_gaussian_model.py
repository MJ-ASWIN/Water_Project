import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pytest

from gaussian_model import (GaussianCoverageModel, confidence_interval,
                            exceedance_probability)


def test_exceedance_known_values():
    assert exceedance_probability(0.3, 0.1, 0.3) == pytest.approx(0.5)
    assert exceedance_probability(0.5, 0.1, 0.3) == pytest.approx(0.97725, abs=1e-4)
    assert exceedance_probability(0.1, 0.1, 0.3) == pytest.approx(0.02275, abs=1e-4)


def test_exceedance_zero_sigma_is_step():
    assert exceedance_probability(0.5, 0.0, 0.3) == 1.0
    assert exceedance_probability(0.1, 0.0, 0.3) == 0.0
    assert exceedance_probability(0.3, 0.0, 0.3) == 0.5


def test_exceedance_invalid_inputs_are_nan():
    assert math.isnan(exceedance_probability(float("nan"), 0.1, 0.3))
    assert math.isnan(exceedance_probability(None, 0.1, 0.3))
    assert math.isnan(exceedance_probability(0.2, float("inf"), 0.3))


def test_exceedance_extreme_tail_stays_in_bounds():
    p = exceedance_probability(0.0, 1e-6, 1.0)
    assert 0.0 <= p <= 1e-12


def test_confidence_interval_clipped():
    lo, hi = confidence_interval(0.02, 0.1)
    assert lo == 0.0 and hi == pytest.approx(0.216)
    lo, hi = confidence_interval(0.98, 0.1)
    assert hi == 1.0


def _feed(model, values, dt=0.1, quality=1.0):
    est = None
    for i, v in enumerate(values):
        est = model.update(i * dt, v, quality)
    return est


def test_needs_min_samples():
    m = GaussianCoverageModel(min_samples=5)
    assert _feed(m, [0.2] * 4) is None
    assert _feed(GaussianCoverageModel(min_samples=5), [0.2] * 5) is not None


def test_constant_coverage_gives_floor_sigma():
    m = GaussianCoverageModel(sigma_floor=0.02)
    est = _feed(m, [0.2] * 20)
    assert est.mean == pytest.approx(0.2)
    assert est.std == pytest.approx(0.02)
    assert est.p_exceed < 1e-6 and est.provisional


def test_linear_trend_is_not_counted_as_noise():
    m = GaussianCoverageModel(sigma_floor=0.02)
    est = _feed(m, [0.1 + 0.02 * i for i in range(15)], dt=1.0)
    assert est.std < 0.03


def test_noise_raises_sigma():
    rng = np.random.default_rng(0)
    est = _feed(GaussianCoverageModel(), list(0.3 + rng.normal(0, 0.05, 15)))
    assert est.std > 0.04


def test_low_quality_inflates_sigma():
    hi = _feed(GaussianCoverageModel(), [0.2] * 10, quality=1.0)
    lo = _feed(GaussianCoverageModel(), [0.2] * 10, quality=0.3)
    assert lo.std > hi.std


def test_out_of_range_is_clamped():
    est = _feed(GaussianCoverageModel(), [1.7] * 8)
    assert est.mean == 1.0
    est = _feed(GaussianCoverageModel(), [-0.4] * 8)
    assert est.mean == 0.0


def test_missing_and_invalid_observations():
    m = GaussianCoverageModel(max_missing=3)
    _feed(m, [0.2] * 8)
    assert m.update(5.0, None) is None
    assert m.update(5.1, float("nan")) is None
    assert m.update(5.2, None) is None               # third miss clears history
    assert m.update(5.3, 0.2) is None                # not enough samples again


def test_non_monotonic_time_ignored():
    m = GaussianCoverageModel()
    _feed(m, [0.2] * 8)
    n_before = m.estimate().n
    m.update(0.0, 0.9)
    assert m.estimate().n == n_before
