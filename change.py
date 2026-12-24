"""Change the size of a part and see what happens, and find how far the output can swing.

    python change.py --tool opamp --set driver_width=30 --set capacitor=1.5

A calculator picks every size for a reason. Changing one and simulating again shows
what that size was doing.
"""

import argparse
import copy
import math

import diffpair
import opamp
from amplifier import VDD, run_spice
from make_table import VCM
from sizing import split

# What can be changed: the name, the label, the unit, the lowest and the highest value
PARTS = {
    "pair_width": ("Pair, width", "um", 0.42, 1000),
    "pair_length": ("Pair, length", "um", 0.15, 20),
    "mirror_width": ("Mirror, width", "um", 0.42, 1000),
    "mirror_length": ("Mirror, length", "um", 0.35, 20),
    "tail_width": ("Tail and its reference, width", "um", 0.42, 1000),
    "reference": ("Reference current", "uA", 0.01, 10000),
    "driver_width": ("Driver, width", "um", 0.42, 5000),
    "driver_length": ("Driver, length", "um", 0.35, 20),
    "source_width": ("Current source, width", "um", 0.42, 5000),
    "capacitor": ("Compensation capacitor", "pF", 0.001, 1000),
    "resistor": ("Series resistor", "kohm", 0.001, 10000)}
USED = {"pair": list(PARTS)[:6], "opamp": list(PARTS)}


def values(tool, d):
    """The sizes of a design, by the names in PARTS."""
    found = {"pair_width": d["pair"]["width"], "pair_length": d["length"],
             "mirror_width": d["mirror"]["width"], "mirror_length": d["mirror"]["length"],
             "tail_width": d["tail"]["width"], "reference": d["tail_current"] * 1e6}
    if tool == "opamp":
        found.update(driver_width=d["driver"]["width"], driver_length=d["driver"]["length"],
                     source_width=d["source"]["width"], capacitor=d["cap"] * 1e12,
                     resistor=d["resistor"] / 1e3)
    return found


def check_changes(tool, changes):
    for name, value in changes.items():
        if name not in USED[tool]:
            return "That part can't be changed."
        label, unit, low, high = PARTS[name]
        if not low <= value <= high:
            unit = {"um": "µm", "uA": "µA", "kohm": "kΩ"}.get(unit, unit)
            return f"{label} must be between {low:g} and {high:g} {unit}."
    return None


def apply(d, changes):
    """A copy of the design with some of its sizes replaced."""
    d = copy.deepcopy(d)
    for name, value in changes.items():
        part, _, what = name.partition("_")
        if what == "width":
            copies, each = split(value)
            d[part].update(width=value, copies=copies, each=each)
        elif name == "pair_length":
            d["length"] = value
        elif what == "length":
            d[part]["length"] = value
        elif name == "reference":
            d["tail_current"] = value * 1e-6
        elif name == "capacitor":
            d["cap"] = value * 1e-12
        elif name == "resistor":
            d["resistor"] = value * 1e3
    return d


def area(tool, d):
    """Gate area of every transistor, um^2."""
    total = 2 * d["pair"]["width"] * d["length"] + 2 * d["mirror"]["width"] * d["mirror"]["length"]
    total += 2 * d["tail"]["width"] * diffpair.TAIL_LENGTH
    if tool == "opamp":
        total += (d["driver"]["width"] * d["driver"]["length"]
                  + d["source"]["width"] * diffpair.TAIL_LENGTH)
    return total


def simulate(tool, d, load_c):
    """The results that the page compares, for a design with any sizes."""
    run = {"pair": diffpair.simulate, "opamp": opamp.simulate}[tool]
    sim = run(d, load_c)[0]
    speed = sim["speed"]
    if tool == "opamp" and math.isfinite(speed) and not 0.7 < speed / d["speed"] < 1.4:
        sim = run({**d, "speed": speed}, load_c)[0]     # the step needs another time scale
    return {**sim, "swing": swing(tool, d, sim["gain"]), "area": area(tool, d)}


def swing(tool, d, gain):
    """The lowest and highest output voltage with at least half the gain, or None.

    A perfect helper amplifier drives the input so that the output goes where it is told. The
    input it needs hardly moves while the gain is high, so the gain is the slope of the
    output against that input.
    """
    if tool == "pair":
        lines = diffpair.circuit(d, 1e-12).replace("Vd diff 0 0 ac 1",
                                                   "Ehelp diff 0 target out 1000")
    else:
        lines = opamp.circuit(d) + f"""
Vc minus 0 {VCM}
Ehelp plus minus target out 1000
Xopen plus minus out vdd ref opamp"""
    inputs = "v(diff)" if tool == "pair" else "v(plus,minus)"
    points, = run_spice(f"swing_{tool}", f"""* How far the output can go
{lines}
Vtarget target 0 {VDD / 2}
.options reltol=1e-6 vntol=1e-10 abstol=1e-15
.control
set wr_singlescale
dc Vtarget 0 {VDD} 0.01
let in = {inputs}
wrdata swing.txt v(out) in
quit
.endc
.end
""", ["swing.txt"])
    slopes = [((a[1] + b[1]) / 2, (b[1] - a[1]) / (b[2] - a[2]) if b[2] > a[2] else 0)
              for a, b in zip(points, points[1:])]
    good = [out for out, slope in slopes if slope >= gain / 2]
    return [min(good), max(good)] if good else None


def run_change(tool, d, load, changes):
    """Simulate a design again with some sizes changed. `load` is in pF."""
    changed = apply(d, changes)
    return changed, simulate(tool, changed, load * 1e-12)


def main():
    parser = argparse.ArgumentParser(description="Change a size of the starting design.")
    parser.add_argument("--tool", choices=USED, default="pair")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=VALUE",
                        help="one of " + ", ".join(f"{n} ({p[1]})" for n, p in PARTS.items()))
    a = parser.parse_args()
    try:
        changes = {name: float(value) for name, value in (x.split("=") for x in a.set)}
    except ValueError:
        parser.error("Write each change as NAME=VALUE")
    problem = check_changes(a.tool, changes)
    if problem:
        parser.error(problem)
    d = (diffpair.run_pair(40, 10, 1, 15) if a.tool == "pair"
         else opamp.run_opamp(1000, 10, 1, 60, 15))["chosen"]
    before, after = simulate(a.tool, d, 1e-12), run_change(a.tool, d, 1, changes)[1]
    for label, key, unit in (("Gain", "gain", 1), ("Speed, MHz", "speed", 1e6),
                             ("Phase margin, degrees", "phase_margin", 1),
                             ("Gate area, um^2", "area", 1)):
        print(f"{label:24}{before[key] / unit:10.4g}{after[key] / unit:10.4g}")
    for n, name in enumerate(("Lowest output, V", "Highest output, V")):
        print(f"{name:24}" + "".join(f"{s['swing'][n]:10.3f}" if s["swing"] else "      none"
                                     for s in (before, after)))


if __name__ == "__main__":
    main()
