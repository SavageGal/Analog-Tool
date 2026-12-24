"""Check the folded-cascode op-amp calculator, by hand against simulation.

    python test_folded.py       needs ngspice; takes under a minute
"""

import math
import random
import statistics
import unittest

import corners
import folded
import mismatch
import noise
import opamp
import tolerance

ASKED = {"gain": 1000, "speed": 10, "load": 1, "margin": 60, "gmid": 15}
START = folded.run_folded(*ASKED.values())


class Folded(unittest.TestCase):
    def test_random_targets(self):
        random.seed(4)
        checked = 0
        while checked < 15:
            asked = (10 ** random.uniform(1.7, 3.4), 10 ** random.uniform(-1, 2.2),
                     10 ** random.uniform(-1, 1.3), random.uniform(45, 75),
                     random.uniform(8, 22))
            r = folded.run_folded(*asked)
            if not r["designs"]:
                continue
            with self.subTest(asked=asked):
                d, sim = r["chosen"], r["sim"]
                self.assertGreater(sim["gain"], asked[0])
                self.assertGreater(sim["speed"], asked[1] * 1e6)
                self.assertGreater(sim["phase_margin"], asked[3])
                self.assertAlmostEqual(sim["gain"] / d["gain"], 1, delta=0.08)
                self.assertAlmostEqual(sim["phase_margin"], d["phase"], delta=8)
            checked += 1

    def test_small_currents(self):          # too little for the narrowest bias transistor
        r = folded.run_folded(2500, 1, 1, 60, 15)
        self.assertGreater(r["sim"]["gain"], 2500)
        self.assertGreater(r["chosen"]["helper_n"]["current"], r["chosen"]["stack_current"])

    def test_every_transistor_has_room(self):
        for name, t in START["sim"]["devices"].items():
            self.assertGreater(t["vds"], t["vdsat"], name)

    def test_keeps_its_gain_better_than_two_stages(self):
        def left(tool, r):
            rows = corners.sweep(tool, r["chosen"], 1)
            return corners.worst(rows, "gain", "gain", 1) / r["sim"]["gain"]

        self.assertGreater(left("folded", START), left("opamp", opamp.run_opamp(*ASKED.values())))

    def test_everywhere(self):
        r = corners.design_for_all("folded", folded.run_folded, folded.check_targets, ASKED, {})
        for target, key, unit in corners.TARGETS["folded"]:
            self.assertGreater(corners.worst(r["rows"], target, key, unit),
                               ASKED[target] * 0.99)

    def test_offset(self):
        small = folded.run_folded(*ASKED.values(), offset=10)
        for r in (START, small):
            found = mismatch.check("folded", r["chosen"], r["sim"]["vout"])
            self.assertAlmostEqual(found["spread"] / r["chosen"]["offset"], 1, delta=0.1)
            self.assertAlmostEqual(statistics.pstdev(found["offsets"]) / found["spread"], 1,
                                   delta=0.15)
        self.assertLess(3 * found["spread"], 10e-3)

    def test_noise(self):
        found = noise.check("folded", START["chosen"], 1)
        self.assertAlmostEqual(found["hand_total"] / found["total"], 1, delta=0.1)
        self.assertAlmostEqual(sum(found["shares"].values()), 1, delta=0.02)

    def test_current_follows_the_reference(self):
        rows = tolerance.sweep("folded", START["chosen"], 1)["rows"]
        less, more = (r["supply_current"] for r in rows if "reference" in r["off"])
        self.assertAlmostEqual(more / less, 1.15 / 0.85, delta=0.05)

    def test_impossible(self):
        r = folded.run_folded(20000, 10, 1, 60, 15)
        self.assertFalse(r["designs"])
        self.assertTrue(math.isfinite(r["best_gain"]))
        self.assertIsNotNone(folded.check_targets(1000, 10, 1, 90, 15))


if __name__ == "__main__":
    unittest.main()
