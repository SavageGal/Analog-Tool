# Step 8: Save a design, and take it elsewhere

## Save and open

Type a name at the top of any page and choose **Save**. **Saved designs** lists what you have. Pick one, and
the app goes to the right page, fills in the targets and sizes the circuit again.

Designs are small files in a folder called Analog Designs, inside Documents. You can copy them,
back them up or send them to someone else who has the app. To remove one, delete its file.

## Export

**Export for ngspice** makes a zip in the same folder. Unpack it anywhere:

| File | What it is |
|---|---|
| `circuit.cir` | The circuit, as text that a simulator can read |
| `report.html` | The targets, results and sizes on one page, ready to print |
| `models/` | The SKY130 transistor models, with their license |

To run the circuit on a PC with the app, open the unpacked folder in File Explorer, type `powershell` in the
address bar and press Enter. Then paste this:

    & "$env:LOCALAPPDATA\Programs\Analog Design Tool\Spice64\bin\ngspice_con.exe" circuit.cir

It prints the same gain and speed that the app showed. Enter `plot vdb(out)` to see the gain at every
frequency, or `quit` to leave. On a computer without the app,
[download ngspice](https://ngspice.sourceforge.io/download.html) and open `circuit.cir` with it.

## Read the circuit file

A circuit file is called a netlist. Each line is one part. This one is a transistor from a differential pair:

    Xm1 left plus tail 0 sky130_fd_pr__nfet_01v8 w=1.31 l=0.35 m=1

- `Xm1` is its name.
- `left plus tail 0` are the wires on its drain, gate, source and body, in that order. `0` is always ground.
- `sky130_fd_pr__nfet_01v8` is the model to use.
- `w` and `l` are the width and length in micrometres, and `m` is the number of copies side by side.

Two parts are connected when they share a wire name. So you can draw the whole circuit from the
file: write down each wire name once, then add the parts between them.

## Try it on paper

Export the starting differential pair and open `circuit.cir` in Notepad.

1. Find the two transistors that share the wire called `tail` as their source. What are they?
2. One PMOS has its gate and drain on the same wire. What does that make it?
3. The line that starts with `Iref` feeds one more transistor. Which wire does it share with the tail
   transistor, and why?

Then change something. Double the width of both pair transistors, save the file and run it again. The gain
should rise from about 59 to 79, because each amp of current now gives more gm.

<details>
<summary>Answers</summary>

1. The input pair, `m1` and `m2`. The tail transistor also touches that wire, but with its drain.
2. The input side of the current mirror. It sets the gate voltage that the other PMOS copies.
3. They share a gate wire. With the same gate voltage and the same size, the tail carries the same current as
   the reference.

</details>
