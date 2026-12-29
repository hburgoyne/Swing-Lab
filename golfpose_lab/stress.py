"""One-factor-at-a-time sensitivity trials on the synthetic scene.

Truth is fixed; only the named factor changes. Timing trials use the
existing timing.estimate epipolar scan on a continuous wrist track.
"""
import numpy as np
import cv2 as cv

from timing import estimate
from .geometry import (JOINTS, benchmark_synthetic, errors_mm, look_at,
                       project, reconstruct_pair, rig_from_poses, summarize,
                       synthetic_cameras, synthetic_trajectory)


def _run(pose_a, pose_b, K, D, rig, truth, pa, pb, max_error=2.0):
    n = truth.shape[0]
    xyz, _ = reconstruct_pair(pa.reshape(n, -1, 2), pb.reshape(n, -1, 2), rig, max_error)
    e = errors_mm(xyz.reshape(-1, 3), truth.reshape(-1, 3), pose_a)
    wrist = e.reshape(n, -1)[:, [JOINTS.index("left_wrist"), JOINTS.index("right_wrist")]]
    club = e.reshape(n, -1)[:, [JOINTS.index(j) for j in ("shaft", "hosel", "heel", "toe")]]
    fast = slice(84, 139)  # downswing window at 120 fps in the synthetic scene
    return dict(overall_mm=summarize(e), wrist_mm=summarize(wrist),
                club_mm=summarize(club),
                downswing_wrist_mm=summarize(wrist[fast]),
                downswing_club_mm=summarize(club[fast]),
                accepted=int(np.isfinite(e).sum()), eligible=int(e.size))


def stress_trials(seed=42):
    rng = np.random.default_rng(seed)
    times, truth = synthetic_trajectory()
    flat = truth.reshape(-1, 3)
    pose_a, pose_b, K, D = synthetic_cameras(90.0)
    rig = rig_from_poses(pose_a, pose_b, K, D)
    pa, _ = project(flat, *pose_a, K, D)
    pb, _ = project(flat, *pose_b, K, D)
    out = {"kind": "synthetic_stress", "seed": seed, "factors": {}}

    out["factors"]["pixel_noise"] = [
        dict(sigma_px=s, **_run(pose_a, pose_b, K, D, rig, truth,
                                pa + rng.normal(0, s, pa.shape) if s else pa,
                                pb + rng.normal(0, s, pb.shape) if s else pb))
        for s in (0, 0.5, 1, 2, 4)]

    # Wrong assumed yaw for camera B (rotate assumed pose about B center).
    yaw = []
    center_b = -pose_b[0].T @ pose_b[1]
    for deg in (-1, -0.5, -0.25, 0.25, 0.5, 1):
        Ry = cv.Rodrigues(np.array([0, np.radians(deg), 0]))[0]
        assumed_b = (pose_b[0] @ Ry.T, -pose_b[0] @ Ry.T @ center_b)
        yaw.append(dict(yaw_error_deg=deg,
                        **_run(pose_a, pose_b, K, D,
                               rig_from_poses(pose_a, assumed_b, K, D), truth, pa, pb)))
    out["factors"]["assumed_b_yaw_error"] = yaw

    # Wrong assumed B center along the baseline.
    base_dir = (center_b - (-pose_a[0].T @ pose_a[1]))
    base_dir /= np.linalg.norm(base_dir)
    center_err = []
    for mm in (-25, -10, -5, 5, 10, 25):
        c = center_b + base_dir * mm / 1000.0
        assumed_b = (pose_b[0], -pose_b[0] @ c)
        center_err.append(dict(center_error_mm=mm,
                               **_run(pose_a, pose_b, K, D,
                                      rig_from_poses(pose_a, assumed_b, K, D),
                                      truth, pa, pb)))
    out["factors"]["assumed_b_center_error"] = center_err

    # Timestamp bias: B observes the scene at t + bias; we pair by nominal t.
    lag = []
    fps = 120.0
    for bias_ms in (-32, -16, -8, -4, -2, 0, 2, 4, 8, 16, 32):
        shift = bias_ms / 1000.0 * fps
        idx = np.arange(len(times)) + shift
        lo = np.clip(np.floor(idx).astype(int), 0, len(times) - 2)
        frac = np.clip(idx - lo, 0, 1)
        shifted = truth[lo] * (1 - frac)[:, None, None] + truth[lo + 1] * frac[:, None, None]
        pb_shift, _ = project(shifted.reshape(-1, 3), *pose_b, K, D)
        lag.append(dict(bias_ms=bias_ms,
                        **_run(pose_a, pose_b, K, D, rig, truth, pa, pb_shift)))
    out["factors"]["timestamp_bias_uncorrected"] = lag

    # True placement change with correct recalibration.
    out["factors"]["separation_recalibrated"] = [
        dict(separation_deg=s,
             overall_mm=benchmark_synthetic(seed=seed, noise_px=1.0,
                                            separation_deg=s)["overall_mm"],
             wrist_mm=None, club_mm=None)
        for s in (30, 60, 90, 120)]
    for row, s in zip(out["factors"]["separation_recalibrated"], (30, 60, 90, 120)):
        b = benchmark_synthetic(seed=seed, noise_px=1.0, separation_deg=s)
        row["accepted"], row["eligible"] = b["accepted"], b["eligible"]
        row["wrist_mm"] = b["per_joint_mm"]["left_wrist"]
        row["club_mm"] = b["per_joint_mm"]["toe"]

    out["timing_estimator"] = timing_trials(seed=seed)
    return out


def timing_trials(seed=42):
    """Inject known signed lag into B timestamps; estimate and correct."""
    rng = np.random.default_rng(seed)
    times, truth = synthetic_trajectory()
    pose_a, pose_b, K, D = synthetic_cameras(90.0)
    rig = rig_from_poses(pose_a, pose_b, K, D)
    wrist = truth[:, JOINTS.index("left_wrist")]
    pa, _ = project(wrist, *pose_a, K, D)
    pb, _ = project(wrist, *pose_b, K, D)
    rows = []
    for bias_ms in (-16, -8, -4, 0, 4, 8, 16):
        face = np.c_[times, pa + rng.normal(0, 0.5, pa.shape)]
        line = np.c_[times + bias_ms / 1000.0, pb + rng.normal(0, 0.5, pb.shape)]
        try:
            est = estimate(face, line, rig)
            rows.append(dict(injected_ms=bias_ms, estimated_ms=est,
                             recovery_error_ms=est - bias_ms, rejected=False))
        except ValueError as exc:
            rows.append(dict(injected_ms=bias_ms, estimated_ms=None,
                             recovery_error_ms=None, rejected=True,
                             reason=str(exc)))
    # Negative control: static point must be rejected, not fitted.
    face = np.c_[times, np.tile(pa[0], (len(times), 1))]
    line = np.c_[times, np.tile(pb[0], (len(times), 1))]
    try:
        est = estimate(face, line, rig)
        rows.append(dict(injected_ms=None, estimated_ms=est, rejected=False,
                         control="static"))
    except ValueError as exc:
        rows.append(dict(injected_ms=None, estimated_ms=None, rejected=True,
                         control="static", reason=str(exc)))
    return rows
