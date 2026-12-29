# GolfPose two-view benchmark

Question: can two fixed grayscale cameras (face-on + down-the-line,
Waveshare OV9281 at a requested 1280×720/120 Hz) recover useful wrist and
club trajectories, and which measurements survive placement, timing and
detection errors?

## Data protection

The GolfPose release is private, authorized-use data. The archive, extracted
files, labels, manifests, splits, tracks, weights and run outputs stay on
private storage outside this checkout (`GOLFPOSE_ROOT`, `SWING_RUNS`); the
CLI refuses paths that resolve inside the repo and never overwrites a run
silently. This repo contains only original code, synthetic fixtures,
methodology and the synthetic aggregates below. No dataset samples, IDs,
links or credentials are committed. Verify the archive SHA-256 and ZIP CRCs
privately (`golfpose_lab.adapter.verify_archive`), reject unsafe paths and
symlinks before extraction, and never deserialize the pickled `.npz`
payloads without an explicit trust decision.

Cite the dataset paper when publishing results derived from it:
Lee, Zhang, Wu & Tseng, "GolfPose: From Regular Posture to Golf Swing
Posture", ICPR 2024 (verify against the release before submission).

## Reproduce

```sh
python3.12 -m venv .venv && . .venv/bin/activate
python -m pip install -r research-requirements.txt
python -m unittest discover -v
export GOLFPOSE_ROOT="$HOME/private/golfpose"   # extracted private copy
export SWING_RUNS="$HOME/private/swing-runs"    # private outputs
python -m golfpose_lab audit
python -m golfpose_lab pairs
python -m golfpose_lab benchmark --limit-swings 5
python -m golfpose_lab benchmark
python -m golfpose_lab stress --seed 42
python -m golfpose_lab pose --seed 42
```

## Capability matrix (from public release documentation, pre-audit)

| Capability | Evidence | Consequence |
|---|---|---|
| 2D labels | COCO JSON, 22 keypoints (17 body + shaft/hosel/heel/toe-down/toe-up) | Single-view pose benchmark possible |
| 3D labels | `data_3d_golf_gt.npz`, Vicon mocap derived | Independent metric truth if conventions verified |
| Views | Release docs describe one DV view for images; a second calibrated camera exists in upstream code | Real stereo only if paired images/labels with a documented shared trial/time key are found by `audit`/`pairs`; never infer sync from filename order |
| Calibration | Not documented inside the release | Metric scoring stops until private calibration is supplied and scale/conventions verified |
| Timing | Nominal rates only until documented timestamps are found | No real timing claims; synthetic lag trials only |
| Splits | Official train/test COCO files; audit subject overlap | Plus subject-disjoint 70/15/15 or leave-one-subject-out |

If views are unpaired: skip real stereo, run synthetic geometry (below)
plus single-view pose. That is the expected path until the audit proves
otherwise.

## Synthetic results (seed 42, simulated — not dataset measurements)

Scene: swing-like wrist/club trajectory, cameras 3.2 m away, 1280×720,
focal 900 px placeholder (real OV9281 lens unmeasured), 90° separation
unless stated, 2 px residual cutoff. Clean geometry recovers truth to
<0.01 mm p95, as required.

| Input | Reference | Pair | Coverage | Median | p95 | Units |
|---|---|---|---|---|---|---|
| Annotated-equivalent, 0 px noise | Synthetic truth | 90° | 2880/2880 | ~0 | ~0 | mm |
| 0.5 px Gaussian noise | Synthetic truth | 90° | 2880/2880 | 2.5 | 5.0 | mm |
| 1 px noise | Synthetic truth | 90° | 2839/2880 | 5.0 | 10.0 | mm |
| 2 px noise | Synthetic truth | 90° | 2311/2880 | 10.2 | 20.2 | mm |
| 4 px noise | Synthetic truth | 90° | 1434/2880 | 20.6 | 39.6 | mm |
| 1 px, 30° separation | Synthetic truth | 30° | 2849/2880 | 7.8 | 22.0 | mm |
| 1 px, 60° separation | Synthetic truth | 60° | 2838/2880 | 5.3 | 12.3 | mm |
| 1 px, 120° separation | Synthetic truth | 120° | 2852/2880 | 5.3 | 10.9 | mm |

Sensitivity ranking (one factor at a time, matched samples):

1. **Assumed camera-B yaw error dominates.** ±0.25° → ~14 mm median,
   ±0.5° → ~28 mm, ±1° → ~56 mm, and coverage collapses at ±1°
   (1408/2880 accepted). Calibration quality, not pixel noise, is the
   binding constraint. Recalibrate after any camera movement; validate on
   held-out board pairs and a known-length rod.
