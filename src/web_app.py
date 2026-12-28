"""Local camera dashboard using the original DWCRE analysis modules.

No public network service; browser frames are processed in memory. Run
python src/web_app.py --port COM4; open the printed local URL in Chrome/Edge.
"""
import argparse,base64,io,json,math,secrets,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
from PIL import Image,ImageOps
from bench_pipeline import BenchPipeline
from windows_serial import WindowsLink

ROOT=Path(__file__).resolve().parents[1]
MAX_BYTES=600000
class App:
    def __init__(self,port):
        self.pipeline=BenchPipeline()
        # A new camera session always needs a fresh reference.
        self.pipeline.clear_reference()
        self.link=WindowsLink(port)
        self.link.start()
        # Random per-process session guard; not a stored credential or external API key.
        self.token=secrets.token_urlsafe(24)
        self.lock=threading.RLock()
        self.last_frame=None
        self.last_receive=0.
        self.stop=threading.Event()
        self.t0=time.monotonic()
        self.logdir=ROOT/"logs"
        self.logdir.mkdir(exist_ok=True)
        self.log=(self.logdir/("camera_"+datetime.now().strftime("%Y%m%d_%H%M%S")+".jsonl")).open("a",encoding="utf-8")
        self.thread=threading.Thread(target=self.watchdog,daemon=True);self.thread.start()
    def watchdog(self):
        while not self.stop.wait(.5):
            with self.lock:
                if not self.last_receive or time.monotonic()-self.last_receive>1.8:
                    if self.last_frame is not None:
                        self.pipeline.invalidate();self.pipeline.motion.reset();self.last_frame=None
                    self.link.send("UNKNOWN")
    def reset(self):
        with self.lock:
            self.pipeline.clear_reference();self.last_frame=None;self.last_receive=0.
            self.link.send("UNKNOWN",force=True)
    def process(self,payload,action):
        with self.lock:
            if action=="frame":
                if len(payload)<10:raise ValueError("Missing camera frame")
                raw=Image.open(io.BytesIO(payload))
                if raw.format not in ("JPEG","PNG") or raw.width*raw.height>2000000:
                    raise ValueError("Unsupported frame")
                image=ImageOps.exif_transpose(raw).convert("RGB")
                image.thumbnail((640,480))
                if min(image.size)<48:raise ValueError("Frame too small")
                frame=np.array(image)[...,::-1].copy()
                self.last_frame=frame
                self.last_receive=time.monotonic()
                info,overlay,_=self.pipeline.process(frame,self.last_receive-self.t0)
                ack=self.link.send(info["level"])
                info["serial_status"]=self.link.status
                info["serial_verified"]=bool(not self.link.simulate and ack)
                info["captured_at"]=datetime.now(timezone.utc).isoformat()
                self.log.write(json.dumps(info,allow_nan=False)+"\n");self.log.flush()
                temp=io.BytesIO();Image.fromarray(overlay[...,::-1]).save(temp,format="JPEG",quality=79)
                info["overlay"]="data:image/jpeg;base64,"+base64.b64encode(temp.getvalue()).decode("ascii")
                return info
            if action=="status":
                return {"serial_status":self.link.status,"serial_port":self.link.port,
                        "serial_verified":bool(not self.link.simulate and self.link.status.startswith("ACK:"))}
            if action=="reference":
                if self.last_frame is None or time.monotonic()-self.last_receive>1.8:raise ValueError("Start the camera first; no fresh frame")
                value=self.pipeline.lock_reference([self.last_frame])
                self.link.send("UNKNOWN",force=True)
                return {"reference":value,"message":"Reference locked; collecting stable frames"}
            if action=="stop":
                self.pipeline.invalidate();self.pipeline.motion.reset()
                self.last_frame=None;self.last_receive=0.
                self.link.send("UNKNOWN",force=True)
                return {"level":"UNKNOWN","serial_status":self.link.status}
            if action=="reset":
                self.reset()
                return {"level":"UNKNOWN","reference":None,"serial_status":self.link.status}
            raise ValueError("Unknown action")
    def close(self):
        self.stop.set();self.thread.join(timeout=3)
        self.link.close();self.log.close()

def handler(app,port):
    class Handler(BaseHTTPRequestHandler):
        def local_host(self):
            return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")
        def do_GET(self):
            if not self.local_host():self.send_error(403);return
            allowed={"/":("index.html","text/html; charset=utf-8"),"/app.js":("app.js","application/javascript; charset=utf-8"),"/style.css":("style.css","text/css; charset=utf-8")}
            if self.path not in allowed:self.send_error(404);return
            name,mime=allowed[self.path];data=(ROOT/"web"/name).read_bytes()
            if name=="index.html":data=data.replace(b"__DWCRE_TOKEN__",app.token.encode())
            self.send_response(200);self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(data)));self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff");self.end_headers();self.wfile.write(data)
        def do_POST(self):
            if not self.local_host() or self.path!="/api" or not secrets.compare_digest(self.headers.get("X-DWCRE-Token",""),app.token):
                self.send_error(403);return
            if self.headers.get("Origin") not in (None,f"http://127.0.0.1:{port}",f"http://localhost:{port}"):
                self.send_error(403);return
            try:
                n=int(self.headers.get("Content-Length","0"))
                if n<0 or n>MAX_BYTES:raise ValueError("Payload too large")
                data=self.rfile.read(n)
                result=app.process(data,self.headers.get("X-DWCRE-Action",""))
                status=200
            except (ValueError,OSError,RuntimeError) as e:
                result={"error":str(e)};status=400
            except Exception as e:
                result={"error":f"Frame processing failed: {type(e).__name__}"};status=500
                with app.lock:app.last_receive=0.;app.link.send("UNKNOWN",force=True)
            out=json.dumps(result,allow_nan=False).encode()
            self.send_response(status);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(out)));self.send_header("Cache-Control","no-store");self.end_headers();self.wfile.write(out)
        def log_message(self,*args):pass
    return Handler

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--port",help="ESP32 e.g. COM4; omit to simulate");p.add_argument("--http-port",type=int,default=8765)
    args=p.parse_args();app=App(args.port)
    server=None
    try:
        server=ThreadingHTTPServer(("127.0.0.1",args.http_port),handler(app,args.http_port))
        print(f"DWCRE dashboard: http://127.0.0.1:{args.http_port}/",flush=True)
        print(f"ESP32: {app.link.status}",flush=True)
        server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        if server:server.server_close()
        app.close()
if __name__=="__main__":main()

