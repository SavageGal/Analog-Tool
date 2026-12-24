"""Check changing a size, and the output range, against other ways to work them out.

    python test_change.py        needs ngspice; takes a few seconds
"""

import unittest

import change
import diffpair
import opamp

DESIGNS = {"pair": diffpair.run_pair(40, 10, 1, 15)["chosen"],
           "opamp": opamp.run_opamp(1000, 10, 1, 60, 15)["chosen"]}


class Change(unittest.TestCase):
    def test_no_change_is_the_same_design(self):
        for tool, d in DESIGNS.items():
            with self.subTest(tool=tool):
                same = change.apply(d, change.values(tool, d))
                for name, value in change.values(tool, d).items():
                    self.assertAlmostEqual(change.values(tool, same)[name] / value, 1, places=9)
                before = change.simulate(tool, d, 1e-12)
                self.assertAlmostEqual(before["area"], d["area"], delta=0.01 * d["area"])

    def test_what_the_page_says_about_each_size(self):
        """The page explains what each size does. Check that the simulation agrees."""
        up, down = 1, -1
        says = {
            "pair": {"pair_width": {"gain": up, "speed": up},
                     "pair_length": {"gain": up, "speed": down},
                     "mirror_width": {"top": up}, "reference": {"gain": down, "speed": up},
                     "mirror_length": {"phase_margin": down, "top": down}},
            "opamp": {"pair_width": {"speed": up, "phase_margin": down},
                      "pair_length": {"speed": down}, "mirror_length": {"gain": up},
                      "tail_width": {"phase_margin": down, "supply_current": down},
                      "reference": {"speed": up, "supply_current": up},
                      "driver_width": {"phase_margin": up, "top": up},
                      "driver_length": {"gain": up, "phase_margin": down},
                      "source_width": {"phase_margin": up, "supply_current": up},
                      "capacitor": {"speed": down, "phase_margin": up},
                      "resistor": {"phase_margin": up}}}
        for tool, parts in says.items():
            d = DESIGNS[tool]
            before = change.simulate(tool, d, 1e-12)
            for name, effects in parts.items():
                after = change.run_change(tool, d, 1, {name: 2 * change.values(tool, d)[name]})[1]
                for key, way in effects.items():
                    with self.subTest(tool=tool, part=name, result=key):
                        a, b = ((s["swing"][1] if key == "top" else s[key])
                                for s in (before, after))
                        self.assertGreater(way * (b - a), 0)

    def test_output_range(self):
        """The usual hand rule: every transistor keeps at least its minimum voltage. The gain
        falls gradually, so the range at half the gain ends within 0.2 V of that."""
        for tool, d in DESIGNS.items():
            with self.subTest(tool=tool):
                sim = change.simulate(tool, d, 1e-12)
                m = sim["devices"]
                low, high = ((sim["tail"] + m["m2"]["vdsat"], 1.8 - m["m4"]["vdsat"])
                             if tool == "pair" else (m["m7"]["vdsat"], 1.8 - m["m6"]["vdsat"]))
                self.assertAlmostEqual(sim["swing"][0], low, delta=0.2)
                self.assertAlmostEqual(sim["swing"][1], high, delta=0.2)

    def test_limits(self):
        self.assertIsNone(change.check_changes("pair", {"pair_width": 3}))
        for tool, name, value in (("pair", "pair_width", 0.1), ("pair", "driver_width", 5),
                                  ("opamp", "capacitor", 0), ("opamp", "resistor", float("nan")),
                                  ("pair", "color", 5)):
            with self.subTest(part=name):
                self.assertTrue(change.check_changes(tool, {name: value}))


if __name__ == "__main__":
    unittest.main()
