"""Step 4c: design an active low-pass filter around one of the op-amps.

    python filter.py --cutoff 1 --q 0.707 --cap 1 --load 1 --within 5

A low-pass filter keeps slow signals and removes fast ones. This one is a Sallen-Key
filter: two equal resistors, two capacitors, and an op-amp that copies its input. It
falls 100 times for every 10 times in frequency, twice as steep as a single resistor and
capacitor, and it needs no coil.

The choices, in order:
    sharpness (Q)   decides the ratio of the two capacitors
    cutoff          decides the resistors, once you pick the smaller capacitor
    accuracy        decides how fast the op-amp has to be: a slow one bends the curve
    op-amp          sized for that speed by opamp.py (two stages) or folded.py (cascode),
                    driving the larger capacitor

The op-amp's input has some capacitance of its own, in parallel with the smaller
capacitor. The simulation measures it, and the capacitor is made that much smaller.
"""

import argparse
import cmath
import math
import sys

import folded
import opamp
from amplifier import SpiceError, corner, run_spice
from make_table import VCM

AMPS = {"opamp": opamp, "folded": folded}   # the two kinds of op-amp to choose from
OPAMP_MARGIN = 60               # degrees
HOLDS = (0, 0.25, 0.5, 1, 2, 4) # a cascode op-amp may need an extra capacitor at its output
                                # to be stable in the filter: sizes to try, in units of C1
INSIDE_MARGIN = 45              # degrees, for a cascode op-amp inside the filter
OPAMP_GMID = 15                 # per volt
OPAMP_GAINS = (1000, 300, 100)  # aim for the first; settle for less when it must be fast
SLOWEST_OPAMP = 2e4             # Hz; slower ones have transistors that are barely on
STEP = 0.1                      # V
ROOM = 0.85                     # use this much of the allowed error at first, because the
                                # simple op-amp model leaves some things out
TRIES = 6                       # then simulate, and allow less if it wasn't enough
MOST_INPUT = 0.8                # of the smaller capacitor that the op-amp's input may supply
FASTEST = 3000                  # op-amp speed as a multiple of the cutoff


# ---------------------------------------------------------------- by hand

def ideal(f, cutoff, q):
    """How much of the signal gets through a perfect filter at frequency f."""
    x = f / cutoff
    return 1 / math.hypot(1 - x * x, x / q)


def half_power(cutoff, q):
    """Where a perfect filter's gain is 71%, the usual meaning of cutoff frequency."""
    a = 1 - 1 / (2 * q * q)
    return cutoff * math.sqrt(a + math.sqrt(a * a + 1))


def two_stage(f, speed, gain):
    """How well a two-stage op-amp copies its input at frequency f. 1 is perfect."""
    # The op-amp's second delay sits near twice its speed at 60 degrees of margin
    a = gain / ((1 + 1j * f * gain / speed) * (1 + 1j * f / (2 * speed)))
    return a / (1 + a)


def cascode(f, speed, gain, rated, back, share, after):
    """The same for a cascode op-amp, and how much of that is the op-amp's own work.

    It has no output stage: it turns the difference between its inputs into a current, and
    everything at its output takes a part of that. So the filter's own resistors matter.
    `rated` is the load that belongs to `speed`. The part between the output and the first
    inner node conducts `back`, `share` of that node's signal reaches the op-amp's input,
    and `after` is what the load or the next stage conducts.
    """
    gm = 2 * math.pi * speed * rated
    pushed = gm / (1 + 1j * f / (2 * speed))
    whole = pushed + back / share           # the filter's own parts push the output too
    return whole / (pushed + back + after + gm / gain), pushed / whole


