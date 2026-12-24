"""Step 6: check a design with random differences between its transistors.

    python mismatch.py          the differential pair's starting design

Two transistors drawn exactly alike still come out slightly different: a few more dopant
atoms here, a slightly thinner oxide there. So the two sides of a differential pair never
balance perfectly. The small input voltage that brings them back into balance is called
the offset, and the circuit can't tell it from a real signal.

This is different from corners.py. A corner shifts every transistor on the chip together.
Here each transistor gets its own random change.

SKY130's models say how much each transistor varies, but the amounts are switched off:
each one is multiplied by a "slope_spectre" parameter that is 0. varied() turns those
into settings on each transistor, where 1 means one standard deviation.

random_copies() simulates many copies of the circuit with random settings.
contributions() changes one setting at a time, to see which transistors matter most.
The calculators estimate the same spread by hand, in diffpair.random_offset().
"""

import math
import os
import random
import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import diffpair
import folded
import mirror
import opamp
import reference
from amplifier import HERE, MODEL, NFET, PFET, PMODEL, conditions, run_spice
from make_table import VCM

COPIES = 200                    # how many random circuits to simulate
AT_ONCE = 20                    # circuits in one simulator run
SETTINGS = {NFET: ("toxe", "vth0", "voff"), PFET: ("toxe", "vth0", "voff", "nfactor")}


# ------------------------------------------------------- transistors that vary

@lru_cache(maxsize=None)
def model_file(device):
    """The typical model, as (parameters, start of the subcircuit, its size ranges)."""
    text = (HERE / "models" / f"{device}__tt.pm3.spice").read_text()
    top, body = text.split(".subckt", 1)
    for key in SETTINGS[device]:
        body = body.replace(f"{device}__{key}_slope_spectre", f"z_{key}")
    settings = " ".join(f"z_{key} = 0" for key in SETTINGS[device])
    body = body.replace("mult = 1 ", f"mult = 1 {settings} ", 1)
    body = body[:body.rindex(".ends")]
    start, *ranges = re.split(r"(?m)^(?=\.model )", body)

    def edge(block, name):
        return float(re.search(rf"\b{name}\s*=\s*([-+.\deE]+)", block)[1]) * 1e6

    return top, ".subckt" + start, [
        (edge(b, "wmin"), edge(b, "wmax"), edge(b, "lmin"), edge(b, "lmax"), b)
        for b in ranges]


def varied(device, width, length):
    """A subcircuit for one size, with settings for its random changes, and its name.

    The full model covers every size in up to 180 ranges. Keeping only the one that is
    needed makes these simulations many times faster.
    """
    _, start, ranges = model_file(device)
    block = next(b for w0, w1, l0, l1, b in ranges if w0 <= width < w1 and l0 <= length < l1)
    name = f"{device}_{width:g}_{length:g}".replace(".", "p")
    return name, start.replace(f".subckt  {device} ", f".subckt {name} ") + block + ".ends\n"


def netlist(title, parts, control):
    """A netlist where each part is (transistors, the rest).

    Each transistor is (name, nodes, device, size, length, settings).
    """
    kinds, lines = {}, []
    for transistors, rest in parts:
        for name, nodes, device, t, length, settings in transistors:
            key = device, t["each"], length
            if key not in kinds:
                kinds[key] = varied(*key)
            # `m` copies share one set of random changes, so tell the model the total
            # area with `mult`. More area averages out more.
            lines.append(f"X{name} {nodes} {kinds[key][0]} w={t['each']:.6g} l={length} "
                         f"m={t['copies']} mult={t['copies']} "
                         + " ".join(f"z_{k}={v:.5g}" for k, v in settings.items()))
        lines.append(rest)
    devices = {device for device, _, _ in kinds}
    constants = "\n".join(
        f'.include "../models/{short}.spice"\n' + corner_constants(device)
        + model_file(device)[0]
        for device, short in ((NFET, "nfet_01v8"), (PFET, "pfet_01v8_lvt"))
        if device in devices)
    return "\n".join([title, constants, *(text for _, text in kinds.values()), *lines,
                      control, ".end", ""])


