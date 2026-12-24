"""Step 7: how much noise a design adds, and where it comes from.

    python noise.py          the differential pair's starting design

The current in a transistor or a resistor is never perfectly steady. There are two kinds
of noise here:

  Thermal noise    Heat shakes the electrons. It is equally strong at every frequency.
  Flicker noise    Electrons get caught in the oxide and are let go again. It is strongest
                   at low frequencies, and weaker in large transistors.

Noise is given as a density, in volts per square root of a hertz, because the amount
depends on how wide a range of frequencies you listen to. Independent noises add up as
squares.

To compare it with a signal, all noise is stated as if it came in at the input. For
filters, whose gain is 1, it is measured at the output instead.
"""

import math

import cascade
import diffpair
import filter as lowpass
import folded
import opamp
from amplifier import MODEL, NFET, PFET, PMODEL, VDD, run_spice
from diffpair import TAIL_LENGTH
from make_table import ROOM, VCM
from sizing import KT4, LOWEST, SLOPE

# For each tool: the input source, and which parts belong together
GROUPS = {
    "size": ("Vin", {"Transistor": ["m1"], "Resistor": ["rd"]}),
    "pair": ("Vd", {"Pair": ["m1", "m2"], "Mirror": ["m3", "m4"], "Tail": ["m5", "m6"]}),
    "opamp": ("Vin", {"Pair": ["m1", "m2"], "Mirror": ["m3", "m4"], "Tail": ["m5", "m8"],
                      "Second stage": ["m6", "m7", "rz"]}),
    "folded": ("Vin", {"Pair": ["m1", "m2"], "PMOS sources": ["m3", "m4", "m13"],
                       "NMOS mirror": ["m10", "m11"],
                       "Cascodes": ["m6", "m7", "m8", "m9", "m14", "m15"], "Tail": ["m5", "m12"]}),
    "filter": ("Vin", {"Resistors": ["r1", "r2"], "Op-amp’s pair": ["m1", "m2"],
                       "Op-amp’s mirror": ["m3", "m4"],
                       "Rest of the op-amp": ["m5", "m6", "m7", "m8", "rz"]})}
GROUPS["chain"] = ("Vin", {"Resistors": ["r1", "r2"], "Op-amps’ pairs": ["m1", "m2"],
                           "Op-amps’ mirrors": ["m3", "m4"],
                           "Rest of the op-amps": ["m5", "m6", "m7", "m8", "rz"]})
# The parts of a cascode op-amp, when a filter has that one
CASCODE_PARTS = {"pair": ["m1", "m2"], "mirror": ["m10", "m11"],
                 "Rest": ["m3", "m4", "m5", "m6", "m7", "m8", "m9", "m12", "m13", "m14", "m15"]}
PMOS = {"m3", "m4"}                         # and m6 in the op-amp


def circuit(tool, d, load_c):
    """The netlist, and the prefix of the names of parts inside the op-amp."""
    if tool == "size":
        return f"""{MODEL}
Vdd vdd 0 {VDD}
Vin in 0 dc {d["vgs"]:.6g} ac 1
RD vdd out {d["rd"]:.6g}
CL out 0 {load_c:.6g}
XM1 out in 0 0 {NFET} w={d["each"]:.6g} l={d["length"]} m={d["copies"]}""", ""
    if tool == "pair":
        return diffpair.circuit(d, load_c), ""
    if tool == "opamp":                     # with the loop open, as in opamp.simulate()
        return f"""{opamp.circuit(d)}
Vin in 0 dc {VCM} ac 1
Xopen in back out vdd ref opamp
CL out 0 {load_c:.6g}
Lback out back 1e12
Cback back 0 1""", "xopen."
    if tool == "folded":
        return folded.open_loop(d, load_c), "xopen."
    maker = lowpass if tool == "filter" else cascade
    return f"{maker.circuit(d, load_c)}\nVin in 0 dc {VCM} ac 1", "xamp."


