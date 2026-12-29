import unittest

import cv2 as cv
import numpy as np

from golfpose_lab.lag_check import trials
from golfpose_lab.pilot import crop_matrix, split


class PilotTests(unittest.TestCase):
    def test_split(self):
        with self.assertRaises(ValueError):
            split(['a', 'b'], ['b'])
        groups = split(['a', 'b', 'c'], ['d'])
        self.assertEqual(groups['test'], ['d'])
        self.assertEqual(sorted(sum(groups.values(), [])), list('abcd'))

    def test_crop(self):
        xy = np.array([[20., 35.], [80., 155.]])
        matrix = crop_matrix(xy)
        crop = cv.transform(xy[None], matrix)
        np.testing.assert_allclose(crop.mean(1), [[128, 128]])
        np.testing.assert_allclose(cv.transform(crop, cv.invertAffineTransform(matrix))[0], xy)

    def test_lag(self):
        rows = trials()
        self.assertEqual(len(rows), 11)
        for r in rows:
            self.assertAlmostEqual(r['oracle']['mm']['mean'], rows[0]['oracle']['mm']['mean'])
            self.assertLess(abs(r['recovery_error_ms']), 2)
            self.assertGreater(r['estimated']['mm']['n'], .9*r['eligible'])

    def test_common_support(self):
        from golfpose_lab.placement import placement
        rows = placement()
        self.assertEqual(len({r['matched_mm']['n'] for r in rows.values()}), 1)
        for row in rows.values():
            self.assertLessEqual(row['common'], row['in_frame'])
            self.assertLess(row['in_frame'], row['total'])
            self.assertGreater(row['matched_mm']['n'], 0)
