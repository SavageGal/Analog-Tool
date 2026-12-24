"""Check the simulations with a supply, resistors and capacitors that are off.

    python test_tolerance.py    needs ngspice; takes a few seconds
"""

import math
import unittest

import cascade
import corners
import diffpair
import filter as lowpass
import opamp
import sizing
import tolerance
from amplifier import OUT

DESIGNS = {"size": sizing.run_sizing(10, 20, 1), "pair": diffpair.run_pair(40, 10, 1, 15),
           "opamp": opamp.run_opamp(1000, 10, 1, 60, 15),
           "filter": lowpass.run_filter(1, 0.707, 1, 1, 5),
           "chain": cascade.run_chain(2, 0, 2, 0.1, 1, 5, 1, 1)}


class Tolerance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.found = {tool: tolerance.sweep(tool, r["chosen"], 1) for tool, r in DESIGNS.items()}

    def row(self, tool, part, way):
        return next(r for r in self.found[tool]["rows"]
                    if part in r["off"] and r["off"][part] * way > 0)

    def test_every_mix_is_simulated(self):
        for tool, found in self.found.items():
            parts = len(tolerance.PARTS[tool])
            self.assertEqual((len(found["rows"]), len(found["mixes"])), (2 * parts, 2 ** parts))
            for row in found["rows"] + found["mixes"]:
                for _, key, _ in corners.TARGETS[tool]:
                    self.assertTrue(math.isfinite(row[key]), (tool, row["off"], key))

    def test_supply_reaches_the_circuit(self):
        """Look in the circuit files: each supply must be in as many as it should be."""
        tolerance.sweep("opamp", DESIGNS["opamp"]["chosen"], 1)
        texts = [(OUT / f"off{n}" / "opamp.cir").read_text() for n in range(8 + 16)]
        for supply, times in (("1.62", 9), ("1.98", 9), ("1.8", 6)):
            self.assertEqual(sum(f"\nVdd vdd 0 {supply}\n" in t for t in texts), times)

    def test_filter_follows_the_textbook(self):
        """The cutoff is 1 / (2 pi R sqrt(C1 C2)), so it moves by as much as R or C."""
        cutoff = DESIGNS["filter"]["sim"]["half_power"]
        for part, limit in (("resistor", 0.15), ("capacitor", 0.10)):
            for way in (-1, 1):
                moved = self.row("filter", part, way)["half_power"] / cutoff
                self.assertAlmostEqual(moved * (1 + way * limit), 1, delta=0.03)
            for edge in ("low_edge", "high_edge"):              # both edges of a band move
                moved = self.row("chain", part, 1)[edge] / DESIGNS["chain"]["sim"][edge]
                self.assertAlmostEqual(moved * (1 + limit), 1, delta=0.03)
        for f, low, high in self.found["filter"]["band"]:
            self.assertLessEqual(low, high)

    def test_opamp_follows_the_textbook(self):
        """The speed is gm / (2 pi C). A larger capacitor also gives more phase margin."""
        small, large = (self.row("opamp", "capacitor", way) for way in (-1, 1))
        self.assertAlmostEqual(small["speed"] / large["speed"], 1.1 / 0.9, delta=0.06)
        self.assertGreater(large["phase_margin"], small["phase_margin"])


if __name__ == "__main__":
    unittest.main()