def groups_of(tool, d):
    """The input source, and the groups of parts for this design."""
    source, groups = GROUPS[tool]
    if d.get("amp") == "folded":
        groups = {name: next((parts for word, parts in CASCODE_PARTS.items() if word in name),
                             parts) for name, parts in groups.items()}
    return source, groups


def cascode_name(part, inside, outside):
    """What ngspice calls a transistor of a cascode op-amp. m12 to m15 are outside it."""
    kind = dict(folded.INSIDE, m12=NFET, m13=PFET, m14=PFET, m15=NFET)[part]
    where = f"x{part}{outside}" if int(part[1:]) > 11 else f"{inside}x{part}"
    return f"onoise.m.{where}.m{kind}"


def simulate(tool, d, load_c, top):
    """[frequency, total, one column for each group] in V^2/Hz, and the flicker part."""
    source, groups = groups_of(tool, d)
    lines, inside = circuit(tool, d, load_c)
    columns = ["onoise_spectrum", "inoise_spectrum"]
    stages = len(d["stages"]) if tool == "chain" else 1
    for part, n in ((p, n) for parts in groups.values() for n in range(1, stages + 1)
                    for p in parts):
        if tool == "chain":
            columns += chain_columns(part, n, d["amp"])
        elif part.startswith("r"):
            columns.append(f"onoise_r.{inside}rz" if part == "rz" else f"onoise_{part}")
        elif "folded" in (tool, d.get("amp")):
            name = cascode_name(part, inside, "")
            columns += [name, f"{name}.1overf"]
        else:
            device = PFET if part in PMOS or (part == "m6" and inside) else NFET
            where = "" if part == "m8" else inside
            columns += [f"onoise.m.{where}x{part}.m{device}",
                        f"onoise.m.{where}x{part}.m{device}.1overf"]
    text = f"""* Noise
{lines}
.control
set wr_singlescale
noise v({f"out{stages}" if tool == "chain" else "out"}) {source} dec 10 1 {top:.6g} 1
setplot noise1
wrdata noise.txt {" ".join(columns)}
quit
.endc
.end
"""
    rows = run_spice("noise", text, ["noise.txt"])[0]
    spectrum, flicker = [], []
    for f, out, at_input, *rest in rows:
        scale = 1.0 if tool in ("filter", "chain") else (at_input / out) ** 2
        values, sums, slow = iter(rest), [], 0.0
        for parts in groups.values():
            total = 0.0
            for part in parts * stages:
                total += next(values) ** 2
                if part.startswith("m"):
                    slow += next(values) ** 2
            sums.append(total * scale)
        spectrum.append([f, out * out * scale, *sums])
        flicker.append(slow * scale)
    return spectrum, flicker


def chain_columns(part, n, amp):
    """The names of one part of stage n in ngspice's results."""
    if part in ("r1", "r2"):
        return [f"onoise_r{n}{'ab'[int(part[1]) - 1]}"]
    if part == "rz":
        return [f"onoise_r.xamp{n}.rz"]
    if amp == "folded":
        name = cascode_name(part, f"xamp{n}.", f"_{n}")
        return [name, f"{name}.1overf"]
    device = PFET if part in PMOS or part == "m6" else NFET
    name = f"xm8_{n}" if part == "m8" else f"xamp{n}.x{part}"
    return [f"onoise.m.{name}.m{device}", f"onoise.m.{name}.m{device}.1overf"]


# --------------------------------------------------------------------- by hand

