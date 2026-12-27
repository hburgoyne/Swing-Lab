import unittest
import numpy as np
from detector import features
from propose import candidates


class Detector(unittest.TestCase):
    def test_background_and_burst(self):
        blank = np.zeros((54, 96), np.uint8)
        flash = blank.copy()
        flash[:, :20] = 180

        def sample(moving):
            return np.array(
                list(
                    features(
                        (i / 120, flash if moving and 240 <= i < 264 else blank)
                        for i in range(600)
                    )
                )
            )

        self.assertEqual(candidates(sample(False)), [])
        events = candidates(sample(True))
        self.assertEqual(len(events), 1)
        self.assertAlmostEqual(events[0], 2.0, delta=0.25)


if __name__ == "__main__":
    unittest.main()