@lru_cache(maxsize=None)
def corner_constants(device):
    """The typical corner's own settings, without the line that loads the full model."""
    text = (HERE / "models" / f"{device}__tt.corner.spice").read_text()
    return re.sub(r"(?m)^\.include.*$", "", text)


def spread(device, width, length, body, bias):
    """How much one transistor's current varies, in amps (one standard deviation).

    `bias` has the drain, gate and source voltage of each point. make_table.py uses this.
    """
    size, lines, probes = {"each": width, "copies": 1}, [f"Vbody body 0 {body}"], []
    transistors = []
    for n, (drain, gate, source) in enumerate(bias):
        lines.append(f"Vg{n} g{n} 0 {gate:.5g}\nVs{n} s{n} 0 {source:.5g}")
        for key in SETTINGS[device]:
            for sign, amount in (("up", 1), ("down", -1)):
                name = f"{n}_{key}_{sign}"
                lines.append(f"Vd{name} d{name} 0 {drain:.5g}")
                transistors.append((name, f"d{name} g{n} s{n} body", device, size, length,
                                    {key: amount}))
                probes.append(f"i(Vd{name})")
    name = f"spread_{device}_{width:g}_{length:g}"
    text = netlist("* How much one transistor varies", [(transistors, "\n".join(lines))],
                   f""".control
set wr_singlescale
op
wrdata {name}.txt {" ".join(probes)}
quit
.endc""")
    row = run_spice(name, text, [f"{name}.txt"])[0][0][-len(probes):]
    each = 2 * len(SETTINGS[device])
    return [math.sqrt(sum(((row[i + j] - row[i + j + 1]) / 2) ** 2 for j in range(0, each, 2)))
            for i in range(0, len(row), each)]


# ---------------------------------------------------------------- the circuits

def pair_copy(d, n, z, rest):
    """The differential pair, with an amplifier that finds the input it needs.

    The output should rest at `rest` volts. Eservo compares it with that, and moves the
    difference between the inputs until it does. That difference is the offset.
    """
    pair, mirror, tail, long = d["pair"], d["mirror"], d["tail"], d["length"]
    return [(f"m1_{n}", f"left{n} plus{n} tail{n} 0", NFET, pair, long, z["m1"]),
            (f"m2_{n}", f"out{n} minus{n} tail{n} 0", NFET, pair, long, z["m2"]),
            (f"m3_{n}", f"left{n} left{n} vdd vdd", PFET, mirror, mirror["length"], z["m3"]),
            (f"m4_{n}", f"out{n} left{n} vdd vdd", PFET, mirror, mirror["length"], z["m4"]),
            (f"m5_{n}", f"tail{n} ref 0 0", NFET, tail, diffpair.TAIL_LENGTH, z["m5"])], \
        f"""Eservo{n} offset{n} 0 rest out{n} 1e3
Eplus{n} plus{n} common offset{n} 0 0.5
Eminus{n} minus{n} common offset{n} 0 -0.5"""


def opamp_copy(d, n, z, rest):
    """The op-amp with its output joined to its - input, so the output copies the + input.
    What it adds is the offset."""
    pair, mirror, tail, long = d["pair"], d["mirror"], d["tail"], d["length"]
    return [(f"m1_{n}", f"left{n} out{n} tail{n} 0", NFET, pair, long, z["m1"]),
            (f"m2_{n}", f"first{n} common tail{n} 0", NFET, pair, long, z["m2"]),
            (f"m3_{n}", f"left{n} left{n} vdd vdd", PFET, mirror, mirror["length"], z["m3"]),
            (f"m4_{n}", f"first{n} left{n} vdd vdd", PFET, mirror, mirror["length"], z["m4"]),
            (f"m5_{n}", f"tail{n} ref 0 0", NFET, tail, diffpair.TAIL_LENGTH, z["m5"]),
            (f"m6_{n}", f"out{n} first{n} vdd vdd", PFET, d["driver"], d["driver"]["length"],
             z["m6"]),
            (f"m7_{n}", f"out{n} ref 0 0", NFET, d["source"], diffpair.TAIL_LENGTH, z["m7"])], \
        f"Eoffset{n} offset{n} 0 out{n} common 1"


