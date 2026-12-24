# Handoff

Updated for version 0.20.0, 24 December 2026. Update this file with every build.

## Where things stand

- **Goal:** an efficient Windows app for learning and doing analog circuit design,
  which anyone can download.
- **Latest build:** 0.20.0 lets filters use the cascode op-amp. Since 0.4.0, GitHub tests each version on
  real Windows and publishes it by itself.
- **Next:** everything that Shefalika asked for is done. Ask Shefalika what to build next.

| Step | What | State |
|---|---|---|
| 1 | Simulate one amplifier and compare it with the hand calculation | Done, 0.1.1 |
| 2 | Turn a target (gain, bandwidth, load) into a transistor size | Done, 0.2.0 |
| 3 | Show the target against the simulated result | Done as part of step 2, 0.2.0 |
| 4a | Differential pair | Done, 0.3.0 |
| 4b | Two-stage op-amp | Done, 0.4.0 |
| 4c | Active filter | Done, 0.5.0 |
| 5 | Check designs in heat and cold, with fast and slow transistors | Done, 0.6.0 |
| 5b | A mirror that keeps the gain in heat | Done, 0.7.0 |
| 6 | Random differences between transistors, and a target for the offset | Done, 0.8.0 |
| 7 | Noise | Done, 0.9.0 |
| 8 | Save, reopen and export designs | Done, 0.10.0 |
| 9 | Transistor charts | Done, 0.11.0 |
| 10 | Change a size and see what happens, and show the output swing | Done, 0.12.0 |
| 11 | Variation in the supply, resistors and capacitors | Done, 0.13.0 |
| 12 | More filters: high-pass, band-pass, higher orders, named shapes | Done, 0.14.0 |
| 13 | Current mirror, simple and cascode | Done, 0.15.0 |
| 14 | Folded-cascode op-amp | Done, 0.16.0 |
| 15 | Voltage reference | Done, 0.17.0 |
| 16 | A limit for the noise | Done, 0.18.0 |
| 17 | Change sizes on the cascode op-amp and current mirror pages | Done, 0.19.0 |
| 18 | Filters that use the cascode op-amp | Done, 0.20.0 |

## How it works

`app.py` starts a web server that only this computer can reach and opens `ui.html` in
an Edge window. The page posts a design to it, `amplifier.py` writes a circuit file,
runs ngspice and returns the numbers. The server stops when the window closes.

For sizing, `sizing.py` reads `models/nfet_table.json`, which `make_table.py` made by
simulating 170 transistor sizes with the drain at 0.9 V. For each length it finds the
narrowest transistor that reaches both targets, then simulates the chosen one. It aims
2% high, and drops that margin when nothing else fits. Transistors wider than 50 um
are split into equal copies.

For the differential pair, `diffpair.py` reads more tables. `pair_table.json` is the
NMOS with its gate at 1.1 V and its source raised, which includes the body effect.
`mirror_table.json` is the PMOS with its gate tied to its drain. The user picks the
pair's gm/ID, the speed sets the current, and every length that reaches the gain is
offered. The mirror has its own length. For each pair
length, the app tries every mirror length at 0.6, 0.7 and 0.8 V, and keeps the one with the most gain
at 125 degrees with slow NMOS and fast PMOS. That gain comes from the `_hot` tables
(`pair_hot`, `mirror_hot`, and `driver_hot` for the op-amp's second stage).

For the op-amp, `opamp.py` uses the differential pair as the first stage, but charging the
compensation capacitor instead of the load. The second stage is a PMOS driver with the
mirror's length and gate voltage, over an NMOS that copies the tail's reference. It tries
up to 20 capacitors with each mirror and keeps the one that needs the least current. The driver's
gm comes from the phase margin. It aims 7% high on speed and 2 degrees high on phase.

For the filter, `filter.py` works out the resistors and capacitors from the cutoff and Q.
It then finds the slowest op-amp that keeps the gain error within the target, using a simple
model of an op-amp, and has `opamp.py` size it. If the simulated error is still too large, it
asks for a faster op-amp and tries again. The simulation also measures the capacitance of the
op-amp's input, which is taken off the smaller capacitor.

For filters with several stages, `cascade.py` gets each stage's frequency and Q from the shape, and splits the allowed error
between the stages in proportion to Q. The resistors of the next stage also load an op-amp, so they are counted
as extra capacitance. The app calls this tool `chain`. A band-pass is the high-pass stages followed by the low-pass ones.

Both filter tools take `amp`: 0 for the two-stage op-amp, 1 for the folded cascode (`AMPS` in `filter.py`). The cascode is
modelled as a gm that pushes current into the parts around it, so `filter.py` and `cascade.py` need the admittance seen from
each op-amp (`way_through` in `folded.py`, `around` in `cascade.py`). Those parts also change its loop. So `stable` checks the
phase margin inside the filter, and `hold` is the capacitor added at the output when it is under 45 degrees (`INSIDE_MARGIN`).
In a high-pass stage, the op-amp's input takes signal away (`stray`, estimated from the pair's gate capacitance), so asking for
a faster op-amp can make the error larger. `all_with_cascodes` therefore tries a few op-amps for each stage and picks the
cheapest mix. When none is accurate enough, it shows the closest one, or none if that is far off. Designs saved before 0.20.0
have no `amp`, and `OLDER` in `designs.py` fills in 0.

