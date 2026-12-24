"""Step 15: design a bandgap voltage reference, a voltage that hardly changes with heat.

    python reference.py --supply 20 --random 3 --load 5

A diode-connected bipolar transistor has about 0.7 V across it, and that falls by almost
2 mV for each degree. Two of them that carry the same current, one much larger than the
other, differ by a voltage that rises with temperature. Add enough of the second to the
first and the changes cancel. The sum is always close to 1.2 V, the bandgap of silicon.

                vref ----+----------+
                         R2         R2         The op-amp makes the voltages at a and b
                         |          |          equal, so both sides carry the same
                         a          b          current, and all of the difference
                         |          R1         between Q1 and Q2 is across R1.
                         Q1         |
                         |          Q2 (several in parallel)
                        ground     ground

The choices, in order:
    supply current   is shared out by fixed ratios, and sets every resistor
    R1               the difference between Q1 and Q2, divided by the current
    R2               what makes the voltage come out the same when cold and when hot
    op-amp           its offset is added 12 times over, so the random error decides its size
    capacitor        keeps the feedback steady with the load that is asked for
"""

import argparse
import math
import sys

from amplifier import MODEL, NFET, PFET, PMODEL, VDD, SpiceError, corner, run_spice
from diffpair import (MARGIN, SIGMAS, fit_width, operating_point, phase_margin,
                      round_up)
from sizing import table

PNP = "sky130_fd_pr__pnp_05v5_W3p40L3p40"
PNP_MODEL = '.include "../models/sky130_fd_pr__pnp_05v5__tt.corner.spice"'
PNP_AREA = 5.17 ** 2            # um^2 of one PNP, with the well around it
COUNTS = (8, 15, 24)            # Q2. With Q1 in the middle these fill a neat square
ROOM_TEMPERATURE = 27
ZERO = 273.15                   # 0 degrees Celsius, in kelvin
COLD, HOT = -40, 125

# How the supply current is shared, in tenths
BIAS, TAIL, OUTPUT = 1, 2, 7    # M8, M5 and M7
BRANCHES = 4                    # of the 7, both sides together. M6 gets the other 3.
SOURCE_LENGTH = 2               # um, for M5, M7 and M8
SOURCE_GMID = 11
PAIR_GMIDS = (10, 12, 14, 16, 18, 20, 22)
MIRROR_GMIDS = (8, 10, 12, 14, 16, 18, 20)
SLOWER = 4                      # how far the loop's speed stays below what delays it
SMALLEST_CAP = 0.3e-12
LOOP_GAIN = 25                  # at least this much, so that errors shrink enough
TAPS = (0, 0.1, 0.2, 0.3, 0.4)  # how far up R2 the op-amp listens
TAIL_ROOM = 0.15                # V, across the tail when it is cold
COLDER = 0.18                   # V, how much more gate voltage the pair needs when it is cold
                                # and slow. Measured, like the next one.
SLOW = 0.05                     # V, how much more a slow NMOS transistor needs


# ---------------------------------------------------- 1. measure the PNPs

def measure_pnp(count, current):
    """[temperature, voltage of Q1, how much less Q2 has], with a current that rises
    with temperature, as it does in the circuit."""
    rows = run_spice("pnp", f"""* One PNP next to {count} in parallel
{PNP_MODEL}
B1 0 one I = {current:.6g}*(temper+{ZERO})/{ROOM_TEMPERATURE + ZERO}
B2 0 many I = {current:.6g}*(temper+{ZERO})/{ROOM_TEMPERATURE + ZERO}
XQ1 0 0 one 0 {PNP}
XQ2 0 0 many 0 {PNP} m={count}
.control
set wr_singlescale
dc temp {COLD} {HOT} 5
wrdata pnp.txt v(one) v(many)
quit
.endc
.end
""", ["pnp.txt"])[0]
    return [[t, one, one - many] for t, one, many in rows]


def at_room(rows, column):
    """Between the two nearest temperatures."""
    before, after = next((a, b) for a, b in zip(rows, rows[1:]) if b[0] >= ROOM_TEMPERATURE)
    x = (ROOM_TEMPERATURE - before[0]) / (after[0] - before[0])
    return before[column] + x * (after[column] - before[column])


# ------------------------------------------------------------ 2. by hand

