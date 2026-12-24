"""Step 14: size a folded-cascode op-amp, which gets its gain from a single stage.

    python folded.py --gain 1000 --speed 10 --load 1 --margin 60

A differential pair loses its gain because its output resistance is low. A cascode, a second
transistor stacked on the first, raises that resistance 10 to 50 times. The stacks don't fit
under the pair, so the pair's current is folded: PMOS current sources feed both the pair and
the stacks beside it, and whatever the pair doesn't take goes down the stack.

The load itself slows the op-amp down in a controlled way, so there is no compensation
capacitor. A larger load makes it slower and steadier.

The choices, in order:
    speed         decides the pair's gm and current, which now charges the load
    stacks        get a little more current than one side of the pair
    gm/ID         of the outer transistors: low is quieter and matches better, but they
                  need more of the voltage
    lengths       the smallest design with enough gain, speed and phase margin
"""

import argparse
import cmath
import math
import sys
from functools import lru_cache

import diffpair
import opamp
from amplifier import MODEL, NFET, PFET, PMODEL, VDD, SpiceError, corner, run_spice
from diffpair import (MARGIN, SIGMAS, TAIL_GMID, TAIL_LENGTH, fit_width, misfit, operating_point,
                      phase_margin, round_up)
from make_table import ROOM, VCM
from sizing import noise_total, table

STACK = 1.2                     # current in a stack, compared with one side of the pair. More
                                # than 1, so that a fast input never starves it
SOURCE_GMIDS = (9, 11, 13)      # per volt, for the transistors next to the supply and ground
CASCODE_GMID = 15
EXTRA_PHASE = 2                 # degrees to aim above the target
STEP = opamp.STEP


# ------------------------------------------------------------ the calculator

@lru_cache(maxsize=200000)
def fitted(job, length_index, current, gmid):
    """fit_width, remembered: neighbouring designs share most of their transistors."""
    return fit_width(job, length_index, current, "gmid", gmid)


def fitted_near(job, length_index, current, gmid):
    """Read at the nearest of many currents, and stretch the transistor to the exact one."""
    near = math.exp(round(math.log(current) * 20) / 20)
    point = fitted(job, length_index, near, gmid)
    if not point:
        return None
    scale = current / near
    return {k: v * scale if k in ("id", "gm", "gds", "cdd", "cgg", "match", "gmb", "width",
                                      "hiss", "crackle")
            else v for k, v in point.items()}


def way_through(d, f):
    """How much of the pair's signal reaches the output at frequency f."""
    x, y, z = f / d["mirror_speed"], f / d["fold_speed"], f / d["lower_speed"]
    half = 1 / (1 + 1j * x / (1 + 1j * z))              # the loop of mirror and cascode
    return d["through"] * (1 + half) / 2 / (1 + 1j * y)


def pair_delay(d, f):
    """The delay of the pair itself, in degrees."""
    x = f / d["pair_speed"]
    return math.degrees(math.atan(x) - math.atan(x / 2))


