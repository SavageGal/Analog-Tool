# Analog Design Tool

A Windows app for learning and doing analog circuit design. It has two tools:

- **Size it from a target.** Enter the gain, bandwidth and load you need. The app
  finds transistor sizes that reach them, simulates the one you choose, and shows the
  steps.
- **Check it by hand.** Enter a transistor's current and size. The app works out the
  amplifier with the textbook equations and shows how close they come to a simulation.

Version 0.2 covers one circuit, the common-source amplifier.

![The app sizing a transistor for a gain of 10 at 20 MHz](docs/screenshot.png)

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
    python sizing.py         sizes a transistor and prints the result as text
    python amplifier.py      prints the hand comparison as text
    python test_sizing.py    checks the calculator against simulations

Add `--help` to `sizing.py` or `amplifier.py` for their options.

`amplifier.py` also saves a plot if matplotlib is installed.

## Files

| File | What it does |
|---|---|
| `amplifier.py` | The hand equations and the simulations. Start reading here. |
| `sizing.py` | The sizing calculator, using the gm/ID method |
| `make_table.py` | Simulates the transistor to make the table `sizing.py` reads |
| `app.py` | Opens the window and connects it to the two tools |
| `ui.html` | Everything you see in the window |
| `models/` | The SKY130 transistor model, and the table made from it |
| `docs/step-1-by-hand.md` | A refresher and a design to work out on paper |
| `docs/step-2-sizing.md` | How sizing works, with an example to work out |
| `HANDOFF.md` | Where the project stands and how to continue it |
| `packaging/build_windows.py` | Builds the installer |

## Build the installer

On Linux or Windows with [NSIS](https://nsis.sourceforge.io) installed:

    pip install py7zr zstandard
    python packaging/build_windows.py

## Limits

This is a learning tool. It uses one transistor type at typical conditions and room
temperature, so check real designs with full process data.

## License

The code in this project is under the MIT license, in `LICENSE`.

The installer also contains ngspice, Python, LLVM's OpenMP library and the SKY130
transistor model. They have their own licenses, listed in `THIRD-PARTY-NOTICES.txt`.
