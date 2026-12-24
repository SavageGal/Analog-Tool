"""Check the random differences between transistors, by hand against simulation.

    python test_mismatch.py       needs ngspice; takes a few seconds
"""

import copy
import math
import unittest

import diffpair
import mismatch
import opamp


def rms(values):
    return math.sqrt(sum(v * v for v in values) / len(values))


class RandomDifferences(unittest.TestCase):
    def test_hand_and_simulation_agree(self):
        for tool, result in (("pair", diffpair.run_pair(40, 10, 1, 15)),
                             ("pair", diffpair.run_pair(20, 50, 0.5, 12)),
                             ("opamp", opamp.run_opamp(1000, 10, 1, 60, 15)),
                             ("opamp", opamp.run_opamp(300, 50, 2, 60, 12))):
            d = result["chosen"]
            found = mismatch.check(tool, d, result["sim"]["vout"])
            with self.subTest(tool=tool, length=d["length"]):
                self.assertAlmostEqual(d["offset"] / found["spread"], 1, delta=0.08)
                self.assertAlmostEqual(rms(found["offsets"]) / found["spread"], 1, delta=0.15)
                self.assertEqual(len(found["offsets"]), mismatch.COPIES)

    def test_no_differences(self):
        """With every setting at zero, what is left is far smaller than the spread."""
        result = diffpair.run_pair(40, 10, 1, 15)
        d = result["chosen"]
        same, = mismatch.offsets("pair", d, [{}], result["sim"]["vout"])
        self.assertLess(abs(same), d["offset"] / 20)

    def test_four_times_the_area_halves_the_spread(self):
        result = diffpair.run_pair(40, 10, 1, 15)
        d, rest = result["chosen"], result["sim"]["vout"]
        larger = copy.deepcopy(d)
        for name in ("pair", "mirror", "tail"):         # four copies side by side
            larger[name]["copies"] *= 4
            larger[name]["width"] *= 4
        larger["tail_current"] *= 4
        before, after = (mismatch.contributions("pair", q, rest) for q in (d, larger))
        self.assertAlmostEqual(rms(after.values()) / rms(before.values()), 0.5, delta=0.02)

    def test_largest_offset(self):
        for tool, run, targets in (("pair", diffpair.run_pair, (40, 10, 1, 15)),
                                   ("opamp", opamp.run_opamp, (1000, 10, 1, 60, 15))):
            with self.subTest(tool=tool):
                result = run(*targets, offset=10)
                d, sim = result["chosen"], result["sim"]
                parts = mismatch.contributions(tool, d, sim["vout"])
                self.assertLess(3e3 * math.sqrt(sum(x * x for x in parts.values())), 10)
                self.assertGreater(sim["gain"], targets[0])
                self.assertGreater(sim["speed"], targets[1] * 1e6)
                none = run(*targets, offset=1)
                self.assertEqual(none["designs"], [])
                self.assertGreater(none["best_offset"], 1e-3)

    def test_opamp_falls_cleanly(self):
        """The output must not jump the wrong way when a large first stage has to fall."""
        for targets in ((1000, 10, 1, 45, 15), (1000, 10, 1, 60, 15), (10000, 1, 1, 60, 15)):
            with self.subTest(targets=targets):
                sim = opamp.run_opamp(*targets, offset=10)["sim"]
                self.assertLess(sim["overshoot"], 0.3)


if __name__ == "__main__":
    unittest.main()
