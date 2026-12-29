"""CLI: python -m golfpose_lab {audit,pairs,benchmark,stress,pose}

Paths come from GOLFPOSE_ROOT / SWING_RUNS and must resolve outside the
checkout. Results are private JSON under SWING_RUNS/<command>-<seed>/ and
are never overwritten silently. --smoke runs the synthetic path only.
"""
import argparse
import importlib.util
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from . import __version__
from .adapter import audit, env_path, find_root, load_coco, subject_split
from .geometry import benchmark_synthetic
from .stress import stress_trials


def _git_sha():
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=Path(__file__).parent.parent,
            text=True).strip()
    except Exception:
        return None


def write_run(command, seed, payload, force=False):
    runs = env_path("SWING_RUNS", "run output")
    out = runs / f"{command}-{seed}"
    if out.exists() and not force:
        raise ValueError(f"Run exists, refusing to overwrite: {out} "
                         "(pass --force to replace)")
    out.mkdir(parents=True, exist_ok=True)
    os.chmod(out, 0o700)
    meta = dict(command=command, seed=seed, version=__version__,
                git_sha=_git_sha(), python=sys.version.split()[0],
                platform=platform.platform(), numpy=np.__version__,
                created_unix=int(time.time()))
    (out / "result.json").write_text(json.dumps(
        dict(metadata=meta, result=payload), indent=2, default=str))
    print(json.dumps(payload, indent=2, default=str)[:4000])
    print(f"\nPrivate result: {out / 'result.json'}")
    return out


def cmd_audit(args):
    root = find_root(env_path("GOLFPOSE_ROOT", "dataset"))
    payload = audit(root)
    payload["capability_matrix"] = capability_matrix(payload)
    return write_run("audit", args.seed, payload, args.force)


def capability_matrix(a):
    coco = [v for v in a["coco"].values() if "images" in v]
    dims = set()
    subjects = set()
    for c in coco:
        dims.update(c["dimensions"])
        subjects.update(k for k in c["subjects"] if k != "None")
    return dict(
        images=a["images"], image_dimension_sets=sorted(dims),
        subjects_seen=sorted(subjects),
        has_3d_npz=any("data_3d" in k for k in a["npz"]),
        has_2d_npz=any("data_2d" in k for k in a["npz"]),
        paired_views="unknown until file naming/view keys are inspected; "
                     "never infer sync from filename order",
        calibration="not in release unless audit documents show otherwise; "
                    "supply private GOLFPOSE_CALIB JSON for metric scoring",
        timing="unknown unless documented timestamps exist",
        valid_experiments="synthetic geometry + stress always; real stereo "
                          "only with documented paired views + calibration; "
                          "single-view pose if images+2D labels present")


def cmd_pairs(args):
    root = find_root(env_path("GOLFPOSE_ROOT", "dataset"))
    payload = dict(coco_files={})
    for p in sorted(root.rglob("*.json")):
        try:
            rows = load_coco(p)
        except Exception as exc:
            payload["coco_files"][str(p.relative_to(root))] = dict(error=str(exc))
            continue
        subjects = sorted({r["subject"] for r in rows if r["subject"]})
        entry = dict(images=len(rows), subjects=subjects,
                     views="unresolved: no documented view key found by adapter")
        if len(subjects) >= 3:
            entry["subject_split_seed42"] = subject_split(subjects, seed=args.seed)
        payload["coco_files"][str(p.relative_to(root))] = entry
    payload["decision"] = ("Skip real stereo until paired views with a "
                           "documented shared trial/time key are proven; "
                           "run synthetic geometry + single-view pose.")
    return write_run("pairs", args.seed, payload, args.force)


def cmd_benchmark(args):
    payload = dict(
        synthetic_clean=benchmark_synthetic(seed=args.seed, noise_px=0.0),
        synthetic_1px=benchmark_synthetic(seed=args.seed, noise_px=1.0),
        residual_sweep={str(px): benchmark_synthetic(
            seed=args.seed, noise_px=1.0, max_error=px)["accepted"]
            for px in (1.0, 2.0, 4.0)},
        real=dict(status="skipped",
                  reason="archive not present or paired views/calibration "
                         "unproven; see audit capability matrix"))
    if args.limit_swings:
        payload["limit_swings"] = args.limit_swings
    return write_run("benchmark", args.seed, payload, args.force)


def cmd_stress(args):
    return write_run("stress", args.seed, stress_trials(seed=args.seed),
                     args.force)


def cmd_pose(args):
    found = {m: bool(importlib.util.find_spec(m))
             for m in ("mediapipe", "mmpose", "ultralytics", "torch")}
    payload = dict(
        status="skipped" if not any(found.values()) else "available-not-run",
        optional_dependencies=found,
        reason="No locally runnable pose estimator with verified usage terms "
               "is installed in the research environment; geometry work "
               "proceeds without it. Add one as a separate optional extra, "
               "record checkpoint provenance privately, compare native vs "
               "grayscale-replicated input on a development subset first.",
        backyard_examples_needed=[
            "false triggers: waggles, address, ball retrieval, walk-throughs",
            "practice swings next to a stationary ball",
            "verified strikes with contact cue",
            "club changes and interruptions"])
    return write_run("pose", args.seed, payload, args.force)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="golfpose_lab", description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    for name, fn in (("audit", cmd_audit), ("pairs", cmd_pairs),
                     ("benchmark", cmd_benchmark), ("stress", cmd_stress),
                     ("pose", cmd_pose)):
        p = sub.add_parser(name)
        p.add_argument("--seed", type=int, default=42)
        p.add_argument("--smoke", action="store_true",
                       help="synthetic-only quick run")
        p.add_argument("--force", action="store_true",
                       help="replace an existing private run directory")
        if name == "benchmark":
            p.add_argument("--limit-swings", type=int, default=0)
        p.set_defaults(fn=fn)
    args = ap.parse_args(argv)
    os.umask(0o077)
    if args.smoke and args.command in ("audit", "pairs"):
        payload = dict(smoke=True, synthetic=benchmark_synthetic(seed=args.seed))
        return write_run(args.command + "-smoke", args.seed, payload, args.force)
    return args.fn(args)


if __name__ == "__main__":
    main()
