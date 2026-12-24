"""Size random targets, simulate each design, and check that it does the job.

    python test_sizing.py        needs ngspice; takes a few seconds
"""

import random
import unittest

import amplifier
import sizing


class Sizing(unittest.TestCase):
    def test_random_targets(self):
        random.seed(1)
        checked = 0
        while checked < 25:
            gain = random.uniform(2, 20)
            bandwidth = 10 ** random.uniform(5, 9)          # Hz
            load = 10 ** random.uniform(-14, -11)           # F
            designs = sizing.size(gain, bandwidth, load)
            if not designs:
                continue
            d = random.choice(designs)
            sim, _, _ = amplifier.simulate_amplifier(
                d["rd"], d["vgs"], d["each"], d["length"], load, d["copies"])
            with self.subTest(gain=gain, bandwidth=bandwidth, load=load, design=d):
                self.assertGreater(sim["gain"], gain * 0.99)
                self.assertGreater(sim["bandwidth"], bandwidth * 0.99)
                self.assertAlmostEqual(sim["current"] / d["current"], 1, delta=0.1)
                through_rd = (amplifier.VDD - sim["vout"]) / d["rd"]
                self.assertAlmostEqual(sim["current"] / through_rd, 1, delta=0.001)
            checked += 1

    def test_impossible_target(self):
        self.assertEqual(sizing.size(30, 1e6, 1e-12), [])
        self.assertAlmostEqual(sizing.best_gain(1e6, 1e-12), 20.3, delta=0.5)

    def test_limits(self):
        self.assertIsNone(sizing.check_targets(10, 20, 1))
        for bad in ((0.5, 20, 1), (10, 0, 1), (10, 20, float("nan")), (10, 1e6, 1)):
            self.assertIsNotNone(sizing.check_targets(*bad))


if __name__ == "__main__":
    unittest.main()
