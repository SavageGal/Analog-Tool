"""Step 2, part 2: from a target to a transistor size, using the gm/ID method.

    python sizing.py --gain 10 --bandwidth 20 --load 1

The hand equations in amplifier.py go wrong at low current. This file replaces them
with a table of simulated transistor data (made by make_table.py). The key number is
gm/ID: how much gain-producing gm you get for each amp you spend.

For this amplifier the three choices separate nicely:
    gain       decides gm/ID, and so the gate voltage
    bandwidth  decides the current, because it sets how small RD must be
    both       decide the width: just enough to carry that current at that gm/ID
"""

import argparse
import json
import math
import sys
from bisect import bisect_right
from functools import lru_cache

from amplifier import HERE, NFET, PFET, VDD, SpiceError, simulate_amplifier

VDS = VDD / 2               # the output sits at half the supply
MAX_WIDTH = 1000            # um in total
MAX_COPY = 50               # um; anything wider is split into equal copies
MARGIN = 1.02               # aim 2% high, to cover reading between table entries


@lru_cache
def table(job="nfet"):
    return json.loads((HERE / "models" / f"{job}_table.json").read_text())


KT4 = 4 * 1.380649e-23 * 300.15             # 4kT at 27 degrees, in joules
LOWEST = 10                                 # Hz; where adding up the noise starts
SLOPE = {NFET: 0.84, PFET: 0.88}            # flicker noise falls as 1 / f^this


# -------------------------------------------------------- reading the table

@lru_cache(maxsize=4096)
def transistor(length_index, width, job="nfet"):
    """Data against gate voltage for one copy of this width.

    Reads between the two nearest widths in the table. Current per um of width
    changes slowly with width, so that is what gets interpolated.
    """
    narrow, wide, a, b = between_widths(job, length_index, width)
    return {key: [p * a + q * b for p, q in zip(narrow[key], wide[key])] for key in narrow}


def between_widths(job, length_index, width):
    """The two nearest rows of the table, and how much of each to use."""
    t = table(job)
    widths, rows = t["widths"], t["data"][length_index]
    i = min(max(bisect_right(widths, width) - 1, 0), len(widths) - 2)
    w0, w1 = widths[i], widths[i + 1]
    x = math.log(width / w0) / math.log(w1 / w0)
    return rows[i], rows[i + 1], width / w0 * (1 - x), width / w1 * x


def split(width):
    """Total width -> (number of copies, width of each)."""
    copies = math.ceil(width / MAX_COPY - 1e-9)
    return copies, width / copies


def noise_total(gm, high, transistors, steady=0.0):
    """All noise from LOWEST to `high`, in volts, as if it came in at the input.

    `transistors` lists (how many, its numbers, which kind). A noise current in any of them
    counts for as much as this voltage at the input: current / gm. `steady` is the noise
    current of resistors, in A^2/Hz.
    """
    total = steady * (high - LOWEST)
    for count, t, device in transistors:
        rest = 1 - SLOPE[device]            # the area under 1 / f^slope
        total += count * (t["hiss"] * (high - LOWEST)
                          + t["crackle"] * (high ** rest - LOWEST ** rest) / rest)
    return math.sqrt(max(total, 0.0)) / gm


def stage_gain(current, gm, gds):
    """Gain with RD chosen to put the output at half the supply."""
    return gm * VDS / (current + gds * VDS)


def bias_for_gain(length_index, width, gain):
    """Highest gate voltage that still reaches `gain`, or None.

    Highest, because more gate voltage means more current from the same width, so
    the transistor can be smaller. Returns the transistor's numbers at that bias.
    """
    copies, each = split(width)
    data = transistor(length_index, each)
    gains = [stage_gain(*point) for point in zip(data["id"], data["gm"], data["gds"])]
    for n in range(len(gains) - 1, 0, -1):
        if gains[n - 1] >= gain > gains[n]:
            x = (gains[n - 1] - gain) / (gains[n - 1] - gains[n])
            break
    else:
        return None
    vgs = table()["vgs"]

    def between(key):           # current is nearly exponential, so use logs
        a, b = data[key][n - 1], data[key][n]
        return copies * a * (b / a) ** x

    return {"vgs": vgs[n - 1] + x * (vgs[n] - vgs[n - 1]),
            **{key: between(key) for key in data}}


# ------------------------------------------------------------ the calculator

def evaluate(length_index, width, gain, load_c):
    """The full design at this width, biased to just reach `gain`."""
    point = bias_for_gain(length_index, width, gain)
    if point is None:
        return None
    rd = VDS / point["id"]
    rout = 1 / (1 / rd + point["gds"])
    copies, each = split(width)
    bandwidth = 1 / (2 * math.pi * rout * (load_c + point["cdd"]))
    return {"length": table()["lengths"][length_index], "width": width,
            "copies": copies, "each": each, "area": width * table()["lengths"][length_index],
            "vgs": point["vgs"], "vout": VDS, "current": point["id"], "rd": rd,
            "gm": point["gm"], "ro": 1 / point["gds"], "cdd": point["cdd"],
            "gmid": point["gm"] / point["id"], "density": point["id"] / width,
            "gain": point["gm"] * rout,
            "bandwidth": bandwidth,
            "noise": noise_total(point["gm"], bandwidth, [(1, point, NFET)], KT4 / rd)}


