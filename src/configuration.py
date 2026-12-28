"""Load/save JSON config, merging with defaults so missing keys never crash.

Old config files keep working: any section/key missing from config/config.json is
filled from DEFAULTS below.
"""
import json
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "config.json"

DEFAULTS = {
    "camera": {"index": 0, "width": 640, "height": 480},
    "roi": {"polygon_norm": [[0.10, 0.50], [0.90, 0.50], [0.98, 0.95], [0.02, 0.95]]},
    "detection": {
        "blur_ksize": 5, "texture_ksize": 7, "texture_max": 8,
        "sat_max": 70, "dev_min": 25, "morph_kernel": 5,
        "min_region_area_frac": 0.003,
        "v_ref": None,          # locked dry-road brightness (None = per-frame ROI median)
    },
    "serial": {"port": None, "baud": 115200, "heartbeat_s": 1.0, "simulate": True},
    # Gaussian uncertainty model (heuristic until calibrated on labelled data)
    "uncertainty": {
        "window": 15, "smooth_n": 5, "min_samples": 5,
        "sigma_floor": 0.02, "sigma_ceiling": 0.25, "quality_inflation": 2.0,
        "threshold": 0.30, "ci_z": 1.96,
    },
    # Temporal trend / short-term prediction
    "temporal": {
        "history_s": 20.0, "fit_window_s": 5.0, "min_span_s": 1.0, "min_points": 6,
        "horizon_s": 3.0, "max_slope_per_s": 0.2, "max_gap_s": 2.0,
    },
    # Risk scoring (weights/thresholds are CONFIGURED, not empirically validated)
    "risk": {
        "weights": {"coverage": 0.40, "exceed_prob": 0.35, "predicted": 0.25},
        "coverage_full_scale": 0.50,
        "medium_threshold": 0.25, "high_threshold": 0.55,
        "min_quality": 0.30, "max_sigma": 0.20, "min_samples": 5,
        "deescalate_frames": 10,
    },
    # Camera-motion check (large shifts are not treated as water changes)
    "motion": {"scale": 0.25, "max_shift_px": 4.0, "min_response": 0.05},
    "logging": {"measurements_csv": "logs/measurements.csv", "events_log": "logs/events.log"},
    "dashboard": {"history_s": 30.0, "panel_width": 420},
}


def _merge(base: dict, over: dict) -> dict:
    out = deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path: Path = CONFIG_PATH) -> dict:
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            return _merge(DEFAULTS, json.load(f))
    return deepcopy(DEFAULTS)


def save_config(cfg: dict, path: Path = CONFIG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def resolve_serial(cfg: dict, port_override=None, force_simulate=False):
    """Never activate a serial device unless hardware is explicitly configured."""
    settings = cfg["serial"]
    port = port_override or settings.get("port")
    simulate = bool(force_simulate or not port or
                    (port_override is None and settings.get("simulate", True)))
    return (None if simulate else port), simulate
