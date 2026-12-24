"""Check the shapes against the textbook, and design random filters and simulate them.

    python test_cascade.py      needs ngspice; takes about a minute
"""

import cmath
import math
import random
import unittest

import cascade


def through(stages, f):
    """What a chain of low-pass stages lets through, with its phase."""
    return math.prod((1 / (1 - (f / f0) ** 2 + 1j * f / f0 / q) for f0, q in stages), start=1)


class Cascade(unittest.TestCase):
    def test_edge_is_at_71_percent(self):
        for shape in cascade.SHAPES:
            for order in cascade.ORDERS:
                stages = cascade.shape_stages(shape, order)
                self.assertEqual(len(stages), order // 2)
                self.assertAlmostEqual(abs(through(stages, 1)), math.sqrt(0.5), delta=0.0005)

    def test_shapes_follow_the_textbook(self):
        for order in cascade.ORDERS:
            for f in (0.2, 0.5, 0.9, 1.5, 4):
                self.assertAlmostEqual(abs(through(cascade.shape_stages("butterworth", order), f)),
                                       1 / math.sqrt(1 + f ** (2 * order)), places=6)
            # Chebyshev: the gain returns to 1 between its peaks, which are 0.5 dB high
            stages = cascade.shape_stages("chebyshev", order)
            gains = [abs(through(stages, n / 1000)) for n in range(1, 901)]
            self.assertAlmostEqual(max(gains), 10 ** (0.5 / 20), delta=0.0005)
            self.assertGreater(min(gains[:680]), 0.999)
            # Bessel: slow signals are all delayed equally
            stages = cascade.shape_stages("bessel", order)
            delays = [-cmath.phase(through(stages, f) / through(stages, f - 0.01)) / 0.01
                      for f in (0.02, 0.2, 0.4)]
            self.assertLess(max(delays) / min(delays) - 1, 0.03)

    def test_parts_make_the_stage(self):
        """With a perfect op-amp, the parts must give the wanted curve."""
        for way in ("low", "high"):
            for q in (0.5, 0.8, 2.5):
                p = cascade.parts(way, 1e5, q, 2e-12)
                for f in (1e4, 9e4, 3e5):
                    self.assertAlmostEqual(cascade.with_opamp(f, way, p, 1e15, 1e9),
                                           cascade.ideal(f, [(way, 1e5, q)]), places=5)

    def test_random_targets(self):
        random.seed(3)
        checked = 0
        while checked < 9:
            kind = checked % 3
            shape, order = random.randrange(3), random.choice((2, 4, 6) if kind < 2 else (2, 4))
            cutoff = 10 ** random.uniform(-2, -0.5)             # MHz
            asked = (kind, shape, order, cutoff, cutoff * random.uniform(4, 20),
                     random.uniform(3, 10), 10 ** random.uniform(0, 0.7), 1, int(checked >= 6))
            if cascade.check_targets(*asked):
                continue
            r = cascade.run_chain(*asked)
            if r["chosen"] is None:
                continue
            with self.subTest(asked=asked):
                sim = r["sim"]
                self.assertLess(sim["error"], asked[5] / 100 * 1.01)
                for edge in ("low_edge", "high_edge"):
                    if edge in r["perfect"]:
                        self.assertAlmostEqual(sim[edge] / r["perfect"][edge], 1, delta=0.1)
                self.assertAlmostEqual(sim["vout"], 1.1, delta=0.02)
            checked += 1

    def test_limits(self):
        good = (0, 0, 4, 0.1, 1, 5, 1, 1, 0)
        self.assertIsNone(cascade.check_targets(*good))
        for place, bad in ((0, 3), (1, 0.5), (2, 3), (3, 0), (5, 0.5), (6, 0.01),
                           (7, float("nan")), (8, 2)):
            asked = list(good)
            asked[place] = bad
            self.assertIsNotNone(cascade.check_targets(*asked))
        self.assertIsNotNone(cascade.check_targets(2, 0, 2, 0.1, 0.3, 5, 1, 1))     # too narrow
        self.assertIsNotNone(cascade.check_targets(0, 2, 6, 0.1, 1, 5, 1, 1))       # too sharp


if __name__ == "__main__":
    unittest.main()
