"""Non-blocking Python -> ESP32 serial link.

Protocol: one of LOW / MEDIUM / HIGH / UNKNOWN followed by '\n'.
send() only stores the desired state; a background thread does the I/O, so the
vision loop never blocks. A state is written on change and re-sent as a
heartbeat (the firmware enters UNKNOWN if it hears nothing for ~5 s).
"""
import logging
import threading
import time
from typing import Optional

log = logging.getLogger("esp32")
VALID_COMMANDS = ("LOW", "MEDIUM", "HIGH", "UNKNOWN")


def encode_command(state: str) -> bytes:
    s = str(state).strip().upper()
    if s not in VALID_COMMANDS:
        raise ValueError(f"Invalid risk state: {state!r}")
    return (s + "\n").encode("ascii")


class Esp32Link:
    def __init__(self, port: Optional[str], baud: int = 115200, heartbeat_s: float = 1.0,
                 reconnect_s: float = 2.0, simulate: bool = False):
        self.port, self.baud = port, baud
        self.heartbeat_s, self.reconnect_s, self.simulate = heartbeat_s, reconnect_s, simulate
        self.connected = False
        self.last_sent: Optional[str] = None
        self.last_error: Optional[str] = None
        self._desired = "UNKNOWN"
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._ser = None

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=3)
        self._close()

    def send(self, state: str) -> None:
        encode_command(state)                      # validate (raises on bad input)
        with self._lock:
            self._desired = state.strip().upper()

    # ---- internals ----
    def _close(self) -> None:
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
        self._ser, self.connected = None, False

    def _connect(self) -> bool:
        if self.simulate:
            self.connected = True
            return True
        try:
            import serial
            self._ser = serial.Serial(self.port, self.baud, timeout=0, write_timeout=1)
            time.sleep(2.0)                        # ESP32 usually resets when the port opens
            self.connected, self.last_error = True, None
            log.info("Connected to %s @ %d", self.port, self.baud)
            return True
        except Exception as exc:                   # missing port, busy port, ...
            self.last_error = str(exc)
            self._close()
            return False

    def _write(self, data: bytes) -> None:
        if self.simulate:
            log.info("[SIM] would send %r", data)
        else:
            self._ser.write(data)

    def _drain(self) -> None:
        if self.simulate or self._ser is None:
            return
        try:
            while self._ser.in_waiting:
                line = self._ser.readline().decode("ascii", "ignore").strip()
                if line:
                    log.debug("ESP32: %s", line)
        except Exception:
            pass

    def _run(self) -> None:
        last_write = 0.0
        while not self._stop.is_set():
            if not self.connected and not self._connect():
                self._stop.wait(self.reconnect_s)
                continue
            with self._lock:
                desired = self._desired
            now = time.time()
            try:
                if desired != self.last_sent or now - last_write >= self.heartbeat_s:
                    self._write(encode_command(desired))
                    self.last_sent, last_write = desired, now
                self._drain()
            except Exception as exc:               # unplugged etc.
                self.last_error = str(exc)
                log.warning("Serial write failed: %s - will reconnect", exc)
                self._close()
                self.last_sent = None
                continue
            self._stop.wait(0.05)
