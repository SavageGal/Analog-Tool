"""Size random op-amps, simulate each one, and check that it does the job.

    python test_opamp.py        needs ngspice; takes under a minute
"""

import random
import unittest

import opamp


class OpAmp(unittest.TestCase):
    def test_random_targets(self):
        random.seed(1)
        checked = 0
        while checked < 25:
            gain = 10 ** random.uniform(2, 4.2)
            speed = 10 ** random.uniform(4.5, 8.3)          # Hz
            load = 10 ** random.uniform(-13, -11)           # F
            margin = random.uniform(45, 75)
            gmid = random.uniform(8, 22)
            designs, _ = opamp.size(gain, speed, margin, load, gmid)
            if not designs:
                continue
            d = random.choice(designs)
            sim, _, _ = opamp.simulate(d, load)
            with self.subTest(gain=gain, speed=speed, load=load, margin=margin,
                              gmid=gmid, design=d):
                self.assertGreater(sim["gain"], gain * 0.99)
                self.assertGreater(sim["speed"], speed * 0.99)
                self.assertGreater(sim["phase_margin"], margin - 1)
                self.assertLess(sim["overshoot"], 0.25)
                self.assertAlmostEqual(sim["vout"], 1.1, delta=0.01)
                self.assertAlmostEqual(sim["supply_current"] / d["supply_current"], 1,
                                       delta=0.2)
                for name, device in sim["devices"].items():
                    self.assertGreater(device["vds"], device["vdsat"] * 1.2, name)
            checked += 1

    def test_impossible_targets(self):
        too_much_gain = opamp.run_opamp(1e6, 1, 1, 60, 15)
        self.assertEqual(too_much_gain["designs"], [])
        self.assertGreater(too_much_gain["best_gain"], 5000)
        self.assertIsNone(opamp.run_opamp(100, 5000, 1, 60, 15)["best_gain"])

    def test_limits(self):
        self.assertIsNone(opamp.check_targets(1000, 10, 1, 60, 15))
        for bad in ((0.5, 10, 1, 60, 15), (1000, 10, 1, 30, 15),
                    (1000, 10, 1, float("nan"), 15), (1000, 10, 1, 60, 30)):
            self.assertIsNotNone(opamp.check_targets(*bad))


if __name__ == "__main__":
    unittest.main()
