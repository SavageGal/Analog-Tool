"""Check the transistor charts against simulations.

    python test_charts.py        needs ngspice; takes a few seconds
"""

import math
import unittest

import charts
import make_table


class Charts(unittest.TestCase):
    def test_charts_match_simulations(self):
        """At a width between two in the table, so this also tests the reading between."""
        for use, width, length in (("nfet", 1.5, 0.18), ("nfet", 8, 1), ("pair", 3.5, 0.5),
                                   ("pair", 30, 4), ("mirror", 1.5, 0.35), ("mirror", 15, 3)):
            points = next(q["points"] for q in charts.curves(use, width) if q["length"] == length)
            real = make_table.characterize(use, width, length)
            for gmid in (8, 12, 16):
                with self.subTest(use=use, width=width, length=length, gmid=gmid):
                    simulated = [[m / i, v, m / g, m / (2 * math.pi * c), i / width]
                                 for i, m, g, c, v in zip(
                                     real["id"], real["gm"], real["gds"], real["cgg"],
                                     charts.table(use)["vgs"]) if i / width >= charts.LEAST]
                    chart, truth = charts.at(points, gmid), charts.at(simulated, gmid)
                    self.assertAlmostEqual(chart[1], truth[1], delta=0.01)
                    for name, a, b in zip(("gain", "speed", "density"), chart[2:], truth[2:]):
                        self.assertAlmostEqual(a / b, 1, delta=0.06, msg=name)

    def test_every_curve_can_be_drawn(self):
        for use in charts.USES:
            for width in (0.42, 5, 50):
                for q in charts.curves(use, width):
                    gmids = [p[0] for p in q["points"]]
                    self.assertGreater(len(gmids), 10)
                    self.assertEqual(gmids, sorted(gmids, reverse=True))
                    self.assertTrue(all(math.isfinite(x) and x > 0 for p in q["points"] for x in p))

    def test_limits(self):
        self.assertIsNone(charts.check_choice("pair", 5))
        for use, width in (("other", 5), ("pair", 0.1), ("pair", 51), ("pair", math.nan)):
            self.assertTrue(charts.check_choice(use, width))


if __name__ == "__main__":
    unittest.main()