2. **Timestamp bias hits the downswing club hardest.** Uncorrected ±2 ms
   → club p95 ~14 mm in the downswing window; ±4 ms → ~29 mm; ±8 ms →
   ~48 mm. Coverage also falls (2742/2880 at 2 ms, 2222/2880 at 8 ms), so
   the 2 px residual filter hides the worst errors — always report
   accepted/eligible beside error. The existing epipolar estimator
   recovered injected lags of −16…+16 ms within ~1.2 ms on a noisy
   synthetic wrist track and correctly rejected a static control.
3. **Pixel noise is linear and manageable at ≤1 px** (~5 mm median).
   At 2–4 px (plausible for a fast, blurred clubhead) errors reach
   10–40 mm and coverage drops sharply. Wrist/body points, being slower
   and larger, should stay nearer the 1 px row; club points will not.
4. **Assumed B-center error** along the baseline: 5 mm → ~3.7 mm median,
   25 mm → ~18 mm. Tape-measure baseline checks are worthwhile but
   secondary to angular calibration.
5. **Separation:** 60–120° is a broad plateau; 30° is clearly worse.
   Face-on/down-line (~90°) is well placed. Do not narrow the pair for
   convenience.

Residual-cutoff sweep at 1 px noise: 1 px cutoff accepts 2323/2880,
2 px accepts 2839/2880, 4 px accepts all. Keep 2 px primary; report the
sweep so rejection cannot hide failures.

## Pose estimator gap

`python -m golfpose_lab pose` currently reports **skipped**: no locally
runnable estimator with verified usage terms is in the research
environment. Geometry conclusions above use annotated-equivalent inputs;
automatic tracking will be worse, especially for club points under motion
blur. Next step is one optional, separately-pinned estimator evaluated on
a development subset (native vs grayscale-replicated input, 2D pixel
error, misses, left/right swaps, paired coverage, warmed latency/memory on
the target Mac — VM numbers do not transfer).

## First backyard validation experiment

1. Rigid-mount both OV9281s ~90° apart, ~3 m from the hitting area;
   record actual delivered frame rate, dropped frames and exposure.
2. Calibrate with the ChArUco board (20–30 pairs), tape-check baseline,
   validate on held-out pairs + known-length rod at several positions.
3. Flash a shared coded light at clip start/end for clock offset/drift;
   swing a rigid wand with two contrasting bands at known spacing.
4. Record labeled shots, rehearsals, waggles and no-swing periods;
   hold out a whole later day.
5. Success criteria, pre-registered: wrist trajectory median error
   ≤10 mm vs wand/rod references, club-band coverage ≥80% through
   downswing at the 2 px cutoff, lag estimate stable within ±1 ms
   across landmarks. Impact-window claims only with a verified contact
   cue; hosel is a proxy, not clubhead center.

## Limitations

Synthetic focal length, trajectory and noise are placeholders. Real
results await the private archive audit: paired-view proof, calibration
conventions, label provenance (2D projections of 3D would make stereo
scoring circular), subject overlap and timing evidence. Negative or
missing-capability findings are valid outcomes and are reported as such.

## Supplemental offline checks

With the paths and base requirements above, use a fresh SWING_RUNS directory.
Run `python -m golfpose_lab.placement` for 1 px synthetic noise with common
in-frame support and 2 px maximum residual. The original synthetic benchmark
includes projections beyond the sensor. Compare both accepted coverage and
errors for points accepted at all four placements. Ray angles are in degrees.
Run `python -m golfpose_lab.lag_check` to compare raw, estimated and oracle
timestamp correction on the same left wrist with 0.5 px noise, linear pixel
interpolation, 80 ms edge trimming and a fixed noise draw across biases.

For a single-view development pilot, set POSE_ONNX to a private local copy of
[OpenCV Zoo MediaPipe Pose](https://github.com/opencv/opencv_zoo/tree/main/models/pose_estimation_mediapipe)
(`pose_estimation_mediapipe_2023mar.onnx`, Apache 2.0). Run
`python -m golfpose_lab.pilot`. This uses OpenCV DNN, batch one, on 20 evenly
spaced labeled frames per training trial after holding out one training golfer
(seed 42). Official test subjects stay separate. Use the pilot split over the
generic per-file proposals in pairs. The 256 px square crop uses 1.5 times
the larger labeled body extent. Compare RGB and repeated gray with the same
crop. Require pose, presence and visibility probabilities at least 0.5.
Report pooled original-pixel wrist distances and count frames where swapping
both accepted wrists reduces total error. Time inference including tensor
conversion and inverse mapping after five warmups, excluding decoding and
cropping. Peak RSS is process-wide in platform-native units. This diagnostic
uses reference crops and does not evaluate person detection or club tracking.

Append `--full` to the pilot command to process every training frame after
reserving validation. The additional balanced means average common accepted
wrists within each trial, then trials within each golfer, then golfers equally.
Trials without any common detections contribute no mean.