def folded_copy(d, n, z, rest):
    """The folded-cascode op-amp, connected like the two-stage one."""
    def fet(name, nodes, device, t):
        return f"{name}_{n}", nodes, device, t, t["length"], z[name]

    tail = {**d["tail"], "length": diffpair.TAIL_LENGTH}
    return [fet("m1", f"foldl{n} common tail{n} 0", NFET, d["pair"]),
            fet("m2", f"foldr{n} out{n} tail{n} 0", NFET, d["pair"]),
            fet("m3", f"foldl{n} refp vdd vdd", PFET, d["source"]),
            fet("m4", f"foldr{n} refp vdd vdd", PFET, d["source"]),
            fet("m5", f"tail{n} ref 0 0", NFET, tail),
            fet("m6", f"left{n} gatep foldl{n} vdd", PFET, d["top_p"]),
            fet("m7", f"out{n} gatep foldr{n} vdd", PFET, d["top_p"]),
            fet("m8", f"left{n} gaten lowl{n} 0", NFET, d["top_n"]),
            fet("m9", f"out{n} gaten lowr{n} 0", NFET, d["top_n"]),
            fet("m10", f"lowl{n} left{n} 0 0", NFET, d["mirror"]),
            fet("m11", f"lowr{n} left{n} 0 0", NFET, d["mirror"])], \
        f"Eoffset{n} offset{n} 0 out{n} common 1"


def mirror_copy(d, n, z, rest):
    """The current mirror. Its "offset" is how far the current is off, as a fraction."""
    unit, long, top = d["unit"], d["length"], d["cascode"]
    many = {"m1": {**unit, "copies": d["p"]}, "m2": {**unit, "copies": d["q"]}}
    ends = {"m1": f"low{n}" if top else f"gate{n}", "m2": f"mid{n}" if top else f"out{n}"}
    parts = [(f"{t}_{n}", f"{ends[t]} gate{n} 0 0", NFET, many[t], long, z[t]) for t in many]
    if top:
        parts += [(f"m3_{n}", f"gate{n} bias low{n} 0", NFET, {**top, "copies": d["p"]},
                   mirror.CASCODE_LENGTH, z["m3"]),
                  (f"m4_{n}", f"out{n} bias mid{n} 0", NFET, {**top, "copies": d["q"]},
                   mirror.CASCODE_LENGTH, z["m4"])]
    return parts, f"""Iref{n} vdd gate{n} {d["current"]:.6g}
Vout{n} rest out{n} 0
Hoffset{n} offset{n} one Vout{n} {1 / d["wanted"]:.6g}"""


def reference_copy(d, n, z, rest):
    """The bandgap reference. Its "offset" is how far the voltage is off, as a fraction.

    The PNPs vary too, but ten times less than the op-amp, so they are all alike here."""
    parts = []
    for name, (nodes, kind, t, length) in reference.transistors(d).items():
        nodes = " ".join(node if node in ("0", "vdd") else f"{node}_{n}"
                         for node in nodes.split())
        parts.append((f"{name}_{n}", nodes, kind, t, length, z.get(name, {})))
    return parts, f"""{reference.passives(d, f"_{n}")}
.nodeset v(vref_{n})={rest:.6g}
Eoffset{n} offset{n} 0 vref_{n} rest {1 / rest:.6g}"""


# For each tool: its circuit, and the kind of each transistor in it
CIRCUITS = {"pair": (pair_copy, {"m1": NFET, "m2": NFET, "m3": PFET, "m4": PFET, "m5": NFET}),
            "opamp": (opamp_copy, {"m1": NFET, "m2": NFET, "m3": PFET, "m4": PFET,
                                   "m5": NFET, "m6": PFET, "m7": NFET}),
            "folded": (folded_copy, dict(folded.INSIDE)),
            "mirror": (mirror_copy, {"m1": NFET, "m2": NFET, "m3": NFET, "m4": NFET}),
            # not the starting circuit, which is off once the reference works
            "reference": (reference_copy, {"m1": PFET, "m2": PFET, "m3": NFET, "m4": NFET,
                                           "m5": PFET, "m6": NFET, "m7": PFET, "m8": PFET})}


