"""Deterministic benchmark based on the supplied synthetic-scene recipe."""
import argparse,csv,json,sys,time
from collections import Counter
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from bench_pipeline import BenchPipeline
from configuration import DEFAULTS
from evaluation import segmentation_metrics,coverage_errors
from roi_manager import build_roi_mask
from water_detection import detect_candidate_water
from windows_serial import WindowsLink
from copy import deepcopy

def scene(base,rng,grow,*,dry_decoy=False):
    h,w=base.shape; yy,xx=np.ogrid[:h,:w]
    truth=((xx-w*.5)/max(1,w*(.02+.40*grow)))**2+((yy-h*.75)/max(1,h*(.01+.18*grow)))**2<=1 if grow>0 else np.zeros((h,w),bool)
    if dry_decoy:
        truth=np.zeros((h,w),bool)
        patch=(xx>w*.17)&(xx<w*.83)&(yy>h*.58)&(yy<h*.92)
    else:patch=truth
    soft=ndi.gaussian_filter(patch.astype(np.float32),.9)
    gray=np.clip((base+rng.normal(0,1.3,(h,w)))*(1-soft)+(195+rng.normal(0,1.3,(h,w)))*soft,0,255).astype(np.uint8)
    return np.repeat(gray[...,None],3,axis=2),truth

def run(port=None,out=ROOT/"results"):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    rng=np.random.default_rng(1);h,w=240,320;fps=15
    base=ndi.gaussian_filter(rng.integers(90,130,(h,w)).astype(np.float32),.7)
    pipe=BenchPipeline(deepcopy(DEFAULTS))
    pipe.lock_reference([scene(base,rng,0)[0] for _ in range(10)])
    roi=build_roi_mask(pipe.cfg["roi"]["polygon_norm"],w,h)>0
    link=WindowsLink(port);link.start()
    rows=[];transitions=[];serial_log=[];prev=None;counts=Counter();conf=Counter();est_values=[];true_values=[];latencies=[]
    acks=Counter();errors=[]
    try:
        for i in range(180):
            t=i/fps;grow=min(1.,max(0.,(t-2)/7.));frame,truth=scene(base,rng,grow)
            info,overlay,predmask=pipe.process(frame,t)
            level=info["level"];counts[level]+=1
            target=float((truth & roi).sum()/roi.sum());actual=float(info["coverage"])
            metrics=segmentation_metrics(predmask,truth,roi)
            for k in ("tp","fp","fn","tn"):conf[k]+=metrics[k]
            est_values.append(actual);true_values.append(target);latencies.append(info["latency_ms"])
            change=level!=prev
            before=link.last_tx
            acknowledged=link.send(level,force=change)
            if link.last_tx!=before:
                serial_log.append({"t":round(t,3),"command":level,"reply":link.status,"verified":bool(port and acknowledged)})
                if port and acknowledged:acks[level]+=1
                if port and not acknowledged:errors.append(link.status)
            if change:
                transitions.append({"t":round(t,3),"level":level,"coverage_pct":round(actual*100,2),"response":link.status})
                prev=level
            rows.append({"frame":i,"t":round(t,3),"truth_coverage":target,"candidate_coverage":actual,
                "level":level,"score":info["score"],"quality":info["quality"],"predicted":info["pred"],"latency_ms":info["latency_ms"]})
            if i in (0,75,179):
                Image.fromarray(overlay[...,::-1]).save(out/f"frame_{i:03}.png")
        frame,truth=scene(base,rng,0,dry_decoy=True)
        decoy=detect_candidate_water(frame,roi.astype(np.uint8)*255,pipe.cfg["detection"])
        decoy_cov=float(np.count_nonzero((decoy.mask>0)&roi)/roi.sum())
        Image.fromarray(decoy.overlay[...,::-1]).save(out/"dry_decoy.png")
        missing=pipe.process(None,13.)[0]["level"]
        link.send("UNKNOWN",force=True)
        tp,fp,fn,tn=(conf[k] for k in ("tp","fp","fn","tn"))
        def div(a,b):return a/b if b else None
        result={"mode":"synthetic stationary textured road; generated ground-truth masks",
          "frames":len(rows),"dry_reference":pipe.reference,"risk_counts":dict(counts),
          "transition_timeline":transitions,"coverage_errors":coverage_errors(est_values,true_values),
          "segmentation":{"precision":div(tp,tp+fp),"recall":div(tp,tp+fn),"f1":div(2*tp,2*tp+fp+fn),"iou":div(tp,tp+fp+fn),"fp_rate":div(fp,fp+tn)},
          "mean_processing_ms":float(np.mean(latencies)),"p95_processing_ms":float(np.percentile(latencies,95)),
          "dry_decoy_candidate_coverage":decoy_cov,"camera_missing_result":missing,
          "serial_mode":"REAL" if port else "SIMULATED","verified_acks_by_state":dict(acks),
          "serial_errors":errors,"serial_log":serial_log,
          "real_accuracy":None,"distance_mm":None,"depth_mm":None}
        (out/"benchmark.json").write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
        with (out/"benchmark_frames.csv").open("w",newline="",encoding="utf-8") as f:
            writer=csv.DictWriter(f,fieldnames=rows[0].keys());writer.writeheader();writer.writerows(rows)
        print(json.dumps({k:v for k,v in result.items() if k!="serial_log"},indent=2))
        return result
    finally:link.close()
if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--port");parser.add_argument("--out",type=Path,default=ROOT/"results")
    args=parser.parse_args();run(args.port,args.out)

