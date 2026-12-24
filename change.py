"""Change the size of a part and see what happens, and find how far the output can swing.

    python change.py --tool opamp --set driver_width=30 --set capacitor=1.5

A calculator picks every size for a reason. Changing one and simulating again shows
what that size was doing.
"""

import argparse
import copy
import math

import diffpair
import folded
import mirror
import mismatch
import opamp
from amplifier import VDD, run_spice
from make_table import VCM
from sizing import MAX_COPY, split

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
    "source_length": ("Current source, length", "um", 0.35, 20),
    "top_p_width": ("PMOS cascode, width", "um", 0.42, 5000),
    "top_p_length": ("PMOS cascode, length", "um", 0.35, 20),
    "top_n_width": ("NMOS cascode, width", "um", 0.42, 5000),
    "top_n_length": ("NMOS cascode, length", "um", 0.15, 20),
    "tail_reference": ("Reference current of the tail", "uA", 0.01, 10000),
    "source_reference": ("Reference current of the sources", "uA", 0.01, 10000),
    "capacitor": ("Compensation capacitor", "pF", 0.001, 1000),
    "resistor": ("Series resistor", "kohm", 0.001, 10000),
    "unit_width": ("Unit, width", "um", 0.42, MAX_COPY),
    "unit_length": ("Unit, length", "um", 0.15, 20),
    "units_in": ("Units on the reference side", "", 1, 100),
    "units_out": ("Units on the output side", "", 1, 100),
    "cascode_width": ("Cascode, width", "um", 0.42, MAX_COPY),
    "helper_width": ("Bias transistor, width", "um", 0.42, 1000)}
SCALES = {"um": 1, "uA": 1e-6, "pF": 1e-12, "kohm": 1e3, "": 1}

# Where each calculator keeps them in its design
PAIR = {"pair_width": ("pair", "width"), "pair_length": ("length",),
        "mirror_width": ("mirror", "width"), "mirror_length": ("mirror", "length"),
        "tail_width": ("tail", "width"), "reference": ("tail_current",)}
USED = {
    "pair": PAIR,
    "opamp": {**PAIR, "driver_width": ("driver", "width"), "driver_length": ("driver", "length"),
              "source_width": ("source", "width"), "capacitor": ("cap",),
              "resistor": ("resistor",)},
    "folded": {f"{part}_{what}": (part, what)
               for part in ("pair", "source", "top_p", "top_n", "mirror")
               for what in ("width", "length")}
    | {"tail_reference": ("tail_reference",), "source_reference": ("source_reference",)},
    "mirror": {"unit_width": ("unit", "width"), "unit_length": ("length",),
               "units_in": ("p",), "units_out": ("q",), "reference": ("current",),
               "cascode_width": ("cascode", "width"), "helper_width": ("helper", "width")}}


def values(tool, d):
    """The sizes of a design, by the names in PARTS. A mirror may have no cascodes."""
    found = {}
    for name, (*part, what) in USED[tool].items():
        holder = d.get(part[0]) if part else d
        if holder:
            found[name] = holder[what] / SCALES[PARTS[name][1]]
    return found


def check_changes(tool, changes):
    for name, value in changes.items():
        if name not in USED[tool]:
            return "That part can't be changed."
        label, unit, low, high = PARTS[name]
        if not low <= value <= high:
            unit = {"um": " µm", "uA": " µA", "kohm": " kΩ", "pF": " pF"}.get(unit, "")
            return f"{label} must be between {low:g} and {high:g}{unit}."
        if name.startswith("units") and value != int(value):
            return f"{label} must be a whole number."
    return None


def apply(tool, d, changes):
    """A copy of the design with some of its sizes replaced."""
    d = copy.deepcopy(d)
    for name, value in changes.items():
        *part, what = USED[tool][name]
        holder = d[part[0]] if part else d
        if what == "width":
            copies, each = split(value)
            holder.update(width=value, copies=copies, each=each)
        elif name.startswith("units"):
            holder[what] = int(value)
        else:
            holder[what] = value * SCALES[PARTS[name][1]]
    if tool == "folded" and "pair_length" in changes:
        d["length"] = d["pair"]["length"]
    if tool == "mirror":                                    # judge the copy by its own reference
        d["wanted"] = d["current"] * d["q"] / d["p"]
    return d


def area(tool, d):
    """Gate area of every transistor that the calculator counts, um^2."""
    if tool == "folded":
        return (sum(2 * d[part]["width"] * d[part]["length"]
                    for part in ("pair", "source", "top_p", "top_n", "mirror"))
                + d["tail"]["width"] * diffpair.TAIL_LENGTH)
    if tool == "mirror":
        top = d["cascode"]["width"] * mirror.CASCODE_LENGTH if d["cascode"] else 0
        return (d["p"] + d["q"]) * (d["unit"]["width"] * d["length"] + top)
    total = 2 * d["pair"]["width"] * d["length"] + 2 * d["mirror"]["width"] * d["mirror"]["length"]
    total += 2 * d["tail"]["width"] * diffpair.TAIL_LENGTH
    if tool == "opamp":
        total += (d["driver"]["width"] * d["driver"]["length"]
                  + d["source"]["width"] * diffpair.TAIL_LENGTH)
    return total


def simulate(tool, d, load_c):
    """The results that the page compares, for a design with any sizes."""
    if tool == "mirror":
        parts = mismatch.contributions("mirror", d, VDD / 2)
        return {**mirror.simulate(d)[0], "area": area(tool, d),
                "random": mirror.SIGMAS * math.sqrt(sum(x * x for x in parts.values()))}
    run = {"pair": diffpair.simulate, "opamp": opamp.simulate, "folded": folded.simulate}[tool]
    sim = run(d, load_c)[0]
    speed = sim["speed"]
    if tool != "pair" and math.isfinite(speed) and not 0.7 < speed / d["speed"] < 1.4:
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
        circuit, ports = ((opamp.circuit, "vdd ref opamp") if tool == "opamp"
                          else (folded.circuit, folded.PORTS))
        lines = circuit(d) + f"""
Vc minus 0 {VCM}
Ehelp plus minus target out 1000
Xopen plus minus out {ports}"""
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
    changed = apply(tool, d, changes)
    return changed, simulate(tool, changed, load * 1e-12)


START = {"pair": lambda: diffpair.run_pair(40, 10, 1, 15),
         "opamp": lambda: opamp.run_opamp(1000, 10, 1, 60, 15),
         "folded": lambda: folded.run_folded(1000, 10, 1, 60, 15),
         "mirror": lambda: mirror.run_mirror(10, 20, 0.5, 2, 5, 1)}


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
    d = START[a.tool]()["chosen"]
    before, after = simulate(a.tool, d, 1e-12), run_change(a.tool, d, 1, changes)[1]
    rows = ((("Output current, uA", "output", 1e-6), ("Steady error, %", "error", 0.01),
             ("Random error, %", "random", 0.01)) if a.tool == "mirror" else
            (("Gain", "gain", 1), ("Speed, MHz", "speed", 1e6),
             ("Phase margin, degrees", "phase_margin", 1)))
    for label, key, unit in (*rows, ("Gate area, um^2", "area", 1)):
        print(f"{label:24}{before[key] / unit:10.4g}{after[key] / unit:10.4g}")
    if a.tool == "mirror":
        return
    for n, name in enumerate(("Lowest output, V", "Highest output, V")):
        print(f"{name:24}" + "".join(f"{s['swing'][n]:10.3f}" if s["swing"] else "      none"
                                     for s in (before, after)))


if __name__ == "__main__":
    main()