For the current mirror, `mirror.py` gets widths and the random error from `sink_table.json`, and lists designs from the smallest
up. The steady error depends on the whole curve, so it simulates them 20 at a time until one passes. It has no noise or
tolerance check. With "Reach the targets everywhere", it aims for a lower output voltage when the hot transistors run out of it.

For the folded-cascode op-amp, `folded.py` uses four more tables. `low_n` and `low_p` are the transistors next to ground and the
supply, with 0.25 V across them (`ROOM` in `make_table.py`). `top_n` and `top_p` are their cascodes, with the drain at the
op-amp's normal output, 1.1 V. The speed sets the current, so the app only searches the lengths and the outer transistors'
gm/ID, about 9,000 combinations in half a second, and keeps the smallest. The currents come from ideal references, which
are set a little higher than their copies to make up for the lower voltage across the copies.

For the voltage reference, `reference.py` designs a bandgap: one PNP against 8, 15 or 24, with an op-amp that drives both sides.
It measures the PNP in ngspice first, because the sum depends on fractions of a millivolt. The op-amp's offset reaches the output
10 to 20 times larger, so the allowed random error decides its area. Its inputs are taken part-way up R2, because a hot PNP leaves the
pair too little voltage. The op-amp's gain is only 25 to 100, as R2 loads it, so `trim` simulates the circuit and
corrects R2 until cold and hot give the same voltage. At 0 V the circuit also balances, so M9 to M11 pull it out of that state.
`test_reference.py` checks this with large offsets. The page has no noise check and no "Reach the targets everywhere", because the
voltage barely moves. The PNP model has no random differences here, so the page says that they are left out.
In `simulate`, `tran` must come last: ngspice gets the PNPs wrong in a dc sweep that follows one.

After each design, the page asks for `/everywhere`. `corners.py` then simulates the same design
with SKY130's tt, ff, ss, fs and sf models at -40, 27 and 125 degrees. `amplifier.conditions`
tells `run_spice` which models and temperature to use, and each combination gets its own folder in
`output/`, so they run at the same time. With "Reach the targets everywhere" ticked,
`design_for_all` aims higher until the worst combination passes. For the op-amp, it also asks for
designs that keep their gain in the `_hot` tables.

For the pair and the op-amp, the page also asks for `/mismatch`. `mismatch.py` simulates 200
random copies, then changes one setting at a time to find each transistor's share. SKY130's models
hold the random amounts, but switched off by `slope_spectre` parameters that are 0. `mismatch.py`
turns those into settings on each transistor. It also cuts the model down to the one size range that is
needed, which is why 200 copies take under a second. The hand estimate is
`diffpair.random_offset`. It uses the `match` column of `pair_table.json` and `mirror_table.json`,
which is 1 / (standard deviation of the gate voltage)², so it grows with the width.

Every sizing page also asks for `/noise`. `noise.py` runs ngspice's noise analysis, which gives the
noise of each part separately. It divides that by the gain, except for the filter, and adds it up from 10 Hz to
the top of the design's range. For the filter, that is 100 times the cutoff, at the output. The hand calculation
simulates each transistor alone for its own thermal and flicker noise, then combines them with the
textbook formulas.

The noise limit works in two layers. The tables hold each transistor's noise current (`hiss` and `crackle`), so `sizing.noise_total`
can estimate the noise of every candidate, and the calculators leave out the loud ones. `noise.within` wraps a calculator: it simulates the
chosen design's noise, and asks for less if it is over the limit. For the filters, `larger_capacitors` raises the smallest capacitor
or lowers the op-amp's own limit, depending on which part adds too much. The limit is for typical transistors at 27 degrees.
"Reach the targets everywhere" doesn't check it in the heat.

`designs.py` keeps saved designs in Documents, in "Analog Designs". The app's own folder is no good for
that, because installing and uninstalling both empty it. A saved design holds only what the user entered, and the
app sizes it again when it is opened. So a later version of the app may give slightly different sizes. An export does keep the exact sizes, in
`circuit.cir` and `report.html`. Its circuit comes from the same function that the noise check uses. An export first runs any checks
the page hasn't finished, so its report is complete.

`charts.py` reads the curves for the charts page straight from the tables, so the page simulates nothing.
Each table covers one set of voltages, which the page states next to the transistor's name. The page itself
finds the values at the chosen gm/ID, with the same method as `charts.at`.

After each mirror, pair or op-amp design, the page asks for `/change` without any changes, which gives it the sizes and results
to compare with. Each edit asks again. `change.py` copies the design, replaces those sizes and
simulates it. It doesn't size anything again. The sentence for each size is in `WHY` in `ui.html`, and
`test_change.py` checks that the simulator agrees with each one. Saving a design doesn't keep these changes, but exporting your version does.

