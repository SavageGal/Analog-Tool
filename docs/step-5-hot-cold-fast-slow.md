# Step 5: hot, cold, fast and slow

A design that works in one simulation may still fail on a real chip. This step checks it
in the conditions a real chip meets.

## What changes from chip to chip

- **Temperature.** Chips are often specified from -40 to 125 degrees. When a transistor gets hot,
  its electrons collide more, so the same current gives less gm.
- **The transistors.** The factory can't make every wafer the same. It promises that every
  transistor will fall between a **slow** and a **fast** limit. A fast one turns on at a lower
  voltage and carries more current.

NMOS and PMOS transistors are made in separate steps, so one kind can be fast while the
other is slow. That gives five cases, called **process corners**: typical, both fast,
both slow, and two mixed. With three temperatures, that makes 15 combinations. The
one-transistor amplifier has no PMOS, so it needs only 9.

## What the app does

Under every design, a table shows the results in each combination. Results that miss their
target have a red cross. No part is changed: it is the same design in different conditions.

Tick **Reach the targets everywhere**, and the app designs it again until the worst
combination passes too. It aims higher than you asked. For the op-amp, it also picks
transistors that keep their gain in the heat. If nothing passes, it shows the design that came
closest.

## Do one by hand

Take the first design on the **Size an amplifier** page: a gain of 10 at 20 MHz into 1 pF.

1. **Find the worst gain.** It is 8.43, with fast transistors at 125 degrees.
2. **Work out what was lost.** 8.43 / 10 = 0.843 of the target.
3. **Aim higher by the same amount.** 10 / 0.843 = **11.9**. Do the same with the bandwidth:
   the worst is 18.5 MHz, so aim for 20 x 20 / 18.5 = **21.6 MHz**.
4. **Try it.** Enter 11.9 and 21.6, and look at the worst values in the table. The gain is still
   slightly short, because a higher gain loses a little more in the heat. The app repeats
   these steps and ends at 12.4 and 21.9 MHz.

The extra current is only about 8%.

## Why the gate voltage matters

The amplifier's table assumes that its gate voltage comes from a second, matching
transistor that carries a known current. If the transistors turn out fast, the matching one
is fast too, and it lowers the gate voltage by the right amount.

With a fixed gate voltage, the current changes with every chip. The line under the table
says how much worse the gain would be. This is why real circuits copy a current instead of fixing a
voltage. The tail of the differential pair does the same.

Transistors on the same chip also differ from each other. [Step 6](step-6-random-differences.md) covers that.

## Things to try in the app

1. On the op-amp page, compare the current with the box ticked and unticked. Which
   combination makes the op-amp need so much more?
2. Look at the gain of the differential pair in the heat. It falls a little, but it still beats
   the target. The app chooses its mirror with this in mind. [Step 4a](step-4a-differential-pair.md)
   explains how.
3. On the filter page, the results hardly change. What holds the gain steady there? The
   answer is feedback.