def numbers(parts, load_c, speed):
    """Everything the calculator knows about a set of transistors at a certain speed."""
    pair, up, down = parts["pair"], parts["source"], parts["mirror"]
    top_p, top_n = parts["top_p"], parts["top_n"]
    # At the fold, most of the signal goes through the cascode, and the rest leaks away
    into = top_p["gm"] + top_p["gmb"] + top_p["gds"]
    through = into / (into + up["gds"] + pair["gds"])
    # What leaks at the output: each stack's lower leak, divided by its cascode's gain
    above = (up["gds"] + pair["gds"]) * top_p["gds"] / (
        top_p["gm"] + top_p["gmb"] + top_p["gds"] + up["gds"] + pair["gds"])
    below = down["gds"] * top_n["gds"] / (
        top_n["gm"] + top_n["gmb"] + top_n["gds"] + down["gds"])
    added = top_p["cdd"] + top_n["cdd"]
    # The signal passes the fold, where the cascode has to move all the capacitance
    fold_c = pair["cdd"] + up["cdd"] + top_p["cgg"]
    fold = (top_p["gm"] + top_p["gmb"]) / (2 * math.pi * fold_c)
    # Half of it goes through the mirror, and through the NMOS cascodes on the way
    mirror_c = 2 * down["cgg"] + top_p["cdd"] + top_n["cdd"]
    mirror = down["gm"] / (2 * math.pi * mirror_c)
    lower = (top_n["gm"] + top_n["gmb"]) / (2 * math.pi * (top_n["cgg"] + down["cdd"]))
    pair_speed = pair["gm"] / (2 * math.pi * pair["cgg"])
    inner = {"through": through, "fold_speed": fold, "mirror_speed": mirror,
             "lower_speed": lower, "pair_speed": pair_speed}
    way = way_through(inner, speed)
    phase = 90 + math.degrees(cmath.phase(way)) - pair_delay(inner, speed)
    ratio_up, ratio_down = up["gm"] / pair["gm"], down["gm"] / pair["gm"]
    return {"gain": pair["gm"] * through / (above + below), "rout": 1 / (above + below),
            "above": 1 / above, "below": 1 / below, "added": added, **inner, "phase": phase,
            "needed": 2 * math.pi * speed * (load_c + added) / abs(way),
            "noise": noise_total(pair["gm"], speed, [(2, pair, NFET), (2, up, PFET),
                                                     (2, down, NFET)]),
            "offset": math.sqrt(2 / pair["match"] + 2 * ratio_up ** 2 / up["match"]
                                + 2 * ratio_down ** 2 / down["match"])}


def evaluate(choice, gmid, speed, load_c, fit=fitted_near, start=None):
    """The design with these lengths (as places in the tables), or None if it can't be that
    fast. `choice` is (pair, PMOS source, PMOS cascode, NMOS mirror, NMOS cascode, gm/ID)."""
    n_pair, n_up, n_top_p, n_down, n_top_n, outer = choice
    current = start or 2 * math.pi * speed * load_c / gmid
    for _ in range(40):
        stack = STACK * current
        parts = {"pair": fit("pair", n_pair, current, gmid),
                 "source": fit("low_p", n_up, current + stack, outer),
                 "top_p": fit("top_p", n_top_p, stack, CASCODE_GMID),
                 "mirror": fit("low_n", n_down, stack, outer),
                 "top_n": fit("top_n", n_top_n, stack, CASCODE_GMID)}
        if not all(parts.values()):
            return None
        found = numbers(parts, load_c, speed)
        better = found["needed"] / parts["pair"]["gmid"]
        if better > 0.1:
            return None
        if abs(better / current - 1) < 1e-3:
            break
        current = better
    else:
        return None
    return {"choice": choice, "parts": parts, "current": current, "speed": speed, **found,
            "area": sum(2 * parts[name]["width"] * length
                        for name, length in lengths(choice).items())}


JOBS = {"pair": "pair", "source": "low_p", "top_p": "top_p", "mirror": "low_n",
        "top_n": "top_n"}


def lengths(choice):
    return {name: table(job)["lengths"][n] for (name, job), n in zip(JOBS.items(), choice)}


