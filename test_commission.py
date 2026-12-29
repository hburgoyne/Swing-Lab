import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import cv2 as cv
import numpy as np

from commission import Calibration, board, validate
from motion_gate import MotionGate
from studio import Frame, Rig


def render(i):
    rng = np.random.default_rng(i+10)
    img = board.generateImage((936, 624))
    src = np.float32([[0, 0], [936, 0], [936, 624], [0, 624]])
    pts = np.c_[src*.00025, np.zeros(4)] - [.117, .078, 0]
    k = np.array([[930., 0, 640], [0, 930., 360], [0, 0, 1]])
    rot = rng.uniform(-.48, .48, 3)
    trans = rng.uniform([-.09, -.07, .52], [.2, .07, .8])
    pairs = []
    for center in [0., .12]:
        dst = cv.projectPoints(pts, rot, trans-[center, 0, 0], k, None)[0]
        transform = cv.getPerspectiveTransform(src, dst.astype(np.float32))
        view = cv.warpPerspective(img, transform, (1280, 720), borderValue=255)
        data = cv.imencode(".jpg", view)[1].tobytes()
        pairs.append([Frame(t, data, 0, (1280, 720)) for t in [1., 1.35]])
    return pairs


class BoardTests(unittest.TestCase):
    def test_full_fit(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/"rig"
            run = Calibration(folder)
            with self.assertRaises(ValueError):
                run.fit()
            run.add(render(0))
            with self.assertRaisesRegex(ValueError, "Similar"):
                run.add(render(0))
            for i in range(1, 24):
                run.add(render(i))
            run.fit()
            self.assertEqual(len(list((folder/"face").glob("*.png"))), 20)
            self.assertEqual(len(list((folder/"check"/"line").glob("*.png"))), 4)
            self.assertTrue((folder/"rig.npz").exists())
            self.assertAlmostEqual(run.report["baseline_m"], .12, delta=.005)
            self.assertLess(run.report["p95_length_mm"], 5)
            with self.assertRaises(ValueError):
                run.fit()

    def test_moving_board_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            frames = [[a[0], b[1]] for a, b in zip(render(2), render(3))]
            with self.assertRaisesRegex(ValueError, "still"):
                Calibration(Path(tmp)/"rig").add(frames)
        with self.assertRaises(ValueError):
            validate({}, [])


class GateTests(unittest.TestCase):
    def run_trace(self, samples):
        gate = MotionGate()
        return sum(gate.step(i*.05, *value) for i, value in enumerate(samples))

    def test_triggers(self):
        quiet = [(0, 0)]*30
        burst = [(4, 3)]*10
        self.assertEqual(self.run_trace(quiet+burst+quiet), 1)
        self.assertEqual(self.run_trace((quiet+burst+quiet)*2), 2)
        for episode in [[(3, 0)]*20, [(4, 4)], [(4, 4)]*100, []]:
            self.assertEqual(self.run_trace(quiet+episode+quiet), 0)

    def test_gap_resets(self):
        gate = MotionGate()
        for i in range(40):
            gate.step(.05*i, 0, 0)
        self.assertTrue(gate.armed)
        self.assertFalse(gate.step(4, 3, 3))
        self.assertFalse(gate.armed)

    def test_opt_in(self):
        rig = Rig(None, 5)
        self.assertFalse(rig.auto)
        rig.command("enable")
        self.assertTrue(rig.auto)
        rig.command("disable")
        self.assertFalse(rig.auto)
        with self.assertRaises(ValueError):
            rig.command("pair")
        with self.assertRaises(ValueError):
            Rig(None, 2).command("enable")

    def test_candidate_guards(self):
        rig = Rig(None, 5)
        rig.command("enable")
        for b in rig.buffers.values():
            for t in (1., 2., 3.):
                b.add(Frame(t, b"jpeg", 0, (4, 4)))
        with patch("studio.time.monotonic", return_value=3.):
            with self.assertRaisesRegex(ValueError, "lead-in"):
                rig.save(onset=1.2)
            with patch("studio.shutil.disk_usage") as usage:
                usage.return_value.free = 100
                with self.assertRaisesRegex(ValueError, "disk space"):
                    rig.save(onset=2.)
                self.assertFalse(rig.auto)
