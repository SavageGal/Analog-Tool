# Step 15: the voltage reference

Many circuits need one voltage that stays put. A converter compares its input with it, and a supply regulator
copies it. Nothing you have met so far can provide it: gate voltages, resistors and currents all change with temperature.

## Two wrongs make a right

A bandgap reference adds two voltages that change in opposite directions.

- **The voltage across a PNP falls as it warms up**, by about 1.7 mV for each degree. (The PNP has its base and collector at ground, so
  it works as a diode.)
- **The difference between two PNPs rises.** Give two of them the same current, but make one of eight equal PNPs side by side.
  Each of the eight gets an eighth of the current, so it needs less voltage. The difference is (kT/q) × ln(8), which is
  54 mV at 27 °C and grows in step with absolute temperature.

The rise is much smaller than the fall, so you multiply it until they cancel. The sum always lands near 1.2 V. That is close to the
bandgap of silicon, which gives the circuit its name.

## The circuit

- **Q1** is one PNP. **Q2** is eight, with **R1** above it.
- **The op-amp** sets the output so that both sides match. The difference between Q1 and Q2 then sits across R1, which sets
  the current.
- **The two R2s** carry the same current, so each has the difference across it, made R2 / R1 times larger.
- The output is the voltage of Q1 plus the voltage across R2.

The op-amp listens part-way up R2 rather than right at the PNPs. A PNP at 125 °C has only about 0.5 V across it, which is too
little for the op-amp's input transistors.

**It needs a push to start.** With no current anywhere, both sides are at 0 V, and the op-amp is content with that too. Three
extra transistors pull current through until the output rises. The one that does the pulling then switches off.

## Why it isn't perfect

- **The op-amp's offset.** The op-amp hears only a small part of any change in the output, so its own offset shows up there 10 to 20 times
  larger. This is by far the largest error in this app's check, and only larger transistors reduce it. That is why accurate
  references are adjusted after they are made.
- **The curve.** The PNP's voltage doesn't fall in a perfectly straight line, so the sum bends slightly. It peaks
  near room temperature.
- **The op-amp's gain.** The R2s load the op-amp, so its gain is modest and its inputs are never quite equal. The app simulates the circuit
  and corrects R2 for it.

## Try it on paper

The supply current is 20 µA, of which each side gets 4 µA. Q2 has 8 PNPs. At 27 °C, kT/q is 25.9 mV and Q1 has 0.716 V across it.

1. What is the difference between Q1 and Q2?
2. Which R1 gives 4 µA?
3. Q1 falls by 1.72 mV per degree, and the difference rises by 0.184 mV per degree. How many times larger must R2 be than R1?
4. What is the output voltage? Use 54.5 mV for the difference, as simulated.
5. The op-amp's offset varies by 1.29 mV (one standard deviation), and the output sees it 14.2 times larger. How far off is the output in the
   worst 3 of 1,000 circuits?

<details>
<summary>Answers</summary>

1. 25.9 mV × ln(8) = 53.9 mV. The simulation gives 54.5 mV, because real PNPs aren't quite ideal.
2. 54.5 mV / 4 µA = 13.6 kΩ.
3. 1.72 / 0.184 = 9.35, so R2 is about 127 kΩ. The app gets 9.36 because it doesn't round.
4. 0.716 + 9.36 × 0.0545 = 1.226 V.
5. 3 × 1.29 mV × 14.2 = 55 mV, or 4.5%.

The simulation gives 1.232 V, and ±4.5% for the random error. From −40 to 125 °C, the voltage changes by only 0.32%.

</details>

## Try it in the app

Open **Design a voltage reference**.

1. Choose **More PNPs**. With 24 instead of 8, the difference is larger and needs less multiplying. Watch what happens to
   the area of the op-amp's pair.
2. Look at **The voltage at each supply voltage**. Below the dotted line, the output simply follows the supply.
3. Choose **Better matched**, then look at the area. A smaller error costs a lot of it.
4. Look at **Switching it on**. The output goes too high for a moment before it settles.

## What the app leaves out

The PNPs and resistors also differ at random from chip to chip, and the app's check covers only the transistors in the op-amp and the current
sources. A real reference is therefore less accurate than the page shows. The app also doesn't show the reference's noise.
