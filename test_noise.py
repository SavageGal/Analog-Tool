"""Check the noise, by hand against simulation.

    python test_noise.py          needs ngspice; takes a few seconds
"""

import copy
import math
import unittest

import cascade
import diffpair
import filter as lowpass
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

    def test_adding_up(self):
        """Steady noise, then 1/f noise, each with a known area."""
        flat = [[f, 4.0] for f in (1, 10, 100)]
        self.assertAlmostEqual(noise.add_up(flat, 5, 50), 4 * 45)
        pink = [[f, 1 / f] for f in (1, 10, 100)]
        self.assertAlmostEqual(noise.add_up(pink, 5, 50), math.log(10))


if __name__ == "__main__":
    unittest.main()
