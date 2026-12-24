"""Step 13: size a current mirror, which copies a current.

    python mirror.py --input 10 --output 20 --low 0.3 --within 5 --random 5

One transistor turns the reference current into a gate voltage. A second one with the same
gate voltage then carries the same current, or a multiple of it if several copies stand side
by side. Almost every analog chip is full of these.

The copy is never perfect, for two reasons:
    steady error   the current rises a little with the output voltage, and drops when
                   there is too little voltage left for the transistor to work
    random error   two transistors drawn alike come out slightly different

The choices, in order:
    ratio      decides how many equal units each side gets
    gm/ID      low copies more accurately, but needs more voltage at the output
    length     longer means steadier and better matched, but larger
    cascode    a second transistor on top holds the first one's voltage still

The calculator gets the widths from a table and estimates the random error by hand. The
steady error depends on the whole curve, so it simulates the candidates, many at once and
the smallest first, until one is good enough.
"""

import argparse
import math
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import diffpair
from amplifier import MODEL, NFET, VDD, SpiceError, run_spice
from sizing import MAX_COPY, table

GMIDS = (6, 7, 8, 9.5, 11, 13, 15, 17, 19, 21)      # per volt; tried at every length
MOST_UNITS = 10                 # on either side
RATIO_ERROR = 0.002             # how close the units must come to the wanted ratio
SIGMAS = diffpair.SIGMAS        # the random error covers 997 of 1,000 mirrors
CASCODE_LENGTH = 0.5            # um; short, because it only has to shield the other one
CASCODE_GMID = 16
ROOMS = (0.0, 0.04, 0.08, 0.13)             # V; how much more than its minimum the lower
                                # transistor of a cascode gets
STEP = 0.01                     # V, between output voltages
AT_ONCE = 20                    # mirrors in one simulator run
MARGIN = 0.95                   # use this much of the allowed errors


# ------------------------------------------------------------ the calculator

def units(current_in, current_out):
    """The smallest whole numbers with this ratio, or None."""
    wanted = current_out / current_in
    pairs = [(p, q) for p in range(1, MOST_UNITS + 1) for q in range(1, MOST_UNITS + 1)
             if abs(q / p / wanted - 1) <= RATIO_ERROR]
    return min(pairs, key=sum) if pairs else None


def random_error(gmid, match, p, q):
    """The spread of the output current as a fraction, one standard deviation.

    A gate voltage that is off by dV changes the current by gm x dV, so gm/ID x dV of it.
    `match` belongs to one unit, and more units average out more.
    """
    return gmid * math.sqrt(1 / (p * match) + 1 / (q * match))


def candidates(current_in, p, q, cascode, low):
    """Every design to consider, with the numbers known by hand."""
    each, found = current_in / p, []
    lengths = table("sink")["lengths"]
    top = None
    if cascode:
        index = lengths.index(CASCODE_LENGTH)
        top = diffpair.fit_width("sink", index, each, "gmid", CASCODE_GMID)
        top = top and diffpair.round_up("sink", index, top, each)
        if not top or top["width"] > MAX_COPY:
            return []
    for index, length in enumerate(lengths):
        for gmid in GMIDS:
            unit = diffpair.fit_width("sink", index, each, "gmid", gmid)
            unit = unit and diffpair.round_up("sink", index, unit, each)
            if not unit or unit["width"] > MAX_COPY:
                continue
            d = {"length": length, "p": p, "q": q, "current": current_in,
                 "wanted": each * q, "unit": unit, "gmid": unit["gmid"], "vgs": unit["vgs"],
                 "minimum": 2 / unit["gmid"],
                 "random": random_error(unit["gmid"], unit["match"], p, q),
                 "slope": unit["gds"] / unit["id"], "cascode": None,
                 "area": (p + q) * unit["width"] * length}
            if not cascode:
                found.append(d)
                continue
            for room in ROOMS:
                bottom = d["minimum"] + room
                if bottom < low + 0.1:              # something must be left for the cascode
                    # Its source sits at `bottom`, so its gate goes that much higher, and a
                    # little more for the body effect
                    found.append({**d, "cascode": top, "bottom": bottom,
                                  "bias": top["vgs"] + bottom * 1.2,
                                  "area": d["area"] + (p + q) * top["width"] * CASCODE_LENGTH})
    return found


