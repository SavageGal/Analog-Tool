"""Step 1: one-transistor (common-source) amplifier, by hand and by simulation.

    python amplifier.py                  the default design, 100 uA
    python amplifier.py --current 5      same transistor, 5 uA
    python amplifier.py --help           everything you can change

The script does four things, in this order:
    1. measure_transistor()  simulates one transistor to get Vt, k' and lambda
    2. hand_design()         uses those three numbers in the textbook equations
    3. simulate_amplifier()  simulates the full amplifier at the same bias
    4. prints both side by side and saves a plot
"""

import argparse
import math
import os
import shutil
import subprocess
import sys
from contextvars import ContextVar
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "output"

VDD = 1.8            # supply voltage, V
NFET = "sky130_fd_pr__nfet_01v8"
PFET = "sky130_fd_pr__pfet_01v8_lvt"      # low threshold, to leave voltage headroom
MODEL = f"""\
.include "../models/nfet_01v8.spice"
.include "../models/{NFET}__tt.corner.spice\""""
PMODEL = f"""\
.include "../models/pfet_01v8_lvt.spice"
.include "../models/{PFET}__tt.corner.spice\""""

# What the simulations run at: (which transistors, degrees Celsius), or None for typical
# ones at 27 degrees. It can also hold a supply voltage and a name for the folder.
# corners.py and tolerance.py change it, separately in each thread.
conditions = ContextVar("conditions", default=None)


class SpiceError(Exception):
    """The simulator is missing or could not run a circuit."""


# ---------------------------------------------------------------- simulator

def find_ngspice():
    """Use the copy in this folder, then $NGSPICE, then whatever is installed."""
    if os.name == "nt":
        candidates = [HERE / "Spice64/bin/ngspice_con.exe",
                      os.environ.get("NGSPICE"),
                      shutil.which("ngspice_con"),
                      r"C:\Spice64\bin\ngspice_con.exe"]
    else:
        candidates = [os.environ.get("NGSPICE"), shutil.which("ngspice")]
    for path in candidates:
        if path and Path(path).exists():
            return str(path)
    raise SpiceError("Could not find the ngspice simulator. See README.md.")


def run_spice(name, netlist, outputs):
    """Write output/<name>.cir, run it, and return the data files it made."""
    folder = OUT
    if conditions.get():
        kind, degrees, *more = conditions.get()
        supply, folder_name = more or (VDD, f"{kind}_{degrees}")
        folder = OUT / folder_name              # its own, so that runs can overlap
        title, rest = netlist.split("\n", 1)
        rest = rest.replace("__tt.corner", f"__{kind}.corner")
        rest = rest.replace(f"\nVdd vdd 0 {VDD}\n", f"\nVdd vdd 0 {supply:.6g}\n")
        netlist = f"{title}\n.temp {degrees}\n{rest}".replace('"../models', '"../../models')
    folder.mkdir(parents=True, exist_ok=True)
    for output in outputs:                      # never read a stale result
        (folder / output).unlink(missing_ok=True)
    (folder / f"{name}.cir").write_text(netlist)
    # Without this flag Windows flashes a console window on every simulation.
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    # One core each. corners.py runs many at once, and they would wait for each other.
    env = {**os.environ, "OMP_THREAD_LIMIT": "1"}
    try:
        result = subprocess.run([find_ngspice(), "-b", f"{name}.cir"], cwd=folder,
                                stdin=subprocess.DEVNULL, capture_output=True,
                                text=True, errors="replace", timeout=60,
                                creationflags=no_window, env=env)
    except subprocess.TimeoutExpired:
        raise SpiceError("The simulation took over a minute, so it was stopped.")
    if not all((folder / output).exists() for output in outputs):
        raise SpiceError(f"ngspice failed on {folder / name}.cir:\n"
                         f"{result.stdout}\n{result.stderr}")
    return [read_table(folder / output) for output in outputs]


def read_table(path):
    return [[float(x) for x in line.split()]
            for line in path.read_text().splitlines() if line.strip()]


# --------------------------------------------------- 1. measure a transistor

