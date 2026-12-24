# Analog Design Tool

A Windows app for learning and doing analog circuit design. It has ten tools:

- **Size an amplifier.** Enter the gain, bandwidth and load you need. The app
  finds transistor sizes that reach them, simulates the one you choose, and shows the
  steps.
- **Check an amplifier by hand.** Enter a transistor's current and size. The app works out the
  amplifier with the textbook equations and shows how close they come to a simulation.
- **Size a current mirror.** Enter a reference and an output current, and how accurate the copy should be. The app sizes a
  simple mirror or a cascode, and shows how its errors come about.
- **Size a differential pair.** Enter the gain, speed and load. The app sizes the input
  stage of an op-amp, simulates it, and shows how well it ignores signals that are the
  same on both inputs.
- **Size an op-amp.** Enter the gain, speed, load and phase margin. The app sizes a
  two-stage op-amp for the least current, then shows its gain, phase and step response.
- **Size a cascode op-amp.** The same targets, reached with a single stage: a folded cascode. It holds its gain
  better in heat and cold, and a heavier load never makes it unsteady.
- **Design a voltage reference.** Enter the supply current, the random error you can accept and the load. The app designs a
  bandgap reference, whose voltage hardly changes with temperature, and shows how it starts up.
- **Design a filter.** Enter the cutoff frequency, sharpness and accuracy. The app works out
  the parts of an active low-pass filter, sizes the op-amp inside it, and compares it with
  a perfect one. The op-amp can be a two-stage or a cascode one.
- **More filters.** Choose low-pass, high-pass or band-pass, a shape (Butterworth, Bessel or Chebyshev) and how
  steeply it should fall. The app works out up to six stages and the op-amp in each, two-stage or cascode.
- **Transistor charts.** See the gain, speed and current that one transistor offers at each gm/ID and length.
  Pick a point and use it in a design.

Every sized design is also checked in heat and cold, with fast and slow transistors. For every circuit except the reference, the app
can resize it to pass everywhere. Another check puts the supply, reference current, resistors and capacitors at their limits. The current mirror, the differential pair, the op-amps and the voltage reference are also simulated 200 times with
random differences between their transistors, which shows how large their offset or error can get. The amplifier, pair, op-amp and filter pages also show how much noise the design adds, and
which parts cause it. Enter a limit there, and the app looks for a design that stays within it.

On the current mirror, differential pair and op-amp pages, you can also change a size by hand and see what it was doing.

You can save a design and open it again, or export it with its transistor models and a one-page report, to run in ngspice
without this app.

Version 0.20 covers seven circuits: the common-source amplifier, the current mirror, the differential pair, the
two-stage op-amp, the folded-cascode op-amp, the bandgap voltage reference and Sallen-Key filters.

![The app designing a voltage reference](docs/screenshot.png)

## Install

