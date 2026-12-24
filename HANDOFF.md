# Handoff

Updated for version 0.1.1, 24 December 2026. Update this file with every build.

## Where things stand

- **Goal:** an efficient Windows app for learning and doing analog circuit design,
  which anyone can download.
- **Released:** 0.1.1, the common-source amplifier worked out by hand and simulated
  side by side. It has been run on a real Windows PC.
- **In progress:** step 2, the sizing calculator.

| Step | What | State |
|---|---|---|
| 1 | Simulate one amplifier and compare it with the hand calculation | Done, 0.1.1 |
| 2 | Turn a target (gain, bandwidth, load) into a transistor size | In progress |
| 3 | Show the target against the simulated result | Planned |
| 4 | Add circuits: differential pair, two-stage op-amp, active filter | Planned |

## How it works

`app.py` starts a web server that only this computer can reach and opens `ui.html` in
an Edge window. The page posts a design to it, `amplifier.py` writes a circuit file,
runs ngspice and returns the numbers. The server stops when the window closes.

The app itself uses only Python's standard library. Keep it that way if you can,
because every added package has to be bundled into the installer.

## Making a build

1. Change `VERSION` in `packaging/build_windows.py`.
2. Run `python packaging/build_windows.py`. The installer appears in `dist/`.
3. Test it (below).
4. Update this file and the README, then commit and push.
5. Create a GitHub release tagged `v<version>` and attach the installer.

## Testing

Install the build and check that the starting design gives a gain of 8.33 by hand and
8.51 simulated. Then try the other buttons, an impossible width such as 200, and
closing the window (`pythonw.exe` should be gone from Task Manager after a few
seconds).

You can test the Windows build on Linux with Wine, with these catches:

- Install both the 64-bit and 32-bit Wine packages, because the installer is 32-bit.
- Clear the environment (`env -i`). Wine 9 crashes if `TMPDIR` is set.
- Start Python with `wine start /wait python/pythonw.exe`. `python.exe` fails under
  Wine 9 when its output is redirected.

## Things to know

- **Never ship the `libomp140.x86_64.dll` that comes with ngspice.** Microsoft doesn't
  allow it to be redistributed. The build script swaps in LLVM's own build.
- The installer isn't code-signed, so Windows shows a warning.
- ngspice versions differ slightly. Version 42 gives 8.34 by hand where 47 gives 8.33.
- The SKY130 model covers widths below 100 um and lengths of 0.15 um and up.
- The model has no wiring or junction capacitance unless a layout is described, so
  real circuits will be slower than the simulation.
