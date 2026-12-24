"""Save designs, open them again, and export them.

Designs go in a folder called "Analog Designs" in Documents, so they are still there after
the app is updated or removed. Each is a small JSON file with the targets. The app finds
the same design again from those.

An export is a zip with everything needed to simulate the circuit without this app: the
circuit file, the transistor models, their license, and a one-page report.
"""

import html
import json
import math
import os
import re
import sys
import time
import zipfile
from io import BytesIO
from pathlib import Path

import folded
import mirror
import noise
import reference
from amplifier import HERE, MODEL, NFET, PFET, VDD

TITLES = {"design": "One-transistor amplifier, sized by hand", "size": "One-transistor amplifier",
          "pair": "Differential pair", "opamp": "Two-stage op-amp",
          "folded": "Folded-cascode op-amp", "filter": "Low-pass filter",
          "chain": "Filter with several stages", "mirror": "Current mirror",
          "reference": "Bandgap voltage reference"}
# What each page asks for: its name in the file, its label and its unit
TARGETS = {
    "design": [("current", "Drain current", "uA"), ("width", "Transistor width", "um"),
               ("length", "Transistor length", "um"), ("load", "Load capacitor", "pF")],
    "size": [("gain", "Gain", "V/V"), ("bandwidth", "Bandwidth", "MHz"),
             ("load", "Load capacitor", "pF")],
    "pair": [("gain", "Gain", "V/V"), ("speed", "Speed, where the gain is 1", "MHz"),
             ("load", "Load capacitor", "pF"), ("gmid", "gm/ID of the pair", "per volt")],
    "opamp": [("gain", "Gain", "V/V"), ("speed", "Speed, where the gain is 1", "MHz"),
              ("load", "Load capacitor", "pF"), ("margin", "Phase margin", "degrees"),
              ("gmid", "gm/ID of the pair", "per volt")],
    "filter": [("cutoff", "Cutoff", "MHz"), ("q", "Sharpness, Q", ""),
               ("cap", "Smaller capacitor", "pF"), ("load", "Load capacitor", "pF"),
               ("within", "Largest gain error", "%"), ("amp", "Op-amp inside", "")],
    "chain": [("kind", "Kind", ""), ("shape", "Shape", ""), ("order", "Order", ""),
              ("cutoff", "Cutoff, or lower edge", "MHz"), ("upper", "Upper edge", "MHz"),
              ("within", "Largest gain error", "%"), ("cap", "Smallest capacitor", "pF"),
              ("load", "Load capacitor", "pF"), ("amp", "Op-amps inside", "")],
    "mirror": [("input", "Reference current", "uA"), ("output", "Output current", "uA"),
               ("low", "Lowest output voltage", "V"), ("within", "Largest steady error", "%"),
               ("random", "Largest random error", "%"), ("cascode", "Circuit", "")]}
TARGETS["folded"] = TARGETS["opamp"]
TARGETS["reference"] = [("supply", "Supply current", "uA"),
                        ("random", "Largest random error", "%"),
                        ("load", "Load capacitor", "pF"), ("count", "PNPs in Q2", "")]
# Choices that the page sends as numbers
CHOICES = {"kind": ("Low-pass", "High-pass", "Band-pass"),
           "shape": ("Butterworth", "Bessel", "Chebyshev, 0.5 dB"),
           "cascode": ("Simple", "Cascode"), "amp": ("Two-stage", "Cascode")}
OLDER = {"amp": 0}                      # what designs saved by older versions leave out
MODELS = ["nfet_01v8.spice", f"{NFET}__tt.corner.spice", f"{NFET}__tt.pm3.spice",
          "pfet_01v8_lvt.spice", f"{PFET}__tt.corner.spice", f"{PFET}__tt.pm3.spice",
          "LICENSE-SKY130.txt"]
PNP_MODELS = ["sky130_fd_pr__pnp_05v5__tt.corner.spice", f"{reference.PNP}.model.spice"]


