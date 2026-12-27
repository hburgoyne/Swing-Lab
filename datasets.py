"""Read research data locally. See BENCHMARK.md for upstream sources."""

import argparse
from collections import defaultdict
from pathlib import Path
import re
import subprocess
import zipfile

from scipy.io import loadmat

DATA = Path("data")
UCF = "https://www.crcv.ucf.edu/THUMOS14/"
SPLITS = {
    "val": ("Validation_set", "videos", "validation"),
    "test": ("test_set", "TH14_test_set_mp4", "test"),
}


def download(url, path):
    if path.exists():
        return
    tmp = path.with_suffix(".part")
    subprocess.run(
        ["curl", "-fsSL", "--retry", "2", "--max-time", "180", url, "-o", str(tmp)],
        check=True,
    )
    tmp.replace(path)


def annotations(split, fetch=False):
    folder, subdir, suffix = SPLITS[split]
    path = DATA / (folder + ".zip")
    if fetch:
        download(f"{UCF}{folder}/TH14_Temporal_annotations_{suffix}.zip", path)
    groups = defaultdict(list)
    with zipfile.ZipFile(path) as z:
        (name,) = [
            n for n in z.namelist() if n.endswith("/GolfSwing_" + split + ".txt")
        ]
        for row in z.read(name).decode().splitlines():
            if not row.strip():
                continue
            key, a, b = row.split()
            if not re.fullmatch("video_" + suffix + "_[0-9]+", key):
                raise ValueError(key)
            groups[key].append((float(a), float(b)))
    if fetch:
        for key in groups:
            download(f"{UCF}{folder}/{subdir}/{key}.mp4", DATA / (key + ".mp4"))
    return groups


def golf():
    rows = loadmat(DATA / "golfDB.mat", simplify_cells=True)["golfDB"]
    return [
        r for r in rows if not r["slow"] and r["view"] in ("face-on", "down-the-line")
    ]


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--fetch-thumos", action="store_true")
    args = p.parse_args()
    DATA.mkdir(exist_ok=True)
    for split in SPLITS:
        groups = annotations(split, args.fetch_thumos)
        print(split, len(groups), sum(map(len, groups.values())))
    with zipfile.ZipFile(DATA / "videos_160.zip") as z:
        for r in golf():
            name = str(int(r["id"])) + ".mp4"
            path = DATA / name
            if not path.exists():
                path.write_bytes(z.read("videos_160/" + name))
    print("GolfDB", len(golf()))
