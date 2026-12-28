"""Windows .NET serial link; no pySerial required. Legacy DWCRE protocol."""
from pathlib import Path
import json,queue,shutil,subprocess,threading,time

class WindowsLink:
    VALID={"LOW","MEDIUM","HIGH","UNKNOWN"}
    def __init__(self,port=None):
        self.port=port;self.proc=None;self.last_ack=None;self.last_sent=None;self.last_tx=0.
        self.last_error=None;self.responses=queue.Queue();self.lock=threading.Lock()
        self.simulate=port is None
    def _read(self,pipe):
        for line in pipe:
            try:self.responses.put(json.loads(line))
            except ValueError:pass
    def start(self):
        if self.simulate:return
        if self.proc:raise RuntimeError("Link already started")
        shell=shutil.which("pwsh") or shutil.which("powershell")
        if not shell:raise RuntimeError("Windows PowerShell unavailable")
        script=Path(__file__).resolve().parents[1]/"scripts"/"serial_bridge.ps1"
        self.proc=subprocess.Popen([shell,"-NoProfile","-NonInteractive","-File",str(script),"-Port",self.port],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        threading.Thread(target=self._read,args=(self.proc.stdout,),daemon=True).start()
        try:
            reply=self.responses.get(timeout=8)
            if reply.get("type")!="open":raise RuntimeError(reply.get("message","Serial open failed"))
            if not self.send("UNKNOWN",force=True):raise RuntimeError(self.last_error)
        except Exception:
            self.close();raise
    def send(self,level,force=False):
        if level not in self.VALID:raise ValueError("Invalid serial command")
        with self.lock:
            now=time.monotonic()
            if not force and level==self.last_sent and now-self.last_tx<1:return self.simulate or self.last_ack=="ACK:"+level
            self.last_sent=level;self.last_tx=now
            if self.simulate:self.last_ack=None;return True
            if self.proc is None or self.proc.poll() is not None:self.last_error="Bridge disconnected";self.last_ack=None;return False
            try:
                self.proc.stdin.write(level+"\n");self.proc.stdin.flush()
                result=self.responses.get(timeout=2)
                self.last_ack=result.get("message") if result.get("type")=="ack" and result.get("message")=="ACK:"+level else None
                self.last_error=None if self.last_ack else result.get("message","No ACK")
                return self.last_ack is not None
            except (OSError,queue.Empty) as exc:
                self.last_error=str(exc) or "Serial acknowledgement timeout";self.last_ack=None
                if self.proc and self.proc.poll() is None:self.proc.terminate()
                return False
    def close(self):
        if self.proc is None:return
        try:
            if self.proc.poll() is None:
                self.proc.stdin.write("UNKNOWN\nQUIT\n");self.proc.stdin.flush()
                self.proc.wait(timeout=3)
        except Exception:
            if self.proc.poll() is None:self.proc.terminate()
        finally:self.proc=None
    @property
    def status(self):
        return "SIMULATED" if self.simulate else self.last_ack or self.last_error or "UNVERIFIED"

