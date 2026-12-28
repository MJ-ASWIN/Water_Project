"""Gaussian model of apparent water coverage:  f_t ~ Normal(mu_t, sigma_t^2).

mu_t   = mean of the last `smooth_n` coverage measurements.
sigma_t = sqrt(sigma_floor^2 + s_res^2) * (1 + quality_inflation * (1 - quality))
          clipped to [sigma_floor, sigma_ceiling]
  s_res  = std of residuals around a straight line fitted to the recent window.
           Removing the linear trend means steady genuine change is NOT counted as
           measurement noise; curved/abrupt real change still inflates sigma (conservative).
  sigma_floor = assumed systematic detector error (a MODELLING ASSUMPTION).

!! These sigmas are HEURISTIC and PROVISIONAL until calibrated against labelled
   masks (see scripts/evaluate_detection.py and docs).
!! Coverage lives in [0, 1] but a Gaussian is unbounded: intervals are clipped to
   [0, 1]; near 0 or 1 the Gaussian is a poor description (a Beta / logit-normal
   model would be the next improvement).
"""
import math
from collections import deque
from dataclasses import asdict, dataclass
from typing import Optional

import numpy as np

try:
    from scipy.stats import norm as _norm
except Exception:                                   # SciPy missing -> math fallback
    _norm = None


def normal_sf(z: float) -> float:
    """Survival function 1 - Phi(z) (numerically accurate in the tails)."""
    if _norm is not None:
        return float(_norm.sf(z))
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def _finite(*vals) -> bool:
    try:
        return all(math.isfinite(float(v)) for v in vals)
    except (TypeError, ValueError):
        return False


def exceedance_probability(mu: float, sigma: float, c: float) -> float:
    """P(f > c) = 1 - Phi((c - mu) / sigma). NaN for invalid input; a step
    function when sigma is (numerically) zero."""
    if not _finite(mu, sigma, c):
        return float("nan")
    mu, sigma, c = float(mu), float(sigma), float(c)
    if sigma < 1e-9:
        return 1.0 if mu > c else (0.5 if mu == c else 0.0)
    return min(1.0, max(0.0, normal_sf((c - mu) / sigma)))


def confidence_interval(mu: float, sigma: float, z: float = 1.96, clip: bool = True):
    lo, hi = mu - z * sigma, mu + z * sigma
    if clip:
        lo, hi = max(0.0, lo), min(1.0, hi)
    return lo, hi


@dataclass
class GaussianEstimate:
    mean: float
    std: float
    ci_low: float
    ci_high: float
    p_exceed: float
    threshold: float
    quality: float
    n: int
    provisional: bool = True        # heuristic sigma, not calibrated

    def to_dict(self) -> dict:
        return asdict(self)


class GaussianCoverageModel:
    def __init__(self, window: int = 15, smooth_n: int = 5, min_samples: int = 5,
                 sigma_floor: float = 0.02, sigma_ceiling: float = 0.25,
                 quality_inflation: float = 2.0, threshold: float = 0.30,
                 ci_z: float = 1.96, max_missing: int = 5):
        self.smooth_n, self.min_samples = smooth_n, min_samples
        self.sigma_floor, self.sigma_ceiling = sigma_floor, sigma_ceiling
        self.quality_inflation, self.threshold, self.ci_z = quality_inflation, threshold, ci_z
        self.max_missing = max_missing
        self._buf: deque = deque(maxlen=window)     # (t, coverage, quality)
        self._missing = 0

    def reset(self) -> None:
        self._buf.clear()
        self._missing = 0

    def update(self, t: float, coverage: Optional[float], quality: float = 1.0
               ) -> Optional[GaussianEstimate]:
        """Add one measurement. Missing / non-finite input yields None; after
        `max_missing` consecutive bad inputs the history is discarded."""
        if coverage is None or not _finite(t, coverage, quality):
            self._missing += 1
            if self._missing >= self.max_missing:
                self._buf.clear()
            return None
        self._missing = 0
        cov = min(1.0, max(0.0, float(coverage)))   # clamp out-of-range values
        q = min(1.0, max(0.0, float(quality)))
        if self._buf and float(t) <= self._buf[-1][0]:
            return self.estimate()                  # ignore non-monotonic timestamps
        self._buf.append((float(t), cov, q))
        return self.estimate()

    def estimate(self) -> Optional[GaussianEstimate]:
        n = len(self._buf)
        if n < self.min_samples:
            return None
        arr = np.array(self._buf, dtype=float)
        ts, ys, qs = arr[:, 0], arr[:, 1], arr[:, 2]
        if n >= 3 and ts[-1] - ts[0] > 1e-6:
            x = ts - ts[-1]
            coef = np.polyfit(x, ys, 1)
            resid = ys - np.polyval(coef, x)
            s_res = math.sqrt(float(np.sum(resid ** 2)) / (n - 2))
        else:
            s_res = float(np.std(ys))
        k = min(self.smooth_n, n)
        mu = float(np.mean(ys[-k:]))
        q = float(np.mean(qs[-k:]))
        sigma = math.sqrt(self.sigma_floor ** 2 + s_res ** 2)
        sigma *= 1.0 + self.quality_inflation * (1.0 - q)
        sigma = min(self.sigma_ceiling, max(self.sigma_floor, sigma))
        lo, hi = confidence_interval(mu, sigma, self.ci_z)
        return GaussianEstimate(mu, sigma, lo, hi,
                                exceedance_probability(mu, sigma, self.threshold),
                                self.threshold, q, n)
