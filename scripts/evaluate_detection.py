"""Evaluate the detector against labelled masks.

Layout:  data/calibration/images/NAME.jpg   +   data/calibration/masks/NAME.png
(mask: white = water, black = not water). Uses the ROI and detection settings in
config/config.json; all metrics are computed inside the ROI.
  python scripts/evaluate_detection.py
Only real labelled images give real numbers - this script never invents any.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cv2
import numpy as np

from configuration import load_config
from coverage_estimator import estimate_coverage
from evaluation import coverage_errors, segmentation_metrics
from roi_manager import build_roi_mask
from water_detection import detect_candidate_water


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", default=str(ROOT / "data/calibration/images"))
    ap.add_argument("--masks", default=str(ROOT / "data/calibration/masks"))
    a = ap.parse_args()
    cfg = load_config()
    imgs = sorted(p for p in Path(a.images).glob("*") if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
    if not imgs:
        raise SystemExit(f"No images in {a.images}. Add images + matching masks first.")
    tot = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    est, ref = [], []
    print(f"{'image':28s} {'prec':>6s} {'rec':>6s} {'F1':>6s} {'IoU':>6s} {'cov_est':>8s} {'cov_ref':>8s}")
    for p in imgs:
        mp = Path(a.masks) / (p.stem + ".png")
        img, gt = cv2.imread(str(p)), cv2.imread(str(mp), cv2.IMREAD_GRAYSCALE)
        if img is None or gt is None:
            print(f"{p.name:28s} skipped (missing image or mask)")
            continue
        h, w = img.shape[:2]
        gt = cv2.resize(gt, (w, h), interpolation=cv2.INTER_NEAREST)
        roi = build_roi_mask(cfg["roi"]["polygon_norm"], w, h)
        res = detect_candidate_water(img, roi, cfg["detection"])
        m = segmentation_metrics(res.mask, gt, roi)
        for k in tot:
            tot[k] += m[k]
        ce, cr = estimate_coverage(res.mask, roi), estimate_coverage(gt, roi)
        if ce and cr:
            est.append(ce["fraction"]); ref.append(cr["fraction"])
        print(f"{p.name:28s} {m['precision']:6.2f} {m['recall']:6.2f} {m['f1']:6.2f} {m['iou']:6.2f} "
              f"{ce['fraction'] if ce else float('nan'):8.3f} {cr['fraction'] if cr else float('nan'):8.3f}")
    tp, fp, fn, tn = (tot[k] for k in ("tp", "fp", "fn", "tn"))
    d = lambda a_, b_: a_ / b_ if b_ else float("nan")
    print("\nOVERALL (pixel-pooled):")
    print(f"  precision {d(tp, tp + fp):.3f}  recall {d(tp, tp + fn):.3f}  F1 {d(2 * tp, 2 * tp + fp + fn):.3f}"
          f"  IoU {d(tp, tp + fp + fn):.3f}  FPR {d(fp, fp + tn):.3f}  FNR {d(fn, fn + tp):.3f}")
    ce = coverage_errors(est, ref)
    print(f"  coverage MAE {ce['mae']:.4f}  RMSE {ce['rmse']:.4f}  (n={ce['n']} images)")


if __name__ == "__main__":
    main()
