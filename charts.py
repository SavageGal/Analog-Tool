"""Transistor charts: what a transistor offers at each gm/ID.

    python charts.py --use pair --width 5 --length 0.5

This reads the same tables as the calculators (make_table.py made them), so there is
nothing to simulate. gm/ID says how much gm you get for each amp. Everything else follows
from it and the length:
    gain     gm / gds, the most gain that one transistor can give
    speed    gm / (2 pi x gate capacitance), where the transistor stops amplifying current
    density  the current for each um of width
The width hardly matters, because gm, gds, current and capacitance all grow with it.
"""

import argparse
import math

from sizing import table, transistor

USES = ("nfet", "pair", "mirror")           # see make_table.py for their voltages
LOW, HIGH = 2, 32                           # the range of gm/ID to show, per volt
LEAST = 1e-10                               # A for each um. Less than this is leakage.


def curves(use, width):
    """For every length: gm/ID, gate voltage, gain, speed and density along the curve."""
    t, found = table(use), []
    for i, length in enumerate(t["lengths"]):
        q = transistor(i, width, use)
        points = [[gm / current, vgs, gm / gds, gm / (2 * math.pi * cgg), current / width]
                  for vgs, current, gm, gds, cgg in zip(t["vgs"], q["id"], q["gm"], q["gds"],
                                                        q["cgg"])
                  if current / width >= LEAST and LOW <= gm / current <= HIGH]
        found.append({"length": length, "points": points})
    return found


def at(points, gmid):
    """The values where the curve crosses this gm/ID, or None if it doesn't."""
    for (high, *a), (low, *b) in zip(points, points[1:]):
        if low <= gmid <= high and high > low:
            x = (high - gmid) / (high - low)
            return [gmid, a[0] + x * (b[0] - a[0]),
                    *(p * (q / p) ** x for p, q in zip(a[1:], b[1:]))]
    return None


def check_choice(use, width):
    if use not in USES:
        return "Choose one of the transistors."
    widths = table(use)["widths"]
    if not widths[0] <= width <= widths[-1]:
        return f"Width must be between {widths[0]:g} and {widths[-1]:g} µm."
    return None


def main():
    parser = argparse.ArgumentParser(description="Read the transistor charts as text.")
    parser.add_argument("--use", choices=USES, default="pair")
    parser.add_argument("--width", type=float, default=5, help="um")
    parser.add_argument("--length", type=float, default=0.5, help="um, one in the table")
    a = parser.parse_args()
    problem = check_choice(a.use, a.width)
    points = next((q["points"] for q in curves(a.use, a.width) if q["length"] == a.length), None)
    if problem or points is None:
        parser.error(problem or f"Choose a length from {table(a.use)['lengths']}")
    print("gm/ID    gate-source V    gain    speed, GHz    current, uA per um")
    for gmid in range(4, 29, 2):
        found = at(points, gmid)
        if found:
            _, vgs, gain, speed, density = found
            print(f"{gmid:5}{vgs:17.3f}{gain:8.1f}{speed / 1e9:14.3g}{density * 1e6:22.3g}")


if __name__ == "__main__":
    main()
