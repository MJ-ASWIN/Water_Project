"""DWC-RE main application: webcam -> detection -> Gaussian -> prediction -> risk -> ESP32 + dashboard.

  python src/main.py --simulate                 (no ESP32 needed)
  python src/main.py --port COM4                (real ESP32)
  python src/main.py --video data/sample_videos/synthetic_rising_water.mp4 --simulate
  python src/main.py --video clip.mp4 --simulate --headless    (no windows, prints summary)

Keys: q quit | r redraw ROI | c lock dry-road reference | x clear it | s save config.
Experimental visual warning prototype - NOT a safety system. LOW never means safe.
"""
import argparse
import logging
import math
import sys
import time
from collections import Counter, deque

import cv2
import numpy as np

from camera import Camera
from configuration import ROOT, load_config, save_config, resolve_serial
from coverage_estimator import estimate_coverage
from dashboard import render_dashboard
from esp32_interface import Esp32Link
from event_logger import EventLogger
from gaussian_model import GaussianCoverageModel
from preprocessing import MotionDetector
from risk_engine import RiskEngine, RiskInputs
from roi_manager import build_roi_mask, select_roi
from temporal_model import PredictionTracker, TemporalPredictor
from water_detection import detect_candidate_water


def parse_args():
    ap = argparse.ArgumentParser(description="Dynamic Water-Crossing Risk Engine")
    ap.add_argument("--camera", type=int, help="camera index (overrides config)")
    ap.add_argument("--video", help="process a video file instead of the webcam")
    ap.add_argument("--port", help="ESP32 serial port, e.g. COM4 (overrides config)")
    ap.add_argument("--simulate", action="store_true", help="do not use real serial hardware")
    ap.add_argument("--headless", action="store_true", help="no windows; print a summary")
    ap.add_argument("--duration", type=float, help="stop after this many seconds")
    ap.add_argument("--lock-ref", action="store_true",
                    help="lock the dry-road brightness reference from the first ~1 s (scene must start dry)")
    return ap.parse_args()


def serial_status(link: Esp32Link) -> str:
    if link.simulate:
        return "SIMULATED (no hardware)"
    if link.connected:
        return f"CONNECTED {link.port}"
    err = f" - {link.last_error[:28]}" if link.last_error else ""
    return f"DISCONNECTED {link.port} (retrying){err}"


def percentile(vals, q):
    return float(np.percentile(vals, q)) if vals else float("nan")