def measure_transistor(width, length):
    """Get Vt, k' and lambda for the square-law model from two sweeps."""
    netlist = f"""* One transistor: sweep the gate, then sweep the drain
{MODEL}
Vg gate 0 0.8
Vd drain 0 {VDD / 2}
XM1 drain gate 0 0 {NFET} w={width} l={length}
.control
set wr_singlescale
dc Vg 0.75 0.90 0.01
wrdata transistor_gate.txt -i(Vd)
dc Vd 0.7 1.1 0.1
wrdata transistor_drain.txt -i(Vd)
quit
.endc
.end
"""
    gate, drain = run_spice("transistor", netlist,
                            ["transistor_gate.txt", "transistor_drain.txt"])

    # Channel-length modulation: the straight line ID = I0 * (1 + lambda*VDS)
    slope, i0 = fit_line([(vds, i) for vds, i in drain])
    lam = slope / i0

    # Square law: sqrt(ID) is a straight line in VGS that crosses zero at Vt
    slope, intercept = fit_line([(vgs, math.sqrt(i)) for vgs, i in gate])
    vt = -intercept / slope
    k = 2 * slope**2 / (width / length) / (1 + lam * VDD / 2)
    return vt, k, lam


def fit_line(points):
    n = len(points)
    mx = sum(x for x, _ in points) / n
    my = sum(y for _, y in points) / n
    slope = (sum((x - mx) * (y - my) for x, y in points)
             / sum((x - mx) ** 2 for x, _ in points))
    return slope, my - slope * mx


# ------------------------------------------------------------ 2. by hand

def hand_design(vt, k, lam, current, width, length, load_c):
    """The textbook equations, in the order you would do them on paper."""
    vds = VDD / 2                                   # centre the output
    rd = (VDD - vds) / current                      # Ohm's law
    clm = 1 + lam * vds
    vov = math.sqrt(2 * current / (k * (width / length) * clm))
    vgs = vt + vov
    gm = 2 * current / vov
    ro = clm / (lam * current)
    rout = rd * ro / (rd + ro)
    return {"rd": rd, "vov": vov, "vgs": vgs, "current": current, "vout": vds,
            "gm": gm, "ro": ro, "gain": gm * rout,
            "bandwidth": 1 / (2 * math.pi * rout * load_c)}


# ------------------------------------------------------- 3. by simulation

def simulate_amplifier(rd, vgs, width, length, load_c, copies=1):
    """`copies` identical transistors in parallel make one very wide transistor."""
    device = f"@m.xm1.m{NFET}"
    netlist = f"""* Common-source amplifier
{MODEL}
Vdd vdd 0 {VDD}
Vin in 0 dc {vgs:.6g} ac 1 sin({vgs:.6g} 0.005 1meg)
RD vdd out {rd:.6g}
CL out 0 {load_c:.6g}
XM1 out in 0 0 {NFET} w={width} l={length} m={copies}
.control
set wr_singlescale
op
wrdata amp_bias.txt v(out) {device}[id] {device}[gm] {device}[gds]
ac dec 50 1k 10g
wrdata amp_gain.txt vm(out)
tran 5n 3u
wrdata amp_wave.txt v(in) v(out)
quit
.endc
.end
"""
    bias, gain, wave = run_spice("amplifier", netlist,
                                 ["amp_bias.txt", "amp_gain.txt", "amp_wave.txt"])
    vout, current, gm, gds = bias[0][-4:]       # these are totals over all copies
    low_freq_gain = gain[0][1]
    return {"current": current, "vout": vout, "gm": gm, "ro": 1 / gds,
            "gain": low_freq_gain,
            "bandwidth": corner(gain, low_freq_gain / math.sqrt(2))}, gain, wave


def corner(points, level):
    """Frequency where the gain first drops through `level`."""
    for (f1, a1), (f2, a2) in zip(points, points[1:]):
        if a1 >= level > a2:
            t = (a1 - level) / (a1 - a2)
            return f1 * (f2 / f1) ** t
    return float("nan")


# ------------------------------------------------------------- 4. report

def report(hand, sim, vt, k, lam):
    print("\nTransistor, measured from simulation")
    print(f"  Vt = {vt:.3f} V    k' = {k * 1e6:.0f} uA/V^2    lambda = {lam:.3f} /V")
    print("\nYour design")
    print(f"  RD = {hand['rd'] / 1e3:.2f} kohm    Vov = {hand['vov']:.3f} V"
          f"    VGS = {hand['vgs']:.3f} V")
    rows = [("Drain current", "current", 1e6, "uA"),
            ("Output voltage", "vout", 1, "V"),
            ("gm", "gm", 1e3, "mS"),
            ("ro", "ro", 1e-3, "kohm"),
            ("Voltage gain", "gain", 1, "V/V"),
            ("Bandwidth", "bandwidth", 1e-6, "MHz")]
    print(f"\n  {'':16}{'By hand':>10}{'Simulated':>11}{'':7}{'Hand is off by':>14}")
    for label, key, scale, unit in rows:
        if math.isnan(sim[key]):                # the gain never rolled off
            print(f"  {label:16}{hand[key] * scale:10.3g}{'none found':>11}")
            continue
        error = (hand[key] / sim[key] - 1) * 100
        print(f"  {label:16}{hand[key] * scale:10.3g}{sim[key] * scale:11.3g}"
              f" {unit:6}{error:+13.1f}%")
    if hand["vgs"] > VDD:
        print("\n  VGS is above the 1.8 V supply. Use a wider or shorter transistor,"
              "\n  or less current.")
    if hand["vov"] < 0.15:
        print("\n  Vov is under 0.15 V, so the square law is out of its depth here."
              "\n  See 'Break it on purpose' in README.md.")


