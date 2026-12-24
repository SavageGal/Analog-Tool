# Step 4c: the active filter

A low-pass filter lets slow signals through and removes fast ones. You need one before
almost every analog-to-digital converter, and to clean noise from a sensor. This step
builds one from the op-amp in step 4b.

## The circuit

One resistor and one capacitor already make a low-pass filter, but a gentle one: above the
cutoff, its gain falls 10 times for every 10 times in frequency. Two of them in a row fall
100 times, but their corner is soft. The gain has already dropped a lot before the cutoff.

This circuit, called a Sallen-Key filter, fixes the corner with an op-amp:

- **Two equal resistors** in series carry the signal to the op-amp.
- **The smaller capacitor, C2,** goes from the op-amp's input to ground.
- **The op-amp** copies its input to the output.
- **The larger capacitor, C1,** goes from the output back to the point between the
  resistors. Near the cutoff it pushes the signal back up, which sharpens the corner.

The **sharpness, Q,** says how strong that push is. At 0.707 the gain stays flat for as
long as possible. Above that it rises to a peak before it falls. At 0.577 the output follows
a step with almost no overshoot.

## Do one by hand

The target is a cutoff of 1 MHz with a Q of 0.707, using 1 pF for the smaller capacitor. The
gain may be off by up to 5% below the cutoff.

1. **Q sets the larger capacitor.** C1 = 4 x Q^2 x C2 = 4 x 0.5 x 1 pF = **2 pF**.
2. **The cutoff sets the resistors.**
   R = 1 / (2 x pi x 1 MHz x sqrt(2 pF x 1 pF)) = **113 kohm** each.
3. **The accuracy sets the op-amp's speed.** A slow op-amp copies its input late, which
   bends the curve. The app calculates the bent curve for different speeds and takes the
   slowest that is good enough. Here that is **6 MHz**, 6 times the cutoff.
4. **Size the op-amp.** It drives the load and C1: 1 + 2 = 3 pF. Use step 4b with a gain of
   1000, a speed of 6.02 MHz and a phase margin of 60 degrees. It needs about **30 uA**.
5. **Allow for the op-amp's input.** Its input transistor adds a little capacitance to C2.
   The app measures it and makes C2 that much smaller. Here it is about 1 fF, too small to
   matter.

Simulating it gives a gain of 71% at 970 kHz and a largest error of 3.4%.

## Why the gain stops falling

Look at the first plot at 10 MHz. A perfect filter lets through 1%, but this one lets
through 2.8%. Up there the op-amp is too slow to hold its output still, so the signal leaks
through C1 straight to the output. If you need to remove signals that far up, you need a
faster op-amp than the accuracy alone asks for.

## A cascode op-amp instead

The page can also build the filter with the folded cascode from step 14. That op-amp has no output stage. It pushes a
current out, and gm says how much for each volt between its inputs.

The filter's resistors take part of that current. So the accuracy no longer sets a speed, but a gm that is large
compared with 1/R. Try it on paper, with the same targets as above:

1. The resistors are 113 kohm. What is 1/R?
2. The app finds that gm has to be about 58 times larger. What is gm?
3. The input pair has a gm/ID of 15. How much current does each side need?
4. The fold carries 1.2 times as much current as the pair, so the supply gives 2 x (1 + 1.2) times the current of one
   side. How much is that?

<details>
<summary>Answers</summary>

1. 1 / 113 kohm = 8.9 uS.
2. 58.2 x 8.9 uS = 517 uS.
3. 517 uS / 15 = 34.5 uA.
4. 4.4 x 34.5 uA = 152 uA. The two-stage op-amp needs about 30 uA.

</details>

Simulating both filters gives this:

| | Two-stage | Cascode |
|---|---|---|
| Largest error below the cutoff | 3.4% | 3.3% |
| Gain at 10 times the cutoff (perfect: 1%) | 2.8% | 0.85% |
| Overshoot after a step (perfect: 4.3%) | 6.8% | 4.1% |
| Noise at the output | 569 uV | 250 uV |
| Power, with the references | 61 uW | 699 uW |

So the cascode is worth its power when little may leak through above the cutoff. It is usually quieter too, but not always.
Far enough above the cutoff, it leaks as well.

**It has to stay stable.** Only a capacitor at its output slows a cascode op-amp down. Inside the filter, the resistors
hide the larger capacitor from it, so it is faster than on its own and could start to oscillate. The app works out the
phase margin in the filter, and adds a capacitor from the output to ground when it would be under 45 degrees.

## Things to try in the app

1. Choose **More accurate**. How much more current does the op-amp take? What happens to the
   gain at 10 times the cutoff?
2. Choose **Sharper corner**. The op-amp now has to be about 58 times faster than the cutoff.
   Look at step 1 on the page: which capacitor made its job harder?
3. Change the smaller capacitor from 1 pF to 0.2 pF. What happens to the power and the
   resistors? Resistors that large take a lot of space on a chip and add noise.
4. Choose **Cascode op-amp**, then change the smaller capacitor to 0.2 pF. The resistors get larger. What happens to the gm it
   needs, and to the power?
5. Choose **Cascode op-amp**, then change the smaller capacitor to 2 pF and the load to 0.05 pF. Which part appears in the circuit, and why?