def resistors(count, current):
    """R1 and R2, and the reference voltage they should give at each temperature."""
    rows = measure_pnp(count, current)
    # R2/R1 makes the voltage equal at both ends of the range. In between it bulges a bit.
    ratio = (rows[0][1] - rows[-1][1]) / (rows[-1][2] - rows[0][2])
    r1 = at_room(rows, 2) / current
    # How much of a change in vref comes back to each input of the op-amp
    slope = (ROOM_TEMPERATURE + ZERO) * 1.380649e-23 / 1.602177e-19 / current   # of a PNP
    at_a, at_b = slope / (slope + ratio * r1), (slope + r1) / (slope + (1 + ratio) * r1)
    curve = [[t, one, ratio * less, one + ratio * less] for t, one, less in rows]
    return {"r1": r1, "r2": ratio * r1, "ratio": ratio, "curve": curve,
            "vref": at_room(curve, 3), "vbe": at_room(rows, 1), "difference": at_room(rows, 2),
            "vbe_slope": (rows[-1][1] - rows[0][1]) / (HOT - COLD),
            "difference_slope": (rows[-1][2] - rows[0][2]) / (HOT - COLD),
            "drift": spread([row[3] for row in curve]),
            "at_a": at_a, "at_b": at_b, "times": 1 / (at_b - at_a), "pnp": slope}


def spread(values):
    return (max(values) - min(values)) / (sum(values) / len(values))


def sources(share):
    """M8, the PMOS that sets the current, as the unit that M5 and M7 are made of."""
    index = table("mirror")["lengths"].index(SOURCE_LENGTH)
    t = fit_width("mirror", index, share, "gmid", SOURCE_GMID)
    t = t and round_up("mirror", index, t, share)
    return t and {**t, "length": SOURCE_LENGTH}


def amplifiers(share):
    """Every op-amp input stage, with its offset. Each side carries one share."""
    def options(job, gmids):
        for n, length in enumerate(table(job)["lengths"]):
            for gmid in gmids:
                t = fit_width(job, n, share, "gmid", gmid)
                t = t and round_up(job, n, t, share)
                if t:
                    yield {**t, "length": length}

    pairs, mirrors = list(options("mirror", PAIR_GMIDS)), list(options("sink", MIRROR_GMIDS))
    for pair in pairs:
        # This table is for 125 degrees and fast PMOS transistors, when the voltage is lowest
        hot = operating_point("mirror_hot", table("mirror")["lengths"].index(pair["length"]),
                              pair["width"], "id", share)
        if not hot:
            continue
        for mirror in mirrors:
            ratio = mirror["gm"] / pair["gm"]
            yield {"pair": pair, "mirror": mirror, "hot_vgs": hot["vgs"], "hot_room": 2 / hot["gmid"],
                   "offset": math.sqrt(2 / pair["match"] + 2 * ratio ** 2 / mirror["match"]),
                   "area": 2 * pair["width"] * pair["length"]
                   + (2 + OUTPUT - BRANCHES) * mirror["width"] * mirror["length"]}


def many(t, copies):
    """A transistor made of several equal ones."""
    return {**t, **{k: t[k] * copies for k in
                    ("id", "gm", "gds", "cdd", "cgg", "copies", "width")}}


def opamp_gain(d, unit, r2):
    """Both stages. The resistors load the second one so much that it has little gain."""
    first = d["pair"]["gm"] / (d["pair"]["gds"] + d["mirror"]["gds"])
    drive = OUTPUT - BRANCHES
    return first * drive * d["mirror"]["gm"] / (
        drive * d["mirror"]["gds"] + OUTPUT * unit["gds"] + 2 / r2)


def lowest_tap(d, curve):
    """How far up R2 the op-amp has to listen, or None if no tap leaves it enough room.

    The PNPs' voltage falls when they get hot, and the pair's does too. Then too little is
    left for the pair above the mirror. Higher up R2 there is more voltage, and it falls less.
    """
    (_, cold, _, top_cold), (_, hot, _, top_hot) = curve[0], curve[-1]
    for tap in TAPS:
        low, high = hot + tap * (top_hot - hot), cold + tap * (top_cold - cold)
        if (low + d["hot_vgs"] - d["mirror"]["vgs"] - SLOW >= d["hot_room"]
                and high + d["pair"]["vgs"] + COLDER + TAIL_ROOM <= VDD):
            return tap
    return None