class Problem(Exception):
    """Something to tell the person, in words they can act on."""


# ------------------------------------------------------------------ the folder

def folder():
    if os.environ.get("ANALOG_DESIGNS"):                # for the tests
        return Path(os.environ["ANALOG_DESIGNS"])
    return documents() / "Analog Designs"


def documents():
    """Ask Windows, because Documents may be in OneDrive or on another drive."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        found = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        personal, current = 5, 0
        if ctypes.windll.shell32.SHGetFolderPathW(None, personal, None, current, found) == 0:
            return Path(found.value)
    return Path.home() / "Documents"


def file_name(name):
    """The name as a file name that Windows accepts."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", str(name))
    name = re.sub(r"\s+", " ", name)[:60].strip(" .")
    if not name:
        raise Problem("Give the design a name first.")
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name):
        raise Problem("Windows doesn't allow that name. Choose another.")
    return name


def write(path, data, replace):
    """Write a whole file or nothing, and never replace one without being told to."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and not replace:
            return False
        part = path.with_name(path.name + ".part")
        part.write_bytes(data)
        part.replace(path)
    except OSError as error:
        raise Problem(f"Could not write {path}. {error.strerror or error}.")
    return True


# ------------------------------------------------------------- save and reopen

def save(name, tool, asked, replace=False):
    """`asked` is what the page sent. Returns the file, or None if the name is taken."""
    path = folder() / f"{file_name(name)}.json"
    keep = {key: asked[key] for key, _, _ in TARGETS[tool]}
    text = json.dumps({"app": "Analog Design Tool", "tool": tool, "targets": keep,
                       **{key: asked[key] for key in ("offset", "noise", "length", "everywhere")
                          if asked.get(key) and key not in keep},
                       "saved": time.strftime("%Y-%m-%d %H:%M")}, indent=2)
    return path if write(path, text.encode(), replace) else None


def saved():
    """Every saved design that can be opened, newest first."""
    found = []
    for path in folder().glob("*.json"):
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            targets = {key: number({**OLDER, **d["targets"]}[key])
                       for key, _, _ in TARGETS[d["tool"]]}
            more = {key: number(d[key]) for key in ("offset", "noise", "length") if key in d}
            found.append((path.stat().st_mtime, {
                "name": path.stem, "tool": d["tool"], "title": TITLES[d["tool"]],
                "targets": targets, **more, "everywhere": d.get("everywhere") is True,
                "saved": str(d.get("saved", ""))[:16]}))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue                                    # not one of ours
    return [d for _, d in sorted(found, key=lambda x: x[0], reverse=True)]


def number(value):
    if isinstance(value, bool) or not math.isfinite(float(value)):
        raise ValueError
    return float(value)


# ---------------------------------------------------------------------- export

def export(name, tool, asked, d, sim, checks, replace=False, changed=False):
    """Write a zip with the circuit, its models and a report. Returns its path, or None."""
    name = file_name(name)
    path = folder() / f"{name}.zip"
    data = BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{name}/circuit.cir", circuit(name, tool, asked, d))
        z.writestr(f"{name}/report.html", report(name, tool, asked, d, sim, checks, changed))
        z.writestr(f"{name}/README.txt", ABOUT)
        for model in MODELS + (PNP_MODELS if tool == "reference" else []):
            z.write(HERE / "models" / model, f"{name}/models/{model}")
    return path if write(path, data.getvalue(), replace) else None


ABOUT = """\
circuit.cir   The circuit. Run it with ngspice, a free circuit simulator:
                  ngspice circuit.cir
              It prints the main results. After that you can type your own commands,
              such as: plot vdb(out)
report.html   The targets, results and sizes. Open it in a browser. You can print it from there.
models/       The SKY130 transistor models that the circuit needs, with their license.
              Keep this folder next to circuit.cir.

