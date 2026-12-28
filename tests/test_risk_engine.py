import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest

from configuration import DEFAULTS
from risk_engine import RiskEngine, RiskInputs, classify_score, compute_score

CFG = dict(DEFAULTS["risk"])


def good(**kw):
    base = dict(coverage_mu=0.05, sigma=0.03, p_exceed=0.0, predicted=0.05, pred_std=0.02,
                quality=0.9, n_samples=15, camera_ok=True, roi_ok=True,
                camera_moving=False, trend_reliable=True)
    base.update(kw)
    return RiskInputs(**base)


def test_classification_boundaries():
    m, h = CFG["medium_threshold"], CFG["high_threshold"]
    assert classify_score(m - 1e-9, m, h) == "LOW"
    assert classify_score(m, m, h) == "MEDIUM"
    assert classify_score(h - 1e-9, m, h) == "MEDIUM"
    assert classify_score(h, m, h) == "HIGH"
    assert classify_score(0.0, m, h) == "LOW" and classify_score(1.0, m, h) == "HIGH"


def test_score_weights_and_normalisation():
    s, comp, used = compute_score(0.5, 1.0, 0.5, CFG)       # everything saturated
    assert s == pytest.approx(1.0) and used
    s2, comp2, used2 = compute_score(0.5, 1.0, None, CFG)   # prediction dropped, renormalised
    assert s2 == pytest.approx(1.0) and not used2 and "predicted" not in comp2
    s3, _, _ = compute_score(0.0, 0.0, 0.0, CFG)
    assert s3 == 0.0


def test_low_medium_high_levels():
    assert RiskEngine(CFG).assess(good()).level == "LOW"
    mid = RiskEngine(CFG).assess(good(coverage_mu=0.22, predicted=0.22, p_exceed=0.0))
    assert mid.level == "MEDIUM"
    hi = RiskEngine(CFG).assess(good(coverage_mu=0.5, predicted=0.5, p_exceed=1.0))
    assert hi.level == "HIGH" and hi.score >= CFG["high_threshold"]


def test_low_never_claims_safe():
    r = RiskEngine(CFG).assess(good())
    assert any("NOT a guarantee" in x for x in r.reasons)


@pytest.mark.parametrize("kw,word", [
    (dict(camera_ok=False), "Camera unavailable"),
    (dict(roi_ok=False), "ROI"),
    (dict(camera_moving=True), "movement"),
    (dict(n_samples=2), "Insufficient"),
    (dict(quality=0.1), "quality"),
    (dict(sigma=0.5), "Uncertainty"),
    (dict(coverage_mu=None), "No valid coverage"),
    (dict(quality=None), "quality unknown"),
])
def test_unknown_conditions(kw, word):
    r = RiskEngine(CFG).assess(good(**kw))
    assert r.level == "UNKNOWN" and r.score is None
    assert any(word in x for x in r.reasons)


def test_unreliable_trend_drops_prediction_term():
    r = RiskEngine(CFG).assess(good(trend_reliable=False, predicted=0.9))
    assert "predicted" not in r.components


def test_escalation_immediate_deescalation_delayed():
    cfg = dict(CFG, deescalate_frames=3)
    e = RiskEngine(cfg)
    hi = good(coverage_mu=0.5, predicted=0.5, p_exceed=1.0)
    lo = good()
    assert e.assess(lo).level == "LOW"
    assert e.assess(hi).level == "HIGH"                      # immediate
    assert e.assess(lo).level == "HIGH"                      # held (1/3)
    assert e.assess(lo).level == "HIGH"                      # held (2/3)
    assert e.assess(lo).level == "LOW"                       # released (3/3)


def test_unknown_is_immediate_and_recovers_immediately():
    cfg = dict(CFG, deescalate_frames=5)
    e = RiskEngine(cfg)
    e.assess(good(coverage_mu=0.5, predicted=0.5, p_exceed=1.0))
    assert e.assess(good(camera_ok=False)).level == "UNKNOWN"
    assert e.assess(good()).level == "LOW"