def circuit(d, name="", output="out"):
    """One mirror, without its supply. `output` is the node that takes the copied current."""
    def fet(label, nodes, t, length, copies):
        return f"X{label}{name} {nodes} 0 {NFET} w={t['each']:.6g} l={length} m={copies}"

    unit, p, q = d["unit"], d["p"], d["q"]
    lines = [f"Iref{name} vdd gate{name} {d['current']:.6g}"]
    if not d["cascode"]:
        return "\n".join(lines + [
            fet("m1", f"gate{name} gate{name} 0", unit, d["length"], p),
            fet("m2", f"{output} gate{name} 0", unit, d["length"], q)])
    top = d["cascode"]
    return "\n".join(lines + [
        bias(d, name),
        fet("m1", f"low{name} gate{name} 0", unit, d["length"], p),
        fet("m3", f"gate{name} bias{name} low{name}", top, CASCODE_LENGTH, p),
        fet("m2", f"mid{name} gate{name} 0", unit, d["length"], q),
        fet("m4", f"{output} bias{name} mid{name}", top, CASCODE_LENGTH, q)])


def bias(d, name=""):
    """What makes the cascodes' gate voltage: a transistor, or a source while searching."""
    if not d.get("helper"):
        return f"Vbias{name} bias{name} 0 {d['bias']:.6g}"
    t = d["helper"]
    return (f"Ibias{name} vdd bias{name} {t['current']:.6g}\n"
            f"Xm5{name} bias{name} bias{name} 0 0 {NFET} w={t['each']:.6g} l={t['length']} "
            f"m={t['copies']}")


# ------------------------------------------------------------- the simulation

def sweep(designs, name):
    """[output voltage, one current for each design]"""
    parts = [f"{circuit(d, f'_{n}', f'out_{n}')}\nVo_{n} out out_{n} 0"
             for n, d in enumerate(designs)]
    currents = " ".join(f"i(Vo_{n})" for n in range(len(designs)))
    return run_spice(name, "\n".join([
        "* Current mirrors", MODEL, f"Vdd vdd 0 {VDD}", "Vout out 0 0.9", *parts, f""".control
set wr_singlescale
dc Vout 0 {VDD} {STEP}
wrdata {name}.txt {currents}
quit
.endc
.end
"""]), [f"{name}.txt"])[0]


def read(d, curve, low):
    """What one curve says about its mirror."""
    off = [(v, i / d["wanted"] - 1) for v, i in curve]
    middle = min(range(len(curve)), key=lambda n: abs(curve[n][0] - VDD / 2))
    (v0, i0), (v1, i1) = curve[middle - 5], curve[middle + 5]
    error = max(abs(e) for v, e in off if v >= low - STEP / 2)
    within = d.get("within", 1)
    # The lowest voltage from which everything above stays within the target
    works = next((v for v, e in reversed(off) if abs(e) > within), -STEP) + STEP
    return {"error": error, "output": curve[middle][1], "works": works,
            "rout": (v1 - v0) / (i1 - i0) if i1 > i0 else math.inf}


def simulate(d, load_c=0):
    """The mirror on its own. (corners.py passes a load, which a steady current ignores.)"""
    curve = [[v, i] for v, i in sweep([d], "mirror")]
    return read(d, curve, d["low"]), curve


# ----------------------------------------------------------------- the whole step

def check_targets(input_, output, low, within, random, cascode):
    """Units: uA, uA, V, percent, percent, 0 or 1. Returns a message, or None if usable."""
    if cascode not in (0, 1):
        return "Choose one of the two circuits."
    if not all(math.isfinite(x) and x > 0 for x in (input_, output, low, within, random)):
        return "Every value must be a number greater than zero."
    if not (0.1 <= input_ <= 1000 and 0.1 <= output <= 5000):
        return "The reference can be 0.1 to 1,000 µA, and the output 0.1 to 5,000 µA."
    if not units(input_, output):
        return (f"The output must be a ratio of whole numbers up to {MOST_UNITS} times the "
                "reference, such as 2, 1/2 or 3/2. Mirrors are built from equal units.")
    if not 0.1 <= low <= 1.2:
        return "The lowest output voltage can be 0.1 to 1.2 V."
    if not (0.1 <= within <= 30 and 0.3 <= random <= 50):
        return "The steady error can be 0.1 to 30%, and the random error 0.3 to 50%."
    return None


