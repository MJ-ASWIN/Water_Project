"""Detection / coverage evaluation metrics (all computed inside the ROI)."""
import math
from typing import Sequence

import numpy as np


def _div(a: float, b: float) -> float:
    return a / b if b > 0 else float("nan")


def segmentation_metrics(pred: np.ndarray, gt: np.ndarray, roi: np.ndarray) -> dict:
    r = roi > 0
    p, g = (pred > 0) & r, (gt > 0) & r
    tp = int(np.count_nonzero(p & g))
    fp = int(np.count_nonzero(p & ~g & r))
    fn = int(np.count_nonzero(~p & g & r))
    tn = int(np.count_nonzero(~p & ~g & r))
    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": _div(tp, tp + fp),
        "recall": _div(tp, tp + fn),
        "f1": _div(2 * tp, 2 * tp + fp + fn),
        "iou": _div(tp, tp + fp + fn),
        "fpr": _div(fp, fp + tn),
        "fnr": _div(fn, fn + tp),
    }


def coverage_errors(est: Sequence[float], ref: Sequence[float]) -> dict:
    e, r = np.asarray(est, float), np.asarray(ref, float)
    if e.size == 0 or e.shape != r.shape:
        return {"mae": float("nan"), "rmse": float("nan"), "n": 0}
    d = e - r
    return {"mae": float(np.mean(np.abs(d))), "rmse": float(math.sqrt(np.mean(d ** 2))),
            "n": int(e.size)}