ngspice: https://ngspice.sourceforge.io/download.html
"""


def circuit(name, tool, asked, d):
    """The circuit as a file that ngspice can run in any folder."""
    if tool == "mirror":
        return mirror_circuit(name, asked, d)
    if tool == "reference":
        return reference_circuit(name, d)
    kind = "size" if tool == "design" else tool
    if tool == "chain":
        out = f"out{len(d['stages'])}"
        inside = {"low": d["cutoff"] / 100, "high": d["cutoff"] * 10,
                  "band": math.sqrt(d["cutoff"] * d["upper"])}[d["kind"]]
        edges = {"low": [("high_edge", "fall=last")], "high": [("low_edge", "rise=1")],
                 "band": [("low_edge", "rise=1"), ("high_edge", "fall=last")]}[d["kind"]]
        chain = "\n".join([f"meas ac gain find vm({out}) at={inside:.6g}",
                           "let level = gain / sqrt(2)",
                           *(f"meas ac {name} when vm({out})=level {way}" for name, way in edges)])
    lines = noise.circuit(kind, d, asked["load"] * 1e-12)[0].replace('"../models/', '"models/')
    title = re.sub(r"[^\x20-\x7e]", "?", name)
    start, measure = (d["cutoff"] / 100, chain) if tool == "chain" else {
        "size": (1e3, """meas ac gain find vm(out) at=1000
let level = gain / sqrt(2)
meas ac bandwidth when vm(out)=level fall=1"""),
        "filter": (d.get("cutoff", 0) / 100, f"""meas ac gain find vm(out) at={d.get("cutoff", 0) / 100:.6g}
let level = gain / sqrt(2)
meas ac cutoff when vm(out)=level fall=1"""),
    }.get(kind) or (max(d["speed"] / d["gain"] / 100, 1e-3), f"""\
meas ac gain find vm(out) at={max(d["speed"] / d["gain"] / 100, 1e-3):.6g}
meas ac speed when vm(out)=1 fall=1
meas ac phase find vp(out) when vm(out)=1 fall=1
let phase_margin = 180 + phase
print phase_margin""")
    note = ("* Lback and Cback hold the output at the right voltage without passing signals "
            "back.\n* They let you see the gain with no feedback, and aren't part of the design.\n"
            if kind in ("opamp", "folded") else "")
    return f"""* {title}: {TITLES[tool]}
* Made by the Analog Design Tool, https://github.com/SavageGal/Analog-Tool
* Sizes are in micrometres. The transistors are typical, at 27 degrees.
{note}{lines}
.control
set units=degrees
op
print v({out if tool == "chain" else "out"})
ac dec 100 {start:.6g} 10g
{measure}
.endc
.end
"""


def mirror_circuit(name, asked, d):
    title = re.sub(r"[^\x20-\x7e]", "?", name)
    model = MODEL.replace('"../models/', '"models/')
    return f"""* {title}: {TITLES["mirror"]}
* Made by the Analog Design Tool, https://github.com/SavageGal/Analog-Tool
* Sizes are in micrometres. The transistors are typical, at 27 degrees.
{model}
Vdd vdd 0 {VDD}
{mirror.circuit(d)}
Vout supply 0 {VDD / 2}
* Vsense only measures the current
Vsense supply out 0
.control
dc Vout 0 {VDD} 0.01
let current = i(Vsense)
meas dc output find current at={VDD / 2}
meas dc at_lowest find current at={asked["low"]:g}
meas dc at_highest find current at={VDD}
.endc
.end
"""


def reference_circuit(name, d):
    title = re.sub(r"[^\x20-\x7e]", "?", name)
    lines = reference.circuit(d).replace('"../models/', '"models/')
    return f"""* {title}: {TITLES["reference"]}
