"""Matched timestamp trials with linear interpolation inside shared support."""
import os

import numpy as np

from swing import reconstruct
from timing import estimate
from .cli import write_run
from .geometry import (errors_mm, project, rig_from_poses, summarize,
                       synthetic_cameras, synthetic_trajectory)


def trials():
    rng = np.random.default_rng(42)
    t, points = synthetic_trajectory()
    a, b, k, d = synthetic_cameras()
    rig = rig_from_poses(a, b, k, d)
    truth = points[:, 0]
    face, line = [project(truth, *pose, k, d)[0] + rng.normal(0, .5, (len(t), 2))
                  for pose in (a, b)]
    use = (t >= .08) & (t <= t[-1]-.08)
    rows = []
    for bias in (-32, -16, -8, -4, -2, 0, 2, 4, 8, 16, 32):
        tb = t + bias/1000
        try:
            lag = estimate(np.c_[t, face], np.c_[tb, line], rig)
        except ValueError:
            lag = None
        row = dict(bias_ms=bias, estimate_ms=lag, eligible=int(use.sum()),
                   recovery_error_ms=None if lag is None else lag-bias)
        for mode, offset in [('raw', 0), ('estimated', lag), ('oracle', bias)]:
            if offset is None:
                continue
            q = t[use] + offset/1000
            if q.min() < tb.min() or q.max() > tb.max():
                raise ValueError("Extrapolation")
            other = np.column_stack([np.interp(q, tb, col) for col in line.T])
            xyz, residual = reconstruct(face[use], other, rig)
            err = errors_mm(xyz, truth[use], a)
            fast = (t[use] >= .7) & (t[use] < 1.15)
            row[mode] = dict(mm=summarize(err), residual_px=summarize(residual),
                             fast_mm=summarize(err[fast]), fast_eligible=int(fast.sum()))
        rows.append(row)
    return rows


if __name__ == '__main__':
    os.umask(0o077)
    write_run('lag', 42, trials())
