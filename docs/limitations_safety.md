# Limitations and safety report

This is an **experimental visual warning prototype** for supervised experiments and demos.
It is not a certified flood-safety or vehicle-navigation system.

## What it cannot know
A single webcam cannot determine water depth, current speed, hidden potholes or road damage,
submerged obstacles, road structural integrity, or whether a specific vehicle can cross.
**LOW never means safe to cross.**

## Known technical weaknesses
* Classical detector: dry smooth asphalt, shadows, reflections, oil, mud and wet (not flooded)
  road can be mistaken for water, and real water can be missed. Output = *candidate* water.
* Brightness reference: by default the ROI median. Once water covers more than ~50% of the ROI
  the median flips to the water brightness and coverage is wrong. Lock a dry-road reference
  (`--lock-ref` or key `c`). A fully wet scene from the start also breaks this assumption.
* Perspective: pixels far from the camera represent more ground area than near pixels, so
  coverage % is not a ground-area %. Camera height/angle changes the numbers.
* Camera motion: large shifts are detected and force UNKNOWN, but slow drift is not detected.
* Night, glare, rain on the lens, fog: not evaluated.
* Uncertainty is heuristic (provisional) until calibrated; the Gaussian ignores the [0,1] bound.
* Prediction extrapolates a line over a short horizon; it cannot foresee sudden changes.
* Software cannot guarantee hardware safety. The ESP32 firmware independently switches to the
  UNKNOWN pattern if no valid command arrives for 5 s.

## Evidence status
Synthetic/unit tests only unless you record real data. No field validation has been done.
Do not quote any performance number that did not come from your own logged runs
(scripts/evaluate_detection.py, scripts/analyze_log.py). Before any real-world safety use:
independent water-level sensing, labelled datasets in many conditions, and expert review.
