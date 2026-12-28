"""Transparent, configurable visual risk scoring.

score = (w_cov*cov_norm + w_exc*P(cov>c) + w_pred*pred_norm) / sum(weights used)
  cov_norm  = clip(mean_coverage / coverage_full_scale, 0, 1)
  pred_norm = clip(predicted_coverage / coverage_full_scale, 0, 1)
  (the predicted term is dropped, weights renormalised, when the trend is unreliable)
level = HIGH if score >= high_threshold, MEDIUM if >= medium_threshold, else LOW.
UNKNOWN is a fail-safe when the evidence is missing/unreliable.

Weights/thresholds are CONFIGURED values, not empirically validated. LOW never
means "safe to cross": no depth, current, road damage or obstacles are measured.
"""
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

RANK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}


@dataclass
class RiskInputs:
    coverage_mu: Optional[float] = None
    sigma: Optional[float] = None
    p_exceed: Optional[float] = None
    predicted: Optional[float] = None
    pred_std: Optional[float] = None
    quality: Optional[float] = None
    n_samples: int = 0
    camera_ok: bool = True
    roi_ok: bool = True
    camera_moving: bool = False
    trend_reliable: bool = False


@dataclass
class RiskAssessment:
    level: str
    score: Optional[float]
    reasons: List[str] = field(default_factory=list)
    components: Dict[str, float] = field(default_factory=dict)


def _ok(v) -> bool:
    return v is not None and math.isfinite(float(v))


def compute_score(mu: float, p_exceed: float, predicted: Optional[float], cfg: dict
                  ) -> Tuple[float, Dict[str, float], bool]:
    wts = cfg["weights"]
    full = max(float(cfg["coverage_full_scale"]), 1e-6)
    comp = {
        "coverage": min(1.0, max(0.0, mu / full)),
        "exceed_prob": min(1.0, max(0.0, p_exceed)),
    }
    used = {"coverage": wts["coverage"], "exceed_prob": wts["exceed_prob"]}
    use_pred = _ok(predicted)
    if use_pred:
        comp["predicted"] = min(1.0, max(0.0, predicted / full))
        used["predicted"] = wts["predicted"]
    total = sum(used.values())
    score = sum(used[k] * comp[k] for k in used) / total if total > 0 else 0.0
    return float(score), comp, use_pred


def classify_score(score: float, medium: float, high: float) -> str:
    if score >= high:
        return "HIGH"
    if score >= medium:
        return "MEDIUM"
    return "LOW"


class RiskEngine:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self._level: Optional[str] = None
        self._down = 0

    def reset(self) -> None:
        self._level, self._down = None, 0

    def _unknown_reasons(self, i: RiskInputs) -> List[str]:
        c, r = self.cfg, []
        if not i.camera_ok:
            r.append("Camera unavailable / no valid frames")
        if not i.roi_ok:
            r.append("ROI invalid or empty")
        if i.camera_moving:
            r.append("Camera movement detected")
        if i.n_samples < c["min_samples"]:
            r.append(f"Insufficient history ({i.n_samples}/{c['min_samples']} samples)")
        if not _ok(i.coverage_mu) or not _ok(i.sigma) or not _ok(i.p_exceed):
            r.append("No valid coverage estimate")
        else:
            if i.sigma > c["max_sigma"]:
                r.append(f"Uncertainty too high (sigma {i.sigma:.2f} > {c['max_sigma']})")
        if _ok(i.quality) and i.quality < c["min_quality"]:
            r.append(f"Detection quality too low ({i.quality:.2f} < {c['min_quality']})")
        elif not _ok(i.quality):
            r.append("Detection quality unknown")
        return r

    def assess(self, i: RiskInputs) -> RiskAssessment:
        c = self.cfg
        why = self._unknown_reasons(i)
        if why:
            self._level, self._down = "UNKNOWN", 0
            return RiskAssessment("UNKNOWN", None, why)

        use_trend = bool(i.trend_reliable) and _ok(i.predicted)
        score, comp, used_pred = compute_score(
            i.coverage_mu, i.p_exceed, i.predicted if use_trend else None, c)
        raw = classify_score(score, c["medium_threshold"], c["high_threshold"])
        level = self._hysteresis(raw)

        reasons = [
            f"Score {score:.2f} -> {raw} (medium>={c['medium_threshold']}, "
            f"high>={c['high_threshold']})",
            f"Coverage {i.coverage_mu * 100:.0f}% (norm {comp['coverage']:.2f}), "
            f"P(cov>thr) {i.p_exceed:.2f}"
            + (f", predicted {i.predicted * 100:.0f}%" if used_pred
               else ", prediction not used (trend unreliable)"),
        ]
        if level != raw:
            reasons.append(f"Holding {level}: de-escalation {self._down}/{c['deescalate_frames']}")
        if level == "LOW":
            reasons.append("LOW is a low visual-risk estimate, NOT a guarantee of safe crossing")
        return RiskAssessment(level, score, reasons, comp)

    def _hysteresis(self, raw: str) -> str:
        """Escalate immediately; de-escalate only after N consecutive lower readings."""
        cur = self._level
        if cur is None or cur == "UNKNOWN" or RANK[raw] >= RANK[cur]:
            self._level, self._down = raw, 0
            return raw
        self._down += 1
        if self._down >= self.cfg["deescalate_frames"]:
            self._level, self._down = raw, 0
            return raw
        return cur
