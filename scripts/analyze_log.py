"""Summarise logs/measurements.csv: runtime performance, risk levels, prediction error.
  python scripts/analyze_log.py [path_to_csv]
Prediction error compares each logged prediction with the Gaussian mean measured at
(t + horizon). Numbers come only from the data actually logged.
"""
import csv
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def col(rows, name):
    out = []
    for r in rows:
        try:
            out.append(float(r[name]))
        except (ValueError, KeyError):
            out.append(float("nan"))
    return np.array(out)


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "logs" / "measurements.csv"
    if not path.exists():
        raise SystemExit(f"{path} not found - run src/main.py first.")
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise SystemExit("Log is empty.")
    t, mean, pred, hz = col(rows, "t"), col(rows, "mean"), col(rows, "pred"), col(rows, "horizon_s")
    lat, fps = col(rows, "latency_ms"), col(rows, "fps")
    print(f"rows: {len(rows)}   duration: {np.nanmax(t) - np.nanmin(t):.1f}s")
    print(f"latency ms: mean {np.nanmean(lat):.1f}  p95 {np.nanpercentile(lat, 95):.1f}  max {np.nanmax(lat):.1f}")
    print(f"FPS (smoothed): mean {np.nanmean(fps):.1f}")
    print("risk levels:", dict(Counter(r["level"] for r in rows)))
    print(f"serial connected in {100 * np.nanmean(col(rows, 'serial_ok')):.0f}% of rows")

    errs = []
    for i in range(len(rows)):
        if np.isfinite(pred[i]) and np.isfinite(hz[i]):
            j = int(np.searchsorted(t, t[i] + hz[i]))
            if j < len(rows) and np.isfinite(mean[j]):
                errs.append(pred[i] - mean[j])
    if errs:
        e = np.array(errs)
        print(f"prediction error (apparent coverage fraction): n={e.size} "
              f"MAE {np.mean(np.abs(e)):.4f}  RMSE {np.sqrt(np.mean(e ** 2)):.4f}  bias {np.mean(e):+.4f}")
    else:
        print("prediction error: not enough predictions logged yet")


if __name__ == "__main__":
    main()