def measure(transistors):
    """Simulate each transistor alone, and state its noise as a voltage at its gate.

    `transistors` maps a name to (device, size, length, drain, gate and source voltage).
    Returns gm, the thermal noise in V^2/Hz, and the flicker noise in V^2/Hz at 1 Hz.
    """
    lines, control, outputs = [], [], []
    for n, (device, size, length, drain, gate, source) in enumerate(transistors.values()):
        body = VDD if device == PFET else 0
        name = f"m.xm{n}.m{device}"
        lines.append(f"""Vd{n} d{n} 0 {drain:.6g}
Vg{n} g{n} 0 {gate:.6g} ac 1
Vs{n} s{n} 0 {source:.6g}
Vb{n} b{n} 0 {body}
XM{n} d{n} g{n} s{n} b{n} {device} w={size["each"]:.6g} l={length} m={size["copies"]}
H{n} out{n} 0 Vd{n} 1""")
        control.append(f"""noise v(out{n}) Vg{n} dec 1 1 10 1
setplot noise{2 * n + 1}
wrdata alone_{n}.txt onoise_spectrum inoise_spectrum onoise.{name}.id onoise.{name}.1overf""")
        outputs.append(f"alone_{n}.txt")
    text = "\n".join(["* Each transistor alone", MODEL, PMODEL, *lines, ".control",
                      "set wr_singlescale", *control, "quit", ".endc", ".end", ""])
    found = {}
    for (name, t), rows in zip(transistors.items(), run_spice("alone", text, outputs)):
        gm = rows[0][1] / rows[0][2]
        found[name] = {"gm": gm, "thermal": (rows[0][3] / gm) ** 2,
                       "flicker": (rows[0][4] / gm) ** 2, "slope": SLOPE[t[0]]}
    return found


def by_hand(tool, d):
    """The numbers for the hand calculation, and the noise density they give at `f`."""
    if tool == "size":
        alone = measure({"transistor": (NFET, d, d["length"], VDD / 2, d["vgs"], 0)})
        resistor = KT4 / d["rd"] / alone["transistor"]["gm"] ** 2
        return {**alone, "resistor": resistor}, \
            lambda f: at_gate(alone["transistor"], f) + resistor
    if tool == "chain":
        return chain_by_hand(d)
    if tool == "folded":
        gates = {"source": d["source"]["vgs"], "mirror": d["mirror"]["vgs"]}
        alone = measure({
            "pair": (NFET, d["pair"], d["length"], VDD - ROOM, VCM, d["tail_voltage"]),
            "source": (PFET, d["source"], d["source"]["length"], VDD - ROOM,
                       VDD - gates["source"], VDD),
            "mirror": (NFET, d["mirror"], d["mirror"]["length"], ROOM, gates["mirror"], 0)})
        ratios = {name: alone[name]["gm"] / alone["pair"]["gm"] for name in gates}
        return {**alone, "ratios": ratios}, lambda f: 2 * at_gate(alone["pair"], f) + sum(
            2 * ratio ** 2 * at_gate(alone[name], f) for name, ratio in ratios.items())
    if tool in ("pair", "opamp"):
        low, vgs = d["tail_voltage"], d["mirror"]["vgs"]
        alone = measure({
            "pair": (NFET, d["pair"], d["length"], VDD - vgs, VCM, low),
            "mirror": (PFET, d["mirror"], d["mirror"]["length"], VDD - vgs, VDD - vgs, VDD)})
        ratio = alone["mirror"]["gm"] / alone["pair"]["gm"]
        return {**alone, "ratio": ratio}, lambda f: (
            2 * at_gate(alone["pair"], f) + 2 * ratio ** 2 * at_gate(alone["mirror"], f))
    alone, amplifier = by_hand(d["amp"], d["opamp"])
    resistor = KT4 * d["r"]

    def output(f):
        """Each source goes to the output in its own way. The filter only weakens the
        noise of the resistors. The op-amp's own noise gets through up to its speed."""
        s = 2j * math.pi * f
        a, b = s * d["r"] * d["c1"], s * d["r"] * d["c2"]
        bottom = 1 + 2 * b + a * b
        if d["amp"] == "folded":
            stage = {**d, "r1": d["r"], "r2": d["r"]}
            through = cascade.paths(f, "low", stage, *cascade.follows(
                f, "low", stage, d["opamp_speed"], d["opamp"]["gain"],
                (d["opamp_load"], lambda f: 2j * math.pi * f * (d["opamp_load"] - d["c1"]))))[3]
        else:
            through = 1 / (bottom / (1 + 2 * b + a + a * b) + 1j * f / d["opamp"]["speed"])
        return (resistor * (1 + abs(1 + a) ** 2) / abs(bottom) ** 2
                + amplifier(f) * abs(through) ** 2)

    return {**alone, "resistors": 2 * resistor}, output


