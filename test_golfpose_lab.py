"""Offline synthetic tests. No dataset, no network."""
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path

import numpy as np
import cv2 as cv

from golfpose_lab.adapter import (audit_coco, require_private_path,
                                  subject_of, subject_split, verify_archive)
from golfpose_lab.geometry import (benchmark_synthetic, camera_center,
                                   errors_mm, look_at, project,
                                   reconstruct_pair, relative_pose,
                                   rig_from_poses, synthetic_cameras,
                                   synthetic_trajectory)
from golfpose_lab.stress import stress_trials, timing_trials
from swing import reconstruct


class GeometryTest(unittest.TestCase):
    def test_relative_pose_nonidentity_a(self):
        pose_a = look_at([1.0, -0.5, 3.0], [0, -1, 0])
        pose_b = look_at([3.0, -0.5, 0.5], [0, -1, 0])
        R, T = relative_pose(*pose_a, *pose_b)
        rng = np.random.default_rng(1)
        X = rng.normal(0, 0.5, (50, 3)) + [0, -1, 0]
        xa = X @ pose_a[0].T + pose_a[1]
        xb = X @ pose_b[0].T + pose_b[1]
        np.testing.assert_allclose(xa @ R.T + T, xb, atol=1e-12)
        np.testing.assert_allclose(camera_center(*pose_a), [1, -0.5, 3], atol=1e-12)

    def test_clean_geometry_under_001mm(self):
        r = benchmark_synthetic(seed=42, noise_px=0.0)
        self.assertEqual(r["accepted"], r["eligible"])
        self.assertLess(r["overall_mm"]["p95"], 0.01)

    def test_swapped_views(self):
        _, truth = synthetic_trajectory(n=60)
        pose_a, pose_b, K, D = synthetic_cameras(90)
        flat = truth.reshape(-1, 3)
        pa, _ = project(flat, *pose_a, K, D)
        pb, _ = project(flat, *pose_b, K, D)
        rig_ab = rig_from_poses(pose_a, pose_b, K, D)
        rig_ba = rig_from_poses(pose_b, pose_a, K, D)
        xyz_ab, _ = reconstruct(pa, pb, rig_ab)
        xyz_ba, _ = reconstruct(pb, pa, rig_ba)
        # Both recover the same world points, expressed in different frames.
        world_ab = (xyz_ab - pose_a[1]) @ pose_a[0]
        world_ba = (xyz_ba - pose_b[1]) @ pose_b[0]
        np.testing.assert_allclose(world_ab, flat, atol=1e-6)
        np.testing.assert_allclose(world_ba, flat, atol=1e-6)

    def test_distortion_round_trip(self):
        pose_a, pose_b, K, _ = synthetic_cameras(90)
        D = np.array([-0.25, 0.08, 0.001, -0.002, 0.01])
        _, truth = synthetic_trajectory(n=40)
        flat = truth.reshape(-1, 3)
        pa, _ = project(flat, *pose_a, K, D)
        pb, _ = project(flat, *pose_b, K, D)
        xyz, err = reconstruct(pa, pb, rig_from_poses(pose_a, pose_b, K, D))
        self.assertLess(np.nanmax(errors_mm(xyz, flat, pose_a)), 0.01)

    def test_unit_conversion_mm(self):
        # A point reconstructed 1 cm off must report 10 mm, not 0.01.
        pose_a = look_at([0, 0, 3], [0, -1, 0])
        truth = np.array([[0.0, -1.0, 0.0]])
        from golfpose_lab.geometry import to_camera_a
        rec = to_camera_a(truth, pose_a) + [0.01, 0, 0]
        self.assertAlmostEqual(errors_mm(rec, truth, pose_a)[0], 10.0, places=9)

    def test_behind_camera_and_corrupted_rejected(self):
        pose_a, pose_b, K, D = synthetic_cameras(90)
        rig = rig_from_poses(pose_a, pose_b, K, D)
        _, truth = synthetic_trajectory(n=10)
        flat = truth.reshape(-1, 3)
        pa, _ = project(flat, *pose_a, K, D)
        pb, _ = project(flat, *pose_b, K, D)
        pb_bad = pb.copy(); pb_bad[0] += 200          # corrupted observation
        xyz, _ = reconstruct(pa, pb_bad, rig)
        self.assertTrue(np.isnan(xyz[0]).all())
        # Mirrored pixels triangulate behind a camera or fail residual.
        xyz2, _ = reconstruct(pa, 2 * np.array([640., 360.]) - pb, rig)
        self.assertTrue(np.isnan(xyz2).mean() > 0.5)

    def test_missing_observations_masked(self):
        r = benchmark_synthetic(seed=42, noise_px=4.0, max_error=1.0)
        self.assertLess(r["accepted"], r["eligible"])  # rejects are counted


