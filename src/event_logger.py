"""CSV measurement log + timestamped event log (also kept in memory for the dashboard)."""
import csv
import math
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import List

FIELDS = ["t", "coverage", "mean", "std", "ci_low", "ci_high", "p_exceed", "pred",
          "pred_std", "horizon_s", "slope", "quality", "score", "level", "cmd",
          "serial_ok", "fps", "latency_ms"]


def _fmt(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return "" if not math.isfinite(v) else f"{v:.5f}"
    return v


class EventLogger:
    def __init__(self, csv_path: Path, events_path: Path, flush_every: int = 20):
        self.csv_path, self.events_path = Path(csv_path), Path(events_path)
        self.csv_path.parent.mkdir(parents=True, exist_ok=True)
        self.events_path.parent.mkdir(parents=True, exist_ok=True)
        new = not self.csv_path.exists() or self.csv_path.stat().st_size == 0
        self._csv_file = open(self.csv_path, "a", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._csv_file, fieldnames=FIELDS)
        if new:
            self._writer.writeheader()
        self._events_file = open(self.events_path, "a", encoding="utf-8")
        self._flush_every, self._rows = flush_every, 0
        self._recent: deque = deque(maxlen=50)

    def log_measurement(self, row: dict) -> None:
        self._writer.writerow({k: _fmt(row.get(k)) for k in FIELDS})
        self._rows += 1
        if self._rows % self._flush_every == 0:
            self._csv_file.flush()

    def event(self, msg: str, level: str = "INFO") -> None:
        now = datetime.now()
        self._events_file.write(f"{now.isoformat(timespec='seconds')} [{level}] {msg}\n")
        self._events_file.flush()
        self._recent.append(f"{now:%H:%M:%S} {msg}")

    def recent(self, n: int = 6) -> List[str]:
        return list(self._recent)[-n:]

    def close(self) -> None:
        for f in (self._csv_file, self._events_file):
            try:
                f.close()
            except Exception:
                pass
