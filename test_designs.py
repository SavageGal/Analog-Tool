"""Save, reopen and export designs, and run the exported circuits somewhere else.

    python test_designs.py        needs ngspice; takes a few seconds
"""

import json
import os
import re
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

import amplifier
import cascade
import corners
import designs
import diffpair
import filter as lowpass
import folded
import mirror
import mismatch
import noise
import opamp
import reference
import sizing

CASES = {
    "size": ({"gain": 10, "bandwidth": 20, "load": 1}, sizing.run_sizing),
    "pair": ({"gain": 40, "speed": 10, "load": 1, "gmid": 15}, diffpair.run_pair),
    "opamp": ({"gain": 1000, "speed": 10, "load": 1, "margin": 60, "gmid": 15},
              opamp.run_opamp),
    "folded": ({"gain": 1000, "speed": 10, "load": 1, "margin": 60, "gmid": 15},
               folded.run_folded),
    "filter": ({"cutoff": 1, "q": 0.707, "cap": 1, "load": 1, "within": 5, "amp": 0},
               lowpass.run_filter),
    "chain": ({"kind": 2, "shape": 0, "order": 2, "cutoff": 0.1, "upper": 1, "within": 5,
               "cap": 1, "load": 1, "amp": 0}, cascade.run_chain),
    "mirror": ({"input": 10, "output": 20, "low": 0.5, "within": 2, "random": 5, "cascode": 1},
               mirror.run_mirror),
    "reference": ({"supply": 20, "random": 5, "load": 5, "count": 8}, reference.run_reference)}

# Every case, and the filters once more with the other op-amp
ALL_CASES = [(tool, *case) for tool, case in CASES.items()] + [
    ("filter", {**CASES["filter"][0], "cap": 2, "load": 0.05, "amp": 1}, lowpass.run_filter),
    ("chain", {**CASES["chain"][0], "kind": 0, "order": 4, "amp": 1}, cascade.run_chain)]


