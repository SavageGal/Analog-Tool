# Step 4a: the differential pair

The one-transistor amplifier amplifies everything on its input, including noise and
drift. A differential pair amplifies only the **difference** between two inputs. Most
op-amps start with one.

## The circuit

- **The pair** is two matched NMOS transistors with their sources joined.
- **The tail** is a transistor below them that supplies a fixed current. The pair shares
  it. If one side takes more, the other gets less.
- **The mirror** is two PMOS transistors at the top. The left one measures the left
  side's current, and the right one copies it.

Raise the + input a little. The left side takes more current, and the mirror copies that
extra current to the right. The right side also takes less. Both changes push the output
the same way, so the output gets the full gm of one transistor, not half.

Raise both inputs together and the tail current doesn't change. Neither do the two
sides, so the output barely moves.

## Do one by hand

The target is a gain of 40 and a speed of 10 MHz into 1 pF, with the pair at a gm/ID of
15 per volt. **Speed** here is the frequency where the gain has fallen to 1. The app aims
7% higher, at 10.7 MHz, because the real tail current comes out slightly low.

These numbers come from the tables. The app chose a pair 0.35 um long and a mirror 3 um
long; the next section says why.

| | gds/ID (per volt) | ID/W (uA per um) |
|---|---|---|
| Pair, 0.35 um long | 0.218 | 3.69 |
| Mirror, 3 um long | 0.0295 | 0.898 |

1. **Speed sets gm.** gm = 2 x pi x 10.7 MHz x 1.0015 pF = **67.3 uS**. This long mirror
   passes on less signal than it gets, so the app adds 7.5%: about **72.5 uS**.
2. **gm/ID sets the current.** ID = 72.5 / 15 = **4.83 uA** on each side, so the tail
   carries **9.67 uA**.
3. **Length sets the gain.** 15 / (0.218 + 0.0295) = **60.6**. That beats 40.
4. **Current sets the widths.** Pair: 4.83 / 3.69 = **1.31 um**.
   Mirror: 4.83 / 0.898 = **5.38 um**.
5. **Check the voltages.** The mirror uses 0.8 V, so the output sits at 1.0 V. The
   inputs rest at 1.1 V and the pair's VGS is 0.794 V, which leaves 0.306 V for the
   tail. It needs about 0.13 V.

Simulating it gives a gain of 59.4 and a speed of 10.5 MHz.

## Keeping the gain when the chip is hot

A gain of 60 looks like far more than you need. It isn't: at 125 degrees, with fast
transistors, it falls to 46.

The mirror is the weak point. Its left transistor has its gate joined to its drain, so the
voltage from gate to source is all it has to work with. A hot, fast PMOS needs less of that
voltage to carry the same current. With too little left, it no longer holds its current
steady: its gds rises, and the gain falls.

Two things help, and the app tries them together:

- **More voltage.** A narrower mirror needs more voltage from gate to source, so more is
  left in the heat. Too much would leave the pair no room.
- **More length.** A longer mirror leaks less, hot or cold. But it is slower, and a slow
  mirror passes on less of the signal, so the pair needs more current.

Up to version 0.6, the app gave the mirror 0.6 V and the same length as the pair. This
example had a gain of 57 at 27 degrees, but only 26 in the worst case. The new design never
falls below 46, for 6% more current. It takes more space: 41 square micrometres of gate
instead of 29.

## Things to try in the app

1. Raise the pair's gm/ID from 15 to 21. What happens to the current, and to the pair's
   width? Why?
2. Ask for a gain of 100 at 200 MHz. Longer transistors give more gain, so why doesn't
   making them longer work here?
3. Look at **How the tail current is shared**. The middle is nearly straight. How large a
   difference between the inputs can you apply before the curve bends? Now lower gm/ID
   to 10 and look again.
