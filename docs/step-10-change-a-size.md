# Step 10: Change a size

The calculators pick every size for you. That is quick, but you learn more by asking what each size was
for. On the differential pair and op-amp pages, **Change a size** lets you replace any of them. The app
simulates your version and shows it next to its own.

Change one size at a time, and predict the result before you look.

## The output range

An amplifier's output can't go all the way to the supply or to ground. Near either end, one of the
transistors runs out of voltage and stops acting as a current source, so the gain drops. The app shows the range where the
gain stays at half or more of its normal value.

The usual hand rule is that every transistor needs at least its minimum voltage, V<sub>DSsat</sub>. For the
op-amp's output, that gives:

- lowest output: V<sub>DSsat</sub> of the current source
- highest output: supply − V<sub>DSsat</sub> of the driver

The simulated range is a little smaller, because the gain starts to fall before a transistor reaches that
limit.

## Experiments for the op-amp

Start with **Starting design**. For each one, predict whether the speed, phase margin and
gain go up, go down or stay the same.

1. Halve the capacitor, from 0.266 to 0.133 pF.
2. Leave that change in. Now win back the phase margin without touching the capacitor. Which two sizes would you change?
3. Go back to the app's sizes. Halve the driver's length, from 0.7 to 0.35 µm.

<details>
<summary>Answers</summary>

1. The speed is gm of the pair / (2π × capacitor), so it rises, from about 10.6 to 17.6 MHz. It doesn't double, because the
   transistors add capacitance of their own. The phase margin falls from 65 to 48 degrees, because the
   second stage is no faster than before. The gain stays the same, because a capacitor passes no steady current.
2. The driver's width and the current source's width. Together they give the second stage more gm. With 60 µm and
   13.4 µm, the phase margin is back to about 62 degrees at 19.7 MHz. The price is about twice the
   current in that stage.
3. The gain falls from about 1180 to 340, because a short transistor loses more signal inside itself. The phase
   margin rises, because at the same width a shorter driver has more gm. That is why the app doesn't
   simply pick the shortest length.

</details>

## Take your version with you

**Export this version** makes a zip with your sizes, like the one in [step 8](step-8-export.md). Saving a design keeps only the
targets, so export your version if you want to keep it.
