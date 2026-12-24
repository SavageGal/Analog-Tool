# Step 13: the current mirror

Every circuit in this app so far has a current mirror in it. The differential pair's tail copies a reference current, and
its load copies one side's current to the other. This step designs one on its own.

## The circuit

You can't easily set a transistor's current with a gate voltage. A few millivolts too many, or a warmer chip, and the current is
wrong. A mirror lets a second transistor find the voltage for you:

- **The reference transistor** has its gate joined to its drain. The reference current has to go through it, so its gate
  voltage settles wherever that current flows.
- **The output transistor** gets the same gate voltage, so it carries the same current.

For twice the current, use two equal transistors side by side. One that is drawn twice as wide isn't exactly
twice as strong. That is why the app only accepts ratios of small whole numbers.

## Two kinds of error

**The steady error** is the same in every copy. The output current rises a little as the output voltage rises, and it
collapses when there is too little voltage left. A longer transistor has a flatter curve.

**The random error** differs from chip to chip. Two transistors drawn alike need slightly different gate voltages.
gm/ID says how much current that costs: at a gm/ID of 10, each millivolt is 1% of the current.

So a mirror wants a **low** gm/ID, the opposite of an amplifier. The price is voltage: a transistor needs about
2 / (gm/ID) volts across it to keep working.

## Try it on paper

Copy 10 µA to 20 µA. The output can go down to 0.3 V. Allow 5% of each error.

1. How many equal units does each side get?
2. What is the lowest gm/ID that still works at 0.3 V?
3. The app picks units of 3.30 by 3 µm at a gm/ID of 7.0. One unit's gate voltage varies by about 1.4 mV (one standard
   deviation). How far off is the current in the worst 3 of 1,000 mirrors? The two sides add up as
   √(1/1 + 1/2).
4. The current rises by about 3.5% per volt. How much does it rise from 0.9 V to 1.8 V?

<details>
<summary>Answers</summary>

1. One and two.
2. 2 / 0.3 = 6.7 per volt.
3. 3 × 7.0 × 1.4 mV × 1.22 = 3.6%.
4. 3.5% × 0.9 = 3.2%.

The simulation gives 3.6% for the random error. The largest steady error is 3.8%, but at the bottom of the range, at 0.3 V, where the
transistor is about to run out of voltage.

</details>

## The cascode

Making a transistor longer only helps so much. A **cascode** is a second transistor on top of the first, with its gate at a
fixed voltage. Its source then hardly moves, whatever the output does, so the lower transistor never notices the output.
The output resistance goes up about 15 times.

It costs voltage, because now two transistors need room. Here the gate of the mirror connects above the
cascode, which lets the lower transistor work with only the voltage it needs.

## Things to try

1. Choose **Works at a lower voltage**. Halving the lowest voltage takes over 20 times the area.
2. Choose **Very steady** and compare the output resistance with the starting design.
3. On the starting design, look at the hot results. Transistors need more voltage in the heat. Tick **Reach the targets
   everywhere** to see what it takes.
4. Swap the currents, so 20 µA makes 10 µA. Which side does the random error come from now?

From the command line, `python mirror.py --help` shows the same choices.
