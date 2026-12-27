# Swing Lab
Stereo geometry starter for two Waveshare OV9281 USB (A) cameras. No automatic capture, timing correction, pose estimation or club detection yet. CAD in cad/. Physical fit unverified.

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
Keep private videos and derived session files in sessions/YYYY-MM-DD/session-id/ outside version control. Back up separately. Use a calibration ID, code commit, club, drill, shot ID, perceived contact, observed outcome and notes per shot. Export paired clips, tracks, residuals and metadata for review. Avoid putting raw video in Git. This starter has no cloud sync.

## Public repository checklist
Keep session data, personal details and credentials outside this repository. Use synthetic test data for public examples. Stage individual files and review both `git diff --cached --stat` and `git diff --cached` before pushing. Inspect binary files and metadata separately. Ignore rules only cover untracked paths and cannot detect embedded secrets.
