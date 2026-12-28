# Test plan

| Level | What | How | Status you can claim |
|---|---|---|---|
| Unit (synthetic) | coverage, Gaussian maths, temporal model, risk boundaries, motion, metrics, serial protocol | `python -m pytest` | "unit tests pass" |
| Pipeline (synthetic video) | rising "puddle" drives LOW->MEDIUM->HIGH | `scripts/make_synthetic_video.py` then `src/main.py --video ... --simulate --lock-ref` | "pipeline works on synthetic data" |
| Hardware-in-the-loop | LEDs, buzzer, UNKNOWN pattern, timeout | `scripts/test_serial.py COMx` and `--timeout-test` | "firmware responds as designed" |
| Detection accuracy | precision/recall/F1/IoU/FPR/FNR, coverage MAE/RMSE | label real images -> `scripts/evaluate_detection.py` | only with your labelled data |
| Runtime | FPS, latency, prediction MAE/RMSE, serial failures | run `src/main.py`, then `scripts/analyze_log.py` | numbers from your log |
| Field | real wet roads, various light | supervised only | not done until you do it |

Serial reliability: unplug the ESP32 during a run (dashboard should show DISCONNECTED and
reconnect after re-plugging); stop the app (board must show UNKNOWN within ~5 s).

# Demonstration checklist
1. Webcam index correct (`camera.index`), fixed on a stand, ROI drawn (key `r`) and saved (`s`).
2. Start with a DRY scene, press `c` to lock the dry-road reference (or use `--lock-ref`).
3. ESP32 flashed; wiring checked; Serial Monitor closed; correct COM port in config / `--port`.
4. `python src/main.py --port COMx` -> dashboard shows ESP32 CONNECTED.
5. Show: dry -> GREEN (LOW); partially wet tray/puddle -> YELLOW; large wet area -> RED + buzzer.
6. Cover the lens or shake the camera -> UNKNOWN pattern (all LEDs blink).
7. Unplug USB -> board falls back to UNKNOWN pattern after 5 s.
8. State clearly: visual estimate only, LOW is not "safe".
