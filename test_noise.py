"""Check the noise, by hand against simulation.

    python test_noise.py          needs ngspice; takes about a minute
"""

import copy
import math
import unittest

import cascade
import corners
import diffpair
import filter as lowpass
import folded
import noise
import opamp
import sizing


class Noise(unittest.TestCase):
    def test_hand_and_simulation_agree(self):
        """Below a tenth of its speed, each circuit should match the hand calculation."""
        for tool, result, load, top in (
                ("size", sizing.run_sizing(10, 20, 1), 1, 20e6),
                ("size", sizing.run_sizing(5, 300, 0.1), 0.1, 300e6),
                ("pair", diffpair.run_pair(40, 10, 1, 15), 1, 10e6),
                ("pair", diffpair.run_pair(20, 500, 1, 12), 1, 500e6),
                ("pair", diffpair.run_pair(40, 10, 1, 15, offset=10), 1, 10e6),
                ("opamp", opamp.run_opamp(1000, 10, 1, 60, 15), 1, 10e6),
                ("opamp", opamp.run_opamp(300, 200, 2, 60, 12), 2, 200e6),
                ("filter", lowpass.run_filter(1, 0.707, 1, 1, 5), 1, 10e6),
                ("filter", lowpass.run_filter(1, 1.3, 1, 1, 5), 1, 10e6),
                ("filter", lowpass.run_filter(1, 0.707, 1, 1, 5, 1), 1, 23e6),
                ("filter", lowpass.run_filter(0.1, 1, 2, 0.05, 5, 1), 0.05, 10e6),
                ("chain", cascade.run_chain(0, 0, 4, 0.1, 1, 5, 1, 1, 1), 1, 10e6),
                ("chain", cascade.run_chain(0, 0, 4, 0.1, 1, 5, 1, 1), 1, 1e6),
                ("chain", cascade.run_chain(1, 0, 4, 0.1, 1, 5, 1, 1), 1, 1e6),
                ("chain", cascade.run_chain(2, 0, 2, 0.1, 1, 5, 1, 1), 1, 5e6)):
            found = noise.check(tool, result["chosen"], load)
            with self.subTest(tool=tool, load=load):
                for f, simulated, hand in found["spectrum"]:
                    if f <= top / 10:
                        self.assertAlmostEqual(hand / simulated, 1, delta=0.05)
                self.assertAlmostEqual(found["hand_total"] / found["total"], 1, delta=0.25)
                # Not exactly 1, because each curve is joined up between points on its own
                self.assertAlmostEqual(sum(found["shares"].values()), 1, delta=0.005)

    def test_four_times_the_circuit_halves_the_noise(self):
        d = diffpair.run_pair(40, 10, 1, 15)["chosen"]
        larger = copy.deepcopy(d)
        for name in ("pair", "mirror", "tail"):         # four copies side by side
            larger[name]["copies"] *= 4
        larger["tail_current"] *= 4
        before, after = noise.check("pair", d, 1), noise.check("pair", larger, 4)
        self.assertAlmostEqual(after["total"] / before["total"], 0.5, delta=0.02)

    def test_estimate(self):
        """What the calculators read from the tables, against the simulation."""
        for tool, result in (("size", sizing.run_sizing(10, 20, 1)),
                             ("pair", diffpair.run_pair(40, 10, 1, 15)),
                             ("opamp", opamp.run_opamp(1000, 10, 1, 60, 15)),
                             ("folded", folded.run_folded(1000, 10, 1, 60, 15))):
            for d in result["designs"][:4]:
                with self.subTest(tool=tool, length=d["length"]):
                    self.assertAlmostEqual(d["noise"] / noise.check(tool, d, 1)["total"], 1,
                                           delta=0.13)

    def test_limits(self):
        """Every design found with a limit must be simulated to stay within it."""
        for tool, run, asked, limit in (
                ("size", sizing.run_sizing, (10, 20, 1), 40),
                ("pair", diffpair.run_pair, (40, 10, 1, 15), 150),
                ("opamp", opamp.run_opamp, (1000, 10, 1, 60, 15), 200),
                ("opamp", opamp.run_opamp, (1000, 10, 1, 60, 15), 80),
                ("folded", folded.run_folded, (1000, 10, 1, 60, 15), 200),
                ("filter", lowpass.run_filter, (1, 0.707, 1, 1, 5), 250),
                ("chain", cascade.run_chain, (2, 0, 2, 0.1, 1, 5, 1, 1), 700)):
            with self.subTest(tool=tool, limit=limit):
                r = noise.within(tool, run, limit)(*asked)
                load = asked[{"filter": 3, "chain": 7}.get(tool, 2)]
                self.assertLessEqual(noise.check(tool, r["chosen"], load)["total"] * 1e6, limit)
                if tool in ("filter", "chain"):
                    self.assertLessEqual(r["sim"]["error"], 0.05)
                else:
                    self.assertGreaterEqual(r["sim"]["gain"], asked[0] * 0.98)

    def test_suggested_load(self):
        for tool, run, asked, limit in (
                ("pair", diffpair.run_pair, (40, 10, 1, 15), 50),
                ("folded", folded.run_folded, (1000, 10, 1, 60, 15), 60)):
            r = noise.within(tool, run, limit)(*asked)
            self.assertFalse(r.get("chosen"))
            again = noise.within(tool, run, limit)(*asked[:2], r["quiet_load"], *asked[3:])
            self.assertLessEqual(again["heard"]["total"] * 1e6, limit)

    def test_too_much_to_ask(self):
        r = noise.within("opamp", opamp.run_opamp, 1)(1000, 10, 1, 60, 15)
        self.assertTrue(r["too_loud"])
        r = noise.within("filter", lowpass.run_filter, 5)(1, 0.707, 1, 1, 5)
        self.assertIn("quiet_cap", r)

    def test_with_every_target_everywhere(self):
        r = corners.design_for_all(
            "opamp", noise.within("opamp", opamp.run_opamp, 250), opamp.check_targets,
            {"gain": 1000, "speed": 10, "load": 1, "margin": 60, "gmid": 15}, {})
        self.assertLessEqual(r["heard"]["total"] * 1e6, 250)
        self.assertGreater(min(row["gain"] for row in r["rows"]), 990)

    def test_adding_up(self):
        """Steady noise, then 1/f noise, each with a known area."""
        flat = [[f, 4.0] for f in (1, 10, 100)]
        self.assertAlmostEqual(noise.add_up(flat, 5, 50), 4 * 45)
        pink = [[f, 1 / f] for f in (1, 10, 100)]
        self.assertAlmostEqual(noise.add_up(pink, 5, 50), math.log(10))


if __name__ == "__main__":
    unittest.main()
