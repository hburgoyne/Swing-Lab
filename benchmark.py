"""Train from GolfDB + THUMOS validation backgrounds, evaluate on unseen videos."""

import numpy as np
from scipy.signal import find_peaks
from sklearn.ensemble import ExtraTreesClassifier
from datasets import DATA, annotations, golf
from detector import cache


def windows(samples):
    # 1.4 seconds before, 0.9 after. Include shape features insensitive to scale.
    m = samples[:, 1:]
    w = np.lib.stride_tricks.sliding_window_view(
        np.pad(m, ((14, 9), (0, 0)), mode="edge"), 24, axis=0
    )
    w = w.reshape(len(m), m.shape[1], 12, 2).mean(axis=-1)
    relative = w / (w.mean(axis=-1, keepdims=True) + 1e-4)
    return np.concatenate([w, relative], axis=1).reshape(len(m), -1)


def peaks(times, score, cut):
    idx = find_peaks(
        np.convolve(score, [0.25, 0.5, 0.25], mode="same"), height=cut, distance=16
    )[0]
    return times[idx]


def counts(predictions, truth):
    # Earliest compatible point matching for non-overlapping intervals.
    free = list(sorted(predictions))
    tp = 0
    for a, b in sorted(truth):
        for i, t in enumerate(free):
            if a <= t <= b:
                tp += 1
                free.pop(i)
                break
    return np.array([tp, len(free), len(truth) - tp])


def build():
    xs, ys = [], []
    for r in golf():
        if r["split"] == 1:
            continue
        raw = cache(DATA / f"{r['id']}.mp4")
        delta = abs(raw[:, 0] - (r["events"][6] - r["events"][0]) / 29.97)
        use = (delta <= 0.21) | (delta >= 0.65)
        xs.append(windows(raw)[use])
        ys.append((delta <= 0.21)[use])
    for name, labels in annotations("val").items():
        raw = cache(DATA / (name + ".mp4"))
        t = raw[:, 0]
        use = np.ones(len(t), bool)
        for a, b in labels:
            use &= (t < a - 1.5) | (t > b + 1.5)
        xs.append(windows(raw)[use])
        ys.append(np.zeros(use.sum(), bool))
    return ExtraTreesClassifier(
        n_estimators=100, min_samples_leaf=3, random_state=13, n_jobs=4
    ).fit(np.vstack(xs), np.concatenate(ys))


def scores(model, raw):
    return raw[:, 0], model.predict_proba(windows(raw))[:, 1]


def evaluate(model):
    clips = []
    for r in golf():
        if r["split"] == 1:
            center = (r["events"][6] - r["events"][0]) / 29.97
            clips.append(
                (
                    scores(model, cache(DATA / f"{r['id']}.mp4")),
                    [(center - 0.3, center + 0.3)],
                )
            )
    for split in ("val", "test"):
        groups = annotations(split)
        videos = [
            (scores(model, cache(DATA / (name + ".mp4"))), labels)
            for name, labels in groups.items()
        ]
        if split == "val":
            stats = []
            for cutoff in np.arange(0.025, 0.501, 0.025):
                tp, fp, fn = np.sum(
                    [counts(peaks(t, p, cutoff), y) for (t, p), y in videos], axis=0
                )
                stats.append((2 * tp / (2 * tp + fp + fn), float(cutoff)))
            _, cut = max(stats)
            print("threshold", round(cut, 3))
        for name, items in (
            [("GolfDB", clips), ("THUMOS", videos)]
            if split == "test"
            else [("development", videos)]
        ):
            result = np.sum(
                [counts(peaks(t, p, cut), y) for (t, p), y in items], axis=0
            )
            print(
                name,
                "seconds",
                round(sum(t[-1] for (t, _), _ in items), 1),
                "TP FP FN",
                result,
            )
    return cut


if __name__ == "__main__":
    model = build()
    evaluate(model)
    from propose import candidates

    for split in ("val", "test"):
        print(
            "motion",
            split,
            np.sum(
                [
                    counts(candidates(cache(DATA / (name + ".mp4"))), intervals)
                    for name, intervals in annotations(split).items()
                ],
                axis=0,
            ),
        )
