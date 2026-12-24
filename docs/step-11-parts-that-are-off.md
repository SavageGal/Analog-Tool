# Step 11: When the other parts are off

Step 5 varied the transistors. Everything around them varies too:

| Part | Limit | Why |
|---|---|---|
| Supply | 10% | The usual limit for a chip's supply |
| Resistors | 15% | Strips of polysilicon, whose width and doping vary |
| Capacitors | 10% | Two metal plates, and the insulator between them varies |
| Reference current | 15% | Usually a voltage across a resistor, so it follows the resistor |

The resistor and capacitor limits are from
[SkyWater's documentation](https://skywater-pdk.readthedocs.io/en/main/rules/device-details.html) for this process.

## All of them together, but not each by itself

These limits say how far a whole chip can be off. Two resistors next to each other on the same chip are off by nearly
the same amount. So a **ratio** of two resistors or two capacitors stays accurate, while a single value doesn't.

Designers use that all the time. A gain set by a ratio of resistors is accurate. A cutoff set by a resistor times a
capacitor isn't, because nothing cancels.

## What the page shows

First, one part at a time is at its low and high limit, so you can see which one matters. The last row has all of them off at
once, and shows the worst mix. The transistors are typical in this check. A real chip can have both problems at
once.

## Try it on paper

The filter's cutoff is 1 / (2π × R × √(C1 × C2)). The starting filter should cut off at 1 MHz.

1. The resistors are 15% high. Where is the cutoff?
2. The resistors are 15% high and the capacitors 10% high. Where is it now?
3. And with both at their low limits?
4. Does the sharpness, Q, change? With equal resistors, it is ½ × √(C1 / C2).

<details>
<summary>Answers</summary>

1. 1 / 1.15 = 0.87 MHz.
2. 1 / (1.15 × 1.10) = 0.79 MHz.
3. 1 / (0.85 × 0.90) = 1.31 MHz.
4. No. It depends only on a ratio of capacitors, so the curve keeps its shape and slides sideways.

The app simulates 0.77 to 1.27 MHz. That is a little lower than your answers, because the op-amp isn't perfect and
already puts the cutoff at 0.97 MHz.

</details>
