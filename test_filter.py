"""Design random filters, simulate each one, and check that it does the job.

    python test_filter.py       needs ngspice; takes under a minute
"""

import math
import random
import unittest

import filter as lowpass


class Filter(unittest.TestCase):
    def test_random_targets(self):
        for amp in range(len(lowpass.AMPS)):
            self.random_targets(amp, 20 if amp == 0 else 12)

    def random_targets(self, amp, count):
        random.seed(1)
        checked = 0
        while checked < count:
            cutoff = 10 ** random.uniform(-2.5, 1)          # MHz
            q = random.uniform(0.5, 1.6)
            cap = 10 ** random.uniform(-0.7, 1)             # pF
            load = 10 ** random.uniform(-1, 1)              # pF
            within = random.uniform(2, 15)                  # percent
            r = lowpass.run_filter(cutoff, q, cap, load, within, amp)
            if r["chosen"] is None:
                continue
            d, sim = r["chosen"], r["sim"]
            with self.subTest(amp=amp, cutoff=cutoff, q=q, cap=cap, load=load, within=within):
                self.assertLess(sim["error"], within / 100 * 1.01)
                self.assertAlmostEqual(sim["half_power"] / d["half_power"], 1,
                                       delta=max(0.03, 1.2 * within / 100))
                self.assertAlmostEqual(sim["gain"], 1, delta=0.02)
                self.assertAlmostEqual(sim["vout"], 1.1, delta=0.01)
                self.assertAlmostEqual(sim["supply_current"] / d["supply_current"], 1,
                                       delta=0.2)
            checked += 1

    def test_ideal(self):
        self.assertAlmostEqual(lowpass.ideal(1, 1, 0.707), 0.707)
        self.assertAlmostEqual(lowpass.half_power(1, math.sqrt(0.5)), 1)
        r, c1, c2 = lowpass.parts(1e6, 1, 1e-12)
        fast = lowpass.with_opamp(2e6, r, c1, c2, 1e13, 1e6)
        self.assertAlmostEqual(fast, lowpass.ideal(2e6, 1e6, 1), places=4)

    def test_cascode_is_kept_stable(self):
        """With hardly any load, the op-amp alone would oscillate in the filter."""
        r = lowpass.run_filter(1, 0.707, 2, 0.05, 5, 1)
        d = r["chosen"]
        self.assertGreater(d["hold"], 0)
        self.assertGreaterEqual(d["opamp"]["inside"], lowpass.INSIDE_MARGIN)
        self.assertLess(r["sim"]["overshoot"], 0.06)
        alone = lowpass.simulate({**d, "hold": 0.0}, 0.05e-12)[0]
        self.assertGreater(alone["overshoot"], r["sim"]["overshoot"])

    def test_cascode_model(self):
        """The simple model of the cascode op-amp, against the simulation."""
        r = lowpass.run_filter(0.1, 0.8, 1, 2, 10, 1)
        d = r["chosen"]
        for f, gain in r["gain"]:
            if f < 1e6:
                hand = lowpass.with_opamp(f, d["r"], d["c1"], d["c2"], d["opamp_speed"],
                                          d["opamp"]["gain"], d["opamp_load"] - d["c1"])
                self.assertAlmostEqual(hand, gain, delta=0.02)

    def test_impossible(self):
        r = lowpass.run_filter(30, 2, 1, 1, 5)
        self.assertIsNone(r["chosen"])
        self.assertGreater(r["speed_needed"], 1e9)

    def test_limits(self):
        self.assertIsNone(lowpass.check_targets(1, 0.707, 1, 1, 5))
        for bad in ((0, 0.707, 1, 1, 5), (1, 0.4, 1, 1, 5), (1, 4, 1, 1, 5),
                    (1, 0.707, 0.01, 1, 5), (1, 0.707, 1, float("nan"), 5),
                    (1, 0.707, 1, 1, 0.5), (1, 0.707, 1, 1, 5, 2)):
            self.assertIsNotNone(lowpass.check_targets(*bad))


if __name__ == "__main__":
    unittest.main()
