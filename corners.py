"""Step 5: check a design in heat and cold, with fast and slow transistors.

No two chips come out the same. The factory promises limits instead: a "fast" transistor
turns on sooner and carries more current than a typical one, and a "slow" one less. Those
limits are called process corners. NMOS and PMOS are made in separate steps, so one can be
fast while the other is slow. Temperature changes both as well.

sweep() takes a finished design and simulates it, without changing any part, in every
combination of those corners and three temperatures.

design_for_all() goes further. Where a design falls short, it aims higher and designs it
again, until the worst combination reaches the target too.
"""

import math
import os
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context

import cascade
import diffpair
import filter as lowpass
import folded
import mirror
import opamp
import reference
from amplifier import MODEL, NFET, VDD, SpiceError, conditions, corner, run_spice

# SKY130's names. In these model files "fs" has slow NMOS and fast PMOS, and "sf" the
# reverse, which is the opposite of what many books mean. test_corners.py checks it.
CORNERS = ["tt", "ff", "ss", "fs", "sf"]
TEMPERATURES = [-40, 27, 125]           # degrees Celsius, the usual industrial range


def amplifier(d, load_c):
    """The one-transistor amplifier, with its gate voltage set in two ways.

    `gain` and `bandwidth` are with a gate voltage that a matching transistor produces,
    so that the current stays as designed. `fixed_gain` is with the gate voltage that
    was right for a typical transistor.
    """
    def fet(name, nodes):
        return f"X{name} {nodes} 0 0 {NFET} w={d['each']} l={d['length']} m={d['copies']}"

    out, fixed = run_spice("everywhere", f"""* Amplifier with two kinds of bias
{MODEL}
Vdd vdd 0 {VDD}
* The matching transistor: Ebias finds the gate voltage at which it carries Iref
{fet("copy", "sense gate")}
Iref vdd sense {d["current"]:.6g}
Ebias gate 0 sense half 1e4
Vhalf half 0 {VDD / 2}
Vin1 in1 gate ac 1
R1 vdd out {d["rd"]:.6g}
C1 out 0 {load_c:.6g}
{fet("main", "out in1")}
Vin2 in2 0 dc {d["vgs"]:.6g} ac 1
R2 vdd out2 {d["rd"]:.6g}
{fet("fixed", "out2 in2")}
.control
set wr_singlescale
ac dec 20 1k 100g
wrdata everywhere_gain.txt vm(out)
wrdata everywhere_fixed.txt vm(out2)
quit
.endc
.end
""", ["everywhere_gain.txt", "everywhere_fixed.txt"])
    return {"gain": out[0][1], "bandwidth": corner(out, out[0][1] / math.sqrt(2)),
            "fixed_gain": fixed[0][1]}


SIMULATE = {"size": amplifier,
            "pair": lambda d, load_c: diffpair.simulate(d, load_c)[0],
            "opamp": lambda d, load_c: opamp.simulate(d, load_c)[0],
            "folded": lambda d, load_c: folded.simulate(d, load_c)[0],
            "filter": lambda d, load_c: lowpass.simulate(d, load_c)[0],
            "chain": lambda d, load_c: cascade.simulate(d, load_c)[0],
            "mirror": lambda d, load_c: mirror.simulate(d)[0],
            "reference": lambda d, load_c: reference.simulate(d)[0]}


def sweep(tool, design, load):
    """One result per combination. `load` is in pF."""
    # These have no PMOS, so the mixed corners would tell them nothing new
    corners = CORNERS[:3] if tool in ("size", "mirror") else CORNERS

    def one(kind, degrees):
        conditions.set((kind, degrees))
        try:
            sim = SIMULATE[tool](design, load * 1e-12)
        except SpiceError:
            raise
        except Exception:               # the circuit stopped working, so there was no
            sim = {}                    # step or crossing to measure
        return {"corner": kind, "temperature": degrees,
                **{k: v for k, v in sim.items() if isinstance(v, (int, float))}}

    with ThreadPoolExecutor(os.cpu_count()) as pool:
        jobs = [pool.submit(copy_context().run, one, kind, degrees)
                for kind in corners for degrees in TEMPERATURES]
        return [job.result() for job in jobs]


