# Step 9: Read the transistor charts

Every calculator in this app starts from the same data: what one transistor does at each size and
voltage. The **Transistor charts** page shows you that data.

## One number to choose first

gm is what makes gain, and current is what it costs. So gm/ID tells you how much you get for each
amp. A high value is efficient, and a low value is fast. The charts show what comes with each choice:

- **Gain** is gm/gds, the most that one transistor can give. The length matters most here. A longer
  transistor gives more gain.
- **Speed** is gm / (2π × gate capacitance). It falls as gm/ID rises, and falls quickly as the length grows.
- **Current for each µm of width** tells you the size. Divide the current you need by this number to
  get the width.

The width barely changes any of the charts. Try it: change the width from 5 to 20 µm. In the
list beside the charts, only the current and gm move much.

## How to size a transistor with the charts

1. Pick a length that has more gain than you need.
2. Pick a gm/ID. Go higher to save current, or lower for speed.
3. Work out the current from the gm you need: ID = gm / (gm/ID).
4. Divide by the current for each µm to get the width.

That is the gm/ID method. The calculators do the same, but try every length for you.

## Try it on paper

You need a differential pair transistor with a gm of 150 µS, a gain of at least 100 and a
speed of at least 1 GHz. Use gm/ID = 15 and the charts for the **NMOS in a differential pair**.

1. Which lengths have enough gain?
2. Which of those are fast enough?
3. How much current does it need, and how wide is it at the shortest of those lengths?

<details>
<summary>Answers</summary>

1. 0.5 µm and longer. At 0.35 µm the gain is only about 78.
2. 0.5 µm (2.9 GHz) and 0.7 µm (1.5 GHz). At 1 µm it is only about 0.74 GHz.
3. ID = 150 µS / 15 = 10 µA. At 0.5 µm long, the chart gives about 3.1 µA for each µm of width, so the
   transistor is about 3.3 µm wide.
</details>

## What the charts leave out

They hold for typical transistors at 27 °C, at the voltages written beside each transistor. With less
voltage from drain to source, the gain falls. The speed counts only the transistor's own gate, so a real
circuit is always much slower.
