# Swing Lab interfaces

## Capture and replay

Run one camera owner per device. The recorder and studio request 1280×720 at 120 Hz. Camera order is face-on then down the line. Studio holds grayscale JPEGs at quality 90 for up to 10 seconds by default, capped at 256 MiB of compressed payload per view. Saving retains references while writing and may temporarily double that budget. Browser previews poll at about 10 Hz. The two preview frames arrive independently.

A take is a new private directory under `sessions/`. Use `session.index(folder, view)` to read a zero-based frame index for each of `face` and `line`. CSV columns are `arrival_s,offset,bytes,motion`. Offset and length locate a JPEG in the corresponding MJPG file. Motion is mean absolute change in an 80×45 thumbnail. The studio trims to common arrival support and subtracts one shared origin. Recordings from the original recorder use its capture start as origin. Never rebase each stream independently. Index equality does not establish correspondence.

## Tracker boundary v1

Use `tracking_contract.FramePose` for each inference result. Input is a single original grayscale image and its view, frame index and arrival seconds. Return an empty landmark mapping for a miss and preserve the source frame key. Each accepted point has original, distorted pixel coordinates with top-left origin, x right, y down. Undo crops, padding and resizing. Scores in [0, 1] are model scores with no cross-model calibration. Left and right are anatomical. Never replace missing observations with zeros or silently interpolate gaps.

For example, a synthetic observation can be constructed with

```python
from tracking_contract import FramePose, Point
pose = FramePose("face", 42, 0.35, 1280, 720, {"left_wrist": Point(610, 340, 0.91)})
```

Retain model version, threshold, preprocessing, calibration ID and timing provenance with each private experiment. Keep shaft, grip, hosel, heel, toe and head center distinct. Discuss new landmarks before changing the vocabulary.

## Reconstruction and coaching

Validate a time mapping before pairing observations. A positive lag queries line at face time plus lag. Pass matched pixels and calibrated distortion to `swing.reconstruct`. Output is metres in face camera coordinates, right/down/forward. Preserve missing values and reprojection residuals in pixels. Target axes need surveyed mat references. Reject low-confidence metrics, including those computed from guessed club geometry.

Future flow is local shot confirmation, validated measurements, optional selected stills, explicit cloud opt-in, one concise coaching cue and local speech. Keep local session IDs, credentials, raw video and licensed research samples out of coaching requests. Suppress feedback on uncertain or stale events. No cloud or speech integration is active in Studio.

## Studio commissioning

The motion gate is off at startup. It samples the maximum thumbnail change
over the preceding 100 ms per camera at roughly 20 Hz. Both maxima must
reach 1.5 grayscale levels. Arm after one quiet second, look for at least
150 ms of activity, then wait 850 ms for the finish. Reset on long motion
or stream gaps. These provisional thresholds depend on exposure, rate and
subject size. Candidate names carry no shot classification.

Calibration uses the 26 mm ChArUco squares. Check stability over approximately
300 ms per view, require 10 common corners and reject near-duplicate poses.
Only the first 20 accepted pairs enter the fit. Four additional poses test
triangulation with a 2 px residual cutoff. Report estimated baseline in
metres, stereo fit RMS and held-out median maximum reprojection residual
in pixels, accepted and total corners, and p95 span error in millimetres.