def chain_by_hand(d):
    """Each stage's noise at its own output, and then through all the stages after it."""
    amps = [by_hand(d["amp"], stage["opamp"])[1] for stage in d["stages"]]
    driven = [None] * len(amps)
    if d["amp"] == "folded":
        wanted = [(s["way"], s["f0"], s["q"]) for s in d["stages"]]
        last = d["stages"][-1]
        own = last["opamp_load"] - last["hold"] - last["c1"]        # the load of the filter
        driven = [(s["opamp_load"], lambda f, s=s, after=after:
                   after(f) + 2j * math.pi * f * s["hold"])
                  for s, (_, after) in zip(d["stages"], cascade.loads(wanted, last["c2"], own))]

    def output(f):
        total = 0.0
        for stage, amplifier, drives in zip(d["stages"], amps, driven):
            follow = ((1 / (1 + 1j * f / stage["opamp"]["speed"]),) if drives is None else
                      cascade.follows(f, stage["way"], stage, stage["opamp_speed"],
                                      stage["opamp"]["gain"], drives))
            signal, first, second, opamp_in = cascade.paths(f, stage["way"], stage, *follow)
            # R2 of a low-pass stage sits between the two inner nodes
            other = first - second if stage["way"] == "low" else second
            total = (total * abs(signal) ** 2 + KT4 / stage["r1"] * abs(first) ** 2
                     + KT4 / stage["r2"] * abs(other) ** 2
                     + amplifier(f) * abs(opamp_in) ** 2)
        return total

    return {}, output


def at_gate(t, f):
    return t["thermal"] + t["flicker"] / f ** t["slope"]


# ----------------------------------------------------------------- adding it up

def add_up(points, low, high):
    """The area under [frequency, V^2/Hz] between two frequencies, in V^2.

    Between two points the density is taken as a straight line on log scales.
    """
    total = 0.0
    for (f1, a1), (f2, a2) in zip(points, points[1:]):
        if a1 <= 0 or a2 <= 0 or f2 <= low or f1 >= high:
            continue
        slope = math.log(a2 / a1) / math.log(f2 / f1)
        start, end = max(f1, low), min(f2, high)
        if abs(slope + 1) < 1e-6:
            total += a1 * f1 * math.log(end / start)
        else:
            total += a1 * f1 / (slope + 1) * ((end / f1) ** (slope + 1)
                                              - (start / f1) ** (slope + 1))
    return total


def check(tool, d, load):
    """Everything the page shows. `load` is in pF."""
    # The filter's own output decides what counts. For the others, stop where the gain ends.
    high = {"size": "bandwidth", "pair": "speed", "opamp": "speed", "folded": "speed",
            "filter": "cutoff",
            "chain": "upper" if d.get("kind") == "band" else "cutoff"}[tool]
    high = d[high] * (100 if tool in ("filter", "chain") else 1)
    spectrum, flicker = simulate(tool, d, load * 1e-12, high * 1.3)
    numbers, density = by_hand(tool, d)
    column = [row[0] for row in spectrum]
    hand = [density(f) for f in column]

    def rms(values):
        return math.sqrt(add_up(list(zip(column, values)), LOWEST, high))

    total = rms([row[1] for row in spectrum])
    slow = rms(flicker)
    return {"spectrum": [[f, math.sqrt(row[1]), math.sqrt(h)] for f, row, h in
                         zip(column, spectrum, hand)],
            "shares": {name: (rms([row[2 + n] for row in spectrum]) / total) ** 2
                       for n, name in enumerate(GROUPS[tool][1])},
            "band": [LOWEST, high], "total": total, "hand_total": rms(hand),
            "flicker_share": (slow / total) ** 2,
            # the frequency where thermal noise takes over, if it does
            "corner": next((f for f, row, s in zip(column, spectrum, flicker)
                            if s < row[1] / 2), None),
            "hand": numbers}


# ---------------------------------------------------------- staying within a limit

TRIES = 6
CLOSER = 0.985                              # aim a little below the limit when it was missed
LARGEST_CAP = 100                           # pF, as the filter pages accept


