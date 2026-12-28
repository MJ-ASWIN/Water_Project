# DWCRE execution and engineering evaluation

Verified on the laptop on 26 Dec 2026. The attached source was preserved and improved; its original synthetic-video file is included.

## Execution evidence
- 70/70 automated tests passed. 64 are the original repository tests (the original motion fixture can run without cv2), plus 6 new conservative pipeline tests.
- Actual prior ESP32 protocol tests: ACK:LOW, ACK:MEDIUM, ACK:HIGH, ACK:UNKNOWN, ERR:INVALID, TIMEOUT.
- Full generated-frame benchmark: 180 frames processed, 20 physical ESP32 acknowledgments, zero serial errors. All 4 risk states were reached: UNKNOWN 5, LOW 88, MEDIUM 16, HIGH 71.
- HTTP integration: local dashboard returned 200; before reference UNKNOWN + ACK:UNKNOWN; stable dry synthetic frame LOW + ACK:LOW; stop UNKNOWN + ACK:UNKNOWN.
- Live physical webcam frames have NOT been verified. The server and synthetic HTTP input path are verified; Chrome window capture failed.
- ESP32 existing firmware remains unchanged. New firmware source not compiled/flashed because the Espressif package download was incomplete.

## Synthetic benchmark metrics (not real-road accuracy)
Precision 100.00%, recall 85.09%, F1 91.94%, IoU 85.09%. Mean absolute coverage error 4.21 percentage points, RMSE 5.14 percentage points. Mean processing time 80.93 ms/frame, p95 107.10 ms/frame. These metrics are for deliberately simple generated scenes only; they do not generalize to road images.

The negative challenge is important: a smooth dry bright patch was detected as candidate water across 48.00% of the road ROI. Therefore the classical detector cannot distinguish all water and non-water surfaces. This is a measured false-positive failure even though the easy synthetic benchmark scored well.

## Engineering-readiness rubric
Estimate 76/100 for a stationary college prototype (not detection accuracy or safety reliability).
- Architecture and integration: 24/25 (portable and modular).
- Automated tests: 20/20 (all tests passed; scope is software behavior).
- Hardware serial protocol: 20/20 (physical ACKs and timeout tested, not sensor validation).
- Real camera / labelled-road validation: 0/20 (not measured).
- Demo reproducibility: 12/15 (benchmark, portable server, logs available; live camera access and full calibration still pending).

## Improvement roadmap
1. Capture a dataset with stationary camera and marked road ROI. Separate scenes between train, tuning and holdout sets. Include dry matte road, smooth dry surface, reflections, shadows, wet asphalt, shallow trays, glare, low light, motion and camera obstruction. Draw ground-truth masks; measure precision, recall, F1, IoU, false positives and false negatives on independent holdout scenes.
2. Compare classical segmentation against a suitably trained segmentation model, using the same holdout scenes. Avoid grading on the synthetic clip or calibration images. Prioritize minimizing misleading numeric results and confidently incorrect LOW outputs, not just a high average F1.
3. Verify webcam selection, placement and lighting in the physical bench. Require a verified dry reference; moving/low-evidence/stale conditions must produce UNKNOWN. A dry reference alone does not prove water classification.
4. Calibrate Gaussian variance/coverage reliability against real errors. Check whether the stated uncertainty intervals cover labelled measurements; consider bounded coverage distributions.
5. Add VL53L1X, B10K angle measurement and calibrated camera/pivot geometry as in the project upgrade guide. Verify separated dry returns A/B and a camera-guided C; withhold edge distance on disagreement. This still does not measure unmarked water depth.
6. Add GPIO LEDs only after physical wiring is confirmed; the current firmware source defaults external indicators off. Verify board package/compilation before flashing.

## Limitations of the two backends
The browser path is the tested camera-only interface. The portable vision backend uses SciPy/Pillow in place of OpenCV; numerical borders and phase-correlation behavior can differ. The preserved OpenCV GUI path still depends on unavailable OpenCV and pySerial packages. The no-reference and stale-data gates apply to the new tested bench pipeline. No prototype output should guide real vehicle crossing.

