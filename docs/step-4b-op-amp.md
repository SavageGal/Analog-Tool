# Step 4b: the two-stage op-amp

A differential pair alone gives a gain of about 100 at most. Adding a second amplifier
after it multiplies the gain into the thousands. The price is stability, and that decides
most of the design.

## The circuit

- **The first stage** is the differential pair from step 4a.
- **The driver** is a PMOS transistor whose gate is the first stage's output. It is the
  second amplifier.
- **The current source** under the driver is an NMOS that copies the same reference as
  the tail.
- **The compensation capacitor** joins the output back to the driver's gate, in series
  with a small resistor.

The driver flips the signal. So the pair's inputs swap names compared with step 4a: the
side with the mirror's input is now the − input.

## Why it needs the capacitor

An op-amp is nearly always used with feedback from the output to the − input. Each stage
delays the signal a little, and the delay turns its phase. If the phase has turned by 180
degrees while the gain is still above 1, the feedback pushes the wrong way and the
circuit oscillates.

The capacitor slows the first stage on purpose. The gain then falls steadily and reaches 1
before the second stage's delay matters much. The phase still left at that point is the
**phase margin**. 60 degrees is a common choice.

## Do one by hand

The target is a gain of 1000 and a speed of 10 MHz into 1 pF, with a phase margin of 60
degrees and the pair at a gm/ID of 15 per volt. The app aims 7% higher in speed, at
10.7 MHz.

These numbers come from the tables, for transistors 0.7 um long. The current source is
1 um long.

| | gm/ID (per volt) | gds/ID (per volt) | ID/W (uA per um) |
|---|---|---|---|
| Pair | 15.0 | 0.105 | |
| Mirror | | 0.266 | |
| Driver | 10.3 | 0.300 | 1.07 |
| Current source | | 0.0697 | |

1. **Pick the capacitor.** The app tries 20 and finds that 266 fF needs the least
   current. By hand, start with about a quarter of the load.
2. **Speed sets the pair's gm.** The pair charges the capacitor, not the load. The second
   stage weakens the signal a little near 10 MHz, so aim for 12.5 MHz:
   gm = 2 x pi x 12.5 MHz x 266 fF = **21 uS**. That needs 21 / 15 = **1.4 uA** a side.
3. **Phase margin sets the driver's gm.** The capacitor turns the phase by 90 degrees.
   180 - 90 - 60 leaves 30, and the app keeps 3 of those for the mirror and to be safe.
   The driver has to move 1.23 pF, which combines the load, the capacitor and its own
   gate: gm = 2 x pi x 10.7 MHz x 1.23 pF / tan(27 degrees) = **163 uS**.
4. **That sets the second stage.** Current: 163 / 10.3 = **15.8 uA**. Driver width:
   15.8 / 1.07 = **14.8 um**.
5. **Check the gain.** First stage: 15 / (0.105 + 0.266) = 40.4. Second stage:
   10.3 / (0.300 + 0.0697) = 27.8. Together: **1125**.
6. **Add the resistor.** 1 / 163 uS = **6.1 kohm**.

Simulating it gives a gain of about 1180, a speed of 10.5 MHz and a phase margin of 65
degrees.

## Things to try in the app

1. Lower the phase margin from 60 to 45. How much current does that save? What happens to
   the step at the bottom of the page?
2. Raise the load from 1 pF to 10 pF. Which stage takes most of the extra current? Why?
3. Choose a longer length from the table. The gain goes up. What else goes up, and why
   does the driver's gate matter here?
