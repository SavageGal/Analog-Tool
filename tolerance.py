"""Check a design with a supply, resistors, capacitors and reference current that are off.

    python tolerance.py --tool filter

corners.py varies the transistors. The parts around them vary too, and each by its own
amount. sweep() changes one at a time, to show which matters. Then it tries every mix of
them, because on a real chip they are all off at once.

The limits for the resistors and capacitors come from SkyWater's "Device Details" page:
P+ poly resistors of 20 squares can be about 15% off, and MiM capacitors 10%. Supplies
are usually kept within 10%. The reference current is usually made with a resistor, so
it gets the resistor's 15%.
"""

import argparse
import itertools
import math
import os
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context

import cascade
import filter as lowpass
from amplifier import VDD, SpiceError, conditions
from corners import SIMULATE

LIMITS = {"supply": 0.10, "reference": 0.15, "resistor": 0.15, "capacitor": 0.10}
PARTS = {"size": ("supply", "reference", "resistor"),
         "pair": ("supply", "reference"),
         "opamp": ("supply", "reference", "resistor", "capacitor"),
         "folded": ("supply", "reference"),
         "filter": ("supply", "reference", "resistor", "capacitor"),
         "chain": ("supply", "reference", "resistor", "capacitor"),
         "reference": ("supply", "resistor", "capacitor")}


def off(tool, d, scale, amp=None):
    """The design with each part multiplied by its number in `scale`. Not the supply. `amp`
    is the kind of op-amp in a stage of a filter."""
    amp = amp or d.get("amp")
    current, r, c = (scale.get(part, 1) for part in ("reference", "resistor", "capacitor"))
    if tool == "size":
        return {**d, "current": d["current"] * current, "rd": d["rd"] * r}
    if tool == "pair":
        return {**d, "tail_current": d["tail_current"] * current}
    if tool == "reference":                 # it makes its own current, with resistors
        return {**d, **{key: d[key] * r for key in ("r1", "r2", "bias_r", "zero")},
                "cap": d["cap"] * c}
    if tool == "folded":                    # all its currents come from one reference
        return {**d, **{key: d[key] * current for key in ("tail_reference", "source_reference")},
                **{key: {**d[key], "current": d[key]["current"] * current}
                   for key in ("helper_n", "helper_p")}}
    if tool == "opamp":
        return {**d, "tail_current": d["tail_current"] * current,
                "resistor": d["resistor"] * r, "cap": d["cap"] * c}
    if tool == "chain":
        return {**d, "stages": [off("stage", stage, scale, d["amp"]) for stage in d["stages"]]}
    resistors = {key: d[key] * r for key in ("r", "r1", "r2") if key in d}
    # The input of the op-amp is part of C2, but it is made of transistors
    return {**d, **resistors, "opamp": off(amp, d["opamp"], scale),
            "c1": d["c1"] * c, "hold": d["hold"] * c, "c2": (d["c2"] - d["input_c"]) * c + d["input_c"]}


def sweep(tool, d, load):
    """`load` is in pF. Returns {"rows": one part off at a time, "mixes": all of them off}.

    Each has `off`, such as {"supply": -0.1}, and the results. For filters there is also
    `band`: the lowest and highest gain of all the mixes at each frequency.
    """
    parts = PARTS[tool]
    single = [{part: way * LIMITS[part]} for part in parts for way in (-1, 1)]
    mixes = [dict(zip(parts, (way * LIMITS[p] for way, p in zip(ways, parts))))
             for ways in itertools.product((-1, 1), repeat=len(parts))]
    curves = []

    def one(n, change):
        conditions.set(("tt", 27, VDD * (1 + change.get("supply", 0)), f"off{n}"))
        changed = off(tool, d, {part: 1 + x for part, x in change.items()})
        try:
            if tool in ("filter", "chain"):
                simulate = lowpass.simulate if tool == "filter" else cascade.simulate
                sim, gain, *_ = simulate(changed, load * 1e-12)
                if n >= len(single):
                    curves.append(gain)
            else:
                sim = SIMULATE[tool](changed, load * 1e-12)
        except SpiceError:
            raise
        except Exception:                   # the circuit stopped working
            sim = {}
        return {"off": change, **{k: v for k, v in sim.items() if isinstance(v, (int, float))}}

    with ThreadPoolExecutor(os.cpu_count()) as pool:
        jobs = [pool.submit(copy_context().run, one, n, change)
                for n, change in enumerate(single + mixes)]
        rows = [job.result() for job in jobs]
    found = {"rows": rows[:len(single)], "mixes": rows[len(single):]}
    if curves:
        found["band"] = [[points[0][0], min(p[1] for p in points), max(p[1] for p in points)]
                         for points in zip(*curves)]
    return found


def main():
    import diffpair
    import folded
    import opamp
    import reference
    import sizing
    start = {"size": lambda: sizing.run_sizing(10, 20, 1),
             "pair": lambda: diffpair.run_pair(40, 10, 1, 15),
             "opamp": lambda: opamp.run_opamp(1000, 10, 1, 60, 15),
             "folded": lambda: folded.run_folded(1000, 10, 1, 60, 15),
             "filter": lambda: lowpass.run_filter(1, 0.707, 1, 1, 5),
             "chain": lambda: cascade.run_chain(0, 0, 4, 0.1, 1, 5, 1, 1),
             "reference": lambda: reference.run_reference(20, 5, 5, 8)}
    parser = argparse.ArgumentParser(description="Check the starting design of a tool.")
    parser.add_argument("--tool", choices=PARTS, default="opamp")
    tool = parser.parse_args().tool
    found = sweep(tool, start[tool]()["chosen"], 1)
    keys = {"size": ("gain", "bandwidth"), "pair": ("gain", "speed"),
            "opamp": ("gain", "speed", "phase_margin"),
            "folded": ("gain", "speed", "phase_margin"), "filter": ("half_power", "error"),
            "chain": ("high_edge", "error"),
            "reference": ("vout", "drift")}[tool]
    print(f"{'':36}" + "".join(f"{key:>14}" for key in keys))
    for row in found["rows"] + found["mixes"]:
        name = ", ".join(f"{part[:9]} {x:+.0%}" for part, x in row["off"].items())
        print(f"{name:52}" + "".join(f"{row.get(key, math.nan):14.4g}" for key in keys))


if __name__ == "__main__":
    main()
