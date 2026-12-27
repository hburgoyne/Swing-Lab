"""Single-view swing proposals. Input frames sampled every 100 ms."""

from pathlib import Path
import numpy as np
import cv2 as cv

HZ = 10


def motion(a, b):
    delta = cv.absdiff(a, b).astype("float32")
    cells = delta.reshape(3, 18, 4, 24).mean(axis=(1, 3))
    moving = delta > 18
    return [
        delta.mean(),
        delta.std(),
        moving.mean(),
        (delta > 50).mean(),
        cells.max(),
        cells.std(),
        cells[:, 1:3].mean(),
        cells[:, ::3].mean(),
        *cells.mean(axis=0),
        *cells.mean(axis=1),
    ]


def features(frames):
    """Yield sample times and motion summaries, keeping camera arrival time for local files."""
    prev = None
    due = None
    for t, frame in frames:
        if due is None:
            due = t
        if t + 1e-6 < due:
            continue
        while due <= t + 1e-6:
            due += 1 / HZ
        small = cv.resize(frame, (96, 54), interpolation=cv.INTER_AREA)
        if small.ndim == 3:
            small = cv.cvtColor(small, cv.COLOR_BGR2GRAY)
        if prev is not None:
            yield [t, *motion(small, prev)]
        prev = small


def video(path):
    reader = cv.VideoCapture(str(path))
    fps = reader.get(cv.CAP_PROP_FPS)
    if not reader.isOpened() or not fps > 0:
        raise ValueError(path)
    try:
        i = 0
        while reader.grab():
            if i == 0 or int((i - 1) * HZ / fps) < int(i * HZ / fps):
                ok, image = reader.retrieve()
                if not ok:
                    raise ValueError(path)
                yield i / fps, image
            i += 1
    finally:
        reader.release()


def cache(path):
    target = path.with_suffix(".motion-v1.npy")
    if not target.exists():
        samples = np.array(list(features(video(path))))
        if len(samples) < 20:
            raise ValueError(path)
        np.save(target, samples)
    return np.load(target, allow_pickle=False)


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor

    cv.setNumThreads(1)
    with ProcessPoolExecutor(4) as pool:
        for result in pool.map(cache, sorted(Path("data").glob("*.mp4"))):
            print(len(result), flush=True)
