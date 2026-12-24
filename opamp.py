"""Step 4b: size a two-stage op-amp, with the differential pair as its first stage.

    python opamp.py --gain 1000 --speed 10 --load 1 --margin 60

The second stage is one PMOS transistor (the driver) with a current source under it. It
multiplies the gain, but it also delays the signal. With feedback, too much delay makes
an op-amp ring or oscillate. A capacitor from the output back to the driver's gate
(the compensation capacitor) prevents that by making the first stage slower.

The choices, in order:
    capacitor     tried over a range, keeping the one that needs the least current
    speed         decides the pair's gm, now charging the capacitor instead of the load
    phase margin  decides the driver's gm, and so the second stage's current
    gain          decides the lengths, as in the differential pair
    resistor      1/gm of the driver, to cancel a side effect of the capacitor
"""

import argparse
import math
import sys

import diffpair
from amplifier import MODEL, NFET, PFET, PMODEL, VDD, SpiceError, corner, run_spice
from diffpair import (MARGIN, MIRROR_VSGS, SIGMAS, TAIL_GMID, TAIL_LENGTH, fit_width,
                      misfit, operating_point, phase_margin)
from make_table import VCM
from sizing import KT4, MAX_WIDTH, table

EXTRA_PHASE = 2                 # degrees to aim above the target
CAP_STEPS = 20                  # how many compensation capacitors to try
LOWEST_VSG = 0.35               # V; below this the mirror and driver are barely on
SLEW_ROOM = 1.1                 # spare current in the source for a falling output
SMALLEST_CAP = 20e-15           # F; anything less is lost among the wiring
STEP = 0.2                      # V, the input step for the buffer test


# ------------------------------------------------------------ the calculator

def evaluate(length_index, gmid, speed, margin, load_c, cap, mirror_index, vsg,
             start=None):
    """The full design with these choices, or None."""
    tail_index = table()["lengths"].index(TAIL_LENGTH)
    narrowest = table("mirror")["widths"][0]
    delay = 1.2                 # how much the later stages weaken the signal; refined
    second = 0.0
    first, driver, source = start, None, None
    if start:
        delay, second = start["aim"] / start["speed"], start["second_current"]
        driver, source = start["driver"], start["source"]
    for _ in range(40):
        first = diffpair.evaluate(length_index, gmid, speed * delay, cap,
                                  mirror_index, vsg, first)
        if not first:
            return None
        mirror, tail = first["mirror"], first["tail"]
        if mirror["vgs"] < LOWEST_VSG:
            return None
        # What one amp in the second stage brings. The driver has the mirror's gate
        # voltage, so the first stage's output balances by itself.
        guess = second or first["tail_current"]
        driver = fit_width("mirror", mirror_index, guess, "vgs", mirror["vgs"], driver)
        source = fit_width("nfet", tail_index, guess, "vgs", tail["vgs"], source)
        if not driver or not source:
            return None
        gate = first["added"] + driver["cgg"]
        out = load_c + driver["cdd"] + source["cdd"]

        # Share out the phase: 90 degrees go to the capacitor, some to the pair and
        # mirror, and the rest is for the driver.
        spare = 90 - margin - EXTRA_PHASE
        for limit in (first["mirror_speed"], first["pair_speed"]):
            x = speed / limit
            spare -= math.degrees(math.atan(x) - math.atan(x / 2))
        if spare < 2:
            return None
        # Two delays: charging the load through the driver, and the resistor with the
        # driver's own gate. Both shrink as the driver's gm grows.
        load_delay = gate * out / cap + gate + out
        gate_delay = gate * out / (gate + out)
        gm = 2 * math.pi * speed * (load_delay + gate_delay) / math.tan(math.radians(spare))
        falling = SLEW_ROOM * first["tail_current"] * (1 + load_c / cap)
        needed = max(gm / driver["gmid"],
                     # When the output has to fall fast, the driver turns off. The source
                     # then has to take the tail's current, which arrives through the
                     # capacitor, and empty the load at the same rate. If it can't, the
                     # output first jumps the wrong way.
                     falling,
                     # but never less than the narrowest transistors carry
                     operating_point("mirror", mirror_index, narrowest, "vgs",
                                     mirror["vgs"])["id"],
                     operating_point("nfet", tail_index, table()["widths"][0], "vgs",
                                     tail["vgs"])["id"])
        if needed > 1 or driver["width"] > MAX_WIDTH:
            return None
        lag = 2 * math.pi * speed * (load_delay + gate_delay) / (driver["gmid"] * needed)
        gain2 = driver["gm"] / (driver["gds"] + source["gds"])
        # With little gain in the second stage, the capacitor looks slightly larger
        new_delay = math.hypot(1, lag) * (1 + (1 + gate / cap) / gain2)
        done = (abs(needed / guess - 1) < 1e-3 and abs(new_delay / delay - 1) < 1e-3)
        second, delay = needed, new_delay
        if done:
            break
    else:
        return None
    driver = diffpair.round_up("mirror", mirror_index, driver, second)
    driver["length"] = mirror["length"]
    source = diffpair.round_up("nfet", tail_index, source, second)
    gain2 = driver["gm"] / (driver["gds"] + source["gds"])
    supply = first["tail_current"] + second
    return {**first, "first_gain": first["gain"], "second_gain": gain2,
            "gain": first["gain"] * gain2,
            "hot_gain": first["hot_gain"] * hot_driver(mirror_index, driver, source, second),
            "speed": speed, "aim": speed * delay,
            "noise": diffpair.noise(first["pair"], mirror, speed),
            "driver": driver, "source": source, "second_current": second,
            "supply_current": supply, "cap": cap, "resistor": 1 / driver["gm"],
            "gate_cap": gate, "out_cap": out, "phase_spare": spare, "lag": lag,
            "phase_gm": gm, "falling_current": falling,
            "area": first["area"] + driver["width"] * driver["length"]
            + source["width"] * TAIL_LENGTH}