def narrowest(length_index, gain, bandwidth, load_c):
    """Smallest width at this length that reaches both targets, or None."""
    def works(width):
        design = evaluate(length_index, width, gain, load_c)
        return design if design and design["bandwidth"] >= bandwidth else None

    low = table()["widths"][0]
    if works(low):
        return works(low)
    high = low
    while not works(high):
        if high >= MAX_WIDTH:
            return None
        low, high = high, min(high * 1.15, MAX_WIDTH)
    for _ in range(12):
        middle = math.sqrt(low * high)
        low, high = (low, middle) if works(middle) else (middle, high)
    width = min(math.ceil(high * 100) / 100, MAX_WIDTH)      # round up to 0.01 um
    return works(width) or works(high)


def size(gain, bandwidth, load_c, noise=math.inf):
    """Every length that can do the job, smallest gate area first. `noise` is in volts."""
    for margin in (MARGIN, 1):              # near the limit, give up the margin
        designs = [narrowest(n, gain * margin, bandwidth * margin, load_c)
                   for n in range(len(table()["lengths"]))]
        if any(d and d["noise"] <= noise for d in designs):
            break
    return sorted((d for d in designs if d and d["noise"] <= noise), key=lambda d: d["area"])


def check_targets(gain, bandwidth, load):
    """Units: V/V, MHz, pF. Returns a message, or None if they are usable."""
    if not all(math.isfinite(x) and x > 0 for x in (gain, bandwidth, load)):
        return "Every value must be a number greater than zero."
    if not (0.01 <= bandwidth <= 10000 and 0.001 <= load <= 1000):
        return ("Bandwidth can be 0.01 to 10,000 MHz, "
                "and the load 0.001 to 1,000 pF.")
    if gain < 1:
        return "Ask for a gain of at least 1."
    return None


def best_gain(bandwidth, load_c):
    """The most gain any size can give at this bandwidth, to help when none fits."""
    low, high = 0.0, 40.0
    for _ in range(9):
        middle = (low + high) / 2
        low, high = (middle, high) if size(middle, bandwidth, load_c) else (low, middle)
    return low


def curves():
    """gm/ID against current per um, one curve per length, for the chart."""
    t = table()
    n = t["widths"].index(10)
    return [{"length": length,
             "points": [[i / 10, gm / i] for i, gm in
                        zip(t["data"][m][n]["id"], t["data"][m][n]["gm"])]}
            for m, length in enumerate(t["lengths"])]


def run_sizing(gain, bandwidth, load, length=None, noise=math.inf):
    """The whole of step 2. Units: V/V, MHz, pF, um, uV."""
    load_c = load * 1e-12
    designs = size(gain, bandwidth * 1e6, load_c, noise / 1e6)
    if not designs:
        loud = size(gain, bandwidth * 1e6, load_c)
        if loud:
            return {"designs": [], "best_noise": min(d["noise"] for d in loud)}
        return {"designs": [], "best_gain": best_gain(bandwidth * 1e6, load_c)}
    chosen = next((d for d in designs if d["length"] == length), designs[0])
    sim, sweep, _ = simulate_amplifier(chosen["rd"], chosen["vgs"], chosen["each"],
                                       chosen["length"], load_c, chosen["copies"])
    return {"designs": designs, "chosen": chosen, "sim": sim, "sweep": sweep,
            "curves": curves()}


def main():
    p = argparse.ArgumentParser(description="Size a common-source amplifier")
    p.add_argument("--gain", type=float, default=10, help="voltage gain, V/V")
    p.add_argument("--bandwidth", type=float, default=20, help="bandwidth, MHz")
    p.add_argument("--load", type=float, default=1, help="load capacitor, pF")
    a = p.parse_args()
    problem = check_targets(a.gain, a.bandwidth, a.load)
    if problem:
        p.error(problem)
    try:
        result = run_sizing(a.gain, a.bandwidth, a.load)
    except SpiceError as error:
        sys.exit(str(error))
    if not result["designs"]:
        sys.exit("No size reaches that. The most gain available at this bandwidth "
                 f"and load is about {result['best_gain']:.1f}.")
    print("Sizes that work, smallest first")
    print(f"  {'L (um)':>7}{'W (um)':>9}{'gm/ID':>8}{'ID (uA)':>10}")
    for d in result["designs"]:
        print(f"  {d['length']:7}{d['width']:9.2f}{d['gmid']:8.1f}{d['current'] * 1e6:10.3g}")
    d, sim = result["chosen"], result["sim"]
    print(f"\nChosen: W = {d['width']:.2f} um ({d['copies']} x {d['each']:.2f}), "
          f"L = {d['length']} um, RD = {d['rd'] / 1e3:.3g} kohm, VGS = {d['vgs']:.3f} V")
    print(f"  Gain:      asked {a.gain:.3g}, simulated {sim['gain']:.3g}")
    print(f"  Bandwidth: asked {a.bandwidth:.3g} MHz, "
          f"simulated {sim['bandwidth'] / 1e6:.3g} MHz")


if __name__ == "__main__":
    main()
