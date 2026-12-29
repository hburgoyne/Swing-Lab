"""Compare recalibrated placements on common in-frame synthetic landmarks."""
import os
import numpy as np

from swing import reconstruct
from .cli import write_run
from .geometry import (JOINTS, errors_mm, project, rig_from_poses, summarize,
                       synthetic_cameras, synthetic_trajectory)


def placement():
    _, points = synthetic_trajectory()
    truth = points.reshape(-1, 3)
    noise = np.random.default_rng(42).normal(size=(2, len(truth), 2))
    cases = {}
    for angle in (30, 60, 90, 120):
        a, b, k, d = synthetic_cameras(angle)
        visible = np.ones(len(truth), bool)
        obs = []
        rays = []
        for pose, delta in zip((a, b), noise):
            uv, depth = project(truth, *pose, k, d)
            visible &= (depth > 0) & ((uv >= 0) & (uv < [1280, 720])).all(1)
            obs.append(uv + delta)
            ray = truth + pose[0].T @ pose[1]
            rays.append(ray/np.linalg.norm(ray, axis=1, keepdims=True))
        angles = np.degrees(np.arccos(np.clip((rays[0]*rays[1]).sum(1), -1, 1)))
        xyz, residual = reconstruct(*obs, rig_from_poses(a, b, k, d))
        cases[angle] = visible, errors_mm(xyz, truth, a), residual, angles
    common = np.logical_and.reduce([v[0] for v in cases.values()])
    accepted = common & np.logical_and.reduce([np.isfinite(v[1]) for v in cases.values()])
    results = {}
    for angle, (visible, error, residual, rays) in cases.items():
        per_joint = {}
        for i, joint in enumerate(JOINTS):
            mask = common & (np.arange(len(truth)) % len(JOINTS) == i)
            per_joint[joint] = dict(eligible=int(mask.sum()), mm=summarize(error[mask]))
        results[angle] = dict(total=len(truth), in_frame=int(visible.sum()),
                              visible_mm=summarize(error[visible]), common=int(common.sum()),
                              common_mm=summarize(error[common]), matched_mm=summarize(error[accepted]),
                              ray_deg=summarize(rays[common]), residual_px=summarize(residual[common]),
                              per_joint=per_joint)
    return results


if __name__ == '__main__':
    os.umask(0o077)
    write_run('placement', 42, placement())
