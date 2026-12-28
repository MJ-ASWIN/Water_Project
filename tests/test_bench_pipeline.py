import sys
from pathlib import Path
from copy import deepcopy
import numpy as np
from scipy.ndimage import gaussian_filter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from bench_pipeline import BenchPipeline
from configuration import DEFAULTS
from temporal_model import PredictionTracker

def texture():
    r=np.random.default_rng(42)
    g=gaussian_filter(r.integers(55,160,(120,160)).astype(np.float32),.7).astype(np.uint8)
    return np.repeat(g[...,None],3,axis=2)

def pipeline():
    return BenchPipeline(deepcopy(DEFAULTS))

def test_uncalibrated_stays_unknown():
    p=pipeline();f=texture()
    for i in range(8): info,_,_=p.process(f,i*.1)
    assert info["level"]=="UNKNOWN" and info["score"] is None
    assert info["depth_mm"] is None and info["edge_distance_mm"] is None

def test_dry_reference_and_stable_scene():
    p=pipeline();f=texture();p.lock_reference([f])
    for i in range(8): info,_,_=p.process(f,i*.1)
    assert info["level"]=="LOW"
    assert info["coverage"]<.05

def test_missing_frames_withhold_and_reset():
    p=pipeline();f=texture();p.lock_reference([f])
    for i in range(8):p.process(f,i*.1)
    assert p.process(None,1.)[0]["level"]=="UNKNOWN"
    assert p.process(f,1.1)[0]["level"]=="UNKNOWN"

def test_stale_history_withheld():
    p=pipeline();f=texture();p.lock_reference([f])
    for i in range(8):p.process(f,i*.1)
    assert p.process(f,4.)[0]["level"]=="UNKNOWN"

def test_dark_scene_invalid():
    p=pipeline();f=texture();p.lock_reference([f])
    assert p.process(np.zeros_like(f),1.)[0]["level"]=="UNKNOWN"

def test_pending_predictions_discarded_not_completed_errors():
    tracker=PredictionTracker()
    tracker.add(0,1,.5);tracker.observe(1,.4);tracker.add(1,1,.7)
    tracker.clear_pending();tracker.observe(2,.1)
    assert tracker.n==1

