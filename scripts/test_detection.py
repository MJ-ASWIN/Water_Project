"""Live detector with tuning sliders.
Run:  python scripts/test_detection.py            (webcam)
      python scripts/test_detection.py clip.mp4   (video file)
Keys: q quit | r redraw ROI | s save ROI + sliders to config/config.json
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import cv2
import numpy as np

from configuration import load_config, save_config
from coverage_estimator import estimate_coverage
from roi_manager import build_roi_mask, select_roi
from water_detection import detect_candidate_water


def main() -> None:
    cfg = load_config()
    cam = cfg["camera"]
    src = sys.argv[1] if len(sys.argv) > 1 else cam["index"]
    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        raise SystemExit("Could not open video source.")
    if isinstance(src, int):
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, cam["width"])
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cam["height"])

    det = cfg["detection"]
    cv2.namedWindow("Controls")
    cv2.imshow("Controls", np.zeros((1, 400), np.uint8))
    nop = lambda _: None
    cv2.createTrackbar("texture_max", "Controls", int(det["texture_max"]), 40, nop)
    cv2.createTrackbar("sat_max", "Controls", int(det["sat_max"]), 255, nop)
    cv2.createTrackbar("dev_min", "Controls", int(det["dev_min"]), 100, nop)

    t_prev = time.time()
    while True:
        ok, frame = cap.read()
        if not ok:
            if not isinstance(src, int):
                break                      # end of video file
            continue                       # dropped webcam frame
        h, w = frame.shape[:2]
        det["texture_max"] = cv2.getTrackbarPos("texture_max", "Controls")
        det["sat_max"] = cv2.getTrackbarPos("sat_max", "Controls")
        det["dev_min"] = cv2.getTrackbarPos("dev_min", "Controls")

        roi_mask = build_roi_mask(cfg["roi"]["polygon_norm"], w, h)
        res = detect_candidate_water(frame, roi_mask, det)
        cov = estimate_coverage(res.mask, roi_mask)

        now = time.time()
        fps = 1.0 / max(now - t_prev, 1e-6)
        t_prev = now
        txt = f"Coverage: {cov['percent']:.1f}%" if cov else "Coverage: INVALID"
        cv2.putText(res.overlay, f"{txt}  Q:{res.quality:.2f}  FPS:{fps:.0f}", (10, 25),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 0), 2)
        cv2.putText(res.overlay, res.diagnostics[-1], (10, h - 12),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 200, 255), 1)
        mask_bgr = cv2.cvtColor(res.mask, cv2.COLOR_GRAY2BGR)
        cv2.imshow("Detection | Mask", np.hstack([res.overlay, mask_bgr]))

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord("r"):
            poly = select_roi(frame)
            if poly:
                cfg["roi"]["polygon_norm"] = poly
        if key == ord("s"):
            save_config(cfg)
            print("Saved config/config.json")
    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