def within(tool, run, limit):
    """run(), but only for designs whose simulated noise stays within `limit`, in uV.

    The result has the last check() in "heard". Without a design, "best_noise" is the least
    noise that was possible, in volts, and "quiet_load" a load in pF that would do.
    """
    if tool in ("filter", "chain"):
        return lambda *values, **extra: larger_capacitors(tool, run, limit, list(values))

    def quieter(*values, **extra):
        result = try_it(*values, **extra)
        if tool != "opamp" and result.get("best_noise"):    # say which load would do
            found, load = result, values[2]
            for _ in range(3):
                load = float(f"{load * (found['best_noise'] * 1e6 / limit) ** 2 * 1.05:.2g}")
                if load > 1000:
                    break
                found = try_it(*values[:2], load, *values[3:], **extra)
                if found.get("chosen"):
                    result["quiet_load"] = load
                if not found.get("best_noise"):
                    break
        return result

    def try_it(*values, **extra):
        """The calculators estimate the noise by hand. Where the simulation finds more, ask
        them for less."""
        aim, best = limit, None
        for _ in range(TRIES):
            result = run(*values, noise=aim, **extra)
            if not result.get("chosen"):
                break
            result["heard"] = check(tool, result["chosen"], values[2])
            total = result["heard"]["total"] * 1e6
            if total <= limit:
                return result
            best = min(best or total, total)
            aim *= CLOSER * limit / total
        if best:
            return {"designs": [], "best_gain": None, "best_offset": None,
                    "best_noise": best / 1e6}
        if not result.get("best_noise") and run(*values, **extra).get("chosen"):
            result["too_loud"] = True               # only the noise limit stands in the way
        return result

    return quieter


def larger_capacitors(tool, run, limit, values):
    """The noise of the resistors falls with the square root of the capacitors, because larger
    capacitors go with smaller resistors. The op-amps get a limit of their own."""
    where = {"filter": 2, "chain": 6}[tool]
    asked = cap = values[where]
    aim = math.inf                                  # uV, for each op-amp
    for tries in range(TRIES):
        if cap > LARGEST_CAP:
            break
        values[where] = cap
        result = run(*values, noise=aim)
        if not result.get("chosen"):
            if tries == 0:
                return result                       # the limit has nothing to do with it
            break
        found = result["heard"] = check(tool, result["chosen"], values[where + 1])
        total = found["total"] * 1e6
        if total <= limit:
            return {**result, "cap": cap, "opamp_noise": aim if aim < math.inf else None}
        # Give each half of what is allowed (as squares), or more if the other needs less
        allowed = (CLOSER * limit) ** 2
        passive = found["shares"]["Resistors"] * total ** 2
        active = total ** 2 - passive
        most = max(allowed / 2, allowed - active)
        if passive > most:
            cap = float(f"{cap * passive / most:.3g}")
        most = max(allowed / 2, allowed - passive)
        if active > most:
            stages = result["chosen"].get("stages", [result["chosen"]])
            loudest = max(s["opamp"]["noise"] for s in stages) * 1e6
            aim = min(aim, loudest) * math.sqrt(most / active)
    return {"chosen": None, "quiet_cap": cap if cap > asked else None}


def main():
    d = diffpair.run_pair(40, 10, 1, 15)["chosen"]
    found = check("pair", d, 1)
    print("Differential pair, starting design. Noise at the input:")
    print(f"  {'Frequency':>12}{'By hand':>12}{'Simulated':>12}   uV per root hertz")
    for f, simulated, hand in found["spectrum"][::10]:
        print(f"  {f:12.0f}{hand * 1e6:12.3f}{simulated * 1e6:12.3f}")
    low, high = found["band"]
    print(f"  From {low} Hz to {high / 1e6:.3g} MHz, it adds up to {found['total'] * 1e6:.0f} uV. "
          f"By hand: {found['hand_total'] * 1e6:.0f} uV.")
    for name, share in found["shares"].items():
        print(f"  {name}: {share * 100:.1f}%")


if __name__ == "__main__":
    main()
