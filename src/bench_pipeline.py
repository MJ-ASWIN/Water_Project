"""Shared camera-only pipeline built from the original project's analysis models."""
from collections import Counter
import math,time
import numpy as np
from configuration import load_config
from coverage_estimator import estimate_coverage
from gaussian_model import GaussianCoverageModel
from preprocessing import MotionDetector
from risk_engine import RiskEngine,RiskInputs
from roi_manager import build_roi_mask
from temporal_model import TemporalPredictor,PredictionTracker
from water_detection import detect_candidate_water

class BenchPipeline:
    def __init__(self,cfg=None):
        self.cfg=cfg if cfg is not None else load_config()
        self.gm=GaussianCoverageModel(**self.cfg["uncertainty"])
        self.tp=TemporalPredictor(**self.cfg["temporal"])
        self.risk=RiskEngine(self.cfg["risk"])
        self.motion=MotionDetector(**self.cfg["motion"])
        self.tracker=PredictionTracker()
        self.roi=None;self.last_t=None;self.last_frame=None;self.level_counts=Counter()
    @property
    def reference(self):
        return self.cfg["detection"].get("v_ref")
    def invalidate(self):
        self.gm.reset();self.tp.reset("invalid evidence");self.risk.reset();self.tracker.clear_pending()
    def lock_reference(self,frames):
        values=[]
        for frame in frames:
            roi=build_roi_mask(self.cfg["roi"]["polygon_norm"],frame.shape[1],frame.shape[0])
            result=detect_candidate_water(frame,roi,self.cfg["detection"])
            if not math.isfinite(result.v_median) or result.quality<0.3:raise ValueError("Dry reference frame has poor quality")
            values.append(result.v_median)
        if not values:raise ValueError("Need a dry reference frame")
        self.cfg["detection"]["v_ref"]=float(np.median(values))
        self.invalidate();self.motion.reset();return self.reference
    def clear_reference(self):
        self.cfg["detection"]["v_ref"]=None;self.invalidate();self.motion.reset()
    def process(self,frame,t):
        start=time.perf_counter()
        if not math.isfinite(t):raise ValueError("Invalid time")
        if self.last_t is not None and (t<=self.last_t or t-self.last_t>self.cfg["temporal"]["max_gap_s"]):
            self.invalidate();self.motion.reset()
        self.last_t=t
        base={"t":float(t),"edge_distance_mm":None,"depth_mm":None,"level":"UNKNOWN",
              "score":None,"coverage":None,"mean":None,"std":None,"pred":None,"quality":None,
              "p_exceed":None,"reference":self.reference,"reasons":[]}
        if frame is None:
            self.invalidate();self.motion.reset();base["reasons"]=["Camera unavailable"];self.level_counts["UNKNOWN"]+=1
            return base,None,None
        h,w=frame.shape[:2]
        if self.roi is None or self.roi.shape!=(h,w):
            self.roi=build_roi_mask(self.cfg["roi"]["polygon_norm"],w,h);self.invalidate();self.motion.reset()
        res=detect_candidate_water(frame,self.roi,self.cfg["detection"])
        cov=estimate_coverage(res.mask,self.roi)
        shift,moving=self.motion.update(frame)
        motion_reliable=self.motion.reliable
        reference_ok=self.reference is not None
        quality_ok=res.quality>=self.cfg["risk"]["min_quality"]
        eligible=reference_ok and quality_ok and cov is not None and not moving and motion_reliable
        if not eligible:
            self.invalidate()
        est=self.gm.update(t,cov["fraction"],res.quality) if eligible else None
        pred=None
        if est:
            self.tp.add(t,est.mean,est.std);pred=self.tp.predict()
            self.tracker.observe(t,est.mean)
            if pred.reliable:self.tracker.add(t,pred.horizon_s,pred.predicted)
        inputs=RiskInputs(coverage_mu=est.mean if est else None,sigma=est.std if est else None,
            p_exceed=est.p_exceed if est else None,predicted=pred.predicted if pred else None,
            pred_std=pred.pred_std if pred else None,quality=res.quality,n_samples=est.n if est else 0,
            camera_ok=True,roi_ok=cov is not None,camera_moving=moving or not motion_reliable,
            trend_reliable=bool(pred and pred.reliable))
        assessment=self.risk.assess(inputs)
        reasons=list(assessment.reasons)
        if not reference_ok:reasons.insert(0,"Lock a verified dry-road reference before estimating coverage risk")
        if not motion_reliable:reasons.insert(0,"Camera motion cannot be verified in this frame")
        self.level_counts[assessment.level]+=1
        base.update(level=assessment.level,score=assessment.score,coverage=cov["fraction"] if cov else None,
                    mean=est.mean if est else None,std=est.std if est else None,
                    ci_low=est.ci_low if est else None,ci_high=est.ci_high if est else None,
                    p_exceed=est.p_exceed if est else None,pred=pred.predicted if pred and pred.reliable else None,
                    pred_std=pred.pred_std if pred and pred.reliable else None,quality=res.quality,
                    motion_px=shift,motion_reliable=motion_reliable,reasons=reasons,
                    latency_ms=(time.perf_counter()-start)*1000)
        self.last_frame=frame
        return base,res.overlay,res.mask

