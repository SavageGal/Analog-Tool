"""Check the simulations in heat and cold, with fast and slow transistors.

    python test_corners.py      needs ngspice; takes under a minute
"""

import unittest

import corners
import diffpair
import filter as lowpass
import opamp
import sizing
from amplifier import MODEL, NFET, PFET, PMODEL, conditions, run_spice

TOOLS = {"size": (sizing, sizing.run_sizing, {"gain": 10, "bandwidth": 20, "load": 1}),
         "pair": (diffpair, diffpair.run_pair,
                  {"gain": 40, "speed": 10, "load": 1, "gmid": 15}),
         "opamp": (opamp, opamp.run_opamp,
                   {"gain": 1000, "speed": 10, "load": 1, "margin": 60, "gmid": 15}),
         "filter": (lowpass, lowpass.run_filter,
                    {"cutoff": 1, "q": 0.707, "cap": 1, "load": 1, "within": 5})}


def current(device, kind, degrees=27):
    model, sign = (MODEL, 1) if device == NFET else (PMODEL, -1)
    token = conditions.set((kind, degrees))
    try:
        [[row]] = run_spice("one", f"""* One transistor
{model}
Vg g 0 {sign * 0.8}
Vd d 0 {sign * 0.9}
X1 d g 0 0 {device} w=5 l=1
.control
set wr_singlescale
op
wrdata one.txt i(Vd)
quit
.endc
.end
""", ["one.txt"])
    finally:
        conditions.reset(token)
    return abs(row[-1])


class Corners(unittest.TestCase):
    def test_names(self):
        """Which transistors each name makes fast or slow."""
        for device, fast, slow in ((NFET, ("ff", "sf"), ("ss", "fs")),
                                   (PFET, ("ff", "fs"), ("ss", "sf"))):
            typical = current(device, "tt")
            for kind in fast:
                self.assertGreater(current(device, kind), typical * 1.05, (device, kind))
            for kind in slow:
                self.assertLess(current(device, kind), typical * 0.95, (device, kind))
            self.assertNotAlmostEqual(current(device, "tt", 125) / typical, 1, places=2)

    def test_typical_is_the_same(self):
        """Typical transistors at 27 degrees must repeat the normal simulation."""
        for tool, (_, run, asked) in TOOLS.items():
            result = run(*asked.values())
            rows = corners.sweep(tool, result["chosen"], asked["load"])
            self.assertEqual(len(rows), 9 if tool == "size" else 15)
            row = next(r for r in rows if (r["corner"], r["temperature"]) == ("tt", 27))
            for _, key, _ in corners.TARGETS[tool]:
                self.assertAlmostEqual(row[key] / result["sim"][key], 1, delta=0.01,
                                       msg=(tool, key))

    def test_design_for_all(self):
        for tool in ("size", "opamp", "filter"):
            module, run, asked = TOOLS[tool]
            result = corners.design_for_all(tool, run, module.check_targets, asked, {})
            for target, key, unit in corners.TARGETS[tool]:
                got = corners.worst(result["rows"], target, key, unit)
                self.assertGreater(corners.share(target, asked[target], got), 0.99,
                                   (tool, target))

    def test_out_of_reach(self):
        """It gives the closest design, or nothing if even typical ones can't do it."""
        asked = {"gain": 20, "bandwidth": 1, "load": 1}
        closest = corners.design_for_all("size", sizing.run_sizing,
                                         sizing.check_targets, asked, {})
        self.assertLess(corners.worst(closest["rows"], "gain", "gain", 1), 20)
        asked["gain"] = 100
        self.assertEqual(corners.design_for_all("size", sizing.run_sizing,
                                                sizing.check_targets, asked, {})["designs"], [])


if __name__ == "__main__":
    unittest.main()
