"""Sharper filters, and other kinds: chains of two-part stages.

    python cascade.py --kind low --shape butterworth --order 4 --cutoff 0.1

One stage of filter.py falls 100 times for every 10 times in frequency. To fall faster, put
stages in a row. They must not all be the same: each gets its own cutoff and Q, chosen so that
together they make a well-known shape:
    Butterworth  the flattest gain
    Bessel       the cleanest step, because it delays all slow signals equally
    Chebyshev    the sharpest corner, in return for gain that ripples by 0.5 dB (6%)

Swapping the resistors and capacitors of a stage turns it around, so it keeps the fast signals
and removes the slow ones: a high-pass filter. A high-pass and a low-pass in a row
make a band-pass.
"""

import argparse
import itertools
import math
import re
import sys

import opamp
from amplifier import VDD, SpiceError, run_spice
from filter import (AMPS, FASTEST, HOLDS, MOST_INPUT, OPAMP_GMID, OPAMP_MARGIN, SLOWEST_OPAMP,
                    STEP, TRIES, cascode, cascode_opamp, two_stage)
from make_table import VCM

KINDS = ("low", "high", "band")
SHAPES = ("butterworth", "bessel", "chebyshev")
RIPPLE = 0.5                    # dB
ORDERS = (2, 4, 6)
TOP = 10                        # a high-pass is checked up to this many times its cutoff
APART = 4                       # a band's edges must be this many times apart, or its
                                # two halves would bend each other's edges
MOST_Q = 3
OPAMP_GAINS = (1000, 300)       # try both, and use the one that needs the least current
MOST_GAIN = 3000                # for sharp stages, or when neither of those will do
SHARP = 1.5                     # Q
RESISTOR_LOAD = 2               # a resistor counts as the capacitor that takes twice its
                                # current at the op-amp's top speed
INPUT = 0.35                    # of the pair's gate capacitance is left when the op-amp follows
LOOSER = (1, 2)                 # shares of the error to try for each cascode op-amp
FAR = 1.5                       # times the allowed error is too far off to show
ROOM = {"opamp": 0.8, "folded": 0.95}   # of the allowed error to use at first
# (frequency, Q) of each stage of a Bessel filter whose gain is 71% at 1
BESSEL = {2: [(1.2720, 0.5774)], 4: [(1.4302, 0.5219), (1.6034, 0.8055)],
          6: [(1.6033, 0.5103), (1.6882, 0.6112), (1.9047, 1.0233)]}


# ---------------------------------------------------------------- the shapes

def low_stage(f, f0, q):
    """How much a perfect low-pass stage lets through."""
    x = f / f0
    return 1 / math.hypot(1 - x * x, x / q)


