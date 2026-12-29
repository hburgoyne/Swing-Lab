# Swing Lab roadmap

The goal is one useful spoken cue after a real shot. Capture, tracking, reconstruction and shot selection run locally. A future opt-in coaching request may include measurements and selected stills. Never send practice footage automatically during development.

| Stage | Evidence needed to move on |
|---|---|
| 1 · Capture | Preview two distinct cameras and save the recent buffer. Replay both streams with a shared time origin. On hardware, log delivered rates, duplicates, blur, gaps and coverage of the club arc. |
| 2 · Calibration and timing | Fit the rig and reserve held-out board pairs. Test a known-length moving wand across the volume. Measure offset and drift with a shared light near both ends. Report residuals, physical errors and rejected samples. |
| 3 · Local tracking | Compare grayscale wrist and club landmarks against private annotations. Overlay both cameras. Report misses and swaps alongside errors. Reject uncertain pairs before triangulation. |
| 4 · Swing replay | Display a synchronized clip and 3D traces. Validate against an independent reference before making metric claims. Retain labeled manual capture when detection fails. |
| 5 · Shot gating | Collect verified strikes, rehearsals, waggles and interruptions. Evaluate a later session blind. Count misses, false triggers per minute and practice swings misclassified as shots. |
| 6 · Coaching | Review a minimized payload locally. Validate one cue per confirmed shot against expert feedback. Allow muting, cancellation and deletion. Measure time to first spoken word. |

Stages 2 and 3 can proceed in parallel. Current camera and latency targets are provisional. A camera mode request does not establish actual delivery. The dashboard measures host arrival only.

Codex owns the local app, calibration workflow, shot detection, replay and coaching integration. Muse leads tracking, geometry validation and biomechanics. Coordinate changes to [interfaces](ARCHITECTURE.md) before depending on them. Keep private results outside Git.
