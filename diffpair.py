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
from make_table import VCM
from sizing import MAX_WIDTH, between_widths, noise_total, split, table

LEAD = 2                        # the pair and mirror must be this much faster than the
                                # target, or that wastes current and turns the phase
MIRROR_VSGS = (0.6, 0.7, 0.8)   # V; more keeps the mirror working when it is hot, and less
                                # leaves the pair more room
HOT_MARGIN = 1.1                # hot gain to aim for: the tables miss a little of the loss
TAIL_LENGTH = 1                 # um
TAIL_GMID = 13                  # low enough to be a good current source, high enough
                                # to work with only about 0.3 V across it
SIGMAS = 3                      # an offset target covers 3 standard deviations, which is
                                # 997 of 1,000 circuits
MARGIN = 1.07                   # aim 7% high: the tail runs a little under its
                                # reference, and we read between table entries


# -------------------------------------------------------- reading the tables

def operating_point(job, length_index, width, key, value):
    """One transistor's numbers where `key` ("id", "gmid" or "vgs") equals `value`.

    The calculators call this thousands of times, so it reads only the columns it needs.
    sizing.transistor() explains how it reads between widths.
    """
    copies, each = split(width)
    t = table(job)
    vgs, (narrow, wide, a, b) = t["vgs"], between_widths(job, length_index, each)

    def column(k, n):
        return copies * (narrow[k][n] * a + wide[k][n] * b)

    def scale(n):                                   # grows with the gate voltage
        if key == "vgs":
            return vgs[n]
        return column("id", n) if key == "id" else -column("gm", n) / column("id", n)

    if key == "gmid":
        value = -value
    low, high = 0, len(vgs) - 1
    if not scale(low) <= value <= scale(high):
        return None
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if scale(middle) <= value else (low, middle)
    s0, s1 = scale(low), scale(high)
    x = (math.log(value / s0) / math.log(s1 / s0) if key == "id"
         else (value - s0) / (s1 - s0))
    point = {}
    for k in narrow:
        c0 = column(k, low)
        point[k] = c0 * (column(k, high) / c0) ** x
    point.update(vgs=vgs[low] + x * (vgs[high] - vgs[low]), gmid=point["gm"] / point["id"],
                 width=width, copies=copies, each=each)
    return point


def fit_width(job, length_index, current, key, value, start=None):
    """The transistor that carries `current` with `key` at `value`.

    Current per um changes slowly with width, so a few corrections are enough. If that
    needs less than the narrowest transistor, use the narrowest one at this current.
    `start` is the answer to a similar question, which saves time.
    """
    narrowest = table(job)["widths"][0]
    width = start["width"] if start else 5.0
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

def evaluate(length_index, gmid, speed, load_c, mirror_index, vsg, start=None):
    """The full design with these lengths and this mirror voltage, or None if it can't
    be that fast. `start` is a similar design, which saves time."""
    current = 2 * math.pi * speed * load_c / gmid       # each side, before parasitics
    pair = mirror = tail = None
    if start:
        current, pair, mirror = start["current"], start["pair"], start["mirror"]
        tail = start["tail"]
    for _ in range(60):
        pair = fit_width("pair", length_index, current, "gmid", gmid, pair)
        mirror = fit_width("mirror", mirror_index, current, "vgs", vsg, mirror)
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
    # Half the signal also goes through the pair's sources, which have the same problem
    pair_speed = pair["gm"] / (2 * math.pi * pair["cgg"])
    if speed > min(mirror_speed, pair_speed) / LEAD:
        return None
    tail_index = table()["lengths"].index(TAIL_LENGTH)
    tail = fit_width("nfet", tail_index, 2 * current, "gmid", TAIL_GMID, tail)
    if not tail:
        return None
    pair = round_up("pair", length_index, pair, current)
    mirror = round_up("mirror", mirror_index, mirror, current)
    tail = round_up("nfet", tail_index, tail, 2 * current)
    length = table("pair")["lengths"][length_index]
    mirror["length"] = table("mirror")["lengths"][mirror_index]
    conductance = pair["gds"] + mirror["gds"]
    return {"length": length, "pair": pair, "mirror": mirror, "tail": tail,
            "current": current, "tail_current": 2 * current,
            "gm": pair["gm"], "gmid": pair["gmid"], "added": added,
            "rout": 1 / conductance, "gain": pair["gm"] / conductance,
            "hot_gain": hot_gain(length_index, mirror_index, pair, mirror, current),
            "offset": random_offset(pair, mirror), "noise": noise(pair, mirror, speed),
            "speed": speed, "mirror_speed": mirror_speed,
            "pair_speed": pair_speed, "loss": loss,
            "tail_voltage": VCM - pair["vgs"],
            "area": 2 * length * pair["width"] + 2 * mirror["length"] * mirror["width"]
            + 2 * TAIL_LENGTH * tail["width"]}


