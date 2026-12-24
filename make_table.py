"""Simulate transistors at many sizes and bias points, and save tables.

    python make_table.py        writes models/*_table.json (about a minute)
    python make_table.py mirror pair     only these tables

You only need to run this if you change the transistor models or the voltages below.
The app comes with the finished tables.

Each table holds one transistor doing one job, with the voltages it has in that job:
    nfet    the amplifier's NMOS: source at ground, drain at 0.9 V
    pair    an NMOS of the differential pair: gate and drain fixed, source moves
    mirror  a PMOS of the current mirror: gate tied to drain
    sink    an NMOS that copies a current: source at ground, drain at 0.9 V, long
    driver  a PMOS in the op-amp's second stage: drain at the op-amp's output
The folded-cascode op-amp stacks two transistors on each side of its output. The one next
to the supply or ground has little voltage, and the cascode shields it from the output:
    low_n, low_p    the NMOS next to ground and the PMOS next to the supply
    top_n, top_p    their cascodes, with the drain at the op-amp's output
A name that ends in _hot is for the conditions where most gain is lost: 125 degrees, with
slow NMOS and fast PMOS transistors.

For every length, width and gate-source voltage (always written as a positive number)
a table stores:
    id    drain current, A
    gm    how much the current changes with gate voltage, S
    gds   how much the current changes with drain voltage, S
    cdd   capacitance the transistor itself adds at the drain, F
    cgg   capacitance of its gate, F (not in the _hot tables)
    gmb   how much the current changes with the source's voltage alone, S (top_ only). A
          cascode's source moves, and its body doesn't, which helps it a little.
    match how alike two of them are, 1/V^2 (pair, mirror, sink and low_ only). One over its square root
          is the standard deviation of the gate voltage that gives a certain current. In
          this form it grows with width, like the others.
    hiss  thermal noise of the drain current, A^2/Hz (nfet, pair, mirror and low_ only)
    crackle  its flicker noise at 1 Hz, A^2/Hz (the same tables)
"""

import json
import math
import os
import sys
from concurrent.futures import ThreadPoolExecutor

from amplifier import (HERE, MODEL, NFET, PFET, PMODEL, VDD, SpiceError, conditions,
                       run_spice)

VCM = 1.1               # voltage on both inputs of the differential pair
PAIR_DRAIN = 1.05       # close to what the mirror leaves at the pair's drains
ROOM = 0.25             # V, across the lower transistor of a cascode
FREQ = 1e6              # for measuring cdd

# Widths are closer together where a model changes from one parameter set to the next.
NFET_WIDTHS = [0.42, 0.5, 0.6, 0.7, 0.85, 1, 1.3, 1.7, 2.2, 3, 4, 5, 6, 7, 10, 20, 50]
PFET_WIDTHS = [0.42, 0.55, 0.8, 1, 1.3, 1.7, 2.2, 3, 4, 5, 6, 7, 10, 20, 50]
PAIR_LENGTHS = [0.35, 0.5, 0.7, 1, 1.5, 2, 3, 4]

# For each job: the model, the sizes, the gate-source voltages (start, stop), and the
# drain, gate and source voltages at a given gate-source voltage v.
JOBS = {
    "nfet": (MODEL, NFET, NFET_WIDTHS, [0.15, 0.18, 0.25, 0.35, 0.5, 0.7, 1, 1.5, 2, 3],
             (0.3, 1.8), lambda v: (VDD / 2, v, 0)),
    "pair": (MODEL, NFET, NFET_WIDTHS, PAIR_LENGTHS,
             (0.3, 1.1), lambda v: (PAIR_DRAIN, VCM, VCM - v)),
    "mirror": (PMODEL, PFET, PFET_WIDTHS, PAIR_LENGTHS,
               (0.2, 1.2), lambda v: (VDD - v, VDD - v, VDD)),
}
JOBS["sink"] = (MODEL, NFET, NFET_WIDTHS, [0.35, 0.5, 0.7, 1, 1.5, 2, 3, 4, 6, 8],
                (0.3, 1.3), lambda v: (VDD / 2, v, 0))
JOBS["low_n"] = (MODEL, NFET, NFET_WIDTHS, PAIR_LENGTHS, (0.4, 1.1), lambda v: (ROOM, v, 0))
JOBS["top_n"] = (MODEL, NFET, NFET_WIDTHS, [0.18, 0.25, 0.35, 0.5, 0.7, 1], (0.4, 1.2),
                 lambda v: (VCM, ROOM + v, ROOM))
JOBS["low_p"] = (PMODEL, PFET, PFET_WIDTHS, PAIR_LENGTHS, (0.2, 1.1),
                 lambda v: (VDD - ROOM, VDD - v, VDD))
JOBS["top_p"] = (PMODEL, PFET, PFET_WIDTHS, [0.35, 0.5, 0.7, 1, 1.5, 2], (0.2, 1.2),
                 lambda v: (VCM, VDD - ROOM - v, VDD - ROOM))
