"""OpenCV dashboard: annotated frame + mask inset, history graph, status panel, events.

Chosen over Streamlit for the prototype: no extra dependency, no webcam re-open
on reruns, and it never blocks the vision loop. (Streamlit can be added later.)
"""
import math
import textwrap
from typing import Optional, Sequence

import cv2
import numpy as np

FONT = cv2.FONT_HERSHEY_SIMPLEX
COLORS = {"LOW": (60, 200, 60), "MEDIUM": (0, 210, 255),
          "HIGH": (50, 50, 240), "UNKNOWN": (170, 170, 170)}


def _put(img, text, org, scale=0.5, color=(235, 235, 235), thick=1):
    cv2.putText(img, text, org, FONT, scale, color, thick, cv2.LINE_AA)


def _f(v, fmt="{:.2f}", na="n/a"):
    if v is None:
        return na
    try:
        return na if not math.isfinite(float(v)) else fmt.format(v)
    except (TypeError, ValueError):
        return na


def draw_history_graph(canvas, x0, y0, gw, gh, hist, t_now, hist_s, info):
    cv2.rectangle(canvas, (x0, y0), (x0 + gw, y0 + gh), (28, 28, 28), -1)
    cv2.rectangle(canvas, (x0, y0), (x0 + gw, y0 + gh), (90, 90, 90), 1)
    horizon = info.get("horizon") or 0.0
    span = hist_s + horizon
    t_start = t_now - hist_s
    covs = [h[1] for h in hist if h[1] is not None]
    ymax = min(1.0, max(0.5, (max(covs) * 1.25) if covs else 0.5))
    pad = 18

    def X(t):
        return int(x0 + (t - t_start) / span * gw)

    def Y(v):
        return int(y0 + gh - pad - (min(max(v, 0.0), ymax) / ymax) * (gh - 2 * pad))

    thr = info.get("threshold")
    if thr is not None and thr <= ymax:
        cv2.line(canvas, (x0, Y(thr)), (x0 + gw, Y(thr)), (60, 60, 200), 1)
        _put(canvas, f"thr {thr * 100:.0f}%", (x0 + 4, Y(thr) - 3), 0.35, (120, 120, 255))
    cv2.line(canvas, (X(t_now), y0), (X(t_now), y0 + gh), (80, 80, 80), 1)   # "now"

    def poly(idx, color, thick):
        pts = [(X(h[0]), Y(h[idx])) for h in hist if h[idx] is not None and h[0] >= t_start]
        if len(pts) > 1:
            cv2.polylines(canvas, [np.array(pts, np.int32)], False, color, thick, cv2.LINE_AA)

    poly(1, (130, 130, 130), 1)       # raw coverage
    poly(2, (255, 220, 120), 2)       # Gaussian mean
    pred, ps, mu = info.get("predicted"), info.get("pred_std"), info.get("mu")
    if pred is not None and math.isfinite(pred) and mu is not None:
        p1, p2 = (X(t_now), Y(mu)), (X(t_now + horizon), Y(pred))
        cv2.line(canvas, p1, p2, (0, 220, 255), 2, cv2.LINE_AA)
        cv2.circle(canvas, p2, 4, (0, 220, 255), -1)
        if ps is not None and math.isfinite(ps):
            cv2.line(canvas, (p2[0], Y(pred + ps)), (p2[0], Y(pred - ps)), (0, 220, 255), 1)
    _put(canvas, f"coverage history ({hist_s:.0f}s) | grey raw, blue mean, yellow prediction",
         (x0 + 6, y0 + 13), 0.38, (200, 200, 200))
    _put(canvas, f"{ymax * 100:.0f}%", (x0 + gw - 40, y0 + 28), 0.35, (160, 160, 160))
    _put(canvas, "0%", (x0 + gw - 28, y0 + gh - 6), 0.35, (160, 160, 160))


def render_dashboard(overlay: np.ndarray, mask: Optional[np.ndarray], info: dict,
                     hist: Sequence, events: Sequence[str], panel_w: int = 420,
                     hist_s: float = 30.0, graph_h: int = 150) -> np.ndarray:
    h, w = overlay.shape[:2]
    canvas = np.full((h + graph_h, w + panel_w, 3), 22, np.uint8)
    view = overlay.copy()
    if mask is not None and mask.shape[:2] == (h, w):
        mw, mh = w // 4, h // 4
        small = cv2.cvtColor(cv2.resize(mask, (mw, mh), interpolation=cv2.INTER_NEAREST),
                             cv2.COLOR_GRAY2BGR)
        view[h - mh - 8:h - 8, w - mw - 8:w - 8] = small
        cv2.rectangle(view, (w - mw - 8, h - mh - 8), (w - 8, h - 8), (255, 255, 255), 1)
        _put(view, "mask", (w - mw - 4, h - mh - 12), 0.4)
    canvas[:h, :w] = view
    t_now = info.get("t", 0.0)
    draw_history_graph(canvas, 0, h, w, graph_h, hist, t_now, hist_s, info)

    x, y, step = w + 12, 0, 19
    level = info.get("level", "UNKNOWN")
    col = COLORS.get(level, COLORS["UNKNOWN"])
    cv2.rectangle(canvas, (w, 0), (w + panel_w, 52), col, -1)
    _put(canvas, f"RISK: {level}", (x, 36), 1.0, (20, 20, 20), 2)
    y = 72
    _put(canvas, f"Score: {_f(info.get('score'))}   (experimental visual estimate)", (x, y), 0.45)
    y += 6
    for line in sum((textwrap.wrap(r, 52) for r in info.get("reasons", [])[:4]), [])[:7]:
        y += 17
        _put(canvas, line, (x, y), 0.4, (190, 190, 190))
    y += 10
    cov = info.get("coverage")
    rows = [
        f"Coverage now: {_f(None if cov is None else cov * 100, '{:.1f}')}%  (candidate water)",
        f"Gaussian: mean {_f(info.get('mu'))} +/- {_f(info.get('sigma'))}  [provisional]",
        f"95% CI: [{_f(info.get('ci_low'))}, {_f(info.get('ci_high'))}]",
        f"P(cov > {_f(info.get('threshold'))}) = {_f(info.get('p_exceed'))}",
        f"Predicted +{_f(info.get('horizon'), '{:.0f}')}s: {_f(info.get('predicted'))} "
        f"+/- {_f(info.get('pred_std'))}  slope {_f(info.get('slope'), '{:+.3f}')}/s",
        f"Detection quality: {_f(info.get('quality'))}   samples: {info.get('n', 0)}",
        f"Camera: {info.get('cam_status', '?')}   Ref: {info.get('ref', 'auto')}",
        f"ESP32: {info.get('serial_status', '?')}",
        f"Last command: {info.get('cmd', '-')}",
        f"FPS {_f(info.get('fps'), '{:.1f}')}   latency {_f(info.get('latency_ms'), '{:.0f}')} ms",
    ]
    for r in rows:
        y += step
        _put(canvas, r[:60], (x, y), 0.46)
    diag = info.get("diag")
    if diag:
        y += step
        _put(canvas, str(diag)[:62], (x, y), 0.38, (0, 180, 255))
    y += 26
    _put(canvas, "Events:", (x, y), 0.45, (200, 200, 120))
    for ev in list(events)[-6:]:
        y += 16
        _put(canvas, ev[:64], (x, y), 0.38, (180, 180, 180))
    return canvas
