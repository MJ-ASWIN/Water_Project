"""Short-term prediction of APPARENT visual coverage (not depth, flow or safety).

Method: weighted least-squares straight line through the recent (t, mu, sigma)
history (weights 1/sigma^2), using real timestamps. The slope is clipped to
+/- max_slope_per_s and the prediction to [0, 1]. Predictive std comes from the
fit covariance, scaled up when the data scatter more than the stated sigmas
(chi-square inflation). The prediction horizon is a PROTOTYPE parameter, not a
validated operational limit. History is cleared after a long time gap and by
`reset()` (e.g. when the camera moves).
"""
import math
from collections import deque
from dataclasses import dataclass
from typing import Optional

import numpy as np


def baseline_prediction(f_t: float, f_prev: float, dt: float, horizon_s: float) -> float:
    """slope = (f_t - f_prev)/dt ; predicted = f_t + slope*horizon (clipped to [0,1])."""
    if dt <= 0 or not all(math.isfinite(v) for v in (f_t, f_prev, dt, horizon_s)):
        return float(min(1.0, max(0.0, f_t)))
    return float(min(1.0, max(0.0, f_t + (f_t - f_prev) / dt * horizon_s)))


@dataclass
class TemporalPrediction:
    horizon_s: float
    slope_per_s: float
    current_fit: float
    predicted: float
    pred_std: float
    n: int
    reliable: bool
    reason: str


class TemporalPredictor:
    def __init__(self, history_s: float = 20.0, fit_window_s: float = 5.0,
                 min_span_s: float = 1.0, min_points: int = 6, horizon_s: float = 3.0,
                 max_slope_per_s: float = 0.2, max_gap_s: float = 2.0):
        self.history_s, self.fit_window_s = history_s, fit_window_s
        self.min_span_s, self.min_points = min_span_s, min_points
        self.horizon_s, self.max_slope = horizon_s, max_slope_per_s
        self.max_gap_s = max_gap_s
        self._h: deque = deque()                    # (t, mu, sigma)
        self.last_reset_reason = ""

    def __len__(self) -> int:
        return len(self._h)

    def reset(self, reason: str = "") -> None:
        self._h.clear()
        self.last_reset_reason = reason

    def add(self, t: float, mu: float, sigma: float) -> None:
        if not all(math.isfinite(float(v)) for v in (t, mu, sigma)):
            return
        sigma = max(float(sigma), 1e-3)
        if self._h:
            if t <= self._h[-1][0]:
                return                              # ignore non-monotonic time
            if t - self._h[-1][0] > self.max_gap_s:
                self.reset("time gap")              # missing frames: do not bridge them
        self._h.append((float(t), min(1.0, max(0.0, float(mu))), sigma))
        while self._h and self._h[0][0] < t - self.history_s:
            self._h.popleft()

    def predict(self, horizon_s: Optional[float] = None) -> TemporalPrediction:
        h = self.horizon_s if horizon_s is None else float(horizon_s)
        if not self._h:
            return TemporalPrediction(h, 0.0, float("nan"), float("nan"), float("nan"),
                                      0, False, "no data")
        t_last, mu_last, sig_last = self._h[-1]
        pts = [p for p in self._h if p[0] >= t_last - self.fit_window_s]
        n = len(pts)
        span = pts[-1][0] - pts[0][0]
        if n < self.min_points or span < self.min_span_s:
            return TemporalPrediction(h, 0.0, mu_last, mu_last, sig_last, n, False,
                                      "insufficient history")
        arr = np.array(pts, dtype=float)
        x, y, s = arr[:, 0] - t_last, arr[:, 1], arr[:, 2]
        w = 1.0 / s ** 2
        X = np.column_stack([np.ones(n), x])
        A = X.T @ (X * w[:, None])
        if abs(np.linalg.det(A)) < 1e-12:
            return TemporalPrediction(h, 0.0, mu_last, mu_last, sig_last, n, False,
                                      "degenerate fit")
        cov = np.linalg.inv(A)
        beta = cov @ (X.T @ (w * y))
        resid = y - X @ beta
        chi2_red = float(np.sum(w * resid ** 2)) / max(n - 2, 1)
        cov = cov * max(1.0, chi2_red)              # inflate if data scatter > stated sigma
        a, b = float(beta[0]), float(beta[1])
        b_c = min(self.max_slope, max(-self.max_slope, b))
        var = cov[0, 0] + h * h * cov[1, 1] + 2.0 * h * cov[0, 1]
        pred = min(1.0, max(0.0, a + b_c * h))
        return TemporalPrediction(h, b_c, min(1.0, max(0.0, a)), pred,
                                  math.sqrt(max(float(var), 0.0)), n, True, "ok")


class PredictionTracker:
    """Compares each prediction with the observation available once its target time arrives."""

    def __init__(self) -> None:
        self._pending: list = []
        self.errors: list = []                      # predicted - observed

    def add(self, t_now: float, horizon_s: float, predicted: float) -> None:
        if math.isfinite(predicted):
            self._pending.append((t_now + horizon_s, predicted))

    def clear_pending(self) -> None:
        """Discard predictions spanning invalid evidence, but keep completed errors."""
        self._pending.clear()

    def observe(self, t_now: float, observed: float) -> None:
        if not math.isfinite(observed):
            return
        keep = []
        for target, pred in self._pending:
            if target <= t_now:
                self.errors.append(pred - observed)
            else:
                keep.append((target, pred))
        self._pending = keep

    @property
    def n(self) -> int:
        return len(self.errors)

    def mae(self) -> float:
        return float(np.mean(np.abs(self.errors))) if self.errors else float("nan")

    def rmse(self) -> float:
        return float(np.sqrt(np.mean(np.square(self.errors)))) if self.errors else float("nan")