def offsets(tool, d, draws, rest):
    """The offset, in volts, of one circuit for each set of random changes in `draws`."""
    copy, kinds = CIRCUITS[tool]
    batches = [draws[i:i + AT_ONCE] for i in range(0, len(draws), AT_ONCE)]

    def run(number):
        batch, name = batches[number], f"mismatch_{number}"
        if tool == "mirror":
            shared, bias = [], f"Vdd vdd 0 {diffpair.VDD}\nVrest rest 0 {rest:.6g}\nVone one 0 -1"
            if d["cascode"]:
                bias += f"\n{MODEL}\n{mirror.bias(d)}"
        elif tool == "reference":
            shared, bias = [], f"""{reference.PNP_MODEL}
Vdd vdd 0 {diffpair.VDD}
Vrest rest 0 {rest:.6g}"""
        else:
            shared = [("ref", "ref ref 0 0", NFET, d["tail"], diffpair.TAIL_LENGTH, {})]
            bias = f"""Vdd vdd 0 {diffpair.VDD}
Vcommon common 0 {VCM}
Vrest rest 0 {rest:.6g}
Iref vdd ref {d["tail_current"]:.6g}"""
        if tool == "folded":                # its references don't vary either
            shared, bias = [], f"""Vdd vdd 0 {diffpair.VDD}
Vcommon common 0 {VCM}
{MODEL}
{PMODEL}
{folded.bias(d)}"""
        text = netlist("* Random copies", [(shared, bias)] + [
            copy(d, n, {t: z.get(t, {}) for t in kinds}, rest) for n, z in enumerate(batch)],
            f""".control
set wr_singlescale
op
wrdata {name}.txt {" ".join(f"v(offset{n})" for n in range(len(batch)))}
quit
.endc""")
        return run_spice(name, text, [f"{name}.txt"])[0][0][-len(batch):]

    with ThreadPoolExecutor(os.cpu_count()) as pool:
        return sum(pool.map(run, range(len(batches))), [])


# ------------------------------------------------------------------- the checks

def random_copies(tool, d, rest, count=COPIES):
    """The offset of many random circuits, in volts. The same ones every time."""
    dice = random.Random(1)
    return offsets(tool, d, [{t: {key: dice.gauss(0, 1) for key in SETTINGS[device]}
                              for t, device in CIRCUITS[tool][1].items()}
                             for _ in range(count)], rest)


def contributions(tool, d, rest):
    """How much each transistor adds to the offset's spread, in volts.

    Each setting goes one standard deviation up and then down, with the others at zero.
    Independent changes add up as squares.
    """
    each = [(t, key) for t, device in CIRCUITS[tool][1].items() for key in SETTINGS[device]]
    found = offsets(tool, d, [{t: {key: way}} for t, key in each for way in (1, -1)], rest)
    total = {}
    for n, (t, _) in enumerate(each):
        total[t] = total.get(t, 0) + ((found[2 * n] - found[2 * n + 1]) / 2) ** 2
    return {t: math.sqrt(x) for t, x in total.items()}


def check(tool, d, rest):
    """Everything the page shows. `rest` is the output's normal voltage."""
    parts = contributions(tool, d, rest)
    return {"offsets": random_copies(tool, d, rest), "parts": parts,
            "spread": math.sqrt(sum(x * x for x in parts.values()))}


def main():
    result = diffpair.run_pair(40, 10, 1, 15)
    d = result["chosen"]
    found = check("pair", d, result["sim"]["vout"])
    many = found["offsets"]
    print("Differential pair, starting design. Spread of the offset (one standard deviation):")
    print(f"  By hand                {d['offset'] * 1e3:.2f} mV")
    print(f"  One change at a time   {found['spread'] * 1e3:.2f} mV")
    print(f"  {len(many)} random circuits    "
          f"{math.sqrt(sum(x * x for x in many) / len(many)) * 1e3:.2f} mV")
    for name, spread_ in found["parts"].items():
        print(f"  From {name}: {spread_ * 1e3:.2f} mV")


if __name__ == "__main__":
    main()
