"""Simulate transistors at many sizes and bias points, and save tables.

    python make_table.py        writes models/*_table.json (about a minute)

You only need to run this if you change the transistor models or the voltages below.
The app comes with the finished tables.

Each table holds one transistor doing one job, with the voltages it has in that job:
    nfet    the amplifier's NMOS: source at ground, drain at 0.9 V
    pair    an NMOS of the differential pair: gate and drain fixed, source moves
    mirror  a PMOS of the current mirror: gate tied to drain

For every length, width and gate-source voltage (always written as a positive number)
a table stores:
    id    drain current, A
    gm    how much the current changes with gate voltage, S
    gds   how much the current changes with drain voltage, S
    cdd   capacitance the transistor itself adds at the drain, F
    cgg   capacitance of its gate, F (mirror only)
"""

import json
import math
import os
from concurrent.futures import ThreadPoolExecutor

from amplifier import (HERE, MODEL, NFET, PFET, PMODEL, VDD, SpiceError, run_spice)

VCM = 1.1               # voltage on both inputs of the differential pair
PAIR_DRAIN = 1.2        # close to what the mirror leaves at the pair's drains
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
STEP = 0.025


def characterize(job, width, length):
    """One copy of the transistor per gate-source voltage, all in a single run."""
    model, device, _, _, (start, stop), voltages = JOBS[job]
    steps = [round(start + n * STEP, 4) for n in range(round((stop - start) / STEP) + 1)]
    body = VDD if device == PFET else 0
    copies = []
    for n, v in enumerate(steps):
        drain, gate, source = voltages(v)
        copies.append(f"Vd{n} d{n} 0 dc {drain:.5g} ac 1\nVg{n} g{n} 0 {gate:.5g}\n"
                      f"Vs{n} s{n} 0 {source:.5g}\n"
                      f"X{n} d{n} g{n} s{n} body {device} w={width} l={length}")
    keys = ("id", "gm", "gds") + (("cgg",) if job == "mirror" else ())
    inside = [[f"@m.x{n}.m{device}[{key}]" for n in range(len(steps))] for key in keys]
    name = f"table_{job}_{width}_{length}"
    netlist = "\n".join([
        f"* Transistor data: {job}, W={width} um, L={length} um", model,
        f"Vbody body 0 {body}", *copies, ".control", "set wr_singlescale",
        "save all " + " ".join(sum(inside, [])), "op",
        *(f"wrdata {name}_{n}.txt {' '.join(names)}" for n, names in enumerate(inside)),
        f"ac lin 1 {FREQ} {FREQ}",
        f"wrdata {name}_ac.txt " + " ".join(f"imag(i(Vd{n}))" for n in range(len(steps))),
        "quit", ".endc", ".end", ""])
    *dc, ac = run_spice(name, netlist, [f"{name}_{n}.txt" for n in range(len(keys))]
                        + [f"{name}_ac.txt"])
    columns = [[abs(x) for x in rows[0][-len(steps):]] for rows in dc]
    columns.append([-i / (2 * math.pi * FREQ) for i in ac[0][-len(steps):]])
    if any(len(column) != len(steps) for column in columns):
        raise SpiceError(f"{name} has the wrong number of points")
    return dict(zip((*keys, "cdd"),
                    ([float(f"{x:.5g}") for x in column] for column in columns)))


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
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        for job in JOBS:
            make(job, pool)


if __name__ == "__main__":
    main()
