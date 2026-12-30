# DWCRE — complete camera-only bench build

Upgraded from the supplied Dynamic Water-Crossing Risk Engine repository. The existing ESP32-WROOM previously tested on COM4 has the compatible legacy protocol; a matching board does not need a new firmware flash for this phase.

## Live interactive demos

The public DWCRE visual-risk dashboard is available in two independent Vercel-hosted editions:

| Edition | Live website |
| --- | --- |
| Royal Green + Gold | [Open Vision Demo](https://dwcre-vision-demo.vercel.app/) |
| Olive Green + Oat Milk + Misty Blue | [Open Olive & Mist Demo](https://dwcre-olive.vercel.app/) |

Both websites use simulated scenes, illustrative visual-risk scores and virtual ESP32 indicators. They run independently of the laptop, webcam and ESP32; they do not expose the local Python server, serial connection or real sensor data. They demonstrate the user experience, not a validated road-crossing decision system.

For the camera-connected hardware bench, use the local setup below.

## Start here (Windows / VS Code)

Install standard Python 3.10+ and open this project folder in VS Code. In its terminal:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-cache-dir -r requirements-portable.txt
.\.venv\Scripts\python.exe -B src\web_app.py
```

This starts simulation mode without an ESP32. It uses a project-local virtual environment, not a Codex runtime or a fixed C: path. To use your connected ESP32, close Arduino Serial Monitor, check the port, and run:

```powershell
.\.venv\Scripts\python.exe -B src\web_app.py --port COM4
```

Replace COM4 with the actual serial port if needed.

1. Open **http://127.0.0.1:8765/** in Chrome or Edge.
2. Press Start camera and permit camera access; select the USB webcam as needed.
3. With the rig stationary, point at a verified dry surface and press Lock dry-road reference.
4. Observe the experimental coverage, uncertainty, visual risk and ESP32 acknowledgement.
5. Stop the camera or press Ctrl+C when finished. The server returns UNKNOWN on stale frames; matching firmware also has a timeout.

Simulation responses are not hardware acknowledgements. The PowerShell launchers also work with the local virtual environment or standard Python, if local script execution policy permits.

## Configuration and privacy

- No cloud API, external service, API key, account or model download is required.
- The dashboard uses a local HTTP endpoint between your browser and the Python process on `127.0.0.1`. Its session token is randomly generated at startup, is not stored in the repository, and protects that connection. Do not expose the development server to the internet.
- The default is simulation with no serial port. Pass `--port COM4` (or your actual port) for real ESP32 communication. The Windows launchers also default to simulation.
- Optional settings: copy `config/config.full_example.json` to `config/config.json` and edit your local camera or serial settings. The copy is excluded from Git; if using a persistent serial port in the legacy OpenCV app, set its port and `simulate: false` explicitly.
- Local logs, calibration imagery, virtual environments and credentials are excluded from Git. The included benchmark files and video are synthetic test artifacts, not real road footage.

## Reproduce the benchmark
```
.\.venv\Scripts\python.exe -B scripts\run_bench.py --port COM4
```
Or, with the numerical Python dependencies already installed:
```
python scripts/run_bench.py --port COM4
python -m pytest -q
```
The benchmark generates labelled synthetic frames based on the original repository's synthetic scene recipe; it is **not** a replay or evaluation of real road footage. The supplied MP4 remains in data/sample_videos and can be used with the original OpenCV runner when OpenCV is installed.

## Contents
- src/: original Gaussian/temporal/risk/coverage modules, portable SciPy/Pillow vision backend, integrated bench pipeline, local dashboard server, verified Windows serial bridge.
- web/: camera UI, cue display and plots/metrics.
- scripts/: original tools, Windows serial bridge, reproducible benchmark.
- firmware/: original newline protocol in the ESP32 sketch, with external GPIO indicators disabled by default for the camera-only setup. This edited sketch was NOT compiled/flashed; existing matching firmware was used for testing.
- tests/: original 64 test cases plus 6 new pipeline/invalid-evidence tests.
- results/: historical test results, 180-frame synthetic benchmark CSV and JSON, synthetic overlays and a deliberately failing dry decoy. Do not interpret them as a new hardware test.
- docs/: original project theory and new engineering evaluation.
- requirements-portable.txt: dependencies for the tested browser/portable path. Original OpenCV app and scripts are preserved as optional; they require OpenCV/pySerial, and this older graphical path was not executed in this environment.

## Interpretation
Candidate image area and model-based visual risk are experimental, not physical measurements or crossing advice. LOW means low apparent cue, not safe. The smooth-surface false-positive benchmark demonstrates that RGB appearance cannot establish standing water. Camera calibration, real labelled imagery, validated uncertainty, and additional ranging hardware are needed for future stages. Water depth and edge distance remain UNKNOWN. Keep demonstrations stationary, on a dry bench; never drive into water using this prototype.

The local server listens only on 127.0.0.1. Webcam frames are processed in memory; only numeric measurements and explanations are written to the local logs folder. No new camera frames are uploaded to a third party or stored by the app.

