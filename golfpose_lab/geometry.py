"""Geometry helpers and synthetic two-view experiments.

Conventions: world-to-camera poses X_cam = R @ X_world + t, metres.
swing.reconstruct expects camera A at the origin and B as (R, T) with
X_b = R @ X_a + T. relative_pose converts a pair of world poses to that form.
"""
import numpy as np
import cv2 as cv

from swing import reconstruct


def relative_pose(R_a, t_a, R_b, t_b):
    """Return (R, T) with X_b = R @ X_a + T, from world-to-camera poses."""
    R_a, R_b = np.asarray(R_a, float), np.asarray(R_b, float)
    t_a, t_b = np.asarray(t_a, float).reshape(3), np.asarray(t_b, float).reshape(3)
    R = R_b @ R_a.T
    T = t_b - R @ t_a
    return R, T


def camera_center(R, t):
    """World position of a camera with world-to-camera pose (R, t)."""
    return -np.asarray(R, float).T @ np.asarray(t, float).reshape(3)


def look_at(center, target, up=(0.0, -1.0, 0.0)):
    """World-to-camera pose for a camera at center looking at target.

    Camera axes: x right, y down, z forward (OpenCV convention).
    """
    center = np.asarray(center, float)
    fwd = np.asarray(target, float) - center
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, np.asarray(up, float))
    right /= np.linalg.norm(right)
    down = np.cross(fwd, right)
    R = np.vstack([right, down, fwd])
    return R, -R @ center


def project(points_world, R, t, K, D):
    """Project Nx3 world points (metres) to pixels."""
    cam = np.asarray(points_world, float) @ np.asarray(R, float).T + np.asarray(t, float)
    px = cv.projectPoints(np.ascontiguousarray(cam), np.zeros(3), np.zeros(3),
                          np.asarray(K, float), np.asarray(D, float))[0]
    return px.reshape(-1, 2), cam[:, 2]


def rig_from_poses(pose_a, pose_b, K, D, L=None, H=None):
    R, T = relative_pose(pose_a[0], pose_a[1], pose_b[0], pose_b[1])
    return dict(K=np.asarray(K, float), D=np.asarray(D, float),
                L=np.asarray(K if L is None else L, float),
                H=np.asarray(D if H is None else H, float), R=R, T=T)


def to_camera_a(points_world, pose_a):
    return np.asarray(points_world, float) @ pose_a[0].T + pose_a[1]


def errors_mm(reconstructed_a, truth_world, pose_a):
    """Euclidean error (mm) of points reconstructed in camera-A frame."""
    truth_a = to_camera_a(truth_world, pose_a)
    return np.linalg.norm(np.asarray(reconstructed_a, float) - truth_a, axis=1) * 1000.0


def summarize(values):
    v = np.asarray(values, float)
    v = v[np.isfinite(v)]
    if not len(v):
        return dict(n=0, mean=None, median=None, p95=None)
    return dict(n=int(len(v)), mean=float(v.mean()), median=float(np.median(v)),
                p95=float(np.percentile(v, 95)))


# --- Synthetic scene -------------------------------------------------------
# A swing-like wrist/club trajectory around a golfer at the origin.
# Face-on camera on +Z, down-the-line camera on +X, both ~3.2 m away,
# 1280x720, focal ~900 px (OV9281-class wide lens placeholder; the real
# lens is unmeasured, so treat focal as a sensitivity variable, not fact).

JOINTS = ["left_wrist", "right_wrist", "left_elbow", "right_elbow",
          "left_shoulder", "right_shoulder", "left_hip", "right_hip",
          "shaft", "hosel", "heel", "toe"]