def finish(design, gmid, load_c):
    """Round the widths up to what can be drawn, and add the tail and the bias transistors."""
    exact = evaluate(design["choice"], gmid, design["speed"], load_c,
                     lambda job, n, i, value: fit_width(job, n, i, "gmid", value),
                     design["current"])
    if not exact:
        return None
    current, long = exact["current"], lengths(exact["choice"])
    stack = STACK * current
    flows = {"pair": current, "source": current + stack, "top_p": stack, "mirror": stack,
             "top_n": stack}
    parts = {}
    for (name, job), n in zip(JOBS.items(), exact["choice"]):
        part = round_up(job, n, exact["parts"][name], flows[name])
        if not part:
            return None
        parts[name] = {**part, "length": long[name]}
    tail_index = table()["lengths"].index(TAIL_LENGTH)
    tail = fit_width("nfet", tail_index, 2 * current, "gmid", TAIL_GMID)
    tail = tail and round_up("nfet", tail_index, tail, 2 * current)
    if not tail:
        return None
    # The references have more voltage across them than their copies, so with the same current
    # the copies would run a little low. Larger reference currents make up for that.
    tail_voltage = VCM - parts["pair"]["vgs"]
    tail_reference = 2 * current * (1 + tail["gds"] / tail["id"] * (tail["vgs"] - tail_voltage))
    # The "mirror" table has PMOS transistors with the gate tied to the drain, as here
    source_reference = operating_point("mirror", exact["choice"][1], parts["source"]["width"],
                                       "vgs", parts["source"]["vgs"])
    # The cascodes' gates sit one gate-source voltage beyond the room they leave
    gate_n = ROOM + parts["top_n"]["vgs"]
    gate_p = ROOM + parts["top_p"]["vgs"]               # measured down from the supply
    helper_n = helper("sink", stack, gate_n)
    helper_p = helper("mirror", stack, gate_p)
    if not (source_reference and helper_n and helper_p):
        return None
    return {**{k: v for k, v in exact.items() if k not in ("parts", "needed", "choice")},
            **numbers(parts, load_c, exact["speed"]), **parts,
            "length": long["pair"], "tail": tail, "tail_current": 2 * current,
            "stack_current": stack, "gm": parts["pair"]["gm"], "gmid": parts["pair"]["gmid"],
            "gate_n": gate_n, "gate_p": VDD - gate_p, "helper_n": helper_n, "helper_p": helper_p,
            "tail_voltage": tail_voltage, "tail_reference": tail_reference,
            "source_reference": source_reference["id"],
            "supply_current": 2 * (current + stack),
            "slew": 2 * current / (load_c + exact["added"]),
            "area": sum(2 * p["width"] * p["length"] for p in parts.values())
            + tail["width"] * TAIL_LENGTH}


def helper(job, current, voltage):
    """A transistor with its gate tied to its drain, that makes a cascode's gate voltage.

    When `current` is too little to bring even the narrowest one to that voltage, it gets
    twice as much, or more.
    """
    for times in (1, 2, 4, 8, 16, 32, 64):
        found = helper_at(job, current * times, voltage)
        if found:
            return found
    return None


def helper_at(job, current, voltage):
    best = None
    for index, length in enumerate(table(job)["lengths"]):
        t = fit_width(job, index, current, "vgs", voltage)
        t = t and round_up(job, index, t, current)
        if t and (not best or abs(t["vgs"] - voltage) < abs(best["vgs"] - voltage) - 0.005):
            best = {**t, "length": length, "current": current}
    return best if best and abs(best["vgs"] - voltage) < 0.05 else None


def size(gain, speed, margin, load_c, gmid, offset=math.inf, noise=math.inf):
    """Every pair length that can do the job, smallest first, and the nearest misses."""
    done, misses = [], []
    for n_pair in range(len(table("pair")["lengths"])):
        good, start = [], None
        for outer in SOURCE_GMIDS:
            for n_up in range(len(table("low_p")["lengths"])):
                for n_top_p in range(len(table("top_p")["lengths"])):
                    for n_down in range(0, len(table("low_n")["lengths"]), 2):
                        for n_top_n in (0, 2, 4):
                            d = evaluate((n_pair, n_up, n_top_p, n_down, n_top_n, outer),
                                         gmid, speed * MARGIN, load_c, start=start)
                            if not d:
                                continue
                            start = d["current"]
                            if d["phase"] < margin + EXTRA_PHASE:
                                continue
                            if d["gain"] >= gain * MARGIN and misfit(d, offset, noise) <= 1:
                                good.append(d)
                            else:
                                misses.append(d)
        for d in sorted(good, key=lambda d: d["area"])[:5]:
            whole = finish(d, gmid, load_c)
            if whole:
                done.append(whole)
                break
    return sorted(done, key=lambda d: d["area"]), misses + done


# ------------------------------------------------------------- the simulation

