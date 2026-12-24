# Step 7: noise

Every circuit adds a little random voltage of its own. A signal smaller than that is lost. This
step shows how much noise a design adds, and where it comes from.

## Two kinds of noise

- **Thermal noise.** Heat shakes the electrons in every transistor and resistor. It is
  equally strong at all frequencies. A higher gm makes it weaker, and that takes current.
- **Flicker noise.** Electrons get caught in the oxide under the gate and are let go again
  later. It is strongest at low frequencies. A larger gate area averages it out, just as it did
  with the offset in [step 6](step-6-random-differences.md).

At some frequency they are equally strong. That is called the **corner**. Below it, flicker noise
matters most. Above it, thermal noise does.

## Volts per square root of a hertz

How much noise you get depends on how wide a range of frequencies you let through. So noise is
given as a density, in V/√Hz. For steady noise, multiply it by the square root of the
range. With 100 nV/√Hz over 1 MHz, you get 100 nV x 1000 = 100 uV.

Independent noises add up as squares, like the random differences in step 6.

## Noise at the input

The noise at the output depends on the gain, so on its own it says little. Divide it by
the gain, and you know how large a signal has to be to stand out. The app does that for the
amplifier, the differential pair and the op-amp. The filter has a gain of 1, so there it shows the noise at the
output.

## Do one by hand

Take the first design on the **Size a differential pair** page. The app simulates each
transistor alone, and states its noise as a voltage at its own gate:

| | gm | Thermal | Flicker at 1 kHz | Flicker at 1 MHz |
|---|---|---|---|---|
| Each pair transistor | 72.4 uS | 20.5 nV/√Hz | 1243 nV/√Hz | 68 nV/√Hz |
| Each mirror transistor | 29.2 uS | 22.0 nV/√Hz | 76 nV/√Hz | 3.7 nV/√Hz |

At 1 MHz:

1. **One pair transistor.** sqrt(20.5² + 68²) = **71 nV/√Hz**.
2. **Both of them.** sqrt(2) x 71 = **101 nV/√Hz**.
3. **The mirror.** One transistor makes sqrt(22.0² + 3.7²) = 22.3 nV/√Hz. To state it at the pair's
   input, multiply by the mirror's gm over the pair's, 29.2 / 72.4 = 0.403. Both together:
   sqrt(2) x 0.403 x 22.3 = **12.7 nV/√Hz**.
4. **Add them as squares.** sqrt(101² + 12.7²) = **102 nV/√Hz**. The simulation gives the same.

The mirror's own transistors are about as noisy as the pair's here, if you look at the
thermal noise. Yet they hardly count, because their gm is lower. That is why designers give the
mirror a low gm/ID.

The tail doesn't appear in the calculation at all. Its noise reaches both sides equally, so
the mirror cancels it.

Now try the same at 1 kHz. You should get 1.76 uV/√Hz, nearly all of it flicker noise.

## Where the hand calculation stops working

Near the top of an op-amp's range, the simulation shows more noise than the hand calculation. The first
stage's gain has fallen by then, so it no longer hides the noise of the second stage. The
capacitor also upsets the balance that cancels the tail's noise.

The filter shows the same thing above its cutoff. The resistors' noise is filtered, but the
op-amp's own noise is not. It gets through until the op-amp itself runs out of speed.

## Things to try in the app

1. On the differential pair page, compare **Starting design** with **Small offset**. Why does the
   design with the smaller offset also have less noise? Why doesn't the noise shrink as much as the
   offset does?
2. Raise the pair's gm/ID to 21. The current falls, and so does the noise. What grew?
3. On the filter page, look at **Sharper corner**. Now the resistors make most of the noise. Halve the
   smaller capacitor, and see what happens to the resistors, the noise and the power.
