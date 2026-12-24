"""Check the voltage reference calculator, by hand against simulation.

    python test_reference.py       needs ngspice; takes under a minute
"""

import random
import statistics
import unittest

import corners
import mismatch
import reference
import tolerance
from amplifier import conditions, run_spice

START = reference.run_reference(20, 5, 5, 8)


def switched_on(d, offset):
    """The voltage after switching on, with this many volts between the op-amp's inputs."""
    end = 2 * reference.switch_on_time(d)          # cold, slow circuits take longer
    lines = reference.circuit(d).replace(
        "Xm1 left inb tail", f"Voffset inb gate {offset:.6g}\nXm1 left gate tail")
    return run_spice("switched", f"""* Switching on
{lines}
Vdd vdd 0 1.8
Vwave wave 0 pulse(0 1 {end / 20:.6g} {end / 20:.6g} 1 1 2)
Bramp ramp 0 V = v(vdd)*v(wave)
Xramp ramp out reference
.control
set wr_singlescale
tran {end / 500:.6g} {end:.6g}
wrdata switched.txt v(out)
quit
.endc
.end
""", ["switched.txt"])[0][-1][1]


class Reference(unittest.TestCase):
    def tearDown(self):
        conditions.set(None)

    def test_random_targets(self):
        random.seed(4)
        checked = 0
        while checked < 25:
            asked = (10 ** random.uniform(0.7, 2.6), random.uniform(2, 15),
                     10 ** random.uniform(-1, 2), random.choice(reference.COUNTS))
            r = reference.run_reference(*asked)
            if not r["chosen"]:
                continue
            d, sim = r["chosen"], r["sim"]
            with self.subTest(asked=asked):
                self.assertLess(3 * d["random"], asked[1] / 100)
                self.assertAlmostEqual(sim["vout"], d["vref"], delta=0.02)
                self.assertLess(sim["drift"], 0.006)
                self.assertGreater(sim["phase_margin"], 55)
                self.assertAlmostEqual(sim["loop_gain"] / d["loop_gain"], 1.1, delta=0.2)
                self.assertAlmostEqual(sim["supply_current"] / asked[0] * 1e6, 1, delta=0.03)
                self.assertAlmostEqual(sim["started"], sim["vout"], delta=0.005)
                self.assertLess(sim["works"], 1.5)
            checked += 1

    def test_the_physics(self):
        """The difference between the PNPs should be kT/q times ln(N)."""
        d = START["chosen"]
        self.assertAlmostEqual(d["difference"] / (0.025865 * 2.0794), 1, delta=0.03)
        self.assertAlmostEqual(d["vbe_slope"], -0.0018, delta=0.0003)
        self.assertAlmostEqual(d["ratio"], -d["vbe_slope"] / d["difference_slope"], delta=0.01)

    def test_random_error_by_hand(self):
        found = mismatch.check("reference", START["chosen"], START["sim"]["vout"])
        self.assertAlmostEqual(found["spread"] / START["chosen"]["random"], 1, delta=0.05)
        self.assertAlmostEqual(statistics.pstdev(found["offsets"]) / found["spread"], 1,
                               delta=0.15)

    def test_everywhere(self):
        rows = corners.sweep("reference", START["chosen"], 5)
        self.assertEqual(len(rows), 15)
        for row in rows:
            self.assertAlmostEqual(row["vout"] / START["sim"]["vout"], 1, delta=0.012)
            self.assertGreater(row["phase_margin"], 50)

    def test_other_parts_off(self):
        found = tolerance.sweep("reference", START["chosen"], 5)
        for row in found["rows"] + found["mixes"]:
            self.assertAlmostEqual(row["vout"] / START["sim"]["vout"], 1, delta=0.012)

    def test_always_starts(self):
        """At 0 V everything balances too. It must not stay there, even with a large offset."""
        for asked in ((20, 5, 5, 8), (3, 12, 0.5, 8), (400, 10, 1, 15)):
            d = reference.trim(reference.size(
                asked[0] * 1e-6, asked[1] / 100, asked[2] * 1e-12, asked[3])[0])
            for kind, degrees in (("ss", -40), ("ff", -40), ("ss", 125), ("ff", 125)):
                for way in (-4, 4):
                    with self.subTest(asked=asked, kind=kind, degrees=degrees, way=way):
                        conditions.set((kind, degrees, 1.62, "switched"))
                        allowed = 4 * d["offset"] * d["times"] * 1.3 + 0.03
                        self.assertAlmostEqual(switched_on(d, way * d["offset"]), d["vref"],
                                               delta=allowed)

    def test_impossible(self):
        self.assertIsNone(reference.run_reference(3, 1, 5, 8)["chosen"])

    def test_limits(self):
        self.assertIsNone(reference.check_targets(20, 5, 5, 8))
        for bad in ((0, 5, 5, 8), (20, 0.01, 5, 8), (20, 5, float("nan"), 8), (20, 5, 5, 9),
                    (9999, 5, 5, 8), (20, 5, 5000, 8)):
            self.assertIsNotNone(reference.check_targets(*bad))


if __name__ == "__main__":
    unittest.main()
