# Step 6: random differences between transistors

Two transistors drawn exactly alike still come out slightly different. This step shows what
that does to a differential pair or an op-amp, and how to design for it.

## Why matching transistors don't match

A small transistor has only a few thousand dopant atoms under its gate, and the number is a
matter of luck. The oxide under the gate is also a little thicker in some places. So
each transistor turns on at a slightly different voltage.

This is not the same as [step 5](step-5-hot-cold-fast-slow.md). There, every transistor on a chip was
fast or slow together. Here, two neighbors differ from each other.

## Offset

A differential pair should balance when its two inputs are equal. If its transistors
differ, it balances at some other point. The input voltage that brings it back into balance is
the **offset**. The circuit can't tell it from a real signal. With a gain of 59, an offset of
10 mV is enough to move the output by 0.6 V.

The offset is different on every chip, so we describe it by its spread. The **standard
deviation** says how far a typical chip strays from zero. About 997 of 1,000 chips stay
within three standard deviations, so the app uses that as the largest offset.

## Area averages out the luck

A larger transistor has more atoms, so the lucky and unlucky places cancel better. Four
times the area gives **half** the spread. This is called Pelgrom's law.

## What the app does

Under each differential pair and op-amp, the app simulates 200 copies. Each transistor
gets its own random changes, in the amounts that SKY130's models give. The plot shows
how many copies have each offset. The table beside it shows which transistors
cause it. For that, the app changes one transistor at a time.

Enter a **largest offset**, and the app only offers designs that stay within it.

## Do one by hand

Take the first design on the **Size a differential pair** page. These numbers come from the
tables:

| | Size (um) | Area (um²) | Its gate voltage strays by | gm/ID (per volt) |
|---|---|---|---|---|
| Each pair transistor | 1.31 / 0.35 | 0.458 | 7.39 mV | 15.0 |
| Each mirror transistor | 5.38 / 3 | 16.1 | 2.71 mV | 6.04 |

1. **The pair.** Two transistors each stray by 7.39 mV. Independent changes add up as
   squares, so together they give sqrt(2) x 7.39 = **10.5 mV**.
2. **The mirror.** It gives sqrt(2) x 2.71 = 3.83 mV at its own gate. To cancel that at the
   input, multiply by the mirror's gm over the pair's. Both carry the same current, so
   that is 6.04 / 15.0 = 0.403. The result is **1.5 mV**.
3. **Add them as squares.** sqrt(10.5² + 1.5²) = **10.6 mV**.
4. **Take three standard deviations.** 3 x 10.6 = **32 mV**. The simulation gives the same.

Now make it stay within 10 mV:

5. **Share it out.** 10 / 3 = 3.33 mV in total. The mirror uses 1.5, which leaves
   sqrt(3.33² - 1.5²) = 2.97 mV for the pair, or 2.97 / sqrt(2) = **2.1 mV** for each transistor.
6. **Find the area.** The spread has to shrink by 7.39 / 2.1 = 3.5 times. The area grows by the
   square of that: 0.458 x 3.5² = **5.7 um²**.

Choose **Small offset** in the app. It picks 5.22 / 2 um, which is 10.4 um². The next shorter length,
1.5 um, has 6.2 um² and just misses. The real spread falls a little slower than the simple rule.

The current stays the same. What you pay with is area: 61 um² in total instead of 41.

## A falling output

Testing this step turned up a separate problem. With a large first stage, some op-amps jumped the
wrong way for a moment when the output had to fall. The second stage pulls the output down with a
fixed current. That current has to take in the first stage's tail current, which arrives
through the capacitor, and empty the load at the same rate. The app now makes it large enough:

    second stage current = 1.1 x tail current x (1 + load / capacitor)

## Things to try in the app

1. On the op-amp page, look at which transistors cause the most offset. Why is it not the pair
   this time? Compare the areas.
2. Choose **Small offset** for the op-amp. This time the current goes up a lot. Larger first-stage
   transistors have more capacitance. What does that do to the phase margin, and what
   does the app do about it?
3. On the differential pair page, set the largest offset to 2 mV. The app says what the smallest
   is. Raise gm/ID to 21 and try again. Why does that help?