def size(supply, luck, load_c, count):
    """The smallest design whose random error stays within `luck`, a fraction of vref."""
    share = supply / 10
    branch = share * BRANCHES / 2
    hand, unit = resistors(count, branch), sources(share)
    if not unit:
        return None, None
    best, good = None, []
    for d in amplifiers(share):
        tap = lowest_tap(d, hand["curve"])
        if tap is None:
            continue
        # A tap makes the voltages at a and b look more alike, so an offset counts for more
        times = hand["times"] / (1 - tap)
        random = d["offset"] * times / hand["vref"]
        best = min(SIGMAS * random, best or 1)
        d = {**d, "tap": tap, "times": times, "random": random}
        if (SIGMAS * random * MARGIN <= luck
                and opamp_gain(d, unit, hand["r2"]) >= LOOP_GAIN * times):
            good.append(d)
    if not good:
        return None, best
    d = {**hand, **min(good, key=lambda d: d["area"])}
    pair, mirror = d["pair"], d["mirror"]
    driver = many(mirror, OUTPUT - BRANCHES)

    # What delays the feedback: the pair's gates behind the resistors, and the load
    below = d["r1"] + d["pnp"] + d["tap"] * d["r2"]
    at_b = 1 / (1 / ((1 - d["tap"]) * d["r2"]) + 1 / below)
    slowest = min(1 / (2 * math.pi * at_b * pair["cgg"]),
                  driver["gm"] / (2 * math.pi * (load_c + driver["cdd"])))
    speed = slowest / SLOWER
    cap = max(pair["gm"] / d["times"] / (2 * math.pi * speed), SMALLEST_CAP)
    gain = opamp_gain(d, unit, d["r2"])
    return {**d, "count": count, "branch": branch, "share": share, "unit": unit,
            "driver": driver, "cap": cap, "zero": 1 / driver["gm"], "load": load_c,
            "bias_r": (VDD - unit["vgs"]) / share, "opamp_gain": gain,
            "loop_gain": gain / d["times"],
            "speed": pair["gm"] / d["times"] / (2 * math.pi * cap),
            "supply_current": supply,
            "area": d["area"] + 10 * unit["width"] * SOURCE_LENGTH
            + (count + 1) * PNP_AREA}, best


# ------------------------------------------------------- 3. by simulation

# The starting circuit. At 0 V everything is balanced too, so the reference could stay
# there. While vref is low, M9 holds M11 on, which turns M6 off, and M7 lifts vref.
START_P = {"each": 0.42, "copies": 1}
START_N = {"each": 0.42, "copies": 1}
STARTS_FROM = 10e-6             # A, that one M11 can turn off
START_LENGTHS = {"m9": 8, "m10": 8, "m11": 1}


def many_starts(d):
    return {**START_N, "copies": max(1, math.ceil(TAIL * d["share"] / STARTS_FROM))}


def transistors(d):
    """{name: (nodes, kind, size, length)}"""
    pair, mirror, unit = d["pair"], d["mirror"], d["unit"]
    return {
        "m1": ("left inb tail tail", PFET, pair, pair["length"]),
        "m2": ("first ina tail tail", PFET, pair, pair["length"]),
        "m3": ("left left 0 0", NFET, mirror, mirror["length"]),
        "m4": ("first left 0 0", NFET, mirror, mirror["length"]),
        "m5": ("tail bias vdd vdd", PFET, many(unit, TAIL), SOURCE_LENGTH),
        "m6": ("vref first 0 0", NFET, d["driver"], mirror["length"]),
        "m7": ("vref bias vdd vdd", PFET, many(unit, OUTPUT), SOURCE_LENGTH),
        "m8": ("bias bias vdd vdd", PFET, unit, SOURCE_LENGTH),
        "m9": ("start vref vdd vdd", PFET, START_P, START_LENGTHS["m9"]),
        "m10": ("start vref 0 0", NFET, START_N, START_LENGTHS["m10"]),
        # it has to beat the whole tail current
        "m11": ("first start 0 0", NFET, many_starts(d), START_LENGTHS["m11"])}


def passives(d, tag="", top="vref"):
    """Everything but the MOS transistors. `tag` goes after each name and node."""
    t = tag
    return f"""R2a{t} {top}{t} ina{t} {d["r2"] * (1 - d["tap"]):.6g}
R2b{t} {top}{t} inb{t} {d["r2"] * (1 - d["tap"]):.6g}
R3a{t} ina{t} a{t} {max(d["r2"] * d["tap"], 1):.6g}
R3b{t} inb{t} b{t} {max(d["r2"] * d["tap"], 1):.6g}
R1{t} b{t} e{t} {d["r1"]:.6g}
XQ1{t} 0 0 a{t} 0 {PNP}
XQ2{t} 0 0 e{t} 0 {PNP} m={d["count"]}
RB{t} bias{t} 0 {d["bias_r"]:.6g}
RZ{t} vref{t} z{t} {d["zero"]:.6g}
CC{t} z{t} first{t} {d["cap"]:.6g}
CL{t} vref{t} 0 {d["load"]:.6g}"""


