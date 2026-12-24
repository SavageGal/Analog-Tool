# Step 1: one amplifier, by hand and by simulation

You will design a one-transistor amplifier on paper, then let a simulator check
you. The transistor model is a real one: the 1.8 V NMOS from SKY130, a free 130 nm
chip process.

The app shows all of this in its window. This page is for working it out on paper
first, or for running the Python script directly.

## The circuit

              VDD = 1.8 V
                 |
                 RD
                 |
                 +-------+----- out
                 |       |
              |--+       CL = 1 pF
    in -------|  NMOS    |
              |--+       |
                 |       |
                GND     GND

A small change at the gate changes the drain current. That current flows through
RD, so the output voltage changes too. More current means a bigger drop across RD,
so when the input goes up, the output goes down. The gain is negative; this page
and the script give its size only.

## Refresher: the six facts you need

| Symbol | Plain meaning | Equation |
|---|---|---|
| Vov | Overdrive: how far the gate is above the threshold | Vov = VGS - Vt |
| ID | Drain current in saturation (the "square law") | ID = 1/2 * k' * (W/L) * Vov^2 * (1 + lambda*VDS) |
| gm | How much ID changes when the gate changes | gm = 2 * ID / Vov |
| ro | The transistor's own output resistance | ro = (1 + lambda*VDS) / (lambda * ID) |
| Gain | gm times all the resistance at the output | A = gm * (RD in parallel with ro) |
| Bandwidth | Where the gain has dropped by 3 dB (to 71%) | f = 1 / (2 * pi * (RD in parallel with ro) * CL) |

**Saturation** means VDS is larger than Vov. This amplifier has to stay there.

## Do it by hand first

Take these as given. The script measures the first three from the transistor.

- Vt = 0.549 V, k' = 225 uA/V^2, lambda = 0.058 /V
- VDD = 1.8 V, W = 20 um, L = 1 um, CL = 1 pF
- You want ID = 100 uA, with the output sitting at 0.9 V (half the supply, so it
  can swing both ways)

Work out, in this order: RD, Vov, VGS, gm, ro, gain, bandwidth. Stop here and try
it. The answers are next.

### Worked answer

1. RD = (1.8 - 0.9) / 100 uA = **9 kohm**
2. 1 + lambda*VDS = 1 + 0.058 * 0.9 = 1.052
3. Vov = sqrt(2 * 100u / (225u * 20 * 1.052)) = **0.206 V**. That is less than
   0.9 V, so the transistor is in saturation.
4. VGS = 0.549 + 0.206 = **0.755 V**
5. gm = 2 * 100u / 0.206 = **0.97 mS**
6. ro = 1.052 / (0.058 * 100u) = **181 kohm**
7. RD in parallel with ro = 8.6 kohm, so gain = 0.97m * 8.6k = **8.3**
8. Bandwidth = 1 / (2 * pi * 8.6k * 1p) = **about 18.6 MHz**

## Then compare

The app (or `python amplifier.py`) gives this:

                     By hand  Simulated       Hand is off by
    Drain current        100       99.4 uA             +0.6%
    Output voltage       0.9      0.906 V              -0.6%
    gm                 0.971      0.994 mS             -2.3%
    ro                   181        176 kohm           +2.6%
    Voltage gain        8.33       8.51 V/V            -2.2%
    Bandwidth           18.6       18.4 MHz            +0.7%

On the sine wave plot, look for the output
being upside down and about 8.5 times bigger than the input.

The match is this close partly because Vt, k' and lambda were measured on this same
transistor near this same bias. The next section moves away from it.

## Break it on purpose

Predict what will happen before you try each one. The app has a button for each.

1. **Lower the current:** `python amplifier.py --current 5`
   The hand gain is 37 but the simulated gain is 25. Vov has fallen to 0.046 V. Down
   there the transistor stops following the square law and its current grows
   exponentially with gate voltage, like a diode's (this is called weak inversion).
   The equations promise more gain than you get.
2. **Raise the current:** `python amplifier.py --current 400`
   Hand gain is about 9% too high this time.
3. **Use the shortest transistor:** `python amplifier.py --length 0.15 --width 3`
   W/L is still 20, yet the simulated gain drops from 8.5 to 5.6. Look at what
   happened to lambda and ro.

## Why this leads to step 2

The square law is good near the bias where you measured it, and wrong at low current,
where a lot of low-power analog design happens. Step 2 replaces the equation with a
table of simulated transistor data, looked up by gm/ID (how much gm you get per unit
of current). That works at low current too.