* Made by the Analog Design Tool, https://github.com/SavageGal/Analog-Tool
* Sizes are in micrometres. The transistors are typical, at 27 degrees.
{lines}
Vdd vdd 0 {VDD}
Xref vdd out reference
* Where to start looking for the normal state. See M9 to M11 for how a real one gets there.
.nodeset v(out)=1.2
.control
op
print v(out)
dc temp {reference.COLD} {reference.HOT} 5
meas dc coldest find v(out) at={reference.COLD}
meas dc hottest find v(out) at={reference.HOT}
meas dc highest max v(out)
meas dc lowest min v(out)
.endc
.end
"""


# ---------------------------------------------------------------------- report

def unit(x, u):
    """9000, "ohm"  ->  "9.00 kohm" """
    if x is None or not math.isfinite(x):
        return "none found"
    for scale, prefix in ((1e9, "G"), (1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"),
                          (1e-6, "µ"), (1e-9, "n"), (1e-12, "p"), (1e-15, "f")):
        if abs(x) >= scale * 0.9995:
            break
    return f"{digits(x / scale)} {prefix}{u}"


def digits(x, n=3):
    return f"{x:.{max(0, n - 1 - math.floor(math.log10(abs(x))))}f}" if x else "0"


def results(tool, sim):
    """(result, value)"""
    if tool == "mirror":
        return [("Output current at 0.9 V", unit(sim["output"], "A")),
                ("Largest steady error", f"{sim['error'] * 100:.2g} %"),
                ("Stays within the target from", unit(sim["works"], "V")),
                ("Output resistance", unit(sim["rout"], "Ω"))]
    if tool == "reference":
        return [("Voltage at 27 °C", f"{sim['vout']:.4f} V"),
                ("Change from −40 to 125 °C", f"{sim['drift'] * 100:.2g} %"),
                ("Change with the supply 10% off", f"{sim['line'] * 100:.2g} %"),
                ("Works from a supply of", f"{sim['works']:.2f} V"),
                ("Ready after switching on", unit(sim["start_time"], "s")),
                ("Phase margin of the feedback", f"{sim['phase_margin']:.0f} degrees"),
                ("Supply current", unit(sim["supply_current"], "A"))]
    gain = ("Voltage gain", f"{digits(sim['gain'])} V/V")
    if tool in ("design", "size"):
        return [gain, ("Bandwidth", unit(sim["bandwidth"], "Hz")),
                ("Output voltage", unit(sim["vout"], "V")),
                ("Current", unit(sim["current"], "A"))]
    if tool == "chain":
        rows = [(label, unit(sim[key], "Hz")) for key, label in
                (("low_edge", "Lower edge, where the gain is 71%"),
                 ("high_edge", "Upper edge, where the gain is 71%")) if key in sim]
        rows.append(("Largest gain error between the edges", f"{sim['error'] * 100:.2g} %"))
        if "overshoot" in sim:
            rows.append(("Overshoot after a step", f"{sim['overshoot'] * 100:.2g} %"))
        return rows + [("Supply current", unit(sim["supply_current"], "A"))]
    if tool == "filter":
        return [("Where the gain falls to 71%", unit(sim["half_power"], "Hz")),
                ("Largest gain error below that", f"{sim['error'] * 100:.2g} %"),
                ("Overshoot after a step", f"{sim['overshoot'] * 100:.2g} %"),
                ("Supply current", unit(sim["supply_current"], "A"))]
    rows = [gain, ("Speed, where the gain is 1", unit(sim["speed"], "Hz")),
            ("Phase margin", f"{sim['phase_margin']:.0f} degrees"
             if math.isfinite(sim["phase_margin"]) else "none found")]
    if "lowest" in sim:
        rows.append(("Output range where the stacks work",
                     f"{sim['lowest']:.2f} to {sim['highest']:.2f} V"))
    if "swing" in sim:
        rows.append(("Output range with at least half the gain",
                     f"{sim['swing'][0]:.2f} to {sim['swing'][1]:.2f} V" if sim["swing"] else "None"))
    if tool == "pair":
        return rows + [("Tail current", unit(sim["tail_current"], "A"))]
    return rows + [("Overshoot after a step", f"{sim['overshoot'] * 100:.2g} %"),
                   ("Settles to within 1% in", unit(sim["settling"], "s")),
                   ("Supply current", unit(sim["supply_current"], "A"))]


def parts(tool, d):
    """(names in the circuit file, what it is, value)"""
    def size(t, length):
        many = f"{t['copies']} × " if t["copies"] > 1 else ""
        return f"{many}{digits(t['each'])} / {length:g} µm"

    if tool in ("design", "size"):
        return [("M1", "NMOS", size(d, d["length"])), ("RD", "Resistor", unit(d["rd"], "Ω")),
                ("Vin", "Gate voltage", unit(d["vgs"], "V"))]
    if tool == "filter":
        return [("R1, R2", "Resistors", unit(d["r"], "Ω")), ("C1", "Capacitor", unit(d["c1"], "F")),
                ("C2", "Capacitor, less the op-amp's input", unit(d["c2"] - d["input_c"], "F")),
                *([("CH", "Capacitor that keeps the op-amp stable", unit(d["hold"], "F"))]
                  if d["hold"] else []),
                *parts(d["amp"], d["opamp"])]
    if tool == "chain":
        rows = []
        for n, s in enumerate(d["stages"], 1):
            way = "low-pass" if s["way"] == "low" else "high-pass"
            rows += [(f"Stage {n}", f"{way.capitalize()}, Q {s['q']:.3f}", unit(s["f0"], "Hz")),
                     (f"R{n}a", "Resistor", unit(s["r1"], "Ω")),
                     (f"R{n}b", "Resistor", unit(s["r2"], "Ω")),
                     (f"C{n}a", "Capacitor", unit(s["c1"], "F")),
                     (f"C{n}b", "Capacitor", unit(s["c2"] - s["input_c"], "F"))]
            if s["hold"]:
                rows.append((f"CH{n}", "Capacitor that keeps the op-amp stable",
                             unit(s["hold"], "F")))
            rows += [(f"{names} in opamp{n}", what, value)
                     for names, what, value in parts(d["amp"], s["opamp"])]
        return rows
    if tool == "mirror":
        many = lambda t, n: {**t, "copies": n}
        rows = [("M1", "Reference side, NMOS", size(many(d["unit"], d["p"]), d["length"])),
                ("M2", "Output side, NMOS", size(many(d["unit"], d["q"]), d["length"]))]
        if d["cascode"]:
            long, t = mirror.CASCODE_LENGTH, d["helper"]
            rows += [("M3", "Cascode, reference side", size(many(d["cascode"], d["p"]), long)),
                     ("M4", "Cascode, output side", size(many(d["cascode"], d["q"]), long))]
            rows += ([("M5", "Makes the cascodes' gate voltage", size(t, t["length"])),
                      ("Ibias", "Current for M5", unit(t["current"], "A"))] if t
                     else [("Vbias", "The cascodes' gate voltage", unit(d["bias"], "V"))])
        return rows + [("Iref", "Reference current", unit(d["current"], "A"))]
    if tool == "reference":
        t = reference.transistors(d)

        def fet(names, what):
            _, _, one, length = t[names.split(",")[0].lower()]
            return names, what, size(one, length)

        rows = [("Q1", "PNP, 3.4 × 3.4 µm", "1"), ("Q2", "The same PNPs in parallel", str(d["count"])),
                ("R1", "Resistor", unit(d["r1"], "Ω")),
                ("R2a, R2b", "Resistors, above the tap", unit(d["r2"] * (1 - d["tap"]), "Ω"))]
        if d["tap"]:
            rows.append(("R3a, R3b", "Resistors, below the tap", unit(d["r2"] * d["tap"], "Ω")))
        return rows + [fet("M1, M2", "Pair, low-threshold PMOS"), fet("M3, M4", "Mirror, NMOS"),
                       fet("M5", "Tail, low-threshold PMOS"), fet("M6", "Driver, NMOS"),
                       fet("M7", "Output current source, low-threshold PMOS"),
                       fet("M8", "Sets the currents of M5 and M7, low-threshold PMOS"),
                       fet("M9", "Starting circuit, low-threshold PMOS"),
                       fet("M10", "Starting circuit, NMOS"), fet("M11", "Starting circuit, NMOS"),
                       ("RB", "Sets the current of M8", unit(d["bias_r"], "Ω")),
                       ("CC", "Compensation capacitor", unit(d["cap"], "F")),
                       ("RZ", "Series resistor", unit(d["zero"], "Ω")),
                       ("CL", "Load capacitor", unit(d["load"], "F"))]
    if tool == "folded":
        def one(names, what, key):
            return names, what, size(d[key], d[key]["length"])

        return [one("M1, M2", "Pair, NMOS", "pair"),
                one("M3, M4, M13", "Current sources and their reference, low-threshold PMOS",
                    "source"),
                ("M5, M12", "Tail and its reference, NMOS", size(d["tail"], folded.TAIL_LENGTH)),
                one("M6, M7", "Cascodes, low-threshold PMOS", "top_p"),
                one("M8, M9", "Cascodes, NMOS", "top_n"),
                one("M10, M11", "Mirror, NMOS", "mirror"),
                one("M14", "Makes the gate voltage of M6 and M7, PMOS", "helper_p"),
                one("M15", "Makes the gate voltage of M8 and M9, NMOS", "helper_n"),
                ("Iref", "Reference current for the tail", unit(d["tail_reference"], "A")),
                ("Irefp", "Reference current for M3 and M4", unit(d["source_reference"], "A")),
                ("Igatep", "Current for M14", unit(d["helper_p"]["current"], "A")),
                ("Igaten", "Current for M15", unit(d["helper_n"]["current"], "A"))]
    rows = [("M1, M2", "Pair, NMOS", size(d["pair"], d["length"])),
            ("M3, M4", "Mirror, low-threshold PMOS", size(d["mirror"], d["mirror"]["length"]))]
    tail = size(d["tail"], noise.TAIL_LENGTH)
    if tool == "pair":
        return rows + [("M5, M6", "Tail and its reference, NMOS", tail),
                       ("Iref", "Reference current", unit(d["tail_current"], "A"))]
    return rows + [("M5, M8", "Tail and its reference, NMOS", tail),
                   ("M6", "Driver, low-threshold PMOS", size(d["driver"], d["driver"]["length"])),
                   ("M7", "Current source, NMOS", size(d["source"], noise.TAIL_LENGTH)),
                   ("CC", "Compensation capacitor", unit(d["cap"], "F")),
                   ("RZ", "Series resistor", unit(d["resistor"], "Ω")),
                   ("Iref", "Reference current", unit(d["tail_current"], "A"))]


WHERE = "−40 to 125 °C, fast and slow transistors"
PARTS_OFF = "with the supply and other parts off"


def lowest(found, where):
    """The worst result of a check that simulated the design in several conditions."""
    rows = []
    for key, label in (("gain", "Lowest gain"), ("bandwidth", "Lowest bandwidth"),
                       ("speed", "Lowest speed"), ("phase_margin", "Smallest phase margin")):
        if not any(key in r and "error" not in r for r in found):
            continue
        values = [r.get(key) for r in found]
        if all(v is not None and math.isfinite(v) for v in values):
            low = min(values)
            value = (f"{digits(low)} V/V" if key == "gain" else f"{low:.0f} degrees"
                     if key == "phase_margin" else unit(low, "Hz"))
        else:
            value = "Fails in some conditions"
        rows.append((f"{label}, {where}", value))
    volts = [r["vout"] for r in found if "works" in r and "ripple" in r]
    if volts:
        rows.append((f"Lowest and highest voltage, {where}",
                     f"{min(volts):.3f} to {max(volts):.3f} V"))
    errors = [r["error"] for r in found if "error" in r]
    if errors:
        rows.append((f"Largest {'steady' if 'rout' in found[0] else 'gain'} error, {where}", f"{max(errors) * 100:.2g} %"))
    return rows


def more_results(tool, checks):
    """What the other checks on the page found."""
    rows = []
    for kind, key, where in (("everywhere", "rows", WHERE), ("tolerance", "mixes", PARTS_OFF)):
        rows += lowest(checks.get(kind, {}).get(key, []), where)
    if "mismatch" in checks:
        spread = 3 * checks["mismatch"]["spread"]
        rows.append(("Random error that 997 of 1,000 circuits stay within", f"±{spread * 100:.2g} %")
                    if tool in ("mirror", "reference") else
                    ("Offset that 997 of 1,000 circuits stay within", "±" + unit(spread, "V")))
    if "noise" in checks:
        found = checks["noise"]
        rows.append((f"Noise, {unit(found['band'][0], 'Hz')} to {unit(found['band'][1], 'Hz')}",
                     unit(found["total"], "V")))
    return rows


STYLE = """body{font:15px/1.45 "Segoe UI",system-ui,sans-serif;color:#18241d;max-width:720px;margin:32px auto;padding:0 20px}
h1{font-size:24px;margin:0}h2{font-size:17px;margin:26px 0 6px}p{margin:4px 0;color:#56635b}
table{border-collapse:collapse;width:100%}td,th{padding:6px 0;border-bottom:1px solid #d9dfda;text-align:left}
td:last-child,th:last-child{text-align:right}th{font-weight:400;color:#56635b}
@media print{body{margin:0 auto;font-size:13px}td,th{padding:4px 0}}"""


def report(name, tool, asked, d, sim, checks, changed=False):
    def table(head, rows):
        def line(cells, kind):
            return "<tr>" + "".join(f"<{kind}>{html.escape(str(c))}</{kind}>"
                                    for c in cells) + "</tr>"
        return ("<table><thead>" + line(head, "th") + "</thead><tbody>"
                + "".join(line(row, "td") for row in rows) + "</tbody></table>")

    wanted = [(label, CHOICES[key][int(asked[key])] if key in CHOICES
               else f"{asked[key]:g} {u}".strip()) for key, label, u in TARGETS[tool]
              if key != "upper" or CHOICES["kind"][int(asked["kind"])] == "Band-pass"]
    if asked.get("offset"):
        wanted.append(("Largest offset", f"{asked['offset']:g} mV"))
    if asked.get("noise"):
        wanted.append(("Most noise", f"{asked['noise']:g} µV"))
    if asked.get("everywhere"):
        wanted.append(("Reach the targets everywhere", "Yes"))
    others = more_results(tool, checks)
    return f"""<!DOCTYPE html>
<html lang="en"><meta charset="utf-8"><title>{html.escape(name)}</title><style>{STYLE}</style>
<h1>{html.escape(name)}</h1>
<p>{TITLES[tool]}, SKY130 process, 1.8 V supply. {time.strftime("%Y-%m-%d")}</p>
{"<p>Some sizes were changed by hand, so this may miss its targets.</p>" if changed else ""}
<h2>{"What was entered" if tool == "design" else "Targets"}</h2>{table(("", "Value"), wanted)}
<h2>Simulated results</h2><p>Typical transistors at 27 °C.</p>
{table(("Result", "Value"), results(tool, sim))}
{"<h2>Further checks</h2>" + table(("Check", "Value"), others) if others else ""}
<h2>Parts</h2><p>Transistors are shown as width / length. The names match circuit.cir.</p>
{table(("Name", "What it is", "Value"), parts(tool, d))}
<p style="margin-top:20px">Made by the Analog Design Tool. This is a learning tool, and it doesn't count the
capacitance of the wiring. Check a design with full process data before building anything.</p></html>
"""


def show_folder():
    """Open the folder in File Explorer."""
    folder().mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        os.startfile(folder())
    else:
        import subprocess
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(folder())])
