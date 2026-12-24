"""Check changing a size, and the output range, against other ways to work them out.

    python test_change.py        needs ngspice; takes a few seconds
"""

import unittest

import change
import designs
import diffpair
import folded
import mirror
import opamp

DESIGNS = {"pair": diffpair.run_pair(40, 10, 1, 15)["chosen"],
           "opamp": opamp.run_opamp(1000, 10, 1, 60, 15)["chosen"],
           "folded": folded.run_folded(1000, 10, 1, 60, 15)["chosen"]}
MIRRORS = {"simple": mirror.run_mirror(10, 20, 0.3, 5, 5, 0)["chosen"],
           "cascode": mirror.run_mirror(10, 20, 0.5, 2, 5, 1)["chosen"]}
UP, DOWN = 1, -1


class Change(unittest.TestCase):
    def test_no_change_is_the_same_design(self):
        for tool, d in [*DESIGNS.items(), *(("mirror", d) for d in MIRRORS.values())]:
            with self.subTest(tool=tool):
                same = change.apply(tool, d, change.values(tool, d))
                for name, value in change.values(tool, d).items():
                    self.assertAlmostEqual(change.values(tool, same)[name] / value, 1, places=9)
                before = change.simulate(tool, d, 1e-12)
                self.assertAlmostEqual(before["area"], d["area"], delta=0.01 * d["area"])

    def test_what_the_page_says_about_each_size(self):
        """The page explains what each size does. Check that the simulation agrees."""
        up, down = UP, DOWN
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
                      "resistor": {"phase_margin": up}},
            "folded": {"pair_width": {"gain": up, "speed": up},
                       "pair_length": {"gain": down, "speed": down},
                       "source_width": {"gain": up},
                       "top_p_width": {"gain": up, "phase_margin": down},
                       "top_p_length": {"gain": up, "phase_margin": down},
                       "top_n_width": {"gain": up}, "mirror_width": {"phase_margin": down},
                       "mirror_length": {"phase_margin": down},
                       "tail_reference": {"speed": up, "slew": down},
                       "source_reference": {"gain": down, "supply_current": up}}}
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

    def test_short_sources_leak(self):
        d = DESIGNS["folded"]
        after = change.run_change("folded", d, 1, {"source_length": 0.5})[1]
        self.assertLess(after["gain"], 0.7 * change.simulate("folded", d, 1e-12)["gain"])

    def test_what_the_page_says_about_the_mirror(self):
        both = {"unit_width": {"works": DOWN, "random": UP},
                "unit_length": {"works": UP, "random": DOWN},
                "units_in": {"output": DOWN}, "units_out": {"output": UP},
                "reference": {"output": UP, "works": UP, "random": DOWN}}
        for kind, d in MIRRORS.items():
            says = both if kind == "simple" else {
                **both, "cascode_width": {"error": DOWN}, "helper_width": {"error": UP}}
            before = change.simulate("mirror", d, 0)
            self.assertEqual("cascode_width" in change.values("mirror", d), kind == "cascode")
            for name, effects in says.items():
                value = 2 * change.values("mirror", d)[name]
                after = change.run_change("mirror", d, 0, {name: value})[1]
                if name == "units_out":
                    self.assertAlmostEqual(after["error"], before["error"], delta=1e-4)
                for key, way in effects.items():
                    with self.subTest(kind=kind, part=name, result=key):
                        self.assertGreater(way * (after[key] - before[key]), 0)

    def test_random_error(self):
        """The mirror's simulated spread, against the hand rule."""
        for kind, d in MIRRORS.items():
            with self.subTest(kind=kind):
                found = change.simulate("mirror", d, 0)["random"]
                self.assertAlmostEqual(found / (3 * d["random"]), 1, delta=0.1)

    def test_changed_parts_reach_the_report(self):
        for tool, d, name, value, text in (
                ("folded", DESIGNS["folded"], "top_p_width", 77, "38.5 "),
                ("mirror", MIRRORS["cascode"], "units_out", 7, "7 × ")):
            changed = change.apply(tool, d, {name: value})
            self.assertTrue(any(text in row[-1] for row in designs.parts(tool, changed)))

    def test_output_range(self):
        """The usual hand rule: every transistor keeps at least its minimum voltage. The gain
        falls gradually, so the range at half the gain ends within 0.2 V of that."""
        for tool, d in DESIGNS.items():
            with self.subTest(tool=tool):
                sim = change.simulate(tool, d, 1e-12)
                m = sim["devices"]
                low, high = ((sim["tail"] + m["m2"]["vdsat"], 1.8 - m["m4"]["vdsat"])
                             if tool == "pair" else (sim["lowest"], sim["highest"])
                             if tool == "folded" else
                             (m["m7"]["vdsat"], 1.8 - m["m6"]["vdsat"]))
                self.assertAlmostEqual(sim["swing"][0], low, delta=0.2)
                self.assertAlmostEqual(sim["swing"][1], high, delta=0.2)

    def test_limits(self):
        self.assertIsNone(change.check_changes("pair", {"pair_width": 3}))
        for tool, name, value in (("pair", "pair_width", 0.1), ("pair", "driver_width", 5),
                                  ("opamp", "capacitor", 0), ("opamp", "resistor", float("nan")),
                                  ("mirror", "units_out", 2.5), ("mirror", "units_in", 0),
                                  ("mirror", "cascode_width", 60), ("pair", "color", 5)):
            with self.subTest(part=name):
                self.assertTrue(change.check_changes(tool, {name: value}))


if __name__ == "__main__":
    unittest.main()
