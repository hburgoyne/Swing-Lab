# Can motion alone find a swing?

Use this baseline for **review suggestions only**. It does not identify contact, infer a practice swing, or estimate start and finish. A missed suggestion is not a negative label. Never trigger spoken advice directly from this detector.

## Pilot results

Each prediction is one point in time. At most one point can match each annotation. Additional points count as unmatched, even when the footage is ambiguous.

| Evaluation | Matched | Unmatched alerts | Missed | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| GolfDB split 1, learned | 141 | 20 | 1 | 87.6% | 99.3% |
| THUMOS14 test, learned | 16 | 57 | 20 | 21.9% | 44.4% |
| THUMOS14 test, motion heuristic | 6 | 72 | 30 | 7.7% | 16.7% |

The eight continuous test videos total about 20.1 minutes. The learned detector produced about 2.8 unmatched alerts per minute. This is far from a reliable coaching trigger. Clip framing, annotation rules, speed changes and background differ. These tests cannot isolate which difference matters most. No paired backyard sessions were used. The motion comparator was added after the learned result was observed. Treat the test split as a public development benchmark from now on.

## Protocol

- Sample grayscale motion at 10 Hz on a 96 by 54 grid. Use global and regional differences over a 2.4 s window, including roughly one second of future context. No audio or pose estimation.
- Select normal-speed face-on and down-the-line GolfDB clips. Use 414 from splits 2–4 for training and 142 from split 1 for testing. Source video IDs are disjoint across these groups. Use the sixth swing event (impact), relative to clip start at nominal 29.97 fps. Train positives within 210 ms, negatives at least 650 ms away. Evaluate within 300 ms. Impact is a timing label here, not a verified contact classifier.
- Add background samples from 11 THUMOS14 validation videos outside the 31 GolfSwing intervals with a 1.5 s exclusion margin. This is weak supervision. Choose the ExtraTrees score threshold by best event F1 on those same development videos (0.15, 19 matches, 16 extra, 12 missed). This is in-sample tuning. Peaks have a minimum spacing of 1.6 s at nominal rate.
- Evaluate on all eight THUMOS14 test videos containing GolfSwing. Count points inside the 36 annotated intervals. Some intervals can cover long slow-motion sequences. Neither result measures false alarms on a dedicated negative-only session. Neither dataset supplies the required shot versus rehearsal labels.
- The lightweight fallback ranks isolated motion bursts relative to surrounding activity. Its benchmark uses the same THUMOS14 test intervals.

## Reproduce locally

Use Python 3.11 or 3.12 in a clean environment. Review upstream data terms before downloading. The original videos, labels, fitted parameters and feature arrays stay local. The GolfDB repo describes its code as CC BY-NC 4.0. Treat video rights separately. No third-party clips or weights are distributed here.

1. From [GolfDB (McNally et al.)](https://github.com/wmcnally/golfdb), save [golfDB.mat](https://github.com/wmcnally/golfdb/blob/master/data/golfDB.mat) and the authors' [preprocessed video archive](https://drive.google.com/file/d/1uBwRxFxW04EqG87VCoX3l6vXeV5T5JYJ/view) as data/golfDB.mat and data/videos_160.zip. Allow several GB for downloads and extraction.
2. The fetch command below retrieves the two temporal annotation archives and 19 individual videos from [THUMOS14 (Jiang et al.)](https://www.crcv.ucf.edu/THUMOS14/download.html) with curl. It also extracts only the 556 required GolfDB clips. Run from the repository root.

    python -m pip install -r research-requirements.txt
    python datasets.py --fetch-thumos
    python detector.py
    python benchmark.py

Motion summaries are cached under data/. Delete *.motion-v1.npy there if changing the source videos or feature extraction. No model pickle is loaded. The trained option rebuilds the forest from local data.

## First personalized experiment

Record uncut sessions from both fixed views. Include waggles, rehearsals next to a stationary ball, shots, club changes, interruptions and no-swing periods. Label one complete session without seeing suggestions first to avoid missing hard negatives. Keep an entire later day blind. Compare per-view performance, temporal agreement and the learned detector against the simple baseline. Log missed swings, duplicate triggers, false alerts per minute, timing error and latency. Evaluate contact separately using changes around the ball. Leave ambiguous evidence unclassified.