def circuit(d, extra="", top="vref"):
    """The models, and the reference as a subcircuit."""
    fets = "\n".join(f"X{name} {nodes} {kind} w={t['each']:.6g} l={length} m={t['copies']}"
                     for name, (nodes, kind, t, length) in transistors(d).items())
    return f"""{MODEL}
{PMODEL}
{PNP_MODEL}
.subckt reference vdd vref{extra}
{fets}
{passives(d, top=top)}
.ends"""


def switch_on_time(d):
    """Long enough for the supply to charge everything many times over."""
    return 15 * (d["load"] + d["cap"] + 8 * d["pair"]["cgg"]) * VDD / d["supply_current"]


def simulate(d, load_c=None):
    """Over temperature, over supply voltage, its feedback, and switching it on."""
    ramp = switch_on_time(d)
    side = d["r2"] + d["pnp"], d["r2"] + d["r1"] + d["pnp"]
    netlist = f"""* Bandgap reference
{circuit(d)}
{circuit(d, " top", "top").split(PNP_MODEL)[1].replace("reference", "opened")}
Vdd vdd 0 {VDD}
Vripple supply vdd dc 0 ac 1
Xref supply out reference
* The loop, open for signals only. Rside stands for the resistors it no longer drives.
Xopen vdd back top opened
Lopen back top 1e12
Vtest test 0 dc 0 ac 1 180
Copen test top 1
Rside back side {1 / (1 / side[0] + 1 / side[1]):.6g}
Cside side 0 1
* Switched on
Vwave wave 0 pulse(0 1 {ramp / 20:.6g} {ramp / 20:.6g} 1 1 2)
Bramp ramp 0 V = v(vdd)*v(wave)
Xramp ramp switched reference
.nodeset v(out)=1.2 v(top)=1.2 v(back)=1.2
.control
set wr_singlescale
save all @m.xref.xm11.m{NFET}[id] @m.xref.xm5.m{PFET}[vds] @m.xref.xm5.m{PFET}[vdsat] @m.xref.xm1.m{PFET}[vds]
op
wrdata ref_bias.txt v(out) i(Vripple) v(xref.a) v(xref.b) v(xref.first) v(xref.left) v(xref.tail) v(xref.start) @m.xref.xm11.m{NFET}[id] @m.xref.xm5.m{PFET}[vds] @m.xref.xm5.m{PFET}[vdsat] @m.xref.xm1.m{PFET}[vds]
dc Vdd 0 2 0.02
wrdata ref_supply.txt v(out)
dc temp {COLD} {HOT} 5
wrdata ref_heat.txt v(out)
ac dec 20 1 1g
wrdata ref_loop.txt vm(back) vp(back) vm(out)
* This has to come last: ngspice gets the PNPs wrong in a dc sweep after a tran
tran {ramp / 1000:.6g} {ramp:.6g}
wrdata ref_start.txt v(ramp) v(switched)
quit
.endc
.end
"""
    bias, loop, start, supply, heat = run_spice("reference", netlist, [
        "ref_bias.txt", "ref_loop.txt", "ref_start.txt", "ref_supply.txt", "ref_heat.txt"])
    row = bias[0][-12:]
    names = ("vout", "supply_current", "a", "b", "first", "left", "tail", "start", "starter",
             "tail_vds", "tail_vdsat", "pair_vds")
    points = [[f, a, p] for f, a, p, _ in loop]
    unity = corner([[f, a] for f, a, _ in points], 1)
    end = start[-1][2]
    late = [t for t, _, v in start if abs(v / end - 1) > 0.01]
    normal = [v for s, v in supply if VDD * 0.9 - 1e-6 <= s <= VDD * 1.1 + 1e-6]
    works = [s for s, v in supply if abs(v / row[0] - 1) > 0.01]
    return {**dict(zip(names, map(abs, row))), "loop_gain": points[0][1], "loop_speed": unity,
            "phase_margin": phase_margin(points, unity),
            "ripple": loop[0][3], "drift": spread([v for _, v in heat]),
            "line": spread(normal), "works": max(works, default=0) + 0.02,
            "started": end, "start_time": (late[-1] if late else 0) - ramp / 10,
            "highest": max(v for *_, v in start)}, \
        {"heat": heat, "supply": supply, "start": start,
         "ripple": [[f, r] for f, _, _, r in loop]}


