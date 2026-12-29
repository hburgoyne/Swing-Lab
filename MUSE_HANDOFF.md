# Swing-Lab | Muse work order

Work in [hburgoyne/Swing-Lab](https://github.com/hburgoyne/Swing-Lab). Use the private GolfPose download already underway on your VM. Implement and run the experiments below. Return a reviewable pull request and a short decision memo. Do not merge your PR.

**Decision to support** — Can two fixed grayscale cameras, one face-on and one down the target line, recover useful wrist and club trajectories? Identify which measurements survive realistic placement, timing and detection errors. Recommend the first backyard validation experiment. The target machine is an Apple silicon MacBook Air with 16 GB RAM. The two Waveshare OV9281 USB cameras request 1280×720 at 120 Hz. Actual frame rates, synchronization and lens models still need measurement.

## 0. Protect the data before doing anything else

- Use the authorized private copy only. Read the accompanying EULA. Keep the archive, extracted files, labels, crops, thumbnails, calibration files, identifiers, manifests, splits, tracks, model weights, logs and caches on private storage outside Git. Keep backups private. No public links, LFS, CI artifacts, experiment trackers or external inference services. Never put credentials or share links into code, commits, reports, command history or PRs.
- Publish only original code, synthetic fixtures, methodology and license-permitted aggregate statistics. Suppress small groups with fewer than five distinct participants in public results. If participant counts or publication rights are uncertain, keep results private and publish the reproducible method alone. Verify the official paper citation from the release before adding it. No reidentification. Commercial use of derived models does not settle weight redistribution.
- Confirm the transfer finished, check capacity, record the archive SHA-256 privately and verify ZIP CRCs. Compare with a publisher checksum if available. Reject unsafe paths, symlinks and unexpected expansion before extraction. Never execute bundled scripts or deserialize untrusted pickles. Preserve the source unchanged. If incomplete, resume privately where supported and proceed with synthetic tests in parallel with the transfer.

## 1. Start from current main

Use a fresh checkout. If resuming a branch, inspect its diff first. Set GOLFPOSE_ROOT to the actual extracted directory and SWING_RUNS to a separate private output directory. The sample paths below are placeholders.

```sh
umask 077
git clone https://github.com/hburgoyne/Swing-Lab.git
cd Swing-Lab
git switch main
git pull --ff-only
git rev-parse HEAD
git switch -c muse/golfpose-two-view
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r research-requirements.txt
python -m unittest discover -v
export GOLFPOSE_ROOT="$HOME/private/golfpose"
export SWING_RUNS="$HOME/private/swing-runs"
mkdir -p "$SWING_RUNS"
```

Expect four baseline tests including geometry. Read README.md, BENCHMARK.md, swing.py, timing.py and their tests. Preserve the capture and review APIs. The existing detector proposes timestamps offline. It cannot classify ball contact. Avoid bundling unrelated refactors.

## 2. Build a local adapter and audit the release

Implement the following new CLI in a golfpose_lab package. These are deliverables to create. Use environment variables for paths. Refuse paths resolving inside the checkout and never overwrite an existing run silently. Provide --help, deterministic ordering, seed 42, explicit failures and a small smoke mode.

```sh
python -m golfpose_lab audit
python -m golfpose_lab pairs
python -m golfpose_lab benchmark --limit-swings 5
python -m golfpose_lab benchmark
python -m golfpose_lab stress --seed 42
python -m golfpose_lab pose --seed 42
```

1. Audit actual files and documentation. Privately index participant, trial, view, frame ID, timestamp and provenance, resolution, validity, visibility and label type. Count subjects, swings, views per swing, paired frames, duplicates, gaps and missing labels. Distinguish measured cadence from nominal FPS. Check whether samples are continuous, phase-only or independent stills.
2. Inventory intrinsics, distortion model, extrinsics, units, handedness, crop/resize transforms, synchronization evidence, skeleton definitions, club landmarks, contact and practice labels. Record unknowns. Never infer synchronized frames from filename order alone. Join using documented shared trial and time keys. Reject ambiguous matches and count every exclusion.
3. Establish whether 3D labels are independently measured, reconstructed from these same cameras, root-relative, or unavailable. Trace whether 2D labels are projections of 3D labels. Mark circular evaluations explicitly. Do not infer metric accuracy from self-consistency.
4. Preserve official splits and audit subject overlap. For a separate generalization check use disjoint participants, approximately 70/15/15 by seeded shuffle, or leave-one-subject-out for small cohorts. Group every view and frame of each swing together. If IDs are unavailable, group by trial and disclose the limitation. Lock pair selection and thresholds on development data before scoring held-out data.

**Checkpoint A** — Write a capability matrix with evidence, missing fields and valid experiments. If views are unpaired, skip real stereo and run synthetic geometry plus single-view pose. If calibration is missing, seek documented reference correspondences or a documented calibration procedure. Otherwise restrict real results to 2D. If timing is unknown, skip real timing claims. Continue independent tasks in every case.

## 3. Benchmark geometry before training

- Convert poses to world-to-camera form, in metres. For X_i = R_i X_world + t_i, compute R = R_b R_aᵀ and T = t_b − R t_a. Transform independent reference points into camera A. Pass K,D for A, L,H for B and R,T to swing.reconstruct. Use original pixel coordinates and compatible OpenCV distortion. Undo crops and avoid double undistortion. Test camera centers, positive depths, baseline and projection on known points. Stop metric scoring if scale or conventions are unresolved.
- Report all eligible pairs on development data. Select the closest face-on/down-line pair using documented target axes and common visibility. Also compare a narrower pair where possible. If axes are missing, label by measured optical separation only. Report ray intersection angles at the subject separately. Use common observations for paired comparisons and report full-set coverage too.
- Start with annotated 2D inputs. Mask missing observations before reconstruction. Retain the existing 2 px cutoff as primary and show a diagnostic sweep at 1, 2 and 4 px. Count eligible reference points, paired observations, accepted points, gaps, negative depths and residual rejects. Report accepted/eligible alongside all errors so rejection cannot hide failures.
- With independent metric truth, compute Euclidean error in mm without fitting scale or pose on test swings. Report mean, median and p95 for wrists, elbows, shoulders, hips and each genuinely labeled club point separately. Distinguish grip, hosel and head center. A wrist path cannot validate clubhead path. Report impact windows only with verified event times.
- Without independent truth, use held-out third-view reprojection in pixels if available, disclosing shared annotation dependencies. Otherwise report two-view residuals and coverage only. For relative truth use clearly labeled relative metrics. Never convert residuals into accuracy claims.
- Average within swing then within subject for headline means. Define percentile pooling explicitly. Bootstrap subjects 1,000 times for 95% intervals where sample size supports it. Report denominators, exclusions and uncertainty limitations.

## 4. Measure sensitivity and synchronization

Use one perturbation at a time with matched samples and fixed seeds. Keep truth fixed. Record unperturbed baselines. Run synthetic known-truth trials even when real data is available.

| Factor | Trials |
|---|---|
| Independent Gaussian pixel noise per coordinate | 0, 0.5, 1, 2, 4 px |
| Assumed camera B yaw error | ±0.25°, ±0.5°, ±1° about its center |
| Assumed B center error | ±5, ±10, ±25 mm along baseline |
| B timestamp bias | 0, ±2, ±4, ±8, ±16, ±32 ms |
| Synthetic camera separation with correct recalibration | 30°, 60°, 90°, 120° at fixed range |

Keep actual placement changes separate from incorrect calibration. Use only continuous timestamped tracks for lag tests. Inject known signed offsets into B timestamps, call timing.estimate on contiguous segments and compare uncorrected, estimated and oracle correction. Positive lag means query B at A time plus lag. Report bias recovery error, rejection rate and downstream 3D error. Exclude extrapolation, gaps and occlusions. Include a static or epipolar-degenerate negative control. Label interpolation assumptions. Do not claim sub-frame precision from a search grid.

**Checkpoint B** — Rank error sources by measured effect and coverage. Give the best supported camera arrangement, tolerance ranges and failure modes. If only simulations are possible, clearly label every conclusion as simulated.

## 5. Quantify the gap to automatic tracking

Use one locally runnable pretrained pose estimator with verified usage terms. Keep optional dependencies separate. Record version, checkpoint provenance and preprocessing privately. Start with a small development subset. Compare native input with grayscale replicated across channels. Map only equivalent joints and reverse all resizing. Measure 2D pixel error, misses, left/right swaps and paired coverage. Repeat the locked geometry benchmark using predicted points. Compare against annotated inputs on common samples. Report warmed-up median and p95 inference latency, hardware, batch size and peak memory. Do not extrapolate VM performance to the Mac.

Defer fine-tuning until the baseline isolates a detection bottleneck. If a compatible model is unavailable, document the reason and finish the geometry work. Do not synthesize shot/practice labels from poses or assume unlabeled frames are negatives. Report whether the release can support continuous swing segmentation. List the backyard examples needed for false triggers, practice swings and verified strikes.

## 6. Completion and return package

- Add offline synthetic tests for transforms with nonidentity camera A, unit conversion, swapped views, distortion, missing/duplicate matches, behind-camera points, corrupted observations, signed lag and subject leakage. Require clean synthetic geometry within 0.01 mm under well-conditioned projections. Test that unsupported data produces explicit skipped results. No dataset or network required for unit tests.
- Keep detailed outputs under SWING_RUNS. Include run metadata, dependency versions, code SHA, seeds, exclusion counts and private machine-readable results. Generate a separate public summary from an explicit allowlist. Never copy raw run directories into Git.
- Commit the package, synthetic tests, optional dependency specification, README link and docs/golfpose-benchmark.md. Include exact reproduction commands and a table with input source, reference type, pair geometry, coverage, median/p95 error, units and limitations. Separate real, simulated and unavailable results. Report negative findings.
- Run the full test suite and repeat the smoke run with the same seed. Compare metrics excluding runtime fields. Stage individual files. Review git status --short, git diff --cached --stat and git diff --cached. Inspect every outgoing commit for credentials, private links, IDs, local paths, imagery, annotations and binary artifacts before pushing. Ignore rules alone cannot protect the dataset.
- Push the reviewed branch and open a PR against main. Return PR URL, head SHA, test counts, completed commands, skipped experiments and causes, top three findings and the next concrete backyard test. Include a private storage retention plan if the VM is temporary. Never attach restricted samples to the PR.

**Done** means another authorized person can reproduce the supported experiments from a private copy and a clean checkout. A documented missing capability is a valid finding. A scaffold without a run on available data is incomplete.
