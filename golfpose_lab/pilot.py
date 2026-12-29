"""Offline single-view audit and oracle-crop wrist pilot for the 22-point release."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
import resource
import time
from pathlib import Path

import cv2 as cv
import numpy as np

from .adapter import env_path, load_coco
from .cli import write_run
from .geometry import summarize

MODEL_SHA = "9d89c599319a18fb7d2e28451a883476164543182bafca5f09eb2cf767ed2f3f"


def split(train, test):
    if set(train) & set(test) or len(train) < 2:
        raise ValueError("Invalid official subject split")
    order = np.random.default_rng(42).permutation(sorted(train)).tolist()
    return dict(train=order[1:], validation=order[:1], test=sorted(test))


def crop_matrix(body):
    center = (body.min(0) + body.max(0)) / 2
    size = np.ptp(body, axis=0).max() * 1.5
    if size <= 0:
        raise ValueError("Empty crop")
    return np.column_stack((np.eye(2)*256/size, 128-center*256/size))


def infer(net, crop, matrix):
    net.setInput(crop[None].astype(np.float32)/255)
    points, score, *_ = net.forward(net.getUnconnectedOutLayersNames())
    wrists = points.reshape(39, 5)[[15, 16]]
    xy = cv.transform(wrists[None, :, :2], cv.invertAffineTransform(matrix))[0]
    return xy, (score.item() >= .5) & (wrists[:, 3:] >= 0).all(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--full', action='store_true', help='All training frames, excluding validation')
    args = parser.parse_args()
    root = env_path("GOLFPOSE_ROOT", "dataset")
    model = env_path("POSE_ONNX", "checkpoint")
    if hashlib.sha256(model.read_bytes()).hexdigest() != MODEL_SHA:
        raise ValueError("Unexpected OpenCV Zoo pose checkpoint")
    net = cv.dnn.readNet(str(model))
    rows = {s: load_coco(next((root/'coco').glob('*kps22_2d_'+s+'.json')))
            for s in ('train', 'test')}
    for path in (root/'coco').glob('*kps22_2d_*.json'):
        keys = json.loads(path.read_text())['categories'][0]['keypoints']
        if len(keys) != 22 or [keys[13], keys[16]] != ['left_wrist', 'right_wrist']:
            raise ValueError("Unsupported wrist mapping")
    groups = split(*({r['subject'] for r in part} for part in rows.values()))
    trials = defaultdict(list)
    visibility = [Counter() for _ in range(22)]
    files = {str(p.relative_to(root/'images')) for p in (root/'images').rglob('*.jpg')}
    seen = set()
    for part in rows.values():
        for r in part:
            name = r['file_name']
            if name not in files or name in seen or len(r['annotations']) != 1:
                raise ValueError("Missing or ambiguous image/label")
            seen.add(name)
            k = np.array(r['annotations'][0]['keypoints']).reshape(22, 3)
            for count, v in zip(visibility, k[:, 2]):
                count[int(v)] += 1
            trials[str(Path(name).parent)].append((name, k))
    stats = {}
    samples = []
    for trial, frames in trials.items():
        ids = [int(Path(n).stem.split('_')[-1]) for n, _ in frames]
        stats[trial] = dict(first=min(ids), last=max(ids), labeled=len(ids),
                            absent_indices=max(ids)-min(ids)+1-len(set(ids)))
        if trial.split('/')[0] in groups['train']:
            indices = range(len(frames)) if args.full else np.linspace(
                0, len(frames)-1, min(20, len(frames)), dtype=int)
            samples.extend(frames[i] for i in indices)
    modes = {}
    for gray in (False, True):
        errors, latency, swaps = [], [], 0
        for name, k in samples:
            if not np.all(k[:17, 2] == 2):
                raise ValueError("Pilot requires complete body labels")
            matrix = crop_matrix(k[:17, :2])
            image = cv.imread(str(root/'images'/name))
            rgb = cv.cvtColor(image, cv.COLOR_BGR2RGB)
            if gray:
                rgb = cv.cvtColor(cv.cvtColor(rgb, cv.COLOR_RGB2GRAY), cv.COLOR_GRAY2RGB)
            crop = cv.warpAffine(rgb, matrix, (256, 256))
            if not errors:
                for _ in range(5):
                    infer(net, crop, matrix)
            start = time.perf_counter()
            xy, ok = infer(net, crop, matrix)
            latency.append((time.perf_counter()-start)*1000)
            ref = k[[13, 16], :2]
            err = np.linalg.norm(xy-ref, axis=1)
            if ok.all() and np.linalg.norm(xy[::-1]-ref, axis=1).sum() < err.sum():
                swaps += 1
            errors.append(np.where(ok, err, np.nan))
        modes['gray' if gray else 'rgb'] = np.array(errors)
        stats_mode = dict(error_px=summarize(errors), latency_ms=summarize(latency),
                          both=int(np.isfinite(errors).all(1).sum()), swap_candidates=swaps)
        if gray:
            mono = stats_mode
        else:
            color = stats_mode
    common = np.isfinite(modes['gray']) & np.isfinite(modes['rgb'])
    trial_ids = np.array([str(Path(name).parent) for name, _ in samples])
    by_subject = {}
    for subject in groups['train']:
        means = []
        for trial in sorted(set(trial_ids)):
            if trial.split('/')[0] != subject:
                continue
            mask = (trial_ids == trial)[:, None] & common
            if mask.any():
                means.append([float(modes[m][mask].mean()) for m in ('rgb', 'gray')])
        if means:
            by_subject[subject] = np.mean(means, axis=0).tolist()
    balanced = np.mean(list(by_subject.values()), axis=0).tolist() if by_subject else None
    write_run('wrist-full' if args.full else 'wrist', 42, dict(
              trial_balanced_rgb_gray_px=by_subject, subject_balanced_rgb_gray_px=balanced,
              groups=groups, trials=stats, visibility=visibility,
              labeled=len(seen), unlabeled=len(files-seen), eligible=len(samples)*2,
              samples=[n for n, _ in samples], rgb=color, gray=mono,
              common_px={m:summarize(e[common]) for m,e in modes.items()},
              opencv=cv.__version__, model_sha256=MODEL_SHA,
              peak_rss_native=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))


if __name__ == '__main__':
    os.umask(0o077)
    main()
