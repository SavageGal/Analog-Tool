"""Size random differential pairs, simulate each one, and check that it does the job.

    python test_diffpair.py        needs ngspice; takes a few seconds
"""

import random
import unittest

import corners
import diffpair
from make_table import HOT


class DifferentialPair(unittest.TestCase):
    def test_random_targets(self):
        random.seed(1)
        checked = 0
        while checked < 25:
            gain = random.uniform(10, 120)
            speed = 10 ** random.uniform(4.5, 8.5)          # Hz
            load = 10 ** random.uniform(-13.3, -11)         # F
            gmid = random.uniform(8, 22)
            designs, _ = diffpair.size(gain, speed, load, gmid)
            if not designs:
                continue
            d = random.choice(designs)
            sim, _, _, sweep = diffpair.simulate(d, load)
            with self.subTest(gain=gain, speed=speed, load=load, gmid=gmid, design=d):
                self.assertGreater(sim["gain"], gain * 0.99)
                self.assertGreater(sim["speed"], speed * 0.99)
                self.assertGreater(sim["phase_margin"], 60)
                self.assertGreater(sim["rejection"], 100)
                self.assertAlmostEqual(sim["gain"] / d["gain"], 1, delta=0.1)
                self.assertAlmostEqual(sim["tail_current"] / d["tail_current"], 1,
                                       delta=0.08)
                for name, device in sim["devices"].items():
                    self.assertGreater(device["vds"], device["vdsat"] * 1.2, name)
                # With a large input difference, one side takes nearly all the current
                self.assertGreater(sweep[-1][1], 20 * sweep[-1][2])
            checked += 1

    def test_hot(self):
        """The gain must hold at 125 degrees with slow NMOS and fast PMOS."""
        for gain, speed, load, gmid in ((40, 10, 1, 15), (45, 13.5, 3.9, 17.5),
                                        (50, 34, 0.11, 13.7), (20, 9.8, 0.47, 12.5)):
            with self.subTest(gain=gain, speed=speed):
                chosen = diffpair.run_pair(gain, speed, load, gmid)["chosen"]
                rows = corners.sweep("pair", chosen, load)
                self.assertGreater(corners.worst(rows, "gain", "gain", 1), gain)
                hot = next(r for r in rows if (r["corner"], r["temperature"]) == HOT)
                self.assertAlmostEqual(hot["gain"] / chosen["hot_gain"], 1, delta=0.15)

    def test_impossible_targets(self):
        too_much_gain = diffpair.run_pair(1000, 1, 1, 15)
        self.assertEqual(too_much_gain["designs"], [])
        self.assertGreater(too_much_gain["best_gain"], 100)
        self.assertIsNone(diffpair.run_pair(20, 5000, 1, 15)["best_gain"])

    def test_limits(self):
        self.assertIsNone(diffpair.check_targets(40, 10, 1, 15))
        for bad in ((0.5, 10, 1, 15), (40, 0, 1, 15), (40, 10, float("nan"), 15),
                    (40, 10, 1, 30)):
            self.assertIsNotNone(diffpair.check_targets(*bad))


if __name__ == "__main__":
    unittest.main()