def stable(d, conducts):
    """The phase margin of a cascode op-amp inside the filter, in degrees.

    `conducts(f)` returns what goes from the output to the inner node, from that node to
    everything around it, how much of its signal reaches the op-amp's input, and what the
    load conducts. The filter's capacitor loads the op-amp less than it seems, because the
    resistors stand between it and ground. So the op-amp is faster than on its own, and
    its inner delay matters more.
    """
    def around(f):                          # once around the loop
        back, first, share, after = conducts(f)
        output = after + 1 / d["rout"] + 2j * math.pi * f * d["added"]
        return (d["gm"] * folded.way_through(d, f) * (1 - share * back / first)
                / (output + back * (1 - back / first)))

    low, high = d["speed"] / 100, d["speed"] * 1000
    if abs(around(low)) < 1:
        return 180.0
    for _ in range(40):
        middle = math.sqrt(low * high)
        low, high = (middle, high) if abs(around(middle)) > 1 else (low, middle)
    margin = 180 + math.degrees(cmath.phase(around(low))) - folded.pair_delay(d, low)
    return margin - 360 if margin > 180 else margin


def cascode_opamp(gain, speed, rated, noise, conducts):
    """The smallest cascode op-amp that is also stable inside the filter, or None."""
    for d in folded.size(gain, speed, OPAMP_MARGIN, rated, OPAMP_GMID, noise=noise)[0]:
        inside = stable(d, conducts)
        if inside >= INSIDE_MARGIN:
            return {**d, "inside": inside}
    return None


def with_opamp(f, r, c1, c2, speed, gain, load_c=None):
    """The same filter with an op-amp of limited speed and gain: a cascode op-amp if there
    is a `load_c`, and otherwise a two-stage one."""
    s = 2j * math.pi * f
    copy = (two_stage(f, speed, gain) if load_c is None else
            cascode(f, speed, gain, load_c + c1, s * c1, 1 / (1 + s * r * c2), s * load_c)[0])
    return abs(copy / ((1 + s * r * c2) * (2 + s * r * c1) - copy * s * r * c1 - 1))


def error(cutoff, q, r, c1, c2, speed, gain, load_c=None):
    """Largest error in the gain up to the cutoff, as a fraction."""
    top = half_power(cutoff, q)
    return max(abs(with_opamp(f, r, c1, c2, speed, gain, load_c) / ideal(f, cutoff, q) - 1)
               for f in (top * n / 20 for n in range(1, 21)))


# ------------------------------------------------------------ the calculator

def parts(cutoff, q, cap):
    """The resistors and the two capacitors."""
    c2, c1 = cap, 4 * q * q * cap
    return 1 / (2 * math.pi * cutoff * math.sqrt(c1 * c2)), c1, c2


def speed_needed(cutoff, q, cap, gain, allowed, load_c=None):
    """The slowest op-amp that keeps the error within `allowed`, or None. `load_c` is for
    a cascode op-amp, as in with_opamp."""
    r, c1, c2 = parts(cutoff, q, cap)
    low, high = 1.0, FASTEST
    if error(cutoff, q, r, c1, c2, high * cutoff, gain, load_c) > allowed:
        return None
    for _ in range(20):
        middle = math.sqrt(low * high)
        good = error(cutoff, q, r, c1, c2, middle * cutoff, gain, load_c) <= allowed
        low, high = (low, middle) if good else (middle, high)
    return max(high * cutoff, SLOWEST_OPAMP)


def design(cutoff, q, cap, load_c, allowed, amp="opamp", noise=math.inf):
    """The whole filter, or None if no op-amp is fast enough. SI units. `amp` is one of AMPS,
    and `noise` limits the op-amp's own noise."""
    r, c1, c2 = parts(cutoff, q, cap)
    for gain in OPAMP_GAINS:
        for hold in HOLDS if amp == "folded" else (0,):
            hold *= c1
            load = load_c + hold
            speed = speed_needed(cutoff, q, cap, gain, allowed,
                                 load if amp == "folded" else None)
            if speed is None:
                continue
            if amp == "folded":
                def conducts(f):
                    s = 2j * math.pi * f
                    share = 1 / (1 + s * r * c2)
                    return s * c1, s * c1 + (2 - share) / r, share, s * load

                chosen = cascode_opamp(gain, speed, load + c1, noise, conducts)
            else:
                designs, _ = opamp.size(gain, speed, OPAMP_MARGIN, load + c1, OPAMP_GMID,
                                        noise=noise)
                chosen = designs[0] if designs else None
            if chosen:
                return {"r": r, "c1": c1, "c2": c2, "hold": hold, "input_c": 0.0,
                        "cutoff": cutoff, "q": q, "half_power": half_power(cutoff, q),
                        "opamp": chosen, "amp": amp, "opamp_gain": gain,
                        "opamp_speed": speed, "ratio": speed / cutoff,
                        "opamp_load": load + c1, "supply_current": chosen["supply_current"]}
    return None