class StressTest(unittest.TestCase):
    def test_noise_monotonic(self):
        med = [benchmark_synthetic(seed=42, noise_px=s)["overall_mm"]["median"]
               for s in (0.5, 1, 2, 4)]
        self.assertEqual(med, sorted(med))

    def test_separation_wider_is_better(self):
        narrow = benchmark_synthetic(seed=42, noise_px=1.0, separation_deg=30)
        wide = benchmark_synthetic(seed=42, noise_px=1.0, separation_deg=90)
        self.assertLess(wide["overall_mm"]["median"],
                        narrow["overall_mm"]["median"])

    def test_timing_signed_lag_and_static_control(self):
        rows = timing_trials(seed=42)
        for row in rows:
            if row["injected_ms"] is not None and not row["rejected"]:
                self.assertAlmostEqual(row["estimated_ms"], row["injected_ms"],
                                       delta=1.5)
        static = [r for r in rows if r.get("control") == "static"][0]
        self.assertTrue(static["rejected"])

    def test_stress_shape(self):
        out = stress_trials(seed=42)
        for factor in ("pixel_noise", "assumed_b_yaw_error",
                       "assumed_b_center_error", "timestamp_bias_uncorrected",
                       "separation_recalibrated"):
            self.assertIn(factor, out["factors"])


class AdapterTest(unittest.TestCase):
    def test_path_inside_checkout_refused(self):
        with self.assertRaises(ValueError):
            require_private_path(Path(__file__).parent / "data", "x")

    def test_subject_split_disjoint(self):
        subjects = [f"G{i}" for i in range(1, 11)]
        split = subject_split(subjects, seed=42)
        sets = [set(split[k]) for k in ("train", "val", "test")]
        self.assertFalse(sets[0] & sets[1] or sets[0] & sets[2] or sets[1] & sets[2])
        self.assertEqual(set().union(*sets), set(subjects))
        with self.assertRaises(ValueError):
            subject_split(["G1", "G2"])

    def test_subject_parsing(self):
        self.assertEqual(subject_of("images/G3/swing1/0001.jpg"), "G3")
        self.assertIsNone(subject_of("images/0001.jpg"))

    def test_archive_safety_and_coco_audit(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            arc = td / "x.zip"
            with zipfile.ZipFile(arc, "w") as zf:
                zf.writestr("golfswing/coco/train.json", "{}")
                zf.writestr("../evil.txt", "no")
            meta = verify_archive(arc)
            self.assertEqual(meta["unsafe_paths"], ["../evil.txt"])
            self.assertIsNone(meta["crc_bad"])
            coco = td / "c.json"
            coco.write_text(json.dumps(dict(
                images=[dict(id=1, file_name="G1/a/1.jpg", width=1280, height=720),
                        dict(id=2, file_name="G1/a/1.jpg", width=1280, height=720)],
                annotations=[dict(image_id=1, keypoints=[1, 2, 2] * 22)],
                categories=[dict(name="golfer", keypoints=["root"])])))
            a = audit_coco(coco)
            self.assertEqual(a["duplicate_file_names"], 1)
            self.assertEqual(a["keypoints_per_annotation"], {22: 1})


if __name__ == "__main__":
    unittest.main()
