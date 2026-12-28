# Dynamic Water-Crossing Risk Engine (DWC-RE)

Experimental visual warning prototype: webcam -> candidate-water detection -> coverage % ->
Gaussian uncertainty -> short-term prediction -> LOW/MEDIUM/HIGH/UNKNOWN -> ESP32 LEDs + buzzer,
with an OpenCV dashboard and CSV logs. It estimates how much of a road ROI *looks like* water;
it does **not** measure depth/current and **LOW never means safe**. See docs/limitations_safety.md.

## Install (Windows, PowerShell, project root)
```
py -m venv .venv                        (skip if it exists)
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest                        # all tests pass
```
Arduino IDE 2.x + "esp32 by Espressif Systems" board package for the firmware (see below).

## Run order
```
python scripts\test_camera.py                       # webcam works (config camera.index)
python scripts\test_detection.py                    # draw ROI (r), tune sliders, save (s)
python scripts\make_synthetic_video.py              # demo clip (no real water needed)
python src\main.py --video data\sample_videos\synthetic_rising_water.mp4 --simulate --lock-ref
python src\main.py --simulate --lock-ref            # live webcam, no ESP32
python src\main.py --port COM4                      # live webcam + real ESP32
```
`src\main.py` keys: q quit | r redraw ROI | c lock dry-road reference | x clear | s save config.
Options: `--camera N`, `--video FILE`, `--port COMx`, `--simulate`, `--headless`, `--duration S`, `--lock-ref`.

## ESP32 (Arduino IDE)
1. File > Preferences > Additional boards manager URLs: `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
2. Boards Manager > install "esp32 by Espressif Systems".
3. Open `firmware/esp32_water_risk/esp32_water_risk.ino`; Board "ESP32 Dev Module"; select Port.
4. Verify (check mark) then Upload (arrow). Hold BOOT if it hangs on "Connecting...".
5. Serial Monitor 115200 / Newline: type HIGH -> red LED + buzzer, `ACK:HIGH`.
6. Close the Serial Monitor before running Python (one program per COM port).

Wiring: GPIO25 green, GPIO26 yellow, GPIO27 red (each via 220-330 ohm to GND), GPIO14 active buzzer
(use a transistor if it draws > ~20 mA). Webcam -> laptop USB (not the ESP32).
LEDs: LOW green | MEDIUM yellow | HIGH red + buzzer | UNKNOWN (or no valid command for 5 s) all blink.

## Tools
* `scripts/test_serial.py --list | COMx | COMx --timeout-test` - hardware test.
* `scripts/evaluate_detection.py` - precision/recall/F1/IoU/FPR/FNR + coverage MAE/RMSE from labelled
  images in `data/calibration/images` and masks in `data/calibration/masks`.
* `scripts/analyze_log.py` - FPS, latency, risk-level counts, prediction MAE/RMSE from `logs/measurements.csv`.
* `config/config.full_example.json` lists every parameter (copy parts into `config/config.json`).

## Files
src/: main, camera, preprocessing (motion), water_detection, coverage_estimator, gaussian_model,
temporal_model, risk_engine, esp32_interface, event_logger, dashboard, evaluation, roi_manager, configuration.
docs/: math_and_scoring.md, limitations_safety.md, test_plan_and_demo_checklist.md.

## Troubleshooting
* Wrong camera: `python scripts\findcamera.py`, then set `camera.index`.
* Everything flagged as water / nothing flagged: lock a dry reference (`c`), re-tune sliders.
* ESP32 DISCONNECTED: check port (`test_serial.py --list`), data cable, driver (CP210x/CH340), Serial Monitor closed.
* UNKNOWN on dashboard: read the reasons text (insufficient history, camera moving, low quality...).