def trim(d):
    """Change R2 a little, so that the simulated voltage is the same when cold and when hot.

    The op-amp's gain is limited, so its two inputs aren't quite equal, and what is left
    between them changes with temperature. Designers correct R2 for it, and so does this.
    """
    d = {**d, "hand_r2": d["r2"]}
    for _ in range(2):
        rows = run_spice("trim", f"""* Bandgap reference over temperature
{circuit(d)}
Vdd vdd 0 {VDD}
Xref vdd out reference
.nodeset v(out)=1.2
.control
set wr_singlescale
dc temp {COLD} {HOT} {HOT - COLD}
wrdata trim.txt v(out)
quit
.endc
.end
""", ["trim.txt"])[0]
        ratio = d["r2"] / d["r1"] + (rows[0][1] - rows[-1][1]) / (
            d["difference_slope"] * (HOT - COLD))
        d["r2"] = ratio * d["r1"]
    return d


# ----------------------------------------------------------------- the whole step

def check_targets(supply, luck, load, count):
    """Units: uA, percent, pF, and one of COUNTS."""
    if count not in COUNTS:
        return "Q2 can be made of 8, 15 or 24 transistors."
    if not all(math.isfinite(x) and x > 0 for x in (supply, luck, load)):
        return "Every value must be a number greater than zero."
    if not 2 <= supply <= 500:
        return "The supply current can be 2 to 500 µA."
    if not 0.2 <= luck <= 20:
        return "The random error can be 0.2 to 20%."
    if not 0.1 <= load <= 100:
        return "The load can be 0.1 to 100 pF."
    return None


def run_reference(supply, luck, load, count):
    """The whole of step 15. Units as in check_targets."""
    chosen, best = size(supply * 1e-6, luck / 100, load * 1e-12, int(count))
    if not chosen:
        return {"chosen": None, "best_random": best}
    chosen = trim(chosen)
    sim, curves = simulate(chosen)
    return {"chosen": chosen, "sim": sim, "curves": curves, "random": luck / 100}


def main():
    p = argparse.ArgumentParser(description="Design a bandgap voltage reference")
    p.add_argument("--supply", type=float, default=20, help="supply current, uA")
    p.add_argument("--random", type=float, default=5, help="largest random error, %%")
    p.add_argument("--load", type=float, default=5, help="load capacitor, pF")
    p.add_argument("--count", type=int, default=8, help="PNPs in Q2: 8, 15 or 24")
    a = p.parse_args()
    problem = check_targets(a.supply, a.random, a.load, a.count)
    if problem:
        p.error(problem)
    try:
        r = run_reference(a.supply, a.random, a.load, a.count)
    except SpiceError as error:
        sys.exit(str(error))
    if not r["chosen"]:
        sys.exit("No size works with that current." if r["best_random"] is None else
                 f"The smallest random error possible is about {r['best_random'] * 100 + 0.05:.3g}%.")
    d, sim = r["chosen"], r["sim"]
    print(f"  R1 {d['r1'] / 1e3:.4g} kohm, R2 {d['r2'] / 1e3:.4g} kohm, "
          f"tap at {d['tap']:.0%}, bias {d['bias_r'] / 1e3:.4g} kohm, capacitor {d['cap'] * 1e12:.3g} pF")
    for name in ("pair", "mirror", "unit"):
        print(f"  {name:8}{d[name]['width']:8.2f} / {d[name]['length']:g} um")
    print(f"  Voltage:       by hand {d['vref']:.4f}, simulated {sim['vout']:.4f} V")
    print(f"  -40 to 125 C:  by hand {d['drift'] * 100:.2f}%, simulated {sim['drift'] * 100:.2f}%")
    print(f"  Random error:  {SIGMAS * d['random'] * 100:.2f}% by hand, asked {a.random:g}%")
    print(f"  Loop gain {sim['loop_gain']:.0f}, phase margin {sim['phase_margin']:.0f} degrees, "
          f"supply current {sim['supply_current'] * 1e6:.3g} uA")
    print(f"  Works from {sim['works']:.2f} V, starts in {sim['start_time'] * 1e6:.3g} us")


if __name__ == "__main__":
    main()
