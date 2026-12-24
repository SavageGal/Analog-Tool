"""Check the current mirror calculator, by hand against simulation.

    python test_mirror.py       needs ngspice; takes under a minute
"""

import random
import statistics
import unittest

import corners
import mirror
import mismatch

START = mirror.run_mirror(10, 20, 0.3, 5, 5, 0)
CASCODE = mirror.run_mirror(10, 20, 0.5, 2, 5, 1)


class Mirror(unittest.TestCase):
    def test_random_targets(self):
        random.seed(2)
        checked = 0
        while checked < 25:
            into = 10 ** random.uniform(0, 2.3)
            asked = (into, into * random.choice((0.5, 1, 1.5, 2, 5)), random.uniform(0.2, 0.7),
                     random.uniform(1, 10), random.uniform(2, 15), checked % 2)
            r = mirror.run_mirror(*asked)
            if r["chosen"] is None:
                continue
            with self.subTest(asked=asked):
                self.assertLess(r["sim"]["error"], asked[3] / 100 * 1.01)
                self.assertLess(3 * r["chosen"]["random"], asked[4] / 100)
                self.assertLessEqual(r["sim"]["works"], asked[2] + 0.011)
            checked += 1

    def test_random_error_by_hand(self):
        for r in (START, CASCODE):
            found = mismatch.check("mirror", r["chosen"], 0.9)
            self.assertAlmostEqual(found["spread"] / r["chosen"]["random"], 1, delta=0.1)
            self.assertAlmostEqual(statistics.pstdev(found["offsets"]) / found["spread"], 1,
                                   delta=0.15)

    def test_cascode_is_steadier(self):
        self.assertGreater(CASCODE["sim"]["rout"], 5 * START["sim"]["rout"])
        self.assertIsNotNone(CASCODE["chosen"]["helper"])

    def test_units(self):
        self.assertEqual(mirror.units(10, 20), (1, 2))
        self.assertEqual(mirror.units(10, 15), (2, 3))
        self.assertEqual(mirror.units(30, 10), (3, 1))
        self.assertIsNone(mirror.units(10, 11.3))

    def test_everywhere(self):
        asked = {"input": 10, "output": 20, "low": 0.4, "within": 6, "random": 6, "cascode": 0}
        r = corners.design_for_all("mirror", mirror.run_mirror, mirror.check_targets, asked, {})
        self.assertLess(max(row["error"] for row in r["rows"]), 0.06 * 1.01)

    def test_impossible(self):
        self.assertIsNone(mirror.run_mirror(10, 20, 0.1, 0.2, 1, 0)["chosen"])

    def test_limits(self):
        self.assertIsNone(mirror.check_targets(10, 20, 0.3, 5, 5, 0))
        for bad in ((0, 20, 0.3, 5, 5, 0), (10, 11.3, 0.3, 5, 5, 0), (10, 20, 2, 5, 5, 0),
                    (10, 20, 0.3, 0, 5, 0), (10, 20, 0.3, 5, float("nan"), 0),
                    (10, 20, 0.3, 5, 5, 2)):
            self.assertIsNotNone(mirror.check_targets(*bad))


if __name__ == "__main__":
    unittest.main()
