# Changes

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
