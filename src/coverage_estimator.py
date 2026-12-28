"""coverage = candidate_water_pixels / valid_road_roi_pixels (image-area measure only)."""
from typing import Optional

import numpy as np


def estimate_coverage(mask: np.ndarray, roi_mask: np.ndarray) -> Optional[dict]:
    """Return None when the measurement is invalid (bad shapes or empty ROI)."""
    if mask is None or roi_mask is None or mask.shape != roi_mask.shape:
        return None
    roi_px = int(np.count_nonzero(roi_mask))
    if roi_px == 0:
        return None
    cand = int(np.count_nonzero((mask > 0) & (roi_mask > 0)))
    frac = cand / roi_px
    return {"fraction": frac, "percent": frac * 100.0, "candidate_px": cand, "roi_px": roi_px}
