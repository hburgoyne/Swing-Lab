"""Read-only adapter for a private GolfPose copy outside the checkout.

Nothing here copies dataset content into the repo. Audit output is counts
and structure only. Pickled .npz payloads are never deserialized unless the
caller passes trust_pickle=True explicitly (publisher archive, private VM).
"""
import hashlib
import json
import os
import re
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

CHECKOUT = Path(__file__).resolve().parent.parent
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
DOC_EXT = {".md", ".txt", ".pdf", ".license"}


def require_private_path(path, label):
    p = Path(path).expanduser().resolve()
    if p == CHECKOUT or CHECKOUT in p.parents:
        raise ValueError(f"{label} must resolve outside the checkout: {p}")
    return p


def env_path(name, label):
    raw = os.environ.get(name)
    if not raw:
        raise ValueError(f"Set {name} to the private {label} directory")
    return require_private_path(raw, name)


def find_root(root):
    """Accept the archive root or a parent containing golfswing/."""
    root = require_private_path(root, "GOLFPOSE_ROOT")
    if not root.exists():
        raise FileNotFoundError(f"GOLFPOSE_ROOT does not exist: {root}")
    for cand in (root, root / "golfswing"):
        if (cand / "coco").is_dir() or list(cand.glob("data_*_golf_gt.npz")):
            return cand
    return root


def verify_archive(path):
    """SHA-256 + ZIP CRC + path-safety audit. Returns private metadata."""
    path = require_private_path(path, "archive")
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    info = dict(bytes=path.stat().st_size, sha256=h.hexdigest())
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        unsafe = [n for n in names
                  if n.startswith(("/", "\\")) or ".." in Path(n).parts]
        links = [i.filename for i in zf.infolist()
                 if (i.external_attr >> 16) & 0o170000 == 0o120000]
        info.update(entries=len(names),
                    uncompressed_bytes=sum(i.file_size for i in zf.infolist()),
                    unsafe_paths=unsafe, symlinks=links,
                    crc_bad=zf.testzip())
    return info


def safe_extract(archive, dest):
    dest = require_private_path(dest, "extract destination")
    meta = verify_archive(archive)
    if meta["unsafe_paths"] or meta["symlinks"] or meta["crc_bad"]:
        raise ValueError(f"Refusing unsafe archive: {meta}")
    if dest.exists() and any(dest.iterdir()):
        raise ValueError(f"Refusing to extract over non-empty {dest}")
    dest.mkdir(parents=True, exist_ok=True)
    os.chmod(dest, 0o700)
    with zipfile.ZipFile(archive) as zf:
        zf.extractall(dest)
    return meta


def audit(root):
    root = find_root(root)
    files = [p for p in root.rglob("*") if p.is_file()]
    ext = Counter(p.suffix.lower() or "<none>" for p in files)
    top = Counter(p.relative_to(root).parts[0] for p in files)
    images = [p for p in files if p.suffix.lower() in IMAGE_EXT]
    sizes = Counter()
    for p in images[:2000]:
        try:
            import cv2 as cv
            im = cv.imread(str(p), cv.IMREAD_GRAYSCALE)
            sizes[None if im is None else im.shape[::-1]] += 1
        except Exception:
            sizes["unreadable"] += 1
    coco = {}
    for p in sorted(root.rglob("*.json")):
        try:
            coco[str(p.relative_to(root))] = audit_coco(p)
        except Exception as exc:  # keep auditing; record, don't guess
            coco[str(p.relative_to(root))] = dict(error=str(exc))
    npz = {}
    for p in sorted(root.rglob("*.npz")):
        with zipfile.ZipFile(p) as zf:
            npz[str(p.relative_to(root))] = dict(
                entries=zf.namelist(),
                note="payload not deserialized (pickle guard)")
    docs = [str(p.relative_to(root)) for p in files
            if p.suffix.lower() in DOC_EXT or "license" in p.name.lower()
            or "eula" in p.name.lower() or "readme" in p.name.lower()]
    return dict(root_name=root.name, files=len(files),
                total_bytes=sum(p.stat().st_size for p in files),
                extensions=dict(sorted(ext.items())),
                top_level=dict(sorted(top.items())),
                images=len(images),
                image_sizes_sampled={str(k): v for k, v in sizes.items()},
                coco=coco, npz=npz, documents=docs)


def audit_coco(path):
    data = json.loads(Path(path).read_text())
    images = data.get("images", [])
    anns = data.get("annotations", [])
    cats = data.get("categories", [])
    names = [im.get("file_name", "") for im in images]
    dims = Counter((im.get("width"), im.get("height")) for im in images)
    vis = Counter()
    kp_counts = Counter()
    for a in anns:
        kps = a.get("keypoints") or []
        kp_counts[len(kps) // 3] += 1
        vis.update(kps[2::3])
    subjects = Counter(subject_of(n) for n in names)
    return dict(images=len(images), annotations=len(anns),
                categories=[c.get("name") for c in cats],
                keypoint_names=[c.get("keypoints") for c in cats],
                dimensions={str(k): v for k, v in dims.items()},
                keypoints_per_annotation=dict(kp_counts),
                visibility=dict(vis),
                subjects={str(k): v for k, v in subjects.items()},
                duplicate_file_names=len(names) - len(set(names)))


_SUBJECT = re.compile(r"(?:^|[/_-])(G\d+|S\d+|subject[_-]?\d+|golfer[_-]?\d+)(?:[/_-]|$)",
                      re.IGNORECASE)


def subject_of(name):
    m = _SUBJECT.search(str(name))
    return m.group(1).upper() if m else None


def load_coco(path):
    data = json.loads(Path(path).read_text())
    by_image = defaultdict(list)
    for a in data.get("annotations", []):
        by_image[a["image_id"]].append(a)
    rows = []
    for im in sorted(data.get("images", []), key=lambda x: x["file_name"]):
        anns = by_image.get(im["id"], [])
        rows.append(dict(file_name=im["file_name"], width=im.get("width"),
                         height=im.get("height"),
                         subject=subject_of(im["file_name"]),
                         annotations=anns))
    return rows


def subject_split(subjects, seed=42, ratios=(0.70, 0.15, 0.15)):
    """Disjoint participant split; every swing of a subject stays together."""
    subjects = sorted(set(subjects))
    if len(subjects) < 3:
        raise ValueError("Need 3+ subjects for a disjoint split; "
                         "use leave-one-subject-out instead")
    rng = np.random.default_rng(seed)
    order = [subjects[i] for i in rng.permutation(len(subjects))]
    n = len(order)
    n_test = max(1, round(n * ratios[2]))
    n_val = max(1, round(n * ratios[1]))
    if n - n_val - n_test < 1:
        n_val = max(1, n - n_test - 1)
    return dict(train=sorted(order[:n - n_val - n_test]),
                val=sorted(order[n - n_val - n_test:n - n_test]),
                test=sorted(order[n - n_test:]))


def load_positions_3d(root, trust_pickle=False):
    """Load data_3d_golf_gt.npz positions_3d dict (subject->action->array)."""
    if not trust_pickle:
        raise ValueError("Refusing to deserialize pickled .npz without "
                         "explicit trust_pickle=True")
    root = find_root(root)
    hits = sorted(root.rglob("data_3d_golf_gt.npz"))
    if not hits:
        raise FileNotFoundError("data_3d_golf_gt.npz not found under GOLFPOSE_ROOT")
    with np.load(hits[0], allow_pickle=True) as data:
        return data["positions_3d"].item()
