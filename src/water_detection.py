"""Classical candidate-water detector (baseline). Output is CANDIDATE water, not confirmed.

Idea: puddles tend to be (a) smooth (low local texture), (b) low colour saturation,
and (c) brighter or darker than the typical road surface in the ROI.
"""
from dataclasses import dataclass, field

try:
    import cv2
except ImportError:
    cv2 = None
import numpy as np
from portable_vision import blur_gray_bgr, local_std, clean_mask, boundary, overlay_bgr


@dataclass
class DetectionResult:
    mask: np.ndarray                 # uint8 0/255, same size as frame
    overlay: np.ndarray              # BGR visualisation
    candidate_px: int
    quality: float                   # 0..1, PROVISIONAL heuristic (uncalibrated)
    diagnostics: list = field(default_factory=list)
    v_ref_used: float = float("nan")   # brightness reference actually used
    v_median: float = float("nan")     # this frame's ROI median brightness (for locking a reference)


def _odd(k: int) -> int:
    k = max(1, int(k))
    return k if k % 2 == 1 else k + 1


def _local_std(gray: np.ndarray, k: int) -> np.ndarray:
    if cv2 is None:
        return local_std(gray, k)
    g = gray.astype(np.float32)
    mean = cv2.blur(g, (k, k))
    sq = cv2.blur(g * g, (k, k))
    return np.sqrt(np.maximum(sq - mean * mean, 0.0))


def detect_candidate_water(frame_bgr: np.ndarray, roi_mask: np.ndarray, p: dict) -> DetectionResult:
    diag = ["Candidate water only - NOT confirmed water."]
    roi_px = int(np.count_nonzero(roi_mask))
    empty = np.zeros(roi_mask.shape, np.uint8)
    if roi_px == 0:
        diag.append("ROI is empty/invalid.")
        return DetectionResult(empty, frame_bgr.copy(), 0, 0.0, diag)

    if cv2 is None:
        s, v, gray = blur_gray_bgr(frame_bgr, p["blur_ksize"])
    else:
        blur = cv2.GaussianBlur(frame_bgr, (_odd(p["blur_ksize"]),) * 2, 0)
        hsv = cv2.cvtColor(blur, cv2.COLOR_BGR2HSV)
        gray = cv2.cvtColor(blur, cv2.COLOR_BGR2GRAY)
        s, v = hsv[..., 1], hsv[..., 2]

    in_roi = roi_mask > 0
    v_median = float(np.median(v[in_roi]))
    # "Typical road brightness": a locked dry-road reference if configured, otherwise the
    # per-frame ROI median (which flips to the water brightness once water covers >50% of the ROI).
    v_ref = p.get("v_ref")
    v_ref = v_median if v_ref is None else float(v_ref)
    smooth = _local_std(gray, _odd(p["texture_ksize"])) < p["texture_max"]
    low_sat = s < p["sat_max"]
    deviates = np.abs(v.astype(np.float32) - v_ref) > p["dev_min"]

    mask = ((smooth & low_sat & deviates & in_roi) * 255).astype(np.uint8)

    min_area = max(1, int(p["min_region_area_frac"] * roi_px))
    if cv2 is None:
        mask = clean_mask(mask>0, in_roi, p["morph_kernel"], min_area)
    else:
        k = _odd(p["morph_kernel"])
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        mask[~in_roi] = 0
        n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        cleaned = np.zeros_like(mask)
        for i in range(1, n):
            if stats[i, cv2.CC_STAT_AREA] >= min_area:
                cleaned[labels == i] = 255
        mask = cleaned
    cand_px = int(np.count_nonzero(mask))

    # --- Provisional quality heuristic (not calibrated) ---
    v_roi = v[in_roi]
    bad_exposure = float(np.mean((v_roi < 15) | (v_roi > 245)))
    exposure_score = 1.0 - min(1.0, bad_exposure * 2.0)
    edges = boundary(mask) if cv2 is None else cv2.morphologyEx(mask, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0
    ambiguous = float(np.count_nonzero(edges & in_roi)) / roi_px
    ambiguity_score = 1.0 - min(1.0, ambiguous * 10.0)
    quality = float(exposure_score * ambiguity_score)

    if bad_exposure > 0.2:
        diag.append("Large part of ROI is over/under-exposed.")
    if cand_px / roi_px > 0.8:
        diag.append("Coverage >80%: brightness reference may be invalid (lock a dry reference: key c).")
    if ambiguous > 0.05:
        diag.append("Many ambiguous boundary pixels (fragmented detection).")

    if cv2 is None:
        overlay = overlay_bgr(frame_bgr,mask,roi_mask)
    else:
        overlay = frame_bgr.copy()
        tint = np.zeros_like(overlay)
        tint[mask > 0] = (255, 120, 0)
        overlay = cv2.addWeighted(overlay, 1.0, tint, 0.5, 0)
        cnts, _ = cv2.findContours(roi_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(overlay, cnts, -1, (0, 255, 255), 2)
    return DetectionResult(mask, overlay, cand_px, quality, diag, v_ref, v_median)