def hot_gain(length_index, mirror_index, pair, mirror, current):
    """The gain in the worst case: 125 degrees, slow NMOS and fast PMOS. 0 if too hot."""
    pair = operating_point("pair_hot", length_index, pair["width"], "id", current)
    mirror = operating_point("mirror_hot", mirror_index, mirror["width"], "id", current)
    return pair["gm"] / (pair["gds"] + mirror["gds"]) if pair and mirror else 0.0


def random_offset(pair, mirror):
    """The spread of the offset, in volts (one standard deviation).

    Both transistors of the pair vary, and both of the mirror. The mirror's changes reach
    the output through its own gm, so at the input they count for gm(mirror) / gm(pair).
    Random changes add up as squares.
    """
    ratio = mirror["gm"] / pair["gm"]
    return math.sqrt(2 / pair["match"] + 2 * ratio**2 / mirror["match"])


def noise(pair, mirror, high):
    """The noise at the input, from 10 Hz to `high`. The tail's reaches both sides equally,
    so it cancels."""
    return noise_total(pair["gm"], high, [(2, pair, NFET), (2, mirror, PFET)])


def misfit(d, offset, noise):
    """How far a design is from its limits, in volts. Up to 1, it stays within both."""
    return max(SIGMAS * d["offset"] / offset, d["noise"] / noise)


def best_mirror(length_index, gmid, speed, load_c, gain, offset, noise):
    """Try every mirror that reaches the targets, and keep the one that holds the most gain
    when it is hot. If none reaches them, returns the one that comes closest."""
    designs = [evaluate(length_index, gmid, speed, load_c, n, vsg)
               for n in range(len(table("mirror")["lengths"])) for vsg in MIRROR_VSGS]
    designs = [d for d in designs if d]
    enough = [d for d in designs if d["gain"] >= gain]
    fits = [d for d in enough if misfit(d, offset, noise) <= 1]
    if fits:
        return max(fits, key=lambda d: d["hot_gain"])
    if enough:
        return min(enough, key=lambda d: misfit(d, offset, noise))
    return max(designs, key=lambda d: d["gain"], default=None)


def size(gain, speed, load_c, gmid, offset=math.inf, noise=math.inf):
    """Every length that can do the job. `offset` and `noise` are limits, in volts. First come those that keep the gain when they
    are hot, and among them the one with the smallest gate area."""
    fast = [best_mirror(n, gmid, speed * MARGIN, load_c, gain * MARGIN, offset,
                        noise)
            for n in range(len(table("pair")["lengths"]))]
    fast = [d for d in fast if d]
    return sorted((d for d in fast if d["gain"] >= gain * MARGIN
                   and misfit(d, offset, noise) <= 1),
                  key=lambda d: (d["hot_gain"] < gain * HOT_MARGIN, d["area"])), fast


# ------------------------------------------------------------- the simulation

def circuit(d, load_c):
    """The netlist lines for the pair, its supply and its inputs."""
    def fet(name, nodes, device, t, length):
        return (f"X{name} {nodes} {device} w={t['each']:.6g} l={length} "
                f"m={t['copies']}")

    pair, mirror, tail, length = d["pair"], d["mirror"], d["tail"], d["length"]
    return f"""{MODEL}
{PMODEL}
Vdd vdd 0 {VDD}
* Vd is the difference between the inputs, Vc is what they have in common
Vc common 0 {VCM} ac 0
Vd diff 0 0 ac 1
E1 plus common diff 0 0.5
E2 minus common diff 0 -0.5
{fet("m1", "left plus tail 0", NFET, pair, length)}
{fet("m2", "out minus tail 0", NFET, pair, length)}
{fet("m3", "left left vdd vdd", PFET, mirror, mirror["length"])}
{fet("m4", "out left vdd vdd", PFET, mirror, mirror["length"])}
{fet("m5", "tail ref 0 0", NFET, tail, TAIL_LENGTH)}
{fet("m6", "ref ref 0 0", NFET, tail, TAIL_LENGTH)}
Iref vdd ref {d["tail_current"]:.6g}
CL out 0 {load_c:.6g}"""