def shape_stages(shape, order):
    """(frequency, Q) of each low-pass stage, for a filter whose gain is 71% at 1."""
    if shape == "bessel":
        return BESSEL[order]
    angles = [math.pi * (2 * k + 1) / (2 * order) for k in range(order // 2)]
    if shape == "butterworth":
        return sorted(((1.0, 1 / (2 * math.sin(a))) for a in angles), key=lambda s: s[1])
    v = math.asinh(1 / math.sqrt(10 ** (RIPPLE / 10) - 1)) / order
    poles = [(math.sinh(v) * math.sin(a), math.cosh(v) * math.cos(a)) for a in angles]
    stages = [(math.hypot(*p), math.hypot(*p) / (2 * p[0])) for p in poles]
    low, high = 1.0, 3.0                                # find where the gain is 71%
    for _ in range(50):
        middle = (low + high) / 2
        through = math.prod(low_stage(middle, *s) for s in stages)
        low, high = (middle, high) if through > math.sqrt(0.5) else (low, middle)
    return sorted(((f0 / low, q) for f0, q in stages), key=lambda s: s[1])


def plan(kind, shape, order, cutoff, upper):
    """The stages of the whole filter, as [("low" or "high", frequency, Q)]."""
    stages = shape_stages(shape, order)
    lows = [("low", (upper if kind == "band" else cutoff) * f0, q) for f0, q in stages]
    highs = [("high", cutoff / f0, q) for f0, q in stages]      # the mirror image
    return {"low": lows, "high": highs, "band": highs + lows}[kind]


def ideal(f, stages):
    """How much a perfect filter lets through at frequency f."""
    return math.prod(low_stage(f, f0, q) if way == "low" else low_stage(f0 * f0 / f, f0, q)
                     for way, f0, q in stages)


def band(kind, cutoff, upper):
    """The frequencies that the filter should let through, as far as we check them."""
    return {"low": (cutoff / 100, cutoff), "high": (cutoff, cutoff * TOP),
            "band": (cutoff, upper)}[kind]


# ------------------------------------------------------------ the calculator

def parts(way, f0, q, cap):
    """The parts of one stage. A low-pass has equal resistors, a high-pass equal capacitors."""
    r = 1 / (2 * math.pi * f0 * cap)
    if way == "low":
        return {"r1": r / (2 * q), "r2": r / (2 * q), "c1": 4 * q * q * cap, "c2": cap}
    return {"r1": r / (2 * q), "r2": r * 2 * q, "c1": cap, "c2": cap}


def conducts(f, way, p):
    """What the parts of a stage conduct: from the input to the first inner node, from there
    to the second, from the output to the first, and from the second to ground."""
    s = 2j * math.pi * f
    if way == "low":
        return 1 / p["r1"], 1 / p["r2"], s * p["c1"], s * p["c2"]
    # In a low-pass stage the op-amp's input is part of C2. Here it only takes some signal away
    return s * p["c1"], s * p["c2"], 1 / p["r1"], 1 / p["r2"] + s * p.get("stray", 0)


def paths(f, way, p, follow, own=1):
    """What reaches a stage's output from its input, from a current into each of its two
    inner nodes, and from a voltage at the op-amp's input. `follow` is how well the op-amp
    copies its input: 1 if it is perfect. `own` is how much of that is its own work."""
    into, across, back, down = conducts(f, way, p)
    share = across / (across + down)
    first = into + back + across * (1 - share)              # all that hangs on node 1
    top = follow / (1 - follow * share * back / first)
    return (top * share * into / first, top * share / first,
            top * (own / (across + down) + share * share / first), top * own)


def follows(f, way, p, speed, gain, drives=None):
    """How well the stage's op-amp copies its input, and how much of that is its own work.
    `drives` is for a cascode op-amp: (the load that belongs to its speed, what comes next)."""
    if drives is None:
        return two_stage(f, speed, gain), 1
    _, across, back, down = conducts(f, way, p)
    rated, after = drives
    return cascode(f, speed, gain, rated, back, across / (across + down), after(f))


def with_opamp(f, way, p, speed, gain, drives=None):
    """What a stage lets through with an op-amp of limited speed and gain."""
    return abs(paths(f, way, p, *follows(f, way, p, speed, gain, drives))[0])


def takes(way, p):
    """What the input of a stage conducts, as a function of the frequency."""
    def after(f):
        into, across, back, down = conducts(f, way, p)
        share = across / (across + down)
        first = into + back + across * (1 - share)
        return into * (1 - into / (first - back * share))
    return after


def loads(stages, cap, load_c):
    """For cascode op-amps: what each of them drives, as follows() needs it."""
    found = []
    for n, (way, f0, q) in enumerate(stages):
        after = (takes(stages[n + 1][0], parts(*stages[n + 1], cap)) if n < len(stages) - 1
                 else lambda f: 2j * math.pi * f * load_c)
        found.append((parts(way, f0, q, cap)["c1"]
                      + (load_c if n == len(stages) - 1 else cap), after))
    return found


def spread(edges, count=25):
    low, high = edges
    return [low * (high / low) ** (n / (count - 1)) for n in range(count)]


def speed_needed(stage, p, edges, gain, allowed, drives=None):
    """The slowest op-amp that keeps this stage within `allowed` in the band, or None."""
    way, f0, q = stage
    points = spread(edges)
    perfect = [ideal(f, [stage]) for f in points]

    def good(speed):
        return all(abs(with_opamp(f, way, p, speed, gain, drives) / i - 1) <= allowed
                   for f, i in zip(points, perfect))

    slow, fast = f0, FASTEST * f0
    if not good(fast):
        return None
    for _ in range(18):
        middle = math.sqrt(slow * fast)
        slow, fast = (slow, middle) if good(middle) else (middle, fast)
    return max(fast, SLOWEST_OPAMP)


def shares(wanted, cap, edges, allowed, driven):
    """How much error each stage may have, so that the whole filter stays within `allowed`.

    Sharp stages are the hardest to keep accurate, so they get more, in proportion to Q. The
    shares can add up to more than the whole, because stages go wrong at different frequencies.
    """
    ps = [parts(*stage, cap) for stage in wanted]
    points = spread(edges)
    perfect = [ideal(f, wanted) for f in points]

    def good(k):
        speeds = [speed_needed(s, p, edges, MOST_GAIN, k * s[2], drives)
                  for s, p, drives in zip(wanted, ps, driven)]
        return None not in speeds and all(
            abs(math.prod(with_opamp(f, s[0], p, speed, MOST_GAIN, drives)
                          for s, p, speed, drives in zip(wanted, ps, speeds, driven)) / i - 1) <= allowed
            for f, i in zip(points, perfect))

    low = allowed / sum(q for _, _, q in wanted)            # sure to be enough
    high = allowed / max(q for _, _, q in wanted)
    for _ in range(6):
        middle = (low + high) / 2
        low, high = (middle, high) if good(middle) else (low, middle)
    return [low * q for _, _, q in wanted]


def around(way, p, after):
    """What the parts around a cascode op-amp conduct, as filter.stable() needs it."""
    def at(f):
        into, across, back, down = conducts(f, way, p)
        share = across / (across + down)
        return back, into + back + across * (1 - share), share, after(f)
    return at


def with_cascode(stage, p, edges, gain, allowed, drives, noise):
    """The cascode op-amp for one stage, or None. It gets an extra capacitor at its output if
    it wouldn't be stable without one. Also returns the stage's gain at each frequency."""
    for hold in HOLDS:
        hold *= p["c1"]
        load = drives[0] + hold

        def after(f):
            return drives[1](f) + 2j * math.pi * f * hold

        speed = speed_needed(stage, p, edges, gain, allowed, (load, after))
        d = speed and cascode_opamp(gain, speed, load, noise, around(stage[0], p, after))
        if d:
            whole = {**p, "stray": INPUT * d["pair"]["cgg"] if stage[0] == "high" else 0}
            curve = [with_opamp(f, stage[0], whole, speed, gain, (load, after))
                     for f in spread(edges)]
            return {**whole, "opamp": d, "opamp_speed": speed, "opamp_gain": gain,
                    "opamp_load": load, "hold": hold}, curve
    return None


def all_with_cascodes(wanted, cap, edges, load_c, allowed, noise):
    """Every stage with a cascode op-amp, or None.

    A large op-amp follows better, but its input also takes more signal away from a high-pass
    stage. So there is a best size, and no fixed share of the error suits every stage. This
    tries a few op-amps for each stage and picks the mix that needs the least current. If
    none is accurate enough, it picks the most accurate one, unless that is far off.
    """
    driven = loads(wanted, cap, load_c)
    each = shares(wanted, cap, edges, allowed, driven)
    options = []
    for stage, share, drives in zip(wanted, each, driven):
        p = parts(*stage, cap)
        found = [with_cascode(stage, p, edges, gain, share * more, drives, noise)
                 for gain in OPAMP_GAINS for more in LOOSER]
        options.append([({"way": stage[0], "f0": stage[1], "q": stage[2], "input_c": 0.0,
                          "share": share, **part}, curve) for part, curve in filter(None, found)])
    perfect = [ideal(f, wanted) for f in spread(edges)]
    best, score = None, (FAR, 0)
    for mix in itertools.product(*options):
        current = sum(part["opamp"]["supply_current"] for part, _ in mix)
        off = max(abs(math.prod(gains) / i - 1)
                  for i, gains in zip(perfect, zip(*(curve for _, curve in mix)))) / allowed
        if (max(off, 1), current) < score:
            best, score = [part for part, _ in mix], (max(off, 1), current)
    return best


def design(kind, shape, order, cutoff, upper, cap, load_c, allowed, amp="opamp",
           noise=math.inf):
    """All stages, or None if one of them needs an op-amp that can't be made. SI units.
    `amp` is one of AMPS, and `noise` limits each op-amp's own noise."""
    wanted, edges = plan(kind, shape, order, cutoff, upper), band(kind, cutoff, upper)
    whole = {"kind": kind, "shape": shape, "order": order, "cutoff": cutoff, "upper": upper,
             "amp": amp}
    if amp == "folded":
        stages = all_with_cascodes(wanted, cap, edges, load_c, allowed, noise)
        return {**whole, "stages": stages} if stages else None
    each = shares(wanted, cap, edges, allowed, [None] * len(wanted))
    stages = []
    for n, stage in enumerate(wanted):
        way, f0, q = stage
        p = parts(way, f0, q, cap)
        after, resistor = load_c, math.inf          # what comes next: the load,
        if n < len(wanted) - 1:                     # or the next stage's first part
            then = wanted[n + 1]
            after = cap if then[0] == "high" else 0
            resistor = parts(*then, cap)["r1"] if then[0] == "low" else math.inf
        drives = after + (p["c1"] if way == "low" else 0) + 0.05e-12
        choices = []
        for gain in OPAMP_GAINS + (MOST_GAIN,):
            if gain == MOST_GAIN and choices and q < SHARP:
                continue
            speed = speed_needed(stage, p, edges, gain, each[n])
            if speed:
                # Current into a resistor needs a strong output, as a capacitor does
                load = drives + RESISTOR_LOAD / (2 * math.pi * speed * resistor)
                choices += [(d["supply_current"], d, speed, gain, load) for d in
                            opamp.size(gain, speed, OPAMP_MARGIN, load, OPAMP_GMID,
                                       noise=noise)[0][:1]]
        if not choices:
            return None
        _, chosen, speed, gain, load = min(choices, key=lambda c: c[0])
        stages.append({"way": way, "f0": f0, "q": q, **p, "input_c": 0.0,
                       "opamp": chosen, "opamp_speed": speed, "opamp_gain": gain, "share": each[n],
                       "opamp_load": load, "hold": 0.0})
    return {**whole, "stages": stages}


# ------------------------------------------------------------- the simulation

def circuit(d, load_c):
    """The netlist lines for everything but the input signal."""
    lines, shared, amp = [], None, AMPS[d["amp"]]
    for n, s in enumerate(d["stages"], 1):
        text = amp.circuit(s["opamp"])
        start, end = text.index(".subckt"), text.index("\nVdd ")
        shared = shared or text[:start] + f"Vdd vdd 0 {VDD}\nVmid mid 0 {VCM}"
        # The reference currents and their transistors: every stage has its own
        reference = re.sub(r"\b(I?ref|Irefp|refp|I?gatep|I?gaten)\b", rf"\g<1>{n}",
                           text[end + 1:].split("\n", 1)[1])
        lines += [text[start:end].replace(".subckt opamp", f".subckt opamp{n}"),
                  re.sub(r"^(Xm\d+)", rf"\g<1>_{n}", reference, flags=re.M)]
        into, out = "in" if n == 1 else f"out{n - 1}", f"out{n}"
        if s["way"] == "low":
            lines += [f"R{n}a {into} x{n} {s['r1']:.6g}", f"R{n}b x{n} y{n} {s['r2']:.6g}",
                      f"C{n}a x{n} {out} {s['c1']:.6g}",
                      f"C{n}b y{n} 0 {s['c2'] - s['input_c']:.6g}"]
        else:
            lines += [f"C{n}a {into} x{n} {s['c1']:.6g}", f"C{n}b x{n} y{n} {s['c2']:.6g}",
                      f"R{n}a x{n} {out} {s['r1']:.6g}", f"R{n}b y{n} mid {s['r2']:.6g}"]
        lines += [f"CH{n} {out} 0 {s['hold']:.6g}"] if s["hold"] else []
        lines += [f"Vamp{n} y{n} plus{n} 0",
                  f"Xamp{n} plus{n} {out} {out} " + " ".join(
            p if p == "vdd" else f"{p}{n}" for p in amp.PORTS.split())]
    return "\n".join([shared, *lines, f"CL out{len(d['stages'])} 0 {load_c:.6g}"])


def simulate(d, load_c):
    """Gain at each frequency, and the response to a step."""
    count, low = len(d["stages"]), d["cutoff"]
    high = d["upper"] if d["kind"] == "band" else low
    out = f"out{count}"
    long = {"low": 1 + 0.75 * count, "high": 2 + count, "band": 0}[d["kind"]] / low
    long = long or 3 / low
    inputs = " ".join(f"cin{n}" for n in range(1, count + 1))
    netlist = f"""* Filter with {count} stages
{circuit(d, load_c)}
Vin in 0 dc {VCM} ac 1 pulse({VCM - STEP / 2} {VCM + STEP / 2} {long / 10:.6g} {long / 2000:.6g} {long / 2000:.6g} 1 2)
.control
set wr_singlescale
op
wrdata chain_bias.txt v({out}) i(Vdd)
ac dec 40 {low / 100:.6g} {high * 1000:.6g}
wrdata chain_gain.txt vm({out})
""" + "".join(f"let cin{n} = im(i(Vamp{n}) / v(plus{n})) / (2 * pi * frequency)\n"
              for n in range(1, count + 1)) + f"""wrdata chain_input.txt {inputs}
tran {min(long / 500, 1 / high / 25):.6g} {long:.6g}
wrdata chain_step.txt v(in) v({out})
quit
.endc
.end
"""
    bias, gain, inputs, step = run_spice("chain", netlist, [
        "chain_bias.txt", "chain_gain.txt", "chain_input.txt", "chain_step.txt"])
    stages = [(s["way"], s["f0"], s["q"]) for s in d["stages"]]
    first, last = band(d["kind"], d["cutoff"], d["upper"])
    # The exact edges are rarely among the simulated points, so read between them
    checked = [f for f, _ in gain if first <= f <= last] + [first, last]
    error = max(abs(value_at(gain, f) / ideal(f, stages) - 1) for f in checked)
    centre = {"low": first, "high": last, "band": math.sqrt(first * last)}[d["kind"]]
    level = value_at(gain, centre) / math.sqrt(2)
    edges = [math.exp(math.log(f1) + math.log(level / a1) / math.log(a2 / a1) * math.log(f2 / f1))
             for (f1, a1), (f2, a2) in zip(gain, gain[1:]) if (a1 - level) * (a2 - level) < 0]
    sim = {"error": error, "gain": value_at(gain, centre), "vout": bias[0][-2],
           "supply_current": abs(bias[0][-1]) - sum(AMPS[d["amp"]].references(s["opamp"])
                                                    for s in d["stages"])}
    if d["kind"] != "low":
        sim["low_edge"] = max((f for f in edges if f < centre), default=math.nan)
    if d["kind"] != "high":
        sim["high_edge"] = min((f for f in edges if f > centre), default=math.nan)
    # How much still gets through at 10 times beyond the edge
    if d["kind"] != "low":
        sim["below"] = value_at(gain, d["cutoff"] / 10)
    if d["kind"] != "high":
        sim["above"] = value_at(gain, high * 10)
    if d["kind"] == "low":
        after = [v for t, _, v in step if t >= long / 10]
        sim["overshoot"] = max(0.0, max(after) - VCM - STEP / 2) / STEP
    near = [min(inputs, key=lambda row: abs(math.log(row[0] / s["f0"]))) for s in d["stages"]]
    columns = (len(near[0]) - 1) // count       # ngspice may write imaginary parts too
    return sim, gain, step[::max(1, len(step) // 500)], \
        [row[1 + n * columns] for n, row in enumerate(near)]


def value_at(points, f):
    for (f1, a1), (f2, a2) in zip(points, points[1:]):
        if f1 * (1 - 1e-5) <= f <= f2 * (1 + 1e-5):
            return a1 * (a2 / a1) ** (math.log(f / f1) / math.log(f2 / f1))
    return math.nan


# ----------------------------------------------------------------- the whole step

def check_targets(kind, shape, order, cutoff, upper, within, cap, load, amp=0):
    """Units: places in KINDS and SHAPES, none, MHz, MHz, percent, pF, pF, place in AMPS."""
    if kind not in (0, 1, 2) or shape not in (0, 1, 2) or order not in ORDERS:
        return "Choose one of the kinds, shapes and orders."
    if amp not in range(len(AMPS)):
        return "Choose one of the two op-amps."
    if not all(math.isfinite(x) and x > 0 for x in (cutoff, upper, within, cap, load)):
        return "Every value must be a number greater than zero."
    if not 0.001 <= cutoff <= 1000:
        return "The cutoff can be 0.001 to 1,000 MHz."
    if kind == 2 and not APART * cutoff <= upper <= 1000 * cutoff:
        return f"The upper edge must be {APART} to 1,000 times the lower one."
    if not (0.05 <= cap <= 100 and 0.001 <= load <= 1000):
        return "The capacitor can be 0.05 to 100 pF, and the load 0.001 to 1,000 pF."
    if not 1 <= within <= 30:
        return "The allowed error can be 1 to 30%."
    q = shape_stages(SHAPES[int(shape)], int(order))[-1][1]
    if q > MOST_Q:
        return (f"That shape needs a stage with a Q of {q:.1f}, and small errors in its parts "
                "would spoil it. Choose a lower order or another shape.")
    return None


def run_chain(kind, shape, order, cutoff, upper, within, cap, load, amp=0,
              noise=math.inf):
    """Design and simulate the whole filter. Units as in check_targets. `noise` is for each
    op-amp alone, in uV."""
    kind, shape, order = KINDS[int(kind)], SHAPES[int(shape)], int(order)
    low, high, c, load_c = cutoff * 1e6, upper * 1e6, cap * 1e-12, load * 1e-12
    target, amp = within / 100, list(AMPS)[int(amp)]
    allowed, best, worked, inputs = target * ROOM[amp], None, None, None
    for tries in range(1, TRIES + 1):
        d = design(kind, shape, order, low, high, c, load_c, allowed,
                   amp, noise / 1e6)
        if d is None:
            if worked is None:
                break
            allowed = (allowed + worked) / 2            # too strict: go halfway back
            continue
        worked = allowed
        for _ in range(3):                  # the op-amps' inputs are part of the capacitors
            for n, s in enumerate(d["stages"]):
                if inputs and s["way"] == "low":
                    s["input_c"] = min(max(inputs[n], 0.0), MOST_INPUT * c)
            sim, gain, step, inputs = simulate(d, load_c)
            if all(s["way"] == "high" or abs(i - s["input_c"]) < 0.005 * c
                   for i, s in zip(inputs, d["stages"])):
                break
        if best is None or sim["error"] < best["sim"]["error"]:
            best = {"chosen": d, "sim": sim, "gain": gain, "step": step, "tries": tries}
        if sim["error"] <= target:
            break
        allowed *= 0.9 * target / sim["error"]
    if best is None:
        return {"chosen": None}
    stages = [(s["way"], s["f0"], s["q"]) for s in best["chosen"]["stages"]]
    best["ideal"] = [ideal(f, stages) for f, _ in best["gain"]]
    best["within"] = target
    d, beyond = best["chosen"], {}                          # what a perfect filter does
    if d["kind"] != "low":
        beyond.update(low_edge=low, below=ideal(low / 10, stages))
    if d["kind"] != "high":
        edge = high if d["kind"] == "band" else low
        beyond.update(high_edge=edge, above=ideal(edge * 10, stages))
    best["perfect"] = beyond
    return best


def main():
    parser = argparse.ArgumentParser(description="Design a filter made of several stages.")
    parser.add_argument("--kind", choices=KINDS, default="low")
    parser.add_argument("--shape", choices=SHAPES, default="butterworth")
    parser.add_argument("--order", type=int, choices=ORDERS, default=4)
    parser.add_argument("--cutoff", type=float, default=0.1, help="MHz (lower edge of a band)")
    parser.add_argument("--upper", type=float, default=1, help="MHz, upper edge of a band")
    parser.add_argument("--within", type=float, default=5, help="largest gain error, percent")
    parser.add_argument("--cap", type=float, default=1, help="pF, the smallest capacitor")
    parser.add_argument("--load", type=float, default=1, help="pF")
    parser.add_argument("--amp", choices=AMPS, default="opamp",
                        help="two-stage or folded-cascode")
    a = parser.parse_args()
    asked = (KINDS.index(a.kind), SHAPES.index(a.shape), a.order, a.cutoff, a.upper, a.within,
             a.cap, a.load, list(AMPS).index(a.amp))
    problem = check_targets(*asked)
    if problem:
        parser.error(problem)
    try:
        r = run_chain(*asked)
    except SpiceError as error:
        sys.exit(str(error))
    if not r["chosen"]:
        sys.exit("No op-amp is fast enough. Lower the cutoff, the order or the accuracy.")
    print("Stage      Frequency, kHz      Q     R1, kohm  R2, kohm   C1, pF  C2, pF  "
          "Op-amp speed, MHz")
    for n, s in enumerate(r["chosen"]["stages"], 1):
        print(f"{n} {s['way']:9}{s['f0'] / 1e3:12.4g}{s['q']:9.3f}{s['r1'] / 1e3:13.4g}"
              f"{s['r2'] / 1e3:10.4g}{s['c1'] * 1e12:9.3g}{s['c2'] * 1e12:8.3g}"
              f"{s['opamp_speed'] / 1e6:12.3g}")
    s = r["sim"]
    print(f"\nLargest gain error in the band: {s['error']:.1%} (allowed {a.within:g}%)")
    for key, label in (("low_edge", "Lower edge"), ("high_edge", "Upper edge")):
        if key in s:
            print(f"{label}: {s[key] / 1e3:.4g} kHz")
    print(f"Supply current: {s['supply_current'] * 1e6:.3g} uA")


if __name__ == "__main__":
    main()