# Hot transistors need less gate voltage, so these tables start lower
JOBS["pair_hot"] = JOBS["pair"][:4] + ((0.2, 1.1), JOBS["pair"][5])
JOBS["mirror_hot"] = JOBS["mirror"][:4] + ((0.05, 1.2), JOBS["mirror"][5])
JOBS["driver_hot"] = JOBS["mirror"][:4] + ((0.05, 1.2), lambda v: (VCM, VDD - v, VDD))
HOT = ("fs", 125)               # see corners.py
STEP = 0.025
NOISES = {"id": "hiss", "1overf": "crackle"}     # ngspice's names, and ours


def characterize(job, width, length):
    """One copy of the transistor per gate-source voltage, all in a single run."""
    conditions.set(HOT if job.endswith("_hot") else None)
    model, device, _, _, (start, stop), voltages = JOBS[job]
    steps = [round(start + n * STEP, 4) for n in range(round((stop - start) / STEP) + 1)]
    body = VDD if device == PFET else 0
    copies = []
    for n, v in enumerate(steps):
        drain, gate, source = voltages(v)
        copies.append(f"Vd{n} d{n} 0 dc {drain:.5g} ac 1\nVg{n} g{n} 0 {gate:.5g}\n"
                      f"Vs{n} s{n} 0 {source:.5g}\n"
                      f"X{n} d{n} g{n} s{n} body {device} w={width} l={length}\n"
                      f"F{n} 0 sum Vd{n} 1")
    keys = ("id", "gm", "gds") + (() if job.endswith("_hot") else ("cgg",))
    if job.startswith("top_"):
        keys += ("gmb",)
    inside = [[f"@m.x{n}.m{device}[{'gmbs' if key == 'gmb' else key}]" for n in range(len(steps))] for key in keys]
    name = f"table_{job}_{width}_{length}"
    # Through Rsum, a noise current in A becomes the same number in V
    noisy = job in ("nfet", "pair", "mirror", "low_n", "low_p")
    noise = ["noise v(sum) Vd0 dec 1 1 10 1", "setplot noise1"] + [
        f"wrdata {name}_{kind}.txt " + " ".join(f"onoise.m.x{n}.m{device}.{kind}"
                                                for n in range(len(steps)))
        for kind in NOISES] if noisy else []
    netlist = "\n".join([
        f"* Transistor data: {job}, W={width} um, L={length} um", model,
        f"Vbody body 0 {body}", "Rsum sum 0 1", *copies, ".control", "set wr_singlescale",
        "save all " + " ".join(sum(inside, [])), "op",
        *(f"wrdata {name}_{n}.txt {' '.join(names)}" for n, names in enumerate(inside)),
        f"ac lin 1 {FREQ} {FREQ}",
        f"wrdata {name}_ac.txt " + " ".join(f"imag(i(Vd{n}))" for n in range(len(steps))),
        *noise, "quit", ".endc", ".end", ""])
    found = run_spice(name, netlist, [f"{name}_{n}.txt" for n in range(len(keys))]
                      + [f"{name}_ac.txt"]
                      + [f"{name}_{kind}.txt" for kind in NOISES if noisy])
    dc, ac, noises = found[:len(keys)], found[len(keys)], found[len(keys) + 1:]
    columns = [[abs(x) for x in rows[0][-len(steps):]] for rows in dc]
    columns.append([-i / (2 * math.pi * FREQ) for i in ac[0][-len(steps):]])
    if any(len(column) != len(steps) for column in columns):
        raise SpiceError(f"{name} has the wrong number of points")
    names = (*keys, "cdd")
    if job in ("pair", "mirror", "sink", "low_n", "low_p"):
        from mismatch import spread             # it needs this file, so not at the top
        names += ("match",)
        columns.append([(gm / s) ** 2 for gm, s in zip(
            columns[1], spread(device, width, length, body, [voltages(v) for v in steps]))])
    if noisy:
        names += tuple(NOISES.values())
        columns += [[x * x for x in rows[0][-len(steps):]] for rows in noises]
    return {name: [float(f"{x:.5g}") for x in column] for name, column in zip(names, columns)}


def make(job, pool):
    _, _, widths, lengths, (start, stop), _ = JOBS[job]
    rows = [[pool.submit(characterize, job, w, l) for w in widths] for l in lengths]
    path = HERE / "models" / f"{job}_table.json"
    path.write_text(json.dumps({
        "widths": widths, "lengths": lengths,
        "vgs": [round(start + n * STEP, 4) for n in range(round((stop - start) / STEP) + 1)],
        "data": [[cell.result() for cell in row] for row in rows]}, separators=(",", ":")))
    print(f"Wrote {path}")


def main():
    jobs = sys.argv[1:] or JOBS
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        for job in jobs:
            make(job, pool)


if __name__ == "__main__":
    main()
