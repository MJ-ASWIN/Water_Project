"""Road region-of-interest: polygon stored as fractions (resolution independent)."""
try:
    import cv2
except ImportError:
    cv2 = None
import numpy as np
from portable_vision import polygon_mask


def build_roi_mask(poly_norm, w: int, h: int) -> np.ndarray:
    if cv2 is None:
        return polygon_mask(poly_norm,w,h)
    mask = np.zeros((h, w), np.uint8)
    if not poly_norm or len(poly_norm) < 3:
        return mask
    pts = np.array([[round(x * w), round(y * h)] for x, y in poly_norm], np.int32)
    cv2.fillPoly(mask, [pts], 255)
    return mask


def select_roi(frame, window: str = "Select ROI"):
    """Left-click add point, right-click undo, Enter accept, Esc cancel."""
    if cv2 is None:
        raise RuntimeError("Interactive OpenCV ROI editor unavailable; use config or browser dashboard")
    h, w = frame.shape[:2]
    pts: list = []

    def on_mouse(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            pts.append((x, y))
        elif event == cv2.EVENT_RBUTTONDOWN and pts:
            pts.pop()

    cv2.namedWindow(window)
    cv2.setMouseCallback(window, on_mouse)
    while True:
        view = frame.copy()
        if pts:
            cv2.polylines(view, [np.array(pts, np.int32)], len(pts) >= 3, (0, 255, 255), 2)
            for p in pts:
                cv2.circle(view, p, 4, (0, 0, 255), -1)
        cv2.putText(view, "L-click add | R-click undo | Enter accept | Esc cancel",
                    (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
        cv2.imshow(window, view)
        key = cv2.waitKey(30) & 0xFF
        if key in (10, 13) and len(pts) >= 3:
            break
        if key == 27:
            cv2.destroyWindow(window)
            return None
    cv2.destroyWindow(window)
    return [[x / w, y / h] for x, y in pts]
