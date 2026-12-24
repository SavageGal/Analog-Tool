"""Step 2, part 1: simulate the transistor at many sizes and gate voltages.

    python make_table.py        writes models/nfet_table.json (about a minute)

You only need to run this if you change the transistor model. The app comes with
the finished table, and sizing.py reads it.

Every entry has the drain at half the supply (0.9 V), because that is where the
amplifier's output sits. For each width, length and gate voltage it stores:
    id    drain current, A
    gm    how much the current changes with gate voltage, S
    gds   how much the current changes with drain voltage, S
    cdd   capacitance the transistor itself adds at the drain, F
"""

import json
import math
import os
from concurrent.futures import ThreadPoolExecutor

from amplifier import HERE, MODEL, NFET, VDD, SpiceError, run_spice

TABLE = HERE / "models" / "nfet_table.json"
# Closer together where the SKY130 model changes from one parameter set to the next
WIDTHS = [0.42, 0.5, 0.6, 0.7, 0.85, 1, 1.3, 1.7, 2.2, 3, 4, 5, 6, 7, 10, 20, 50]   # um
LENGTHS = [0.15, 0.18, 0.25, 0.35, 0.5, 0.7, 1, 1.5, 2, 3]   # um
START, STOP, STEP = 0.3, 1.8, 0.025                          # gate voltage, V
FREQ = 1e6                                                   # for measuring cdd


def characterize(size):
    width, length = size
    name = f"table_{width}_{length}"
    device = f"@m.xm1.m{NFET}"
    gates = [START + n * STEP for n in range(round((STOP - START) / STEP) + 1)]
    # One swept transistor for the currents, then one copy per gate voltage so that
    # a single AC run measures the drain capacitance at every bias.
    copies = "\n".join(
        f"Vg{n} g{n} 0 {vgs:.4g}\nVd{n} d{n} 0 dc {VDD / 2} ac 1\n"
        f"X{n} d{n} g{n} 0 0 {NFET} w={width} l={length}"
        for n, vgs in enumerate(gates))
    netlist = f"""* Transistor data for W={width} um, L={length} um
{MODEL}
Vg gate 0 {START}
Vd drain 0 {VDD / 2}
XM1 drain gate 0 0 {NFET} w={width} l={length}
{copies}
.control
set wr_singlescale
save all {device}[id] {device}[gm] {device}[gds]
dc Vg {START} {STOP + STEP / 10} {STEP}
wrdata {name}_dc.txt {device}[id] {device}[gm] {device}[gds]
ac lin 1 {FREQ} {FREQ}
wrdata {name}_ac.txt {" ".join(f"imag(i(Vd{n}))" for n in range(len(gates)))}
quit
.endc
.end
"""
    dc, ac = run_spice(name, netlist, [f"{name}_dc.txt", f"{name}_ac.txt"])
    cdd = [-i / (2 * math.pi * FREQ) for i in ac[0][1:]]
    if not len(dc) == len(cdd) == len(gates):
        raise SpiceError(f"{name} has the wrong number of points")
    short = [[float(f"{x:.5g}") for x in column] for column in
             ([r[1] for r in dc], [r[2] for r in dc], [r[3] for r in dc], cdd)]
    return dict(zip(("id", "gm", "gds", "cdd"), short))


def main():
    sizes = [(w, l) for l in LENGTHS for w in WIDTHS]
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        data = dict(zip(sizes, pool.map(characterize, sizes)))
    TABLE.write_text(json.dumps({
        "widths": WIDTHS, "lengths": LENGTHS,
        "vgs": [round(START + n * STEP, 4) for n in range(len(data[sizes[0]]["id"]))],
        "data": [[data[w, l] for w in WIDTHS] for l in LENGTHS]},
        separators=(",", ":")))
    print(f"Wrote {TABLE}")


if __name__ == "__main__":
    main()
