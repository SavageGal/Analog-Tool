# Changes

## 0.20.0

- Filters can now use cascode op-amps, on both filter pages. Less leaks through at 10 times the cutoff, and the noise is usually lower, but they take more power.
- The app checks that each cascode op-amp is stable inside the filter, and adds a capacitor when it wouldn't be.
- The noise, heat and cold, and other checks work with both kinds. So do saving and exporting.
- The filter guides explain when each op-amp is the better choice, with a new example to work out on paper.

## 0.19.0

- Change sizes by hand on the cascode op-amp and current mirror pages too, and see what each one was doing.
- The guide to changing sizes has new experiments for both circuits.

## 0.18.0

- Set a noise limit on the amplifier, differential pair, op-amp and filter pages, and the app looks for a design that stays within it.
- If a limit can't be reached, the app says how close it can get, or which load would make it possible.
- The lists of lengths now show the noise of each design.
- The noise guide explains why low noise takes larger capacitors, with a new example to work out on paper.

## 0.17.0

- New page: design a voltage reference. It is a bandgap reference, and gives about 1.2 V that hardly changes with temperature.
- See the two opposite changes that cancel, the lowest supply it works from, and how it starts up.
- Includes 200 random copies, the hot, cold, fast and slow check, and parts that are off.
- New guide on bandgap references, with an example to work out on paper.

## 0.16.0

- New page: size a folded-cascode op-amp, which gets high gain from a single stage.
- Includes the hot, cold, fast and slow check, random differences, noise, and parts that are off.
- New guide that compares it with the two-stage op-amp, with an example to work out on paper.

## 0.15.0

- New page: size a current mirror. Enter the currents, the lowest output voltage and the errors you can accept.
- Choose a simple mirror or a cascode, which holds the current much steadier.
- Includes 200 random copies, and the hot, cold, fast and slow check.
- New guide on mirrors, with an example to work out on paper.

## 0.14.0

- New page: more filters. Low-pass, high-pass and band-pass, with up to three stages for each edge.
- Choose the shape: Butterworth (flattest), Bessel (cleanest step) or Chebyshev (sharpest corner).
- These filters get the same checks as the other designs, and you can save and export them too.
- New guide on stages and shapes, with an example to work out on paper.

## 0.13.0

- Every design is now also checked with the supply, reference current, resistors and capacitors
  at their limits, one at a time and all at once. The page says which part matters most.
- The filter page shows where the whole curve can end up.
- New guide on these variations, with an example to work out on paper.

## 0.12.0

- New on the differential pair and op-amp pages: change any size, and see the result next to the
  app's own design. The page says what that size does. You can export your version too.
- Both pages now show the output range: how low and how high the output can go before the
  gain drops to half.
- New guide on changing sizes, with experiments to predict before you try them.

## 0.11.0

- New page: transistor charts. They show the gain, speed and current of a transistor at every
  gm/ID, for each length. Click a point to choose it, then use it in the differential pair or
  check it as an amplifier.
- New guide on reading the charts, with an example to work out on paper.

## 0.10.0

- Save a design and open it again later. Designs are small files in Documents, in a folder
  called Analog Designs, so updating or removing the app leaves them alone.
- Export a design as a zip that runs in ngspice without this app. It holds the circuit, the
  transistor models and a one-page report of the targets, results and sizes.
- New guide on reading and running an exported circuit.

## 0.9.0

- Every sized design now shows its noise: how strong it is at each frequency, what it adds up to,
  and which parts cause it, by hand and simulated.
- New guide on noise, with an example to work out on paper.

## 0.8.0

- New check for the differential pair and the op-amp: 200 copies with random differences between
  their transistors. It shows how large the offset gets and which transistors cause it.
- New option: enter the largest offset you can accept, and the app sizes the design for it.
- Some op-amps with a large first stage jumped the wrong way for a moment when their output had
  to fall. The app now gives the second stage enough current to prevent that. The overshoot
  it reports now covers falling as well as rising, so it is higher for some designs.

## 0.7.0

- The differential pair now keeps its gain when it is hot. The app picks the length and voltage
  of the mirror, its weak point, to hold as much gain as possible at 125 degrees.
- Op-amps that must reach their targets everywhere need much less power than before.
- The op-amp calculator tries more kinds of design, and allows for the delay of the pair itself.

## 0.6.0

- Every design is now checked at -40, 27 and 125 degrees, with fast and slow transistors.
- New option: "Reach the targets everywhere" sizes a design so that it passes all of those.

## 0.5.0

- New page: design an active low-pass filter from its cutoff, sharpness and accuracy.
- The filter page sizes the op-amp it needs, and can open it on the op-amp page.

## 0.4.0

- New page: size a two-stage op-amp from its gain, speed, load and phase margin.
- It shows the gain, the phase and the response to a step.

## 0.3.0

- New page: size a differential pair.

## 0.2.0

- New page: size an amplifier from a target, instead of checking a size you already have.

## 0.1.1

- First version: check a one-transistor amplifier by hand and by simulation.