For the output range, a perfect helper amplifier drives the input so that the output goes to each voltage in
turn. The gain there is the slope of the output against that input.

The page asks for `/tolerance` last. `tolerance.py` simulates typical transistors with one part at its limit, then with
every mix of limits. The supply is part of `amplifier.conditions`, and `run_spice` writes it into the circuit file. So each circuit
must have the line `Vdd vdd 0 {VDD}` exactly. The limits come from
[SkyWater's device details](https://skywater-pdk.readthedocs.io/en/main/rules/device-details.html): 20 squares of P+ poly
for the resistors, and the MiM capacitor. "Reach the targets everywhere" doesn't aim for these limits, but usually covers them.

The app itself uses only Python's standard library. Keep it that way if you can,
because every added package has to be bundled into the installer.

## Making a build

1. Change `VERSION` in `packaging/build_windows.py`, and add the version to
   `CHANGELOG.md`. That text becomes the release notes.
2. Run `python packaging/build_windows.py`. The installer appears in `dist/`.
3. Test it (below).
4. Update this file and the README, then commit and push to `main`.

GitHub does the rest (`.github/workflows/release.yml`). When `main` has a version that
hasn't been released, it builds the installer, then installs and tests it on a real
Windows machine. If everything passes, it publishes the release. **So pushing a new
version makes it public.** Results are on the repository's Actions page. To hold a
version back, don't push the new `VERSION` yet.

## Testing

Run `test_sizing.py`, `test_diffpair.py`, `test_opamp.py`, `test_filter.py`, `test_cascade.py`, `test_mirror.py`, `test_folded.py`, `test_reference.py`,
`test_corners.py`, `test_mismatch.py`, `test_noise.py`, `test_designs.py`, `test_charts.py`,
`test_change.py` and `test_tolerance.py` first. The first four size 20 to 25
random targets and simulate every one. Run the files one after another, or each in its own copy of the folder:
side by side in one folder, they overwrite each other's files in `output`.

Then install the build. On the sizing page, the first design should be 9.45 um by
0.18 um and reach both targets. On the hand page, check that the starting design gives a gain of 8.33 by hand and
8.51 simulated. On the differential pair page, the first design should have a pair of
1.31 um by 0.35 um, a mirror of 5.38 um by 3 um and a simulated gain of about 59.4. Nearly all copies should have an offset within 32 mV, and the noise should add up to about 296 uV. On the op-amp page, it should have a driver of 15.0 um by
0.7 um, a gain of about 1180 and a phase margin of about 65 degrees. On the filter page, it should have two
resistors of 113 kohm and a simulated error of about 3.4%. On the reference page, it should give about 1.232 V, with a change of about 0.32% from cold to hot. Save a design, open it again, and export it. Then try the other buttons, an impossible width such as 200, and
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
- ngspice reports the current of parallel copies (`m=`) as a total. Don't multiply it.
- The table assumes a 1.8 V supply with the output at 0.9 V. A circuit with another
  output voltage needs a table that covers more drain voltages.
- The mirror uses the low-threshold PMOS (`pfet_01v8_lvt`). The standard one needs
  about 1.1 V from gate to source here, which leaves no room for the pair and tail.
- The PMOS model needs extra parameters from SKY130's `lod.spice`. They are copied into
  `models/pfet_01v8_lvt.spice`.
- The differential pair aims 7% high, because the tail runs up to 6% below its
  reference. It rejects sizes whose pair or mirror is less than twice as fast as the target.
- The op-amp's open-loop simulation uses a huge coil and capacitor to set the output
  voltage without letting signals feed back. They aren't part of the design.
- The op-amp calculator skips designs whose mirror has under 0.35 V from gate to source,
  because the tables end at 0.2 V and the transistors are barely on there.
- The second stage of the op-amp must carry at least 1.1 x tail current x (1 + load / capacitor).
  With less, the output first jumps up when it should fall.
- Parallel copies (`m=`) share one random draw in the model, so `mismatch.py` passes the number of
  copies as `mult`, which makes the model use the total area.
- The op-amp's noise is simulated with the loop open. Above about a tenth of its speed, the second stage
  and the tail add noise that the hand calculation leaves out.
- High-Q filters need a very fast op-amp and a large C1, so at higher cutoffs the filter page
  often says no op-amp is fast enough. That is a real limit of this circuit.
- In SKY130's model files, `fs` has slow NMOS and fast PMOS, and `sf` the reverse. Many books
  use the names the other way round. `test_corners.py` checks this.
- `run_spice` limits ngspice to one core. Without that, simulations that run together wait for
  each other and take over 20 times longer.
- ngspice versions differ slightly. Version 42 gives 8.34 by hand where 47 gives 8.33.
- The SKY130 model covers widths below 100 um and lengths of 0.15 um and up.
- The model has no wiring or junction capacitance unless a layout is described, so
  real circuits will be slower than the simulation.