def hot_driver(mirror_index, driver, source, current):
    """The second stage's gain in the worst case, as in diffpair.hot_gain()."""
    hot = operating_point("driver_hot", mirror_index, driver["width"], "id", current)
    return hot["gm"] / (hot["gds"] + source["gds"]) if hot else 0.0


def cheapest(length_index, gmid, speed, margin, load_c, gain, hot_gain, offset, noise):
    """Try mirrors and capacitors, and keep the design that needs the least current.

    If nothing does it all, returns the one that comes closest.
    """
    low, high = max(load_c * 0.03, SMALLEST_CAP), max(load_c * 3, SMALLEST_CAP * 100)
    if noise < math.inf:            # the capacitor sets the noise: it falls as 1 / sqrt(cap)
        low = max(low, KT4 / (math.pi * noise ** 2))
        high = max(high, low * 20)
    caps = [float(f"{low * (high / low) ** (n / (CAP_STEPS - 1)):.3g}")
            for n in range(CAP_STEPS)]
    good, rest, most = [], [], 1.0                  # `most` is in amps
    for mirror_index in range(len(table("mirror")["lengths"])):
        for vsg in MIRROR_VSGS:
            tried, last = {}, None

            def current(n):
                nonlocal last
                if n not in tried:
                    tried[n] = evaluate(length_index, gmid, speed, margin, load_c, caps[n],
                                        mirror_index, vsg, last)
                    last = tried[n] or last
                d = tried[n]
                return d["supply_current"] if d and d["noise"] <= noise else math.inf

            # The current has one lowest point, so look near the best of a few
            best = min(range(1, CAP_STEPS, 3), key=current)
            if current(best) == math.inf:
                best = CAP_STEPS - 1                    # the quietest
            elif current(best) > most * 1.1:            # it won't catch up
                continue
            for n in range(best - 2, best + 3):
                if 0 <= n < CAP_STEPS:
                    current(n)
            for d in filter(None, tried.values()):
                if d["gain"] >= gain and d["hot_gain"] >= hot_gain \
                        and misfit(d, offset, noise) <= 1:
                    good.append(d)
                    most = min(most, d["supply_current"])
                else:
                    rest.append(d)
    if good:
        return min(good, key=lambda d: d["supply_current"])
    enough = [d for d in rest if d["gain"] >= gain]
    fits = [d for d in enough if misfit(d, offset, noise) <= 1]
    if fits:                                        # only the hot gain is too low
        return max(fits, key=lambda d: d["hot_gain"])
    if enough:
        return min(enough, key=lambda d: misfit(d, offset, noise))
    return max(rest, key=lambda d: d["gain"], default=None)


def size(gain, speed, margin, load_c, gmid, hot=False, offset=math.inf, noise=math.inf):
    """Every length that can do the job, lowest current first. The limits are in volts.

    With `hot`, the ones that keep the gain in the worst case come before the others.
    """
    fast = [cheapest(n, gmid, speed * MARGIN, margin, load_c, gain * MARGIN,
                     gain if hot else 0, offset, noise)
            for n in range(len(table("pair")["lengths"]))]
    fast = [d for d in fast if d]
    return sorted((d for d in fast if d["gain"] >= gain * MARGIN
                   and misfit(d, offset, noise) <= 1),
                  key=lambda d: (hot and d["hot_gain"] < gain, d["supply_current"])), fast


