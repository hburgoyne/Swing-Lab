# Swing Lab
Stereo geometry starter for two Waveshare OV9281 USB (A) cameras. Includes manual session capture, interval labeling and an experimental timing estimator. Offline review suggestions are experimental. Automatic interval segmentation, pose estimation, club detection and coaching are pending. CAD in cad/. Physical fit unverified.

## Camera dashboard

After [setup](#setup), start from the repository root.

    python studio.py --demo
    python studio.py --cameras 1 2 --seconds 10

Run one command at a time. The first simulates two views without hardware.
The second opens the selected devices immediately, face-on first. Check
camera indices and record only with consent. The browser connects to a
local server. Keep its URL private. Press Ctrl+C in Terminal to release
the cameras, even if you already closed the tab.

Use **Save recent clip** after a swing. The dashboard saves overlapping
buffered frames under a unique name in sessions/ and shows a replay command.
Only saved clips persist. The buffer can be shorter than requested when it
reaches 256 MiB per view. A save needs at least one second of overlap.
Monitor delivered rate, 95th percentile arrival interval and intervals over
25 ms (75 ms for the slower demo). Browser refresh is slower than capture.
The views are independent until calibrated and time-aligned.

See the [roadmap](ROADMAP.md), [interfaces](ARCHITECTURE.md) and
[tracking plan](MUSE_WORK_ORDER_02.md).

### Guided calibration

With real cameras and automatic capture off, expand **Board calibration**.
Use the unscaled target and verify the printed dimensions. Keep both cameras
fixed and hold the board still. Capture 20 varied training poses followed
by four different check poses. Move through the shared field of view with
varied tilts. After the last pair select **Fit and check rig**. Leave Studio
running until the fit finishes. Restarting Studio starts a new rig folder.

Find the training pairs, check pairs, rig.npz and check.json in the displayed
sessions folder. The check report pools absolute errors between reconstructed
corner-to-corner lengths and nominal printed lengths, using corners accepted
at the 2 px cutoff. Review coverage alongside errors. This checks self-consistency
against the same target. Verify scale with an independent wand and tape measure.
Timing and dynamic accuracy still need separate validation.

### Automatic motion candidates

Enable **Automatic clips** with at least four seconds configured (ten recommended).
Stand still until armed. Make one swing and pause at the finish. Both views
must show sustained motion before a quiet finish. Each candidate saves the
recent overlapping buffer with at least half a second of lead-in. Clips may
overlap. Use the displayed replay command to label shots, practice swings
and other events. Detection is experimental. Save manually if a swing is
missed. Test the workflow without cameras using the periodic demo motion.

Automatic saves stop when the projected remaining space falls below 2 GiB.
Watch disk use and stop Studio with Ctrl+C when finished. Closing the browser
alone leaves capture running.

## Optional review suggestions

After recording, generate candidate timestamps and reopen review. Choose a candidate to jump 1.5 seconds before it. Verify boundaries and shot type manually. The command only replaces suggestions.json in that session. It never edits labels.json.

    python propose.py iron01 --view face
    python session.py review iron01

This defaults to a simple motion heuristic with no downloads. For the stronger experimental model, follow [the benchmark instructions](BENCHMARK.md) first and add `--trained` to the proposal command. Both run offline after recording. Review the entire session for missed swings.
## First session on macOS

Use the setup below first. Grant camera permission to the application running Python if prompted. Use a new session name per take. Example camera indices only, with the face-on camera first:

    python session.py record check01 --cameras 1 2 --seconds 8
    python session.py review check01

Review opens a local browser page. Verify the two views and make sure neither is the built-in camera. Stop review with Ctrl-C. If necessary swap indices or try another pair. Record only with consent. Nothing is uploaded. Review in a single tab.

The recorder requests 1280×720 at 120 fps via OpenCV (AVFoundation on macOS). Check the actual dimensions and delivered rates printed in Terminal. Requested settings may be ignored. These rates include possible duplicates. JPEG encoding and disk writes in each camera worker can reduce frame rates. Test both cameras together and check disk use with `du -sh sessions/check01` before longer sessions. Set aside several GB. This is a short-session data collection tool, not the final continuous pipeline.

    python session.py record iron01 --cameras 1 2 --seconds 60
    python session.py review iron01

- Include a few seconds of stillness and normal transitions. Alternate shots and rehearsals in varied order. Keep the same club for the first tests. In a separate session include only addressing the ball, waggles, stepping away and retrieving balls.
- Scrub to the first purposeful takeaway. Press S. Choose shot (ball struck), practice (intentional rehearsal without contact) or other (waggle, aborted swing or ambiguous contact). Advance to the first stable finish before resetting and press E. Space plays or pauses, arrows step by face-on frame. Labels save after each edit. Review pairs by nearest host arrival only. Use one consistent view for boundaries. Frame stepping is for labeling, not measuring impact time.
- Mark every swing. Keep background between labels intact and flag uncertain events as other. Review the full take before treating unlabeled time as background. Hold out a whole later practice day for evaluation. Avoid dividing adjacent frames from a swing across train and test.
- Session folder contains two indexed grayscale JPEG streams (.mjpg), CSVs (monotonic arrival seconds since session start, byte offset and length, mean absolute change in an 80×45 thumbnail) and labels.json containing [start_s,end_s,kind] rows. Arrival times include driver buffering. Keep recordings, labels and derived metrics private.
- Next benchmark motion-based proposals against manual intervals. Track missed swings, false triggers per minute, boundary errors and shot/practice confusion separately. Add a contact cue if the swing itself cannot distinguish the two. In live mode a bounded queue should let recording continue while a separate worker reviews the last swing. Suppress advice on uncertain, incomplete or stale events.

## Experimental timing
After calibration and independent tracking of the same landmark in both views, run:

    python timing.py sessions/demo/rig.npz sessions/demo/face_point.csv sessions/demo/line_point.csv

Each input has a header followed by seconds,x_px,y_px. Use a continuous moving segment with no occlusion. This is separate from interval labeling. The scan tests a constant offset within ±40 ms by measuring distance to calibrated epipolar lines after undistortion. A positive 6 ms result means to sample line at face time plus 0.006 s. The 0.1 ms search step is not measurement precision. Rejection thresholds are provisional. Compare multiple landmarks and time windows before trusting any result. Check against a known motion reference. Timing jitter, calibration bias, motion along epipolar lines and incorrect tracks can defeat the estimator. It never rewrites the original data.

Run `python -m unittest test_session test_timing` for synthetic recording and timing checks.


## Setup
Use a fresh Python 3.11 or 3.12 environment. Run from this directory.

    python -m pip install -r requirements.txt
    python test_swing.py

## Camera commissioning
1. Confirm each stream and both together at 1280 x 720. Check actual unique frame rate, dropped frames and blur. Record camera IDs, mode, gain, exposure and monotonic timestamps. Use independent USB controllers if bandwidth is insufficient. Preserve the same orientation and crop in calibration and capture.
2. Print SwingTarget.pdf at 100% and measure the pattern. Mount flat on a rigid surface. For greater range, print at 200% on larger paper and double BOTH lengths in the board definition in swing.py. Keep original camera resolution. 
3. Fix the cameras. Hold the board still facing between them, with both seeing its printed face. Collect 20–30 matching PNG pairs with the same names in sessions/demo/face and sessions/demo/line. Vary tilt, distance and position throughout the common field. If the single sheet is too small use a larger board. Reserve extra pairs separately for validation.
4. Run python swing.py sessions/demo to save rig.npz. This fits standard pinhole plus distortion. Check reported baseline against a tape measure. On held-out frames reconstruct a known-length rod at several positions, including edges. Inspect spatial errors before relying on measurements. Recalibrate after moving a camera. If errors rise at the edges, compare a fisheye model.
5. For each single landmark, supply matched observations in a CSV with header seconds,face_x,face_y,line_x,line_y in original pixels. Run python swing.py sessions/demo sessions/demo/matches.csv to write sessions/demo/track.csv (overwritten on each run). Camera coordinates are right, down, forward from face-on camera. Points behind either camera or with more than 2 px reprojection residual become NaN. This provisional filter cannot guarantee timing or identity.
6. Record three surveyed noncollinear references on the mat (ball, point along target line, perpendicular point). A future transform to those axes is needed for comparing setups and impact path.

## Next experiments
- Record a shared coded light source at both ends of each clip to estimate clock offset and drift. Measure residual timing using a moving rigid wand. USB arrival times alone are inadequate. Test short exposures against actual blur. Interpolate only within validated limits.
- Manually label a slow swing first. Track a small contrasting band near the hosel and one near the grip. Check projected tracks against manual labels on held-out swings. The hosel is a proxy, not the clubhead center. For true head pose use calibrated rigid landmarks on the head. Flag gaps and occlusions. Track body joints separately.
- Validate normal-speed swings against reference instrumentation before reporting impact metrics. Compare several shots with labeled outcomes. Record launch monitor data if available.

## Data

For new authorized swing clips, follow the [Muse collection brief](MUSE_DATA_COLLECTION.md) and [v1 schema and ingestion guide](DATA_SCHEMA.md). Use the separate [GolfPose handoff](LAPTOP_HANDOFF.md) only for that release.
Keep private videos and derived session files in sessions/YYYY-MM-DD/session-id/ outside version control. Back up separately. Use a calibration ID, code commit, club, drill, shot ID, perceived contact, observed outcome and notes per shot. Export paired clips, tracks, residuals and metadata for review. Avoid putting raw video in Git. This starter has no cloud sync.

## Public repository checklist
Keep session data, personal details and credentials outside this repository. Use synthetic test data for public examples. Stage individual files and review both `git diff --cached --stat` and `git diff --cached` before pushing. Inspect binary files and metadata separately. Ignore rules only cover untracked paths and cannot detect embedded secrets.

## Two-view research handoff

Follow [MUSE_HANDOFF.md](MUSE_HANDOFF.md) for the private GolfPose evaluation.
See [docs/golfpose-benchmark.md](docs/golfpose-benchmark.md) for the two-view
benchmark package (`python -m golfpose_lab`), synthetic sensitivity results
and the first backyard validation experiment. Dataset and run outputs stay
on private storage outside this checkout.
Keep the dataset and run directory outside the checkout. Run all offline synthetic
checks with `python -m unittest discover -v` after installing the base requirements.
See [BENCHMARK.md](BENCHMARK.md) for the separate motion proposal experiment.
