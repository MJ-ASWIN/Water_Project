"""Phase 1: verify the webcam. Click the video window and press q to quit."""
import time
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import cv2
from configuration import load_config

cam = load_config()["camera"]
cap = cv2.VideoCapture(cam["index"])
if not cap.isOpened():
    raise SystemExit("Camera failed to open. Change camera.index in config/config.json (try 1 or 2).")
cap.set(cv2.CAP_PROP_FRAME_WIDTH, cam["width"])
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cam["height"])

t0, n = time.time(), 0
while True:
    ok, frame = cap.read()
    if not ok:
        print("Dropped frame")
        continue
    n += 1
    fps = n / (time.time() - t0)
    cv2.putText(frame, f"FPS {fps:.1f}  (q to quit)", (10, 25),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    cv2.imshow("DWC-RE camera test", frame)
    if cv2.waitKey(1) & 0xFF == ord("q"):
        break
cap.release()
cv2.destroyAllWindows()