def simulate(d, load_c):
    """The whole circuit: bias, gain at each frequency, and a sweep of the input."""
    mirror = d["mirror"]
    inside = [("m1", NFET), ("m2", NFET), ("m3", PFET), ("m4", PFET), ("m5", NFET)]
    wanted = " ".join(f"@m.x{name}.m{device}[{key}]" for name, device in inside
                      for key in ("id", "gm", "gds", "vds", "vdsat"))
    netlist = f"""* Differential pair with a current-mirror load
{circuit(d, load_c)}
* For the sweep only, Rhold drops to 1 ohm and holds the output still. Left open, the
* output would hit its limits and hide how the pair shares the current.
Vhold hold 0 {VDD - mirror["vgs"]:.4g}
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


def out_of_reach(gain, fast, offset=math.inf, noise=math.inf):
    """What to say when no design does everything: the best gain, and the smallest offset
    and noise (V) among the designs that have enough gain, if they are over the limit."""
    enough = [d for d in fast if d["gain"] >= gain * MARGIN]
    least = min((SIGMAS * d["offset"] for d in enough), default=0)
    quietest = min((d["noise"] for d in enough), default=0)
    return {"designs": [], "best_gain": max((d["gain"] / MARGIN for d in fast), default=None),
            "best_offset": least * MARGIN if least > offset else None,
            "best_noise": quietest if quietest > noise else None, "clash": bool(enough)}


def run_pair(gain, speed, load, gmid, length=None, offset=math.inf, noise=math.inf):
    """The whole of step 4a. Units: V/V, MHz, pF, per volt, um, mV, uV."""
    load_c, limits = load * 1e-12, (offset / 1e3 / MARGIN, noise / 1e6)
    designs, fast = size(gain, speed * 1e6, load_c, gmid, *limits)
    if not designs:
        return out_of_reach(gain, fast, *limits)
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
    p.add_argument("--offset", type=float, default=math.inf,
                   help="largest offset, mV (default: any)")
    a = p.parse_args()
    problem = check_targets(a.gain, a.speed, a.load, a.gmid)
    if problem:
        p.error(problem)
    try:
        result = run_pair(a.gain, a.speed, a.load, a.gmid, offset=a.offset)
    except SpiceError as error:
        sys.exit(str(error))
    if not result["designs"]:
        if result["best_gain"] is None:
            sys.exit("No size is that fast. Lower the speed, the load or gm/ID.")
        if result["best_offset"] is not None:
            sys.exit("No design keeps the offset that small. The smallest is about "
                     f"{result['best_offset'] * 1e3:.2g} mV.")
        sys.exit(f"No length reaches that gain. The most is about {result['best_gain']:.0f}.")
    print("Sizes in um that work. The ones that keep their gain when hot come first.")
    print(f"  {'Pair L':>7}{'Pair W':>9}{'Mirror L':>10}{'Mirror W':>10}{'Tail W':>9}"
          f"{'Tail (uA)':>11}{'Offset (mV)':>13}{'Gain':>7}")
    for d in result["designs"]:
        print(f"  {d['length']:7}{d['pair']['width']:9.2f}{d['mirror']['length']:10}"
              f"{d['mirror']['width']:10.2f}{d['tail']['width']:9.2f}"
              f"{d['tail_current'] * 1e6:11.3g}{SIGMAS * d['offset'] * 1e3:13.3g}{d['gain']:7.1f}")
    sim = result["sim"]
    print(f"\nSimulated with a pair of L = {result['chosen']['length']} um")
    print(f"  Gain:         asked {a.gain:.3g}, simulated {sim['gain']:.3g}")
    print(f"  Speed:        asked {a.speed:.3g} MHz, simulated {sim['speed'] / 1e6:.3g} MHz")
    print(f"  Phase margin: {sim['phase_margin']:.0f} degrees")
    print(f"  Rejects common signals {sim['rejection']:.3g} times better")


if __name__ == "__main__":
    main()