Download `Analog-Design-Tool-Setup.exe` from the
[latest release](https://github.com/SavageGal/Analog-Tool/releases/latest) and run it. It needs 64-bit Windows 10 or 11.
It doesn't need administrator rights, Python or an internet connection.

The installer isn't code-signed, so Windows may say "Windows protected your PC". If
you trust where you got it, choose **More info**, then **Run anyway**.

To remove it, use **Settings > Apps > Installed apps**.

## Run from source

You need Python 3.8 or newer and [ngspice](https://ngspice.sourceforge.io/download.html).

    python app.py            opens the app window
    python sizing.py         sizes an amplifier and prints the result as text
    python diffpair.py       sizes a differential pair and prints the result as text
    python mirror.py         sizes a current mirror and prints the result as text
    python opamp.py          sizes a two-stage op-amp and prints the result as text
    python folded.py         sizes a folded-cascode op-amp and prints the result as text
    python reference.py      designs a voltage reference and prints the result as text
    python filter.py         designs a low-pass filter and prints the result as text
    python cascade.py        designs a filter with several stages, and prints it as text
    python amplifier.py      prints the hand comparison as text
    python test_sizing.py    checks the amplifier calculator against simulations
    python test_diffpair.py  checks the differential pair calculator the same way
    python test_opamp.py     checks the op-amp calculator the same way
    python test_folded.py    checks the folded-cascode op-amp calculator
    python test_filter.py    checks the filter calculator the same way
    python test_cascade.py   checks filters with several stages, and their shapes
    python test_mirror.py    checks the current mirror calculator
    python test_reference.py  checks the voltage reference, and that it always starts
    python test_corners.py   checks the simulations in heat and cold
    python test_mismatch.py  checks the random differences between transistors
    python test_noise.py     checks the noise
    python charts.py         prints the transistor charts as text
    python test_charts.py    checks the charts against simulations
    python change.py         changes a size of the starting design and compares the results
    python test_change.py    checks changing a size, and the output range
    python test_tolerance.py  checks variation in the supply, resistors and capacitors
    python test_designs.py   checks saved designs, and runs exported circuits elsewhere

Add `--help` to any of the calculators for its options.

`amplifier.py` also saves a plot if matplotlib is installed.

## Files

| File | What it does |
|---|---|
| `amplifier.py` | The hand equations and the simulations. Start reading here. |
| `sizing.py` | The sizing calculator, using the gm/ID method |
| `diffpair.py` | The differential pair calculator |
| `mirror.py` | The current mirror calculator |
| `opamp.py` | The two-stage op-amp calculator |
| `filter.py` | The active filter calculator |
| `cascade.py` | The calculator for filters with several stages |
| `corners.py` | Checks a design in heat and cold, with fast and slow transistors |
| `tolerance.py` | Checks a design with the supply, resistors and capacitors off |
| `mismatch.py` | Checks a design with random differences between its transistors |
| `noise.py` | Works out how much noise a design adds, and where it comes from |
| `designs.py` | Saves designs, opens them again, and exports them |
| `charts.py` | Works out the transistor charts |
| `change.py` | Simulates a design with changed sizes, and finds its output range |
| `make_table.py` | Simulates transistors to make the tables the calculators read |
| `app.py` | Opens the window and connects it to the tools |
| `ui.html` | Everything you see in the window |
| `models/` | The SKY130 transistor models, and the tables made from them |
| `docs/step-1-by-hand.md` | A refresher and a design to work out on paper |
| `docs/step-2-sizing.md` | How sizing works, with an example to work out |
| `docs/step-4a-differential-pair.md` | How the differential pair works, with an example |
| `docs/step-4b-op-amp.md` | How the op-amp works, with an example |
| `docs/step-4c-active-filter.md` | How the filter works, with an example |
| `docs/step-5-hot-cold-fast-slow.md` | Why designs need that check, with an example |
| `docs/step-6-random-differences.md` | Why matching transistors differ, with an example |
| `docs/step-7-noise.md` | How noise works, with an example |
| `docs/step-8-export.md` | How to read and run an exported circuit |
| `docs/step-9-charts.md` | How to read the transistor charts, with an example |
| `docs/step-10-change-a-size.md` | Experiments with changing sizes |
| `docs/step-11-parts-that-are-off.md` | How the other parts vary, with an example |
| `docs/step-12-more-filters.md` | Stages, shapes, high-pass and band-pass, with an example |
| `docs/step-13-current-mirror.md` | How a current mirror works, with an example |
| `folded.py` | The folded-cascode op-amp calculator |
| `docs/step-14-folded-cascode.md` | How a folded cascode works, with an example |
| `reference.py` | The voltage reference calculator |
| `docs/step-15-voltage-reference.md` | How a bandgap reference works, with an example |
| `HANDOFF.md` | Where the project stands and how to continue it |
| `CHANGELOG.md` | What changed in each version |
| `packaging/build_windows.py` | Builds the installer |
| `packaging/test_installed.ps1` | Installs the app on Windows and tests it |
| `.github/workflows/release.yml` | Has GitHub build, test and publish each new version |

## Build the installer

On Linux or Windows with [NSIS](https://nsis.sourceforge.io) installed:

    pip install py7zr zstandard
    python packaging/build_windows.py

## Limits

This is a learning tool. It covers temperature, fast or slow
transistors, random differences between them, and variation in the parts around them, but not the worst of all those at once, and not wiring. Check real designs with full process data.

## License

The code in this project is under the MIT license, in `LICENSE`.

The installer also contains ngspice, Python, LLVM's OpenMP library and the SKY130
transistor model. They have their own licenses, listed in `THIRD-PARTY-NOTICES.txt`.
