"""Create a SYNTHETIC test video: textured road, then a smooth bright "puddle" that grows.

This is a pipeline demo/test (no real water!). It lets you exercise the Gaussian model,
prediction, risk levels and ESP32 LEDs without waiting for rain.
  python scripts/make_synthetic_video.py
  python src/main.py --video data/sample_videos/synthetic_rising_water.mp4 --simulate
"""
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "sample_videos" / "synthetic_rising_water.mp4"

W, H, FPS = 640, 480, 15
DRY_S, GROW_S, HOLD_S = 5, 20, 5


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(1)
    base = rng.integers(90, 130, (H, W)).astype(np.float32)
    base = cv2.GaussianBlur(base, (0, 0), 1.2)
    writer = cv2.VideoWriter(str(OUT), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    if not writer.isOpened():
        raise SystemExit("Could not create video writer (codec missing).")
    n = (DRY_S + GROW_S + HOLD_S) * FPS
    for i in range(n):
        t = i / FPS
        grow = min(1.0, max(0.0, (t - DRY_S) / GROW_S))
        img = base + rng.normal(0, 2.0, (H, W)).astype(np.float32)   # sensor noise
        if grow > 0:
            m = np.zeros((H, W), np.float32)
            cv2.ellipse(m, (320, 360), (int(10 + 250 * grow), int(4 + 85 * grow)), 0, 0, 360, 1.0, -1)
            m = cv2.GaussianBlur(m, (0, 0), 2.0)
            puddle = 195 + rng.normal(0, 2.0, (H, W)).astype(np.float32)
            img = img * (1 - m) + puddle * m
        g = np.clip(img, 0, 255).astype(np.uint8)
        writer.write(cv2.cvtColor(g, cv2.COLOR_GRAY2BGR))
    writer.release()
    print(f"Wrote {OUT}  ({n} frames, {n / FPS:.0f}s)")


if __name__ == "__main__":
    main()
