"""Step 4a: size a differential pair, the input stage of most op-amps.

    python diffpair.py --gain 40 --speed 10 --load 1

Five transistors. Two matched NMOS transistors (the pair) share one tail current. Two
PMOS transistors (the mirror) copy the current of the left side onto the right side, so
the single output carries the difference between the inputs. The fifth sets the tail
current, by copying a reference current through a sixth transistor of the same size.

The choices, in order:
    gm/ID      yours to pick: high saves current, low saves area
    speed      decides gm, and so the current
    gain       decides the length, because longer transistors leak less signal current
    voltages   decide the mirror and tail widths, so every transistor has room to work
"""

import argparse
import math
import sys

from amplifier import (MODEL, NFET, PFET, PMODEL, VDD, SpiceError, corner,
                       run_spice)
from make_table import PAIR_DRAIN, VCM
from sizing import MAX_WIDTH, split, table, transistor

MIRROR_LEAD = 2                 # the mirror must be at least this much faster than the
                                # target, or it wastes current and turns the phase
MIRROR_VSG = VDD - PAIR_DRAIN   # leaves the pair's drains where its table was made
TAIL_LENGTH = 1                 # um
TAIL_GMID = 13                  # low enough to be a good current source, high enough
                                # to work with only about 0.3 V across it
MARGIN = 1.07                   # aim 7% high: the tail runs a little under its
                                # reference, and we read between table entries


# -------------------------------------------------------- reading the tables

def operating_point(job, length_index, width, key, value):
    """One transistor's numbers where `key` ("id", "gmid" or "vgs") equals `value`."""
    copies, each = split(width)
    data = transistor(length_index, each, job)
    vgs = table(job)["vgs"]
    if key == "id":
        scale = [math.log(copies * i) for i in data["id"]]
        value = math.log(value)
    elif key == "gmid":
        scale = [-gm / i for gm, i in zip(data["gm"], data["id"])]
        value = -value
    else:
        scale = vgs
    for n in range(len(vgs) - 1, 0, -1):            # from strong drive downwards
        if scale[n - 1] <= value <= scale[n]:
            x = (value - scale[n - 1]) / (scale[n] - scale[n - 1])
            break
    else:
        return None
    point = {k: copies * column[n - 1] * (column[n] / column[n - 1]) ** x
             for k, column in data.items()}
    point.update(vgs=vgs[n - 1] + x * (vgs[n] - vgs[n - 1]), gmid=point["gm"] / point["id"],
                 width=width, copies=copies, each=each)
    return point


def fit_width(job, length_index, current, key, value):
    """The transistor that carries `current` with `key` at `value`.

    Current per um changes slowly with width, so a few corrections are enough. If that
    needs less than the narrowest transistor, use the narrowest one at this current.
    """
    narrowest = table(job)["widths"][0]
    width = 5.0
    for _ in range(12):
        point = operating_point(job, length_index, width, key, value)
        if point is None:
            return None
        better = width * current / point["id"]
        if better > MAX_WIDTH:
            return None
        if better < narrowest:
            return operating_point(job, length_index, narrowest, "id", current)
        if abs(better / width - 1) < 1e-4:
            break
        width = better
    return point


def round_up(job, length_index, point, current):
    """Widths are drawn in steps of 0.01 um."""
    width = math.ceil(point["width"] * 100 - 1e-6) / 100
    return operating_point(job, length_index, width, "id", current)


# ------------------------------------------------------------ the calculator