def synthetic_trajectory(n=240, fps=120.0):
    """Return (times, points) points shape (n, len(JOINTS), 3) metres.

    Downswing is fast: clubhead-equivalent (toe) peaks near 40 m/s.
    """
    t = np.arange(n) / fps
    phase = np.clip((t - 0.7) / 0.45, 0, 1)          # backswing+pause, then downswing
    swing = -2.4 + 4.6 * (phase ** 2.2)               # radians, accelerating
    back = -2.4 * np.clip(t / 0.7, 0, 1) ** 0.7
    ang = np.where(t < 0.7, back, swing)
    # Hands travel on an arc about the shoulders; club extends from hands.
    shoulder_c = np.array([0.0, -1.45, 0.0])          # y down: ground is y=0
    arm = 0.62
    hands = shoulder_c + np.c_[arm * np.sin(ang) * 0.9,
                               arm * np.cos(ang) * 0.95 - 0.1,
                               0.25 * np.sin(ang)]
    club_ang = ang - 0.9 * np.clip(phase, 0, 1) ** 2  # lag then release
    club_dir = np.c_[np.sin(club_ang), np.cos(club_ang), 0.15 * np.sin(club_ang)]
    club_dir /= np.linalg.norm(club_dir, axis=1, keepdims=True)
    pts = {}
    pts["left_wrist"] = hands + [0.03, 0, 0.02]
    pts["right_wrist"] = hands - [0.03, 0.02, -0.02]
    pts["left_elbow"] = shoulder_c + (hands - shoulder_c) * 0.55 + [0.05, 0.05, 0.08]
    pts["right_elbow"] = shoulder_c + (hands - shoulder_c) * 0.55 - [0.05, 0.02, -0.06]
    pts["left_shoulder"] = np.tile(shoulder_c + [0.0, 0, 0.21], (n, 1))
    pts["right_shoulder"] = np.tile(shoulder_c + [0.0, 0, -0.21], (n, 1))
    pts["left_hip"] = np.tile([-0.02, -0.95, 0.11], (n, 1))
    pts["right_hip"] = np.tile([-0.02, -0.95, -0.11], (n, 1))
    pts["shaft"] = hands + club_dir * 0.45
    pts["hosel"] = hands + club_dir * 1.02
    pts["heel"] = hands + club_dir * 1.08 + [0, 0.02, -0.03]
    pts["toe"] = hands + club_dir * 1.10 + [0, 0.02, 0.07]
    return t, np.stack([pts[j] for j in JOINTS], axis=1)


def synthetic_cameras(separation_deg=90.0, distance=3.2, focal=900.0,
                      size=(1280, 720), distortion=(-0.08, 0.02, 0.0, 0.0, 0.0)):
    """Face-on camera fixed on +Z; second camera rotated about the golfer."""
    target = np.array([0.0, -1.0, 0.0])
    a_center = target + np.array([0.0, 0.35, distance])
    theta = np.radians(separation_deg)
    b_center = target + np.array([distance * np.sin(theta), 0.35,
                                  distance * np.cos(theta)])
    K = np.array([[focal, 0, size[0] / 2], [0, focal, size[1] / 2], [0, 0, 1.]])
    D = np.asarray(distortion, float)
    return look_at(a_center, target), look_at(b_center, target), K, D


def reconstruct_pair(pts_a, pts_b, rig, max_error=2.0):
    """pts_* are (n, joints, 2). Returns xyz (n, joints, 3) in A frame, err px."""
    n, j, _ = pts_a.shape
    xyz, err = reconstruct(pts_a.reshape(-1, 2), pts_b.reshape(-1, 2), rig,
                           max_error=max_error)
    return xyz.reshape(n, j, 3), err.reshape(n, j)


def benchmark_synthetic(seed=42, noise_px=0.0, separation_deg=90.0,
                        max_error=2.0, focal=900.0, distance=3.2, n=240):
    rng = np.random.default_rng(seed)
    _, truth = synthetic_trajectory(n=n)
    pose_a, pose_b, K, D = synthetic_cameras(separation_deg, distance, focal)
    rig = rig_from_poses(pose_a, pose_b, K, D)
    flat = truth.reshape(-1, 3)
    pa, da = project(flat, *pose_a, K, D)
    pb, db = project(flat, *pose_b, K, D)
    if noise_px:
        pa = pa + rng.normal(0, noise_px, pa.shape)
        pb = pb + rng.normal(0, noise_px, pb.shape)
    xyz, err = reconstruct_pair(pa.reshape(n, -1, 2), pb.reshape(n, -1, 2), rig, max_error)
    e = errors_mm(xyz.reshape(-1, 3), flat, pose_a).reshape(n, -1)
    accepted = np.isfinite(e)
    per_joint = {}
    for ji, name in enumerate(JOINTS):
        s = summarize(e[:, ji])
        s["accepted"] = int(accepted[:, ji].sum())
        s["eligible"] = int(n)
        per_joint[name] = s
    return dict(kind="synthetic", seed=seed, noise_px=noise_px,
                separation_deg=separation_deg, max_error_px=max_error,
                focal_px=focal, distance_m=distance,
                baseline_m=float(np.linalg.norm(rig["T"])),
                accepted=int(accepted.sum()), eligible=int(e.size),
                overall_mm=summarize(e), per_joint_mm=per_joint)
