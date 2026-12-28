# Mathematical explanation (engineering view)

All quantities describe **apparent visual coverage** of candidate water inside the road ROI
(an image-area fraction in [0, 1]). They are not depth, volume, current or safety.

## 1. Coverage
`coverage = candidate_water_pixels_in_ROI / ROI_pixels` (src/coverage_estimator.py).
Returns "invalid" (None) for an empty ROI or mismatched mask.

## 2. Gaussian model (src/gaussian_model.py)
`f_t ~ Normal(mu_t, sigma_t^2)`
* `mu_t` = mean of the last `smooth_n` coverage measurements.
* `s_res` = standard deviation of residuals about a straight line fitted to the last `window`
  frames. Fitting the line first means a *steady genuine change* of the scene is not
  mis-counted as measurement noise (noise vs. real change).
* `sigma_t = sqrt(sigma_floor^2 + s_res^2) * (1 + quality_inflation*(1 - quality))`, clipped to
  `[sigma_floor, sigma_ceiling]`. `sigma_floor` is an assumed systematic detector error.
* 95% interval: `mu +/- 1.96 sigma`, clipped to [0, 1].
* Exceedance: `P(f_t > c) = 1 - Phi((c - mu_t)/sigma_t)` using SciPy `norm.sf` (accurate in the
  tails). `sigma -> 0` becomes a step function; NaN/inf inputs return NaN.

**Provisional:** sigma is a heuristic, not a calibrated statistic. Calibration needs labelled
masks: compare predicted intervals with actual errors (e.g. does the 95% interval contain the
reference coverage ~95% of the time?). A Gaussian is unbounded while coverage is bounded;
near 0 or 1 a Beta or logit-normal model would be better.

## 3. Temporal prediction (src/temporal_model.py)
Baseline: `slope = (f_t - f_prev)/dt`, `pred = f_t + slope*horizon` (function `baseline_prediction`).
Used model: weighted least squares line through the last `fit_window_s` seconds of
`(t, mu, sigma)` with weights `1/sigma^2` and **real timestamps**.
* Slope clipped to `+/- max_slope_per_s`; prediction clipped to [0, 1].
* Predictive variance from the fit covariance: `Var(a) + h^2 Var(b) + 2h Cov(a,b)`, inflated by
  the reduced chi-square when the data scatter more than the stated sigmas.
* History is cleared after a time gap > `max_gap_s` and when the camera moves.
* `horizon_s` (default 3 s) is a **prototype parameter**, not a validated operational limit.
* PredictionTracker compares each prediction with the observation once its target time arrives
  (MAE, RMSE reported on exit and by scripts/analyze_log.py).

## 4. Risk score (src/risk_engine.py)
```
cov_norm  = clip(mu / coverage_full_scale, 0, 1)
pred_norm = clip(predicted / coverage_full_scale, 0, 1)
score = (w_cov*cov_norm + w_exc*P(f>c) + w_pred*pred_norm) / (sum of weights used)
```
The prediction term is dropped (weights renormalised) when the trend is unreliable.
`HIGH` if score >= high_threshold, `MEDIUM` if >= medium_threshold, else `LOW`.
`UNKNOWN` (fail-safe) if: camera unavailable, ROI invalid, camera moving, too few samples,
no valid estimate, sigma > max_sigma, or quality < min_quality.
De-escalation (HIGH->MEDIUM->LOW) needs `deescalate_frames` consecutive lower readings;
escalation and UNKNOWN are immediate. Weights and thresholds live in config/config.json and
are configured values, **not empirically validated**.
