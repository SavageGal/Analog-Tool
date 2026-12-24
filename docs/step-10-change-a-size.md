# Step 10: Change a size

The calculators pick every size for you. That is quick, but you learn more by asking what each size was
for. On the current mirror, differential pair and op-amp pages, **Change a size** lets you replace most of them. The app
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

## Experiments for the cascode op-amp

Start with **Starting design** on the **Size a cascode op-amp** page. The pair and the stacks share the current of the
two PMOS sources: each source gives 10.6 µA, of which the pair takes 4.8 and the stack gets the rest.

1. Double the length of the PMOS cascode, from 1.5 to 3 µm. What happens to the gain, and what does it cost?
2. Go back to the app's sizes. Raise the tail's reference current from 9.94 to 20 µA. The speed goes up. What happens to the **fastest output change**, and why?
3. Leave that change in, and set the sources' reference current to 17 µA. What do you win back, and what do you pay?

<details>
<summary>Answers</summary>

1. The gain rises from about 1110 to 1560, because a longer cascode shields the output better. The phase margin falls from 84 to
   74 degrees. At the same width it has less gm, and it has more capacitance, so the fold gets slower.
2. It falls, from 7.0 to 4.8 V/µs. The pair now takes almost all of the sources' current, so little is left for the stacks, and only the
   stacks can move the output. The gain almost doubles, because transistors with little current leak less.
3. The output now moves at 11.4 V/µs, and the speed is 16.4 MHz. The gain is back to about 1100. The supply current rises from
   21 to 31 µA. That is why the app gives the stacks 1.2 times the current of one side of the pair.

</details>

## Experiments for the current mirror

Start with **Starting design** on the **Size a current mirror** page: units of 3.3 / 3 µm, one on the reference side and two at the output.

1. Double the length of the units, to 6 µm. Which error improves, and which one gets worse?
2. Now double the width as well, to 6.6 µm. What did that fix, and what does it cost?
3. Go back to the app's sizes. Raise the reference current to 20 µA. From which output voltage does the copy still work?
   Get the old value back without changing the size of a unit.

<details>
<summary>Answers</summary>

1. The random error falls from 3.6 to 1.7%. The steady error gets worse, from 3.8 to 6.4%. The longer transistor needs more voltage, and at
   0.3 V there isn't enough.
2. With the same shape as before, the gate voltage is back where it was. The steady error is now 2.5%, and the random error stays low. The mirror has four times the
   area.
3. From 0.35 V instead of 0.27 V. Use 2 units on the reference side and 4 at the output. Each unit carries 10 µA again, so everything is
   as before, with twice the current and twice the area.

</details>

## Take your version with you

**Export this version** makes a zip with your sizes, like the one in [step 8](step-8-export.md). Saving a design keeps only the
targets, so export your version if you want to keep it.