# ------------------------------------------------------------- the simulation

PORTS = "vdd ref opamp"


def references(d):
    """All the current that the reference transistors take, in A."""
    return d["tail_current"]


def circuit(d):
    """The models, the op-amp as a subcircuit, and its supply and reference current."""
    def fet(name, nodes, device, t, length):
        return (f"X{name} {nodes} {device} w={t['each']:.6g} l={length} "
                f"m={t['copies']}")

    pair, mirror, tail, length = d["pair"], d["mirror"], d["tail"], d["length"]
    return f"""{MODEL}
{PMODEL}
.subckt opamp plus minus out vdd ref
{fet("m1", "left minus tail 0", NFET, pair, length)}
{fet("m2", "first plus tail 0", NFET, pair, length)}
{fet("m3", "left left vdd vdd", PFET, mirror, mirror["length"])}
{fet("m4", "first left vdd vdd", PFET, mirror, mirror["length"])}
{fet("m5", "tail ref 0 0", NFET, tail, TAIL_LENGTH)}
{fet("m6", "out first vdd vdd", PFET, d["driver"], d["driver"]["length"])}
{fet("m7", "out ref 0 0", NFET, d["source"], TAIL_LENGTH)}
RZ first middle {d["resistor"]:.6g}
CC middle out {d["cap"]:.6g}
.ends
Vdd vdd 0 {VDD}
Iref vdd ref {d["tail_current"]:.6g}
{fet("m8", "ref ref 0 0", NFET, tail, TAIL_LENGTH)}"""


def simulate(d, load_c):
    """Gain and phase with the loop open, then a step with the output fed back."""
    inside = [("m1", NFET), ("m2", NFET), ("m3", PFET), ("m4", PFET), ("m5", NFET),
              ("m6", PFET), ("m7", NFET)]
    wanted = " ".join(f"@m.xopen.x{name}.m{device}[{key}]" for name, device in inside
                      for key in ("id", "gm", "gds", "vds", "vdsat"))
    start = max(d["speed"] / d["gain"] / 100, 1e-3)
    half = 4 / d["speed"]                               # time for one step to settle
    edge = half / 1000
    netlist = f"""* Two-stage op-amp
{circuit(d)}
* Open loop: the huge coil passes the steady output voltage back, to set the bias,
* but blocks every signal.
Vin in 0 dc {VCM} ac 1
Xopen in back out vdd ref opamp
CL1 out 0 {load_c:.6g}
Lback out back 1e12
Cback back 0 1
* Closed loop: the output drives the minus input, so it should copy the plus input.
Vstep step 0 pulse({VCM - STEP / 2} {VCM + STEP / 2} {half / 8:.6g} {edge:.6g} {edge:.6g} {half:.6g} 1)
Xbuffer step copy copy vdd ref opamp
CL2 copy 0 {load_c:.6g}
.control
set wr_singlescale
save all {wanted}
op
wrdata opamp_bias.txt v(out) v(xopen.first) v(xopen.tail) {wanted}
ac dec 20 {start:.6g} 10g
wrdata opamp_gain.txt vm(out) vp(out)
tran {half / 400:.6g} {half * 2.125:.6g}
wrdata opamp_step.txt v(step) v(copy)
quit
.endc
.end
"""
    bias, response, step = run_spice(
        "opamp", netlist, ["opamp_bias.txt", "opamp_gain.txt", "opamp_step.txt"])
    row = bias[0][-3 - 5 * len(inside):]
    devices = {name: dict(zip(("id", "gm", "gds", "vds", "vdsat"), map(abs, row[n:n + 5])))
               for (name, _), n in zip(inside, range(3, len(row), 5))}
    magnitude = [[f, a] for f, a, _ in response]
    unity = corner(magnitude, 1)
    supply = devices["m5"]["id"] + devices["m7"]["id"]
    return {"gain": response[0][1], "speed": unity,
            "phase_margin": phase_margin(response, unity),
            "supply_current": supply, "vout": row[0], "first": row[1], "tail": row[2],
            **step_numbers(step, half), "devices": devices}, \
        phases(response), step