# For each tool: the target's name, the result it applies to, and that result's unit
TARGETS = {"size": [("gain", "gain", 1), ("bandwidth", "bandwidth", 1e6)],
           "pair": [("gain", "gain", 1), ("speed", "speed", 1e6)],
           "opamp": [("gain", "gain", 1), ("speed", "speed", 1e6),
                     ("margin", "phase_margin", 1)],
           "folded": [("gain", "gain", 1), ("speed", "speed", 1e6),
                      ("margin", "phase_margin", 1)],
           "filter": [("within", "error", 0.01)], "chain": [("within", "error", 0.01)],
           "mirror": [("within", "error", 0.01)],
           "reference": []}              # it has no target that a larger design could reach
TRIES = 8
CLOSE = 0.995                           # near enough to count as reached


def worst(rows, target, key, unit):
    """The worst result, in the target's units. NaN if the circuit failed somewhere."""
    values = [row.get(key, math.nan) / unit for row in rows]
    if any(math.isnan(v) for v in values):
        return math.nan
    return max(values) if target == "within" else min(values)


def next_aim(target, wanted, got, aim):
    """Where to aim so that the worst result reaches what was wanted."""
    if math.isnan(got):
        return aim * 0.7 if target == "within" else aim * 1.3
    if target == "within":
        return aim if got <= wanted / CLOSE else tidy(aim * 0.97 * wanted / got)
    if got >= wanted * CLOSE:
        return aim
    # Degrees add up; everything else scales
    if target == "margin":
        return round(aim + wanted - got + 0.5, 1)
    return tidy(aim * 1.01 * wanted / got)


def tidy(x):
    return float(f"{x:.3g}")


def share(target, wanted, got):
    """How much of the target the worst result reaches. 1 is all of it."""
    if math.isnan(got):
        return 0.0
    return wanted / got if target == "within" else got / wanted


def design_for_all(tool, run, check, asked, extra):
    """Design for every combination. `asked` is {target: value}, in run's order.

    Returns the result of run() with `aim`, the typical targets that were used, and
    `rows` from sweep(). If no design does it all, this is the one that comes closest.
    """
    aim, best, best_share, usable, stuck = dict(asked), None, -1.0, None, 0
    if tool == "opamp":                 # the pair does this by itself
        extra = {**extra, "hot": True}
    for _ in range(TRIES):
        result = {} if check(*aim.values()) else run(*aim.values(), **extra)
        if not result.get("chosen"):
            if usable is None:
                return result                           # not even typical ones can do it
            aim = {k: tidy(math.sqrt(aim[k] * usable[k])) for k in aim}  # go halfway back
            continue
        usable = aim
        if tool == "mirror":            # judge it by what was asked, not by the aim
            result["chosen"].update(low=asked["low"], within=asked["within"] / 100)
            result["asked_low"] = asked["low"]
        rows = sweep(tool, result["chosen"], asked.get("load", 0))
        got = {target: worst(rows, target, key, unit) for target, key, unit in TARGETS[tool]}
        reached = min(share(target, asked[target], got[target]) for target in got)
        stuck = 0 if reached > best_share + 0.01 else stuck + 1
        if reached > best_share:
            best, best_share = {**result, "aim": aim, "rows": rows}, reached
        if reached >= CLOSE or stuck == 2:
            break
        if tool == "mirror" and any(row["works"] > asked["low"] for row in rows):
            aim = {**aim, "low": tidy(aim["low"] * 0.9)}        # it runs out of voltage
            continue
        aim = {**aim, **{target: next_aim(target, asked[target], got[target], aim[target])
                         for target in got}}
    return best
