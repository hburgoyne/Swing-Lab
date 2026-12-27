"""Suggest moments to inspect in a recorded session. Never change labels."""

import argparse
import json
from pathlib import Path

import cv2 as cv
import numpy as np

from detector import features
from session import VIEWS, index


def candidates(raw):
    """Rank bursts by short motion above the local baseline. No supervised training."""
    if len(raw) < 8:
        return []
    time = raw[:, 0]
    speed = raw[:, 1]
    smooth = np.convolve(speed, [0.25, 0.5, 0.25], mode="same")
    context = np.lib.stride_tricks.sliding_window_view(
        np.pad(smooth, 15, mode="edge"), 31
    )
    prominence = (smooth - np.median(context, axis=1)) / np.maximum(
        1.0, np.median(context, axis=1)
    )
    eligible = np.where((prominence >= 1.5) & (smooth >= 2.0) & (raw[:, 3] < 0.45))[0]
    keep = []
    for i in eligible[np.argsort(-prominence[eligible])]:
        if all(abs(time[i] - time[j]) >= 1.6 for j in keep):
            keep.append(i)
    return sorted(float(time[i]) for i in keep)


def read(folder, view, rows):
    with (folder / (view + ".mjpg")).open("rb") as stream:
        due = rows[0][0]
        for t, offset, n in rows:
            if t + 1e-6 < due:
                continue
            while due <= t + 1e-6:
                due += 0.1
            stream.seek(offset)
            im = cv.imdecode(
                np.frombuffer(stream.read(n), np.uint8), cv.IMREAD_GRAYSCALE
            )
            if im is None:
                raise ValueError("Unreadable frame")
            yield t, im


def propose(folder, view, model=None):
    rows = {v: index(folder, v) for v in VIEWS}
    lo = max(x[0][0] for x in rows.values())
    hi = min(x[-1][0] for x in rows.values())
    raw = np.array(list(features(read(folder, view, rows[view]))))
    if len(raw) < 8:
        raise ValueError("Need a longer recording")
    if model is None:
        times = candidates(raw)
    else:
        from benchmark import scores, peaks

        times = peaks(*scores(model, raw), 0.15)
    times = [float(t) for t in times if lo <= t <= hi]
    (folder / "suggestions.json").write_text(json.dumps(times, allow_nan=False))
    return times


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("session")
    p.add_argument("--view", choices=VIEWS, default="face")
    p.add_argument(
        "--trained",
        action="store_true",
        help="Rebuild from the local research datasets",
    )
    args = p.parse_args()
    if Path(args.session).name != args.session or args.session in ("", ".", ".."):
        p.error("Use a simple session name")
    model = None
    if args.trained:
        from benchmark import build

        model = build()
    print(
        "Review candidates:",
        len(propose(Path("sessions") / args.session, args.view, model)),
    )