def run_mirror(input_, output, low, within, random, cascode):
    """Design and simulate a mirror. Units as in check_targets."""
    p, q = units(input_, output)
    steady, luck = within / 100, random / 100
    every = candidates(input_ * 1e-6, p, q, bool(cascode), low)
    calm = [d for d in every if SIGMAS * d["random"] <= luck * MARGIN]
    result = {"chosen": None, "within": steady, "random": luck,
              "best_random": min((SIGMAS * d["random"] for d in every), default=None)}
    if not calm:
        return result
    calm.sort(key=lambda d: d["area"])
    for d in calm:
        d.update(low=low, within=steady)
    chosen, errors = smallest(calm, steady * MARGIN)
    if not chosen:
        return {**result, "best_error": min(errors)}
    if chosen["cascode"]:
        chosen["helper"] = bias_transistor(chosen)
    sim, curve = simulate(chosen)
    return {**result, "chosen": chosen, "sim": sim, "curve": curve}


def smallest(designs, allowed):
    """The first design with a steady error within `allowed`, and all errors seen."""
    batches = [designs[i:i + AT_ONCE] for i in range(0, len(designs), AT_ONCE)]
    cores, seen = os.cpu_count() or 1, []

    def errors(number):
        rows = sweep(batches[number], f"mirrors_{number}")
        return [read(d, [[row[0], row[1 + n]] for row in rows], d["low"])["error"]
                for n, d in enumerate(batches[number])]

    with ThreadPoolExecutor(cores) as pool:
        for first in range(0, len(batches), cores):
            group = range(first, min(first + cores, len(batches)))
            seen += sum(pool.map(errors, group), [])
            for d, error in zip(designs, seen):
                if error <= allowed:
                    return d, seen
    return None, seen


def bias_transistor(d):
    """A transistor that makes the cascode's gate voltage from one more unit of current."""
    each = d["current"] / d["p"]
    for index in range(len(table("sink")["lengths"])):
        t = diffpair.fit_width("sink", index, each, "vgs", d["bias"])
        # The narrowest one gets its current, but not always this voltage
        if t and abs(t["vgs"] - d["bias"]) < 0.02:
            t = diffpair.round_up("sink", index, t, each)
            return {**t, "length": table("sink")["lengths"][index],
                    "current": each}
    return None


def main():
    parser = argparse.ArgumentParser(description="Size a current mirror.")
    parser.add_argument("--input", type=float, default=10, help="uA, the reference")
    parser.add_argument("--output", type=float, default=20, help="uA")
    parser.add_argument("--low", type=float, default=0.3, help="V, lowest output voltage")
    parser.add_argument("--within", type=float, default=5, help="steady error, percent")
    parser.add_argument("--random", type=float, default=5, help="random error, percent")
    parser.add_argument("--cascode", action="store_true")
    a = parser.parse_args()
    asked = (a.input, a.output, a.low, a.within, a.random, int(a.cascode))
    problem = check_targets(*asked)
    if problem:
        parser.error(problem)
    try:
        r = run_mirror(*asked)
    except SpiceError as error:
        sys.exit(str(error))
    d = r["chosen"]
    if not d:
        sys.exit("Nothing reaches that. Best random error "
                 f"{r['best_random'] or math.nan:.1%}, best steady error with an allowed random "
                 f"error {r.get('best_error', math.nan):.1%}.")
    print(f"{d['p']} + {d['q']} units of {d['unit']['width']:.2f} / {d['length']:g} um, "
          f"gm/ID {d['gmid']:.1f}, gate {d['vgs']:.2f} V, {d['area']:.0f} um2")
    if d["cascode"]:
        print(f"Cascodes of {d['cascode']['width']:.2f} / {CASCODE_LENGTH} um, gates at "
              f"{d['bias']:.2f} V, made by "
              f"{d['helper']['width']:.2f} / {d['helper']['length']:g} um" if d["helper"] else "")
    print(f"Random error, 3 sigma, by hand: {SIGMAS * d['random']:.1%} (allowed {a.random:g}%)")
    s = r["sim"]
    print(f"Steady error from {a.low:g} V up: {s['error']:.1%} (allowed {a.within:g}%)")
    print(f"Works from {s['works']:.2f} V. Output resistance {s['rout'] / 1e6:.3g} Mohm")


if __name__ == "__main__":
    main()