def evaluate(length_index, gmid, speed, load_c):
    """The full design at this length, or None if it can't be that fast."""
    current = 2 * math.pi * speed * load_c / gmid       # each side, before parasitics
    for _ in range(60):
        pair = fit_width("pair", length_index, current, "gmid", gmid)
        mirror = fit_width("mirror", length_index, current, "vgs", MIRROR_VSG)
        if not pair or not mirror:
            return None
        added = pair["cdd"] + mirror["cdd"]
        # Half the signal goes through the mirror. It passes on a little less than it
        # gets, because some leaks away, and it can't follow above mirror_speed.
        node = mirror["gm"] + mirror["gds"] + pair["gds"]
        mirror_speed = node / (2 * math.pi * (2 * mirror["cgg"] + added))
        x = speed / mirror_speed
        loss = 2 / abs(1 + mirror["gm"] / node / (1 + 1j * x))
        needed = 2 * math.pi * speed * (load_c + added) * loss / pair["gmid"]
        if abs(needed / current - 1) < 1e-4:
            break
        current = needed
    else:
        return None
    if x > 1 / MIRROR_LEAD:
        return None
    tail_index = table()["lengths"].index(TAIL_LENGTH)
    tail = fit_width("nfet", tail_index, 2 * current, "gmid", TAIL_GMID)
    if not tail:
        return None
    pair = round_up("pair", length_index, pair, current)
    mirror = round_up("mirror", length_index, mirror, current)
    tail = round_up("nfet", tail_index, tail, 2 * current)
    length = table("pair")["lengths"][length_index]
    conductance = pair["gds"] + mirror["gds"]
    return {"length": length, "pair": pair, "mirror": mirror, "tail": tail,
            "current": current, "tail_current": 2 * current,
            "gm": pair["gm"], "gmid": pair["gmid"], "added": added,
            "rout": 1 / conductance, "gain": pair["gm"] / conductance,
            "speed": speed, "mirror_speed": mirror_speed, "loss": loss,
            "tail_voltage": VCM - pair["vgs"],
            "area": 2 * length * (pair["width"] + mirror["width"])
            + 2 * TAIL_LENGTH * tail["width"]}


def size(gain, speed, load_c, gmid):
    """Every length that can do the job, smallest gate area first."""
    fast = [evaluate(n, gmid, speed * MARGIN, load_c)
            for n in range(len(table("pair")["lengths"]))]
    fast = [d for d in fast if d]
    return sorted((d for d in fast if d["gain"] >= gain * MARGIN),
                  key=lambda d: d["area"]), fast


# ------------------------------------------------------------- the simulation

def simulate(d, load_c):
    """The whole circuit: bias, gain at each frequency, and a sweep of the input."""
    def fet(name, nodes, device, t, length):
        return (f"X{name} {nodes} {device} w={t['each']:.6g} l={length} "
                f"m={t['copies']}")

    pair, mirror, tail, length = d["pair"], d["mirror"], d["tail"], d["length"]
    inside = [("m1", NFET), ("m2", NFET), ("m3", PFET), ("m4", PFET), ("m5", NFET)]
    wanted = " ".join(f"@m.x{name}.m{device}[{key}]" for name, device in inside
                      for key in ("id", "gm", "gds", "vds", "vdsat"))
    netlist = f"""* Differential pair with a current-mirror load
{MODEL}
{PMODEL}
Vdd vdd 0 {VDD}
* Vd is the difference between the inputs, Vc is what they have in common
Vc common 0 {VCM} ac 0
Vd diff 0 0 ac 1
E1 plus common diff 0 0.5
E2 minus common diff 0 -0.5
{fet("m1", "left plus tail 0", NFET, pair, length)}
{fet("m2", "out minus tail 0", NFET, pair, length)}
{fet("m3", "left left vdd vdd", PFET, mirror, length)}
{fet("m4", "out left vdd vdd", PFET, mirror, length)}
{fet("m5", "tail ref 0 0", NFET, tail, TAIL_LENGTH)}
{fet("m6", "ref ref 0 0", NFET, tail, TAIL_LENGTH)}
Iref vdd ref {d["tail_current"]:.6g}
CL out 0 {load_c:.6g}
* For the sweep only, Rhold drops to 1 ohm and holds the output still. Left open, the
* output would hit its limits and hide how the pair shares the current.
Vhold hold 0 {PAIR_DRAIN}
Rhold out hold 1e15
.control
set wr_singlescale
save all {wanted}
op
wrdata pair_bias.txt v(out) v(left) v(tail) {wanted}
ac dec 20 100 10g
wrdata pair_diff.txt vm(out) vp(out)
alter Vd ac = 0
alter Vc ac = 1
ac dec 20 100 10g
wrdata pair_common.txt vm(out)
alter Rhold = 1
dc Vd -0.3 0.3 0.005
wrdata pair_sweep.txt @m.xm1.m{NFET}[id] @m.xm2.m{NFET}[id]
quit
.endc
.end
"""
    bias, diff, common, sweep = run_spice(
        "pair", netlist, ["pair_bias.txt", "pair_diff.txt", "pair_common.txt",
                          "pair_sweep.txt"])
    row = bias[0][-3 - 5 * len(inside):]
    devices = {name: dict(zip(("id", "gm", "gds", "vds", "vdsat"), map(abs, row[n:n + 5])))
               for (name, _), n in zip(inside, range(3, len(row), 5))}
    magnitude = [[f, a] for f, a, _ in diff]
    unity = corner(magnitude, 1)
    gain = diff[0][1]
    return {"gain": gain, "speed": unity, "phase_margin": phase_margin(diff, unity),
            "bandwidth": corner(magnitude, gain / math.sqrt(2)),
            "rejection": gain / common[0][1],
            "vout": row[0], "left": row[1], "tail": row[2],
            "tail_current": devices["m5"]["id"], "gm": devices["m1"]["gm"],
            "rout": 1 / (devices["m2"]["gds"] + devices["m4"]["gds"]),
            "devices": devices}, magnitude, common, sweep