# ------------------------------------------------------------- the simulation

def circuit(d, load_c):
    """The netlist lines for everything but the input signal."""
    extra = f"\nCH out 0 {d['hold']:.6g}" if d["hold"] else ""
    return f"""{AMPS[d["amp"]].circuit(d["opamp"])}
R1 in x {d["r"]:.6g}
R2 x plus {d["r"]:.6g}
C1 x out {d["c1"]:.6g}
C2 plus 0 {d["c2"] - d["input_c"]:.6g}
Vin_amp plus into 0
Xamp into out out {AMPS[d["amp"]].PORTS}
CL out 0 {load_c:.6g}{extra}"""


def simulate(d, load_c):
    """Gain at each frequency, and the response to a step."""
    cutoff = d["cutoff"]
    long = max(3, 3 * d["q"]) / cutoff
    netlist = f"""* Sallen-Key low-pass filter
{circuit(d, load_c)}
Vin in 0 dc {VCM} ac 1 pulse({VCM - STEP / 2} {VCM + STEP / 2} {long / 10:.6g} {long / 1000:.6g} {long / 1000:.6g} 1 2)
.control
set wr_singlescale
op
wrdata filter_bias.txt v(out) i(Vdd)
ac dec 40 {cutoff / 100:.6g} {cutoff * 1000:.6g}
wrdata filter_gain.txt vm(out)
let cin = im(i(Vin_amp) / v(plus)) / (2 * pi * frequency)
wrdata filter_input.txt cin
tran {long / 500:.6g} {long:.6g}
wrdata filter_step.txt v(in) v(out)
quit
.endc
.end
"""
    bias, gain, step, cin = run_spice("filter", netlist, [
        "filter_bias.txt", "filter_gain.txt", "filter_step.txt", "filter_input.txt"])
    begin = long / 10
    after = [v for t, _, v in step if t >= begin]
    low, high = step[0][2], VCM + STEP / 2
    limit = d["half_power"]
    steady = gain[0][1]
    return {"half_power": corner(gain, steady / math.sqrt(2)), "gain": steady,
            "error": max(abs(a / ideal(f, cutoff, d["q"]) - 1)
                         for f, a in gain if f <= limit),
            "at_ten": value_at(gain, 10 * cutoff), "peak": max(a for _, a in gain) / steady,
            "input_c": min(cin, key=lambda p: abs(p[0] - cutoff))[1],
            "vout": bias[0][-2],
            "supply_current": abs(bias[0][-1]) - AMPS[d["amp"]].references(d["opamp"]),
            "overshoot": max(0.0, max(after) - high) / (high - low)}, gain, step


def value_at(points, f):
    for (f1, a1), (f2, a2) in zip(points, points[1:]):
        if f1 <= f <= f2:
            return a1 * (a2 / a1) ** (math.log(f / f1) / math.log(f2 / f1))
    return float("nan")


# ----------------------------------------------------------------- the whole step

def check_targets(cutoff, q, cap, load, within, amp=0):
    """Units: MHz, none, pF, pF, percent, place in AMPS. Returns a message, or None if usable."""
    if not all(math.isfinite(x) and x > 0 for x in (cutoff, q, cap, load, within)):
        return "Every value must be a number greater than zero."
    if amp not in range(len(AMPS)):
        return "Choose one of the two op-amps."
    if not 0.001 <= cutoff <= 1000:
        return "The cutoff can be 0.001 to 1,000 MHz."
    if not 0.5 <= q <= 3:
        return ("The sharpness, Q, can be 0.5 to 3. Below that this circuit has no use, "
                "and above it small errors in the parts change the curve too much.")
    if not (0.05 <= cap <= 100 and 0.001 <= load <= 1000):
        return ("The smaller capacitor can be 0.05 to 100 pF, "
                "and the load 0.001 to 1,000 pF.")
    if not 1 <= within <= 30:
        return "The allowed error can be 1 to 30%."
    return None