def phases(points):
    """[frequency, gain, phase in degrees], with the phase starting near zero."""
    rows, turn, last = [], 0.0, points[0][2]
    for f, a, p in points:
        turn += (p - last + math.pi) % (2 * math.pi) - math.pi
        last = p
        rows.append([f, a, math.degrees(turn)])
    return rows


def step_numbers(step, half):
    """Overshoot of both steps, and settling time and slew rate of the rising one."""
    begin = half / 8
    fall = [v for t, _, v in step if t > begin + half]
    rising = [(t - begin, v) for t, _, v in step if begin <= t <= begin + half]
    low, high = rising[0][1], rising[-1][1]
    size_ = high - low
    overshoot = max(0.0, max(v for _, v in rising) - high, max(fall) - high,
                    fall[-1] - min(fall)) / size_
    settled = next((t for t, v in reversed(rising) if abs(v - high) > 0.01 * size_), 0.0)

    def crossing(level):
        target = low + level * size_
        return next(t1 + (target - v1) / (v2 - v1) * (t2 - t1)
                    for (t1, v1), (t2, v2) in zip(rising, rising[1:]) if v2 >= target > v1)
    slew = 0.4 * size_ / (crossing(0.6) - crossing(0.2))
    return {"overshoot": overshoot, "settling": settled, "slew": slew}


# ----------------------------------------------------------------- the whole step

def check_targets(gain, speed, load, margin, gmid):
    """Units: V/V, MHz, pF, degrees, per volt. Returns a message, or None if usable."""
    if not math.isfinite(margin) or not 45 <= margin <= 75:
        return ("The phase margin can be 45 to 75 degrees. Lower rings badly, and "
                "higher costs a lot of current.")
    return diffpair.check_targets(gain, speed, load, gmid)


def run_opamp(gain, speed, load, margin, gmid, length=None, hot=False,
              offset=math.inf, noise=math.inf):
    """The whole of step 4b. Units: V/V, MHz, pF, degrees, per volt, um, mV, uV."""
    load_c, limits = load * 1e-12, (offset / 1e3 / MARGIN, noise / 1e6)
    designs, fast = size(gain, speed * 1e6, margin, load_c, gmid, hot, *limits)
    if not designs:
        return diffpair.out_of_reach(gain, fast, *limits)
    chosen = next((d for d in designs if d["length"] == length), designs[0])
    sim, response, step = simulate(chosen, load_c)
    return {"designs": designs, "chosen": chosen, "sim": sim, "response": response,
            "step": step}


def main():
    p = argparse.ArgumentParser(description="Size a two-stage op-amp")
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
        result = run_opamp(a.gain, a.speed, a.load, a.margin, a.gmid, offset=a.offset)
    except SpiceError as error:
        sys.exit(str(error))
    if not result["designs"]:
        if result["best_gain"] is None:
            sys.exit("No size is that fast. Lower the speed, the load, the phase margin "
                     "or gm/ID.")
        if result["best_offset"] is not None:
            sys.exit("No design keeps the offset that small. The smallest is about "
                     f"{result['best_offset'] * 1e3:.2g} mV.")
        sys.exit(f"No length reaches that gain. The most is about {result['best_gain']:.0f}.")
    print("Sizes in um that work, lowest current first")
    print(f"  {'Pair L':>7}{'Pair W':>9}{'Mirror L':>10}{'Mirror W':>10}"
          f"{'Driver W':>10}{'Cap (pF)':>10}{'Total (uA)':>12}{'Offset (mV)':>13}{'Gain':>8}")
    for d in result["designs"]:
        print(f"  {d['length']:7}{d['pair']['width']:9.2f}{d['mirror']['length']:10}"
              f"{d['mirror']['width']:10.2f}{d['driver']['width']:10.2f}{d['cap'] * 1e12:10.3g}"
              f"{d['supply_current'] * 1e6:12.3g}{SIGMAS * d['offset'] * 1e3:13.3g}{d['gain']:8.0f}")
    sim = result["sim"]
    print(f"\nSimulated with a pair of L = {result['chosen']['length']} um")
    print(f"  Gain:         asked {a.gain:.4g}, simulated {sim['gain']:.4g}")
    print(f"  Speed:        asked {a.speed:.3g} MHz, simulated {sim['speed'] / 1e6:.3g} MHz")
    print(f"  Phase margin: asked {a.margin:.0f}, simulated {sim['phase_margin']:.0f} degrees")
    print(f"  Overshoot {sim['overshoot'] * 100:.1f}%, settles in {sim['settling'] * 1e9:.3g} ns, "
          f"slews {sim['slew'] / 1e6:.3g} V/us")


if __name__ == "__main__":
    main()