def circuit(d):
    """The models, the op-amp as a subcircuit, and its supply and reference currents."""
    def fet(name, nodes, device, t):
        return (f"X{name} {nodes} {device} w={t['each']:.6g} l={t['length']} "
                f"m={t['copies']}")

    tail = {**d["tail"], "length": TAIL_LENGTH}
    return f"""{MODEL}
{PMODEL}
.subckt opamp plus minus out vdd ref refp gatep gaten
{fet("m1", "foldl plus tail 0", NFET, d["pair"])}
{fet("m2", "foldr minus tail 0", NFET, d["pair"])}
{fet("m3", "foldl refp vdd vdd", PFET, d["source"])}
{fet("m4", "foldr refp vdd vdd", PFET, d["source"])}
{fet("m5", "tail ref 0 0", NFET, tail)}
{fet("m6", "left gatep foldl vdd", PFET, d["top_p"])}
{fet("m7", "out gatep foldr vdd", PFET, d["top_p"])}
{fet("m8", "left gaten lowl 0", NFET, d["top_n"])}
{fet("m9", "out gaten lowr 0", NFET, d["top_n"])}
{fet("m10", "lowl left 0 0", NFET, d["mirror"])}
{fet("m11", "lowr left 0 0", NFET, d["mirror"])}
.ends
Vdd vdd 0 {VDD}
{bias(d)}"""


def bias(d):
    """Four transistors that turn reference currents into gate voltages."""
    def fet(name, nodes, device, t, length):
        return f"X{name} {nodes} {device} w={t['each']:.6g} l={length} m={t['copies']}"

    n, p = d["helper_n"], d["helper_p"]
    return f"""Iref vdd ref {d["tail_reference"]:.6g}
Irefp refp 0 {d["source_reference"]:.6g}
Igatep gatep 0 {p["current"]:.6g}
Igaten vdd gaten {n["current"]:.6g}
{fet("m12", "ref ref 0 0", NFET, d["tail"], TAIL_LENGTH)}
{fet("m13", "refp refp vdd vdd", PFET, d["source"], d["source"]["length"])}
{fet("m14", "gatep gatep vdd vdd", PFET, p, p["length"])}
{fet("m15", "gaten gaten 0 0", NFET, n, n["length"])}"""


INSIDE = [("m1", NFET), ("m2", NFET), ("m3", PFET), ("m4", PFET), ("m5", NFET),
          ("m6", PFET), ("m7", PFET), ("m8", NFET), ("m9", NFET), ("m10", NFET),
          ("m11", NFET)]
PORTS = "vdd ref refp gatep gaten opamp"


def references(d):
    """All the current that the reference transistors take, in A."""
    return (d["tail_reference"] + d["source_reference"] + d["helper_n"]["current"]
            + d["helper_p"]["current"])


def open_loop(d, load_c):
    """The op-amp without feedback. The huge coil passes the steady output voltage back, to
    set the bias, but blocks every signal."""
    return f"""{circuit(d)}
Vin in 0 dc {VCM} ac 1
Xopen in back out {PORTS}
CL1 out 0 {load_c:.6g}
Lback out back 1e12
Cback back 0 1"""


def simulate(d, load_c):
    """Gain and phase with the loop open, a step with the output fed back, and the range of
    outputs over which the gain holds."""
    wanted = " ".join(f"@m.xopen.x{name}.m{device}[{key}]" for name, device in INSIDE
                      for key in ("id", "gm", "gds", "vds", "vdsat"))
    start = max(d["speed"] / d["gain"] / 100, 1e-3)
    half = max(4 / d["speed"], 3 * STEP / d["slew"])    # time for one step to settle
    edge = half / 1000
    netlist = f"""* Folded-cascode op-amp
{open_loop(d, load_c)}
* Closed loop: the output drives the minus input, so it should copy the plus input.
Vstep step 0 pulse({VCM - STEP / 2} {VCM + STEP / 2} {half / 8:.6g} {edge:.6g} {edge:.6g} {half:.6g} 1)
Xbuffer step copy copy {PORTS}
CL2 copy 0 {load_c:.6g}
.control
set wr_singlescale
save all {wanted}
op
wrdata folded_bias.txt v(out) v(xopen.foldr) v(xopen.lowr) v(xopen.tail) v(gatep) v(gaten) {wanted}
ac dec 20 {start:.6g} 10g
wrdata folded_gain.txt vm(out) vp(out)
tran {half / 400:.6g} {half * 2.125:.6g}
wrdata folded_step.txt v(step) v(copy)
quit
.endc
.end
"""
    rows, response, step = run_spice(
        "folded", netlist, ["folded_bias.txt", "folded_gain.txt", "folded_step.txt"])
    row = rows[0][-6 - 5 * len(INSIDE):]
    devices = {name: dict(zip(("id", "gm", "gds", "vds", "vdsat"), map(abs, row[n:n + 5])))
               for (name, _), n in zip(INSIDE, range(6, len(row), 5))}
    unity = corner([[f, a] for f, a, _ in response], 1)
    return {"gain": response[0][1], "speed": unity,
            "phase_margin": phase_margin(response, unity),
            "supply_current": devices["m3"]["id"] + devices["m4"]["id"],
            **dict(zip(("vout", "fold", "low", "tail", "gate_p", "gate_n"), row)),
            # The output can go this far before a stacked transistor runs out of voltage
            "lowest": row[2] + devices["m9"]["vdsat"],
            "highest": row[1] - devices["m7"]["vdsat"],
            **opamp.step_numbers(step, half), "devices": devices}, \
        opamp.phases(response), step