def run_filter(cutoff, q, cap, load, within, amp=0, noise=math.inf):
    """The whole of step 4c. Units as in check_targets, and uV (for the op-amp alone)."""
    f, c, load_c, target = cutoff * 1e6, cap * 1e-12, load * 1e-12, within / 100
    allowed, best, worked, input_c = target * ROOM, None, None, 0.0
    for tries in range(1, TRIES + 1):
        d = design(f, q, c, load_c, allowed, list(AMPS)[int(amp)], noise / 1e6)
        if d is None:
            if worked is None:
                break
            allowed = (allowed + worked) / 2        # too strict: go halfway back
            continue
        worked = allowed
        for _ in range(3):
            d["input_c"] = min(max(input_c, 0.0), MOST_INPUT * c)
            sim, gain, step = simulate(d, load_c)
            settled = abs(sim["input_c"] - d["input_c"]) < 0.005 * c
            input_c = sim["input_c"]
            if settled:
                break
        if best is None or sim["error"] < best["sim"]["error"]:
            best = {"chosen": d, "sim": sim, "gain": gain, "step": step, "tries": tries}
        if sim["error"] <= target:
            break
        allowed *= 0.9 * target / sim["error"]
    if best is None:
        return {"chosen": None,
                "speed_needed": speed_needed(f, q, c, OPAMP_GAINS[0], target * ROOM,
                                             load_c if amp else None)}
    best["ideal"] = [ideal(point[0], f, q) for point in best["gain"]]
    best["within"] = target
    return best


def main():
    p = argparse.ArgumentParser(description="Design an active low-pass filter")
    p.add_argument("--cutoff", type=float, default=1, help="cutoff frequency, MHz")
    p.add_argument("--q", type=float, default=0.707, help="sharpness")
    p.add_argument("--cap", type=float, default=1, help="smaller capacitor, pF")
    p.add_argument("--load", type=float, default=1, help="load capacitor, pF")
    p.add_argument("--within", type=float, default=5, help="allowed gain error, percent")
    p.add_argument("--amp", choices=AMPS, default="opamp", help="two-stage or folded-cascode")
    a = p.parse_args()
    amp = list(AMPS).index(a.amp)
    problem = check_targets(a.cutoff, a.q, a.cap, a.load, a.within)
    if problem:
        p.error(problem)
    try:
        result = run_filter(a.cutoff, a.q, a.cap, a.load, a.within, amp)
    except SpiceError as error_:
        sys.exit(str(error_))
    d = result["chosen"]
    if d is None:
        sys.exit("No op-amp this tool can make is fast enough. Lower the cutoff or Q, use "
                 "a smaller capacitor, or allow more error.")
    amp, sim = d["opamp"], result["sim"]
    print(f"R = {d['r'] / 1e3:.4g} kohm (two)   C1 = {d['c1'] * 1e12:.3g} pF   "
          f"C2 = {d['c2'] * 1e12:.3g} pF")
    print(f"Op-amp: {d['ratio']:.3g} times faster than the cutoff, pair L = {amp['length']} um, "
          f"{amp['supply_current'] * 1e6:.3g} uA")
    print(f"  Gain falls to 71% at: ideal {d['half_power'] / 1e6:.4g} MHz, "
          f"simulated {sim['half_power'] / 1e6:.4g} MHz")
    print(f"  Largest error up to there: allowed {a.within:.3g}%, "
          f"simulated {sim['error'] * 100:.2g}%")
    print(f"  Gain at 10 times the cutoff: ideal {ideal(10, 1, a.q):.3g}, "
          f"simulated {sim['at_ten']:.3g}")


if __name__ == "__main__":
    main()
