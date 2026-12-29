import unittest

from tracking_contract import FramePose, Point


class ContractTests(unittest.TestCase):
    def test_missing_and_immutable(self):
        points = {}
        pose = FramePose("line", 0, 0, 640, 360, points)
        points["left_wrist"] = Point(0, 0, 1)
        self.assertEqual(len(pose.landmarks), 0)
        with self.assertRaises(TypeError):
            pose.landmarks["toe"] = Point(1, 1, .8)

    def test_bounds(self):
        for point in (Point(-1, 0, .4), Point(640, 0, .8), Point(0, 360, 1)):
            with self.assertRaises(ValueError):
                FramePose("face", 0, .1, 640, 360, {"shaft": point})
        with self.assertRaises(ValueError):
            Point(float("nan"), 5, .5)
        with self.assertRaises(ValueError):
            Point(12, 9, 2)

    def test_keys(self):
        p = Point(12, 9, .7)
        pose = FramePose("face", 12, .2, 1280, 720, {"hosel": p})
        self.assertIs(pose.landmarks["hosel"], p)
        for view, idx, t, key in [("side", 0, 0, "toe"), ("face", -1, 0, "heel"),
                                   ("line", 0, float("inf"), "grip"), ("line", 0, 0, "club")]:
            with self.assertRaises(ValueError):
                FramePose(view, idx, t, 1280, 720, {key: p})