# ----------------------------------------------------------------- the whole step

check_targets = opamp.check_targets


def run_folded(gain, speed, load, margin, gmid, length=None, offset=math.inf,
               noise=math.inf):
    """The whole of step 14. Units: V/V, MHz, pF, degrees, per volt, um, mV, uV."""
    load_c, limits = load * 1e-12, (offset / 1e3 / MARGIN, noise / 1e6)
    designs, fast = size(gain, speed * 1e6, margin, load_c, gmid, *limits)
    if not designs:
        return diffpair.out_of_reach(gain, fast, *limits)
    chosen = next((d for d in designs if d["length"] == length), designs[0])
    sim, response, step = simulate(chosen, load_c)
    return {"designs": designs, "chosen": chosen, "sim": sim, "response": response,
            "step": step}


def main():
    p = argparse.ArgumentParser(description="Size a folded-cascode op-amp")
    p.add_argument("--gain", type=float, default=1000, help="voltage gain, V/V")
    p.add_argument("--speed", type=float, default=10,
                   help="frequency where the gain falls to 1, MHz")
    p.add_argument("--load", type=float, default=1, help="load capacitor, pF")
    p.add_argument("--margin", type=float, default=60, help="phase margin, degrees")
    p.add_argument("--gmid", type=float, default=15, help="gm/ID of the pair, per volt")
    p.add_argument("--offset", type=float, default=math.inf,
                   help="largest offset, mV (default: any)")
    a = p.parse_args()
    problem = check_targets(a.gain, a.speed, a.load, a.margin, a.gmid)
    if problem:
        p.error(problem)
    try:
        result = run_folded(a.gain, a.speed, a.load, a.margin, a.gmid, offset=a.offset)
    except SpiceError as error:
        sys.exit(str(error))
    if not result["designs"]:
        if result["best_gain"] is None:
            sys.exit("No size is that fast. Lower the speed, the load, the phase margin "
                     "or gm/ID.")
        if result["best_offset"] is not None:
            sys.exit("No design keeps the offset that small. The smallest is about "
                     f"{result['best_offset'] * 1e3:.2g} mV.")
        sys.exit(f"No design reaches that gain. The most is about {result['best_gain']:.0f}.")
    d, sim = result["chosen"], result["sim"]
    for name, title in (("pair", "Pair"), ("source", "PMOS sources"), ("top_p", "PMOS cascodes"),
                        ("mirror", "NMOS mirror"), ("top_n", "NMOS cascodes")):
        print(f"  {title:15}{d[name]['width']:8.2f} / {d[name]['length']:g} um")
    print(f"  Gain:         asked {a.gain:.4g}, by hand {d['gain']:.4g}, simulated {sim['gain']:.4g}")
    print(f"  Speed:        asked {a.speed:.3g} MHz, simulated {sim['speed'] / 1e6:.3g} MHz")
    print(f"  Phase margin: asked {a.margin:.0f}, by hand {d['phase']:.0f}, "
          f"simulated {sim['phase_margin']:.0f} degrees")
    print(f"  Current {sim['supply_current'] * 1e6:.3g} uA, "
          f"output from {sim['lowest']:.2f} to {sim['highest']:.2f} V")
    print(f"  Overshoot {sim['overshoot'] * 100:.1f}%, settles in {sim['settling'] * 1e9:.3g} ns, "
          f"slews {sim['slew'] / 1e6:.3g} V/us")


if __name__ == "__main__":
    main()