def plot(hand, sim, gain, wave):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("\nNo plot: run 'pip install matplotlib' to get one.")
        return
    ink, muted, grid = "#191919", "#666666", "#e7e7e7"
    blue, orange = "#257de0", "#f47230"
    plt.rcParams.update({"font.size": 10, "text.color": ink,
                         "axes.labelcolor": muted, "xtick.color": muted,
                         "ytick.color": muted, "axes.edgecolor": grid})
    fig, (left, right) = plt.subplots(1, 2, figsize=(11, 4.4), facecolor="#ffffff")

    freq = [f for f, _ in gain]
    left.loglog(freq, [hand["gain"] / math.hypot(1, f / hand["bandwidth"])
                       for f in freq], color=orange, lw=2, ls="--", label="By hand")
    left.loglog(freq, [a for _, a in gain], color=blue, lw=2, label="Simulated")
    left.set(title="Gain against frequency", xlabel="Frequency (Hz)",
             ylabel="Gain (V/V)", ylim=(0.01, hand["gain"] * 3))
    left.legend(frameon=False, loc="lower left")

    time = [row[0] * 1e6 for row in wave]
    for column, color, label in ((1, orange, "Input"), (2, blue, "Output")):
        values = [row[column] for row in wave]
        start = values[0]
        right.plot(time, [(v - start) * 1e3 for v in values], color=color, lw=2,
                   label=label)
    right.set(title="A 5 mV, 1 MHz sine through the amplifier",
              xlabel="Time (us)", ylabel="Change from bias (mV)")
    right.legend(frameon=False, loc="upper right", ncols=2)
    right.margins(y=0.2)

    for axis in (left, right):
        axis.set_facecolor("#ffffff")
        axis.grid(color=grid, lw=0.6)
        axis.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "amplifier.png", dpi=150)
    print(f"\nPlot saved to {OUT / 'amplifier.png'}")


def check_limits(current, width, length, load):
    """Return a message if the design is outside what the model covers."""
    if not all(math.isfinite(x) and x > 0 for x in (current, width, length, load)):
        return "Every value must be a number greater than zero."
    if not (0.42 <= width < 100 and 0.15 <= length < 100):
        return ("The SKY130 model covers widths of 0.42 to 100 um "
                "and lengths of 0.15 to 100 um.")
    return None


def run_design(current, width, length, load):
    """The whole of step 1. Units: uA, um, um, pF."""
    vt, k, lam = measure_transistor(width, length)
    hand = hand_design(vt, k, lam, current * 1e-6, width, length, load * 1e-12)
    sim, gain, wave = simulate_amplifier(hand["rd"], hand["vgs"], width, length,
                                         load * 1e-12)
    return {"vt": vt, "k": k, "lam": lam, "hand": hand, "sim": sim,
            "gain": gain, "wave": wave}


def main():
    p = argparse.ArgumentParser(description="Common-source amplifier: hand vs simulation")
    p.add_argument("--current", type=float, default=100, help="drain current, uA")
    p.add_argument("--width", type=float, default=20, help="transistor width, um")
    p.add_argument("--length", type=float, default=1, help="transistor length, um")
    p.add_argument("--load", type=float, default=1, help="load capacitor, pF")
    a = p.parse_args()
    problem = check_limits(a.current, a.width, a.length, a.load)
    if problem:
        p.error(problem)
    try:
        d = run_design(a.current, a.width, a.length, a.load)
    except SpiceError as error:
        sys.exit(str(error))
    report(d["hand"], d["sim"], d["vt"], d["k"], d["lam"])
    plot(d["hand"], d["sim"], d["gain"], d["wave"])


if __name__ == "__main__":
    main()
