"""Stationary ChArUco sampling and held-out stereo diagnostics."""
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import cv2 as cv
import numpy as np

from swing import board, calibrate, corners, reconstruct


def decode(frame):
    image = cv.imdecode(np.frombuffer(frame.jpeg, np.uint8), cv.IMREAD_GRAYSCALE)
    if image is None:
        raise ValueError("Unreadable camera frame")
    return image


def movement(first, second):
    ids = sorted(first.keys() & second.keys())
    if len(ids) < 10:
        return float("inf")
    return float(np.percentile([np.linalg.norm(first[i]-second[i]) for i in ids], 90))


def stationary(frames):
    images, points = [], []
    for previous, current in frames:
        image = decode(current)
        now = corners(image)
        if current.t-previous.t < .2 or movement(corners(decode(previous)), now) > 2:
            raise ValueError("Hold the board still for half a second with 10+ corners in each view.")
        images.append(image)
        points.append(now)
    if images[0].shape != images[1].shape:
        raise ValueError("Match camera resolutions first.")
    shared = sorted(points[0].keys() & points[1].keys())
    if len(shared) < 10:
        raise ValueError("Need 10 shared board corners. Turn the board toward both cameras.")
    return images, points, shared


def validate(rig, pairs):
    residuals, lengths = [], []
    total = accepted = 0
    for a, b in pairs:
        ids = sorted(a.keys() & b.keys())
        xyz, error = reconstruct([a[i] for i in ids], [b[i] for i in ids], rig)
        good = np.isfinite(xyz).all(axis=1)
        total += len(ids)
        accepted += int(good.sum())
        residuals.extend(error[np.isfinite(error)].tolist())
        if good.sum() < 4:
            raise ValueError("Fewer than four valid corners in a check pose. Recheck the setup.")
        ref = board.getChessboardCorners()[ids][good]
        i, j = np.triu_indices(len(ref), 1)
        distances = np.linalg.norm(xyz[good][i]-xyz[good][j], axis=1)
        lengths.extend((1000*abs(distances-np.linalg.norm(ref[i]-ref[j], axis=1))).tolist())
    if not lengths:
        raise ValueError("Missing check poses")
    return dict(accepted=accepted, total=total, median_px=float(np.median(residuals)),
                p95_length_mm=float(np.percentile(lengths, 95)))


class Calibration:
    train = 20
    check = 4

    def __init__(self, folder):
        self.folder = Path(folder)
        self.samples = []
        self.report = None
        self.shape = None

    def status(self):
        return dict(count=len(self.samples), train=self.train, check=self.check,
                    report=self.report, folder=str(self.folder))

    def add(self, frames):
        n = len(self.samples)
        if n >= self.train+self.check:
            raise ValueError("All pairs collected. Run the fit.")
        images, points, ids = stationary(frames)
        if self.shape and self.shape != images[0].shape:
            raise ValueError("Resolution changed. Restart the calibration.")
        if any(max(movement(a, b) for a, b in zip(old, points)) < 12 for old in self.samples):
            raise ValueError("Similar pose already saved. Change board position or tilt.")
        target = self.folder if n < self.train else self.folder/"check"
        if not n:
            self.folder.mkdir(mode=0o700, parents=True, exist_ok=False)
        for view, image in zip(("face", "line"), images):
            path = target/view/f"{n:03}.png"
            path.parent.mkdir(parents=True, exist_ok=True)
            if not cv.imwrite(str(path), image):
                raise OSError("Could not write board image")
        self.samples.append(points)
        self.shape = images[0].shape
        return f"Saved pair {n+1} with {len(ids)} shared corners."

    def fit(self):
        if len(self.samples) != self.train+self.check or self.report:
            raise ValueError("Collect all pairs before fitting once.")
        with TemporaryDirectory(dir=self.folder) as temp:
            tmp = Path(temp)
            calibrate(self.folder, tmp/"rig.npz")
            with np.load(tmp/"rig.npz", allow_pickle=False) as rig:
                if not all(np.isfinite(rig[k]).all() for k in rig.files):
                    raise ValueError("Nonfinite calibration. Repeat with varied poses.")
                report = validate(rig, self.samples[self.train:])
                report.update(baseline_m=float(np.linalg.norm(rig["T"])),
                              stereo_rms_px=float(rig["rms"][2]))
            (self.folder/"check.json").write_text(json.dumps(report, indent=2, allow_nan=False))
            shutil.move(tmp/"rig.npz", self.folder/"rig.npz")
            self.report = report
        return "Fit saved. Compare the baseline with a tape measure before use."