def main() -> int:
    args = parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    cfg = load_config()
    cam_cfg = cfg["camera"]
    source = args.video if args.video else (args.camera if args.camera is not None
                                             else cam_cfg["index"])
    cam = Camera(source, cam_cfg["width"], cam_cfg["height"])
    if not cam.open():
        print(f"Could not open source {source!r}. Check camera.index in config/config.json.")
        return 1

    ev = EventLogger(ROOT / cfg["logging"]["measurements_csv"], ROOT / cfg["logging"]["events_log"])
    sc = cfg["serial"]
    port, simulate = resolve_serial(cfg, args.port, args.simulate)
    link = Esp32Link(port, sc["baud"], sc["heartbeat_s"], simulate=simulate)
    link.start()

    gm = GaussianCoverageModel(**cfg["uncertainty"])
    tp = TemporalPredictor(**cfg["temporal"])
    risk = RiskEngine(cfg["risk"])
    motion = MotionDetector(**cfg["motion"])
    tracker = PredictionTracker()
    dash = cfg["dashboard"]
    thr = cfg["uncertainty"]["threshold"]

    ev.event(f"Started. source={source!r} serial={serial_status(link)}")
    level_counts, latencies = Counter(), []
    hist: deque = deque()
    roi_mask, last_size = None, (cam_cfg["height"], cam_cfg["width"])
    prev_level, was_moving, fps_ema, frame_idx, rows = None, False, 0.0, 0, 0
    last_median = float('nan')
    t0, t_prev = time.monotonic(), time.perf_counter()
    delay_ms = 1
    warm: list = []

    try:
        while True:
            t_loop = time.perf_counter()
            ok, frame = cam.read()
            if cam.ended:
                break
            t = (frame_idx / cam.fps) if cam.is_file else (time.monotonic() - t0)
            if args.duration and t >= args.duration:
                break

            info = {"t": t, "threshold": thr, "horizon": tp.horizon_s,
                    "cam_status": "OK" if cam.healthy else "UNAVAILABLE"}
            overlay, mask = np.zeros((*last_size, 3), np.uint8), None
            inputs = RiskInputs(camera_ok=False)
            cov_frac = est = pred = None

            if not ok:
                if cam.healthy:                       # transient dropped frame
                    time.sleep(0.005)
                    continue
                info["diag"] = "No frames from camera"
            else:
                frame_idx += 1
                h, w = frame.shape[:2]
                last_size = (h, w)
                if roi_mask is None or roi_mask.shape != (h, w):
                    roi_mask = build_roi_mask(cfg["roi"]["polygon_norm"], w, h)
                shift, moving = motion.update(frame)
                if moving:
                    gm.reset()
                    tp.reset("camera motion")
                    if not was_moving:
                        ev.event(f"Camera movement detected (shift {shift:.1f}px) - resetting models",
                                 "WARN")
                elif was_moving:
                    ev.event("Camera steady again")
                was_moving = moving

                res = detect_candidate_water(frame, roi_mask, cfg["detection"])
                overlay, mask = res.overlay, res.mask
                last_median = res.v_median
                if args.lock_ref and cfg["detection"].get("v_ref") is None:
                    warm.append(res.v_median)
                    if len(warm) >= 15:
                        cfg["detection"]["v_ref"] = float(np.median(warm))
                        ev.event(f"Dry-road reference locked at {cfg['detection']['v_ref']:.0f}")
                cov = estimate_coverage(res.mask, roi_mask)
                if cov is not None:
                    cov_frac = cov["fraction"]
                if not moving:
                    est = gm.update(t, cov_frac, res.quality)
                if est is not None:
                    tp.add(t, est.mean, est.std)
                    pred = tp.predict()
                    tracker.observe(t, est.mean)
                    if pred.reliable:
                        tracker.add(t, pred.horizon_s, pred.predicted)
                inputs = RiskInputs(
                    coverage_mu=est.mean if est else None,
                    sigma=est.std if est else None,
                    p_exceed=est.p_exceed if est else None,
                    predicted=pred.predicted if pred else None,
                    pred_std=pred.pred_std if pred else None,
                    quality=res.quality, n_samples=est.n if est else 0,
                    camera_ok=True, roi_ok=cov is not None, camera_moving=moving,
                    trend_reliable=bool(pred and pred.reliable))
                info["diag"] = res.diagnostics[-1]
                vr = cfg["detection"].get("v_ref")
                info["ref"] = f"locked {vr:.0f}" if vr is not None else "auto (median)"
                info["cam_status"] = "OK" + (" (MOVING)" if moving else "")

            assess = risk.assess(inputs)
            link.send(assess.level)
            if assess.level != prev_level:
                ev.event(f"Risk {prev_level or '-'} -> {assess.level}: {assess.reasons[0]}")
                prev_level = assess.level
            level_counts[assess.level] += 1

            now = time.perf_counter()
            fps_ema = (1 / max(now - t_prev, 1e-6)) if fps_ema == 0 else \
                0.9 * fps_ema + 0.1 * (1 / max(now - t_prev, 1e-6))
            t_prev = now
            latency_ms = (now - t_loop) * 1000
            latencies.append(latency_ms)

            info.update({
                "level": assess.level, "score": assess.score, "reasons": assess.reasons,
                "coverage": cov_frac,
                "mu": est.mean if est else None, "sigma": est.std if est else None,
                "ci_low": est.ci_low if est else None, "ci_high": est.ci_high if est else None,
                "p_exceed": est.p_exceed if est else None,
                "predicted": pred.predicted if pred and pred.reliable else None,
                "pred_std": pred.pred_std if pred and pred.reliable else None,
                "slope": pred.slope_per_s if pred and pred.reliable else None,
                "quality": inputs.quality, "n": inputs.n_samples,
                "serial_status": serial_status(link), "cmd": assess.level,
                "fps": fps_ema, "latency_ms": latency_ms})
            hist.append((t, cov_frac, est.mean if est else None))
            while hist and hist[0][0] < t - dash["history_s"]:
                hist.popleft()

            ev.log_measurement({
                "t": t, "coverage": cov_frac, "mean": info["mu"], "std": info["sigma"],
                "ci_low": info["ci_low"], "ci_high": info["ci_high"], "p_exceed": info["p_exceed"],
                "pred": info["predicted"], "pred_std": info["pred_std"],
                "horizon_s": tp.horizon_s if info["predicted"] is not None else None,
                "slope": info["slope"], "quality": info["quality"], "score": assess.score,
                "level": assess.level, "cmd": assess.level, "serial_ok": int(link.connected),
                "fps": fps_ema, "latency_ms": latency_ms})
            rows += 1

            if not args.headless:
                cv2.imshow("DWC-RE dashboard", render_dashboard(
                    overlay, mask, info, hist, ev.recent(6), dash["panel_width"], dash["history_s"]))
                if cam.is_file:
                    delay_ms = max(1, int(1000 / cam.fps - latency_ms))
                key = cv2.waitKey(delay_ms) & 0xFF
                if key == ord("q"):
                    break
                if key == ord("r") and ok:
                    poly = select_roi(frame)
                    if poly:
                        cfg["roi"]["polygon_norm"] = poly
                        roi_mask = None
                        gm.reset(); tp.reset("ROI changed"); risk.reset()
                        ev.event("ROI changed")
                if key == ord("c") and ok:        # capture dry-road brightness reference
                    cfg["detection"]["v_ref"] = float(last_median)
                    gm.reset(); tp.reset("reference changed"); risk.reset()
                    ev.event(f"Reference locked at {last_median:.0f} (press x to clear)")
                if key == ord("x"):
                    cfg["detection"]["v_ref"] = None
                    ev.event("Reference cleared (auto median)")
                if key == ord("s"):
                    save_config(cfg)
                    ev.event("Config saved")
    except KeyboardInterrupt:
        pass
    finally:
        link.send("UNKNOWN")                          # tell the board we are stopping
        for _ in range(20):
            if link.last_sent == "UNKNOWN" or not link.connected:
                break
            time.sleep(0.05)
        link.stop()
        ev.event(f"Stopped. frames={frame_idx} prediction errors n={tracker.n} "
                 f"MAE={tracker.mae():.4f} RMSE={tracker.rmse():.4f}")
        ev.close()
        cam.release()
        cv2.destroyAllWindows()

    print("\n=== Run summary ===")
    print(f"frames processed : {frame_idx}")
    print(f"mean FPS (EMA end): {fps_ema:.1f}")
    print(f"latency ms       : mean {np.mean(latencies) if latencies else float('nan'):.1f}, "
          f"p95 {percentile(latencies, 95):.1f}")
    print(f"risk levels      : {dict(level_counts)}")
    print(f"prediction error : n={tracker.n} MAE={tracker.mae():.4f} RMSE={tracker.rmse():.4f} "
          f"(horizon {tp.horizon_s}s, apparent coverage fraction)")
    print(f"logs             : {ROOT / cfg['logging']['measurements_csv']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
