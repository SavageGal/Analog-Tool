# Analog Design Tool

A Windows app for learning analog circuit design. You choose a transistor's current
and size. The app works out the amplifier with the textbook equations, simulates the
same circuit, and shows how close the equations came.

Version 0.1 covers one circuit, the common-source amplifier.

![The app comparing a hand calculation with a simulation](docs/screenshot.png)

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
    python amplifier.py      prints the same comparison as text (--help for options)

`amplifier.py` also saves a plot if matplotlib is installed.

## Files

| File | What it does |
|---|---|
| `amplifier.py` | The hand equations and the simulations. Start reading here. |
| `app.py` | Opens the window and connects it to `amplifier.py` |
| `ui.html` | Everything you see in the window |
| `models/` | The SKY130 transistor model |
| `docs/step-1-by-hand.md` | A refresher and a design to work out on paper |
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
