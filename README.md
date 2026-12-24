# Analog Design Tool

A Windows app for learning and doing analog circuit design. It has three tools:

- **Size an amplifier.** Enter the gain, bandwidth and load you need. The app
  finds transistor sizes that reach them, simulates the one you choose, and shows the
  steps.
- **Check an amplifier by hand.** Enter a transistor's current and size. The app works out the
  amplifier with the textbook equations and shows how close they come to a simulation.
- **Size a differential pair.** Enter the gain, speed and load. The app sizes the input
  stage of an op-amp, simulates it, and shows how well it ignores signals that are the
  same on both inputs.

Version 0.3 covers two circuits: the common-source amplifier and the differential pair.

![The app sizing a differential pair for a gain of 40 at 10 MHz](docs/screenshot.png)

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
    python amplifier.py      prints the hand comparison as text
    python test_sizing.py    checks the amplifier calculator against simulations
    python test_diffpair.py  checks the differential pair calculator the same way

Add `--help` to `sizing.py`, `diffpair.py` or `amplifier.py` for their options.

`amplifier.py` also saves a plot if matplotlib is installed.

## Files

| File | What it does |
|---|---|
| `amplifier.py` | The hand equations and the simulations. Start reading here. |
| `sizing.py` | The sizing calculator, using the gm/ID method |
| `diffpair.py` | The differential pair calculator |
| `make_table.py` | Simulates transistors to make the tables the calculators read |
| `app.py` | Opens the window and connects it to the tools |
| `ui.html` | Everything you see in the window |
| `models/` | The SKY130 transistor models, and the tables made from them |
| `docs/step-1-by-hand.md` | A refresher and a design to work out on paper |
| `docs/step-2-sizing.md` | How sizing works, with an example to work out |
| `docs/step-4a-differential-pair.md` | How the differential pair works, with an example |
| `HANDOFF.md` | Where the project stands and how to continue it |
| `packaging/build_windows.py` | Builds the installer |

## Build the installer

On Linux or Windows with [NSIS](https://nsis.sourceforge.io) installed:

    pip install py7zr zstandard
    python packaging/build_windows.py

## Limits

This is a learning tool. It uses typical transistors at room temperature, so check real designs with full process data.

## License

The code in this project is under the MIT license, in `LICENSE`.

The installer also contains ngspice, Python, LLVM's OpenMP library and the SKY130
transistor model. They have their own licenses, listed in `THIRD-PARTY-NOTICES.txt`.