class Designs(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        os.environ["ANALOG_DESIGNS"] = str(Path(self.temporary.name) / "Analog Designs")

    def tearDown(self):
        del os.environ["ANALOG_DESIGNS"]
        self.temporary.cleanup()

    def run_exported(self, name):
        """Unpack an export in a new folder, run it, and return what it prints."""
        with zipfile.ZipFile(designs.folder() / f"{name}.zip") as z:
            z.extractall(self.temporary.name)
        done = subprocess.run([amplifier.find_ngspice(), "-b", "circuit.cir"],
                              cwd=Path(self.temporary.name) / name, capture_output=True,
                              text=True, errors="replace", timeout=60,
                              stdin=subprocess.DEVNULL)
        return {key: float(value) for key, value in
                re.findall(r"^(\S+)\s*=\s*([-+.\deE]+)", done.stdout, re.M)}

    def test_exported_circuits_give_the_same_numbers(self):
        for tool, asked, run in ALL_CASES:
            with self.subTest(tool=tool, amp=asked.get("amp")):
                result = run(*asked.values())
                d, sim = result["chosen"], result["sim"]
                name = f"My {tool} {asked.get('amp', 0)}"
                self.assertTrue(designs.export(name, tool, asked, d, sim, {}))
                found = self.run_exported(name)
                if tool == "mirror":
                    self.assertAlmostEqual(found["output"] / sim["output"], 1, delta=0.002)
                    continue
                if tool == "reference":
                    drift = (found["highest"] - found["lowest"]) / found["v(out)"]
                    self.assertAlmostEqual(found["v(out)"], sim["vout"], delta=0.0005)
                    self.assertAlmostEqual(drift, sim["drift"], delta=0.0002)
                    continue
                self.assertAlmostEqual(found.get("v(out)", found.get("v(out2)")), sim["vout"], delta=0.002)
                self.assertAlmostEqual(found["gain"] / sim["gain"], 1, delta=0.005)
                if tool == "size":
                    self.assertAlmostEqual(found["bandwidth"] / sim["bandwidth"], 1, delta=0.01)
                elif tool == "filter":
                    self.assertAlmostEqual(found["cutoff"] / sim["half_power"], 1, delta=0.01)
                elif tool == "chain":
                    for edge in {"low_edge", "high_edge"} & set(sim):
                        self.assertAlmostEqual(found[edge] / sim[edge], 1, delta=0.01)
                else:
                    self.assertAlmostEqual(found["speed"] / sim["speed"], 1, delta=0.01)
                    self.assertAlmostEqual(found["phase_margin"], sim["phase_margin"], delta=1)

    def test_hand_design(self):
        asked = {"current": 100, "width": 20, "length": 1, "load": 1}
        result = amplifier.run_design(*asked.values())
        d = {"rd": result["hand"]["rd"], "vgs": result["hand"]["vgs"], "each": 20,
             "copies": 1, "length": 1}
        designs.export("By hand", "design", asked, d, result["sim"], {})
        self.assertAlmostEqual(self.run_exported("By hand")["gain"] / result["sim"]["gain"], 1,
                               delta=0.005)

    def test_report(self):
        for tool, asked, run in ALL_CASES:
            with self.subTest(tool=tool, amp=asked.get("amp")):
                result = run(*asked.values())
                d, sim, load = result["chosen"], result["sim"], asked.get("load", 0)
                checks = {"everywhere": {"rows": corners.sweep(tool, d, load)}}
                if tool in noise.GROUPS:
                    checks["noise"] = noise.check(tool, d, load)
                if tool in mismatch.CIRCUITS:
                    checks["mismatch"] = mismatch.check(tool, d, sim.get("vout", 0.9))
                page = designs.report("A <b> & c", tool, asked, d, sim, checks)
                self.assertIn("A &lt;b&gt; &amp; c", page)
                self.assertIn("125 °C, fast and slow", page)
                self.assertNotIn("none found", page)
                self.assertNotIn("nan", page)

    def test_save_and_reopen(self):
        asked = {**CASES["pair"][0], "offset": 10.0, "noise": 150.0, "length": 3.0, "everywhere": True}
        self.assertTrue(designs.save("First", "pair", asked))
        self.assertIsNone(designs.save("First", "opamp", CASES["opamp"][0]))    # taken
        self.assertEqual(designs.saved()[0]["tool"], "pair")
        self.assertTrue(designs.save("First", "opamp", CASES["opamp"][0], replace=True))
        self.assertEqual(designs.saved()[0]["tool"], "opamp")
        designs.save("Second", "pair", asked)
        d = next(d for d in designs.saved() if d["name"] == "Second")
        self.assertEqual(d["targets"], CASES["pair"][0])
        self.assertEqual((d["offset"], d["noise"], d["length"], d["everywhere"]),
                         (10, 150, 3, True))

    def test_filters_saved_by_older_versions_open(self):
        asked = CASES["filter"][0]
        path = designs.save("Old", "filter", asked)
        old = json.loads(path.read_text())
        del old["targets"]["amp"]
        path.write_text(json.dumps(old))
        self.assertEqual(designs.saved()[0]["targets"], asked)

    def test_other_files_are_left_out(self):
        folder = designs.folder()
        folder.mkdir()
        for name, text in {"a": "not json", "b": "[]", "c": '{"tool": "pair"}',
                           "d": json.dumps({"tool": "size", "targets": {
                               "gain": "x", "bandwidth": 1, "load": 1}}),
                           "e": '{"tool": "size", "targets": {"gain": NaN, "bandwidth": 1, '
                                '"load": 1}}'}.items():
            (folder / f"{name}.json").write_text(text)
        self.assertEqual(designs.saved(), [])

    def test_documents_folder(self):
        if os.name == "nt":
            self.assertTrue(designs.documents().is_dir())

    def test_names(self):
        self.assertEqual(designs.file_name("..\\..\\up/there: 10 MHz?"), "up there 10 MHz")
        for bad in ("", "  ", "...", "CON", "nul.txt", "\\/"):
            with self.subTest(name=bad), self.assertRaises(designs.Problem):
                designs.file_name(bad)


if __name__ == "__main__":
    unittest.main()