def phase_margin(points, unity):
    """How far the phase is from 180 degrees where the gain falls to 1."""
    if math.isnan(unity):
        return unity
    start = points[0][2]
    turn, last = 0.0, start                         # ngspice reports radians
    for (f1, _, p1), (f2, _, p2) in zip(points, points[1:]):
        step = (p2 - p1 + math.pi) % (2 * math.pi) - math.pi
        if f2 >= unity:
            turn += step * math.log(unity / f1) / math.log(f2 / f1)
            break
        turn += step
    return 180 + math.degrees(turn)


# ----------------------------------------------------------------- the whole step

def check_targets(gain, speed, load, gmid):
    """Units: V/V, MHz, pF, per volt. Returns a message, or None if they are usable."""
    if not all(math.isfinite(x) and x > 0 for x in (gain, speed, load, gmid)):
        return "Every value must be a number greater than zero."
    if not (0.01 <= speed <= 10000 and 0.001 <= load <= 1000):
        return ("Speed can be 0.01 to 10,000 MHz, "
                "and the load 0.001 to 1,000 pF.")
    if not 8 <= gmid <= 22:
        return ("The pair's gm/ID can be 8 to 22 per volt. Lower than that leaves too "
                "little voltage for the tail, and higher makes the pair enormous.")
    if gain < 1:
        return "Ask for a gain of at least 1."
    return None


def run_pair(gain, speed, load, gmid, length=None):
    """The whole of step 4a. Units: V/V, MHz, pF, per volt, um."""
    load_c = load * 1e-12
    designs, fast = size(gain, speed * 1e6, load_c, gmid)
    if not designs:
        return {"designs": [],
                "best_gain": max((d["gain"] / MARGIN for d in fast), default=None)}
    chosen = next((d for d in designs if d["length"] == length), designs[0])
    sim, diff, common, sweep = simulate(chosen, load_c)
    return {"designs": designs, "chosen": chosen, "sim": sim, "diff": diff,
            "common": common, "sweep": sweep}


def main():
    p = argparse.ArgumentParser(description="Size a differential pair")
    p.add_argument("--gain", type=float, default=40, help="voltage gain, V/V")
    p.add_argument("--speed", type=float, default=10,
                   help="frequency where the gain falls to 1, MHz")
    p.add_argument("--load", type=float, default=1, help="load capacitor, pF")
    p.add_argument("--gmid", type=float, default=15, help="gm/ID of the pair, per volt")
    a = p.parse_args()
    problem = check_targets(a.gain, a.speed, a.load, a.gmid)
    if problem:
        p.error(problem)
    try:
        result = run_pair(a.gain, a.speed, a.load, a.gmid)
    except SpiceError as error:
        sys.exit(str(error))
    if not result["designs"]:
        if result["best_gain"] is None:
            sys.exit("No size is that fast. Lower the speed, the load or gm/ID.")
        sys.exit(f"No length reaches that gain. The most is about {result['best_gain']:.0f}.")
    print("Sizes that work, smallest first")
    print(f"  {'L (um)':>7}{'Pair W':>9}{'Mirror W':>10}{'Tail W':>9}{'Tail (uA)':>11}{'Gain':>7}")
    for d in result["designs"]:
        print(f"  {d['length']:7}{d['pair']['width']:9.2f}{d['mirror']['width']:10.2f}"
              f"{d['tail']['width']:9.2f}{d['tail_current'] * 1e6:11.3g}{d['gain']:7.1f}")
    sim = result["sim"]
    print(f"\nSimulated with L = {result['chosen']['length']} um")
    print(f"  Gain:         asked {a.gain:.3g}, simulated {sim['gain']:.3g}")
    print(f"  Speed:        asked {a.speed:.3g} MHz, simulated {sim['speed'] / 1e6:.3g} MHz")
    print(f"  Phase margin: {sim['phase_margin']:.0f} degrees")
    print(f"  Rejects common signals {sim['rejection']:.3g} times better")


if __name__ == "__main__":
    main()
