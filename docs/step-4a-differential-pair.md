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

These numbers come from the tables, for transistors 1 um long.

| | gds/ID (per volt) | ID/W (uA per um) |
|---|---|---|
| Pair | 0.0931 | 1.57 |
| Mirror | 0.170 | 0.604 |

1. **Speed sets gm.** gm = 2 x pi x 10.7 MHz x 1.0025 pF = **67.4 uS**. The mirror
   passes on slightly less signal than it gets, so the app adds 1.4%: **68.4 uS**.
2. **gm/ID sets the current.** ID = 68.4 / 15 = **4.56 uA** on each side, so the tail
   carries **9.13 uA**.
3. **Length sets the gain.** 15 / (0.0931 + 0.170) = **57**. That beats 40, so 1 um is
   long enough.
4. **Current sets the widths.** Pair: 4.56 / 1.57 = **2.90 um**.
   Mirror: 4.56 / 0.604 = **7.56 um**.
5. **Check the voltages.** The mirror uses 0.6 V, so the output sits at 1.2 V. The
   inputs rest at 1.1 V and the pair's VGS is 0.757 V, which leaves 0.343 V for the
   tail. It needs about 0.13 V.

Simulating it gives a gain of 56.8 and a speed of 10.4 MHz.

## Things to try in the app

1. Raise the pair's gm/ID from 15 to 21. What happens to the current, and to the pair's
   width? Why?
2. Ask for a gain of 100 at 200 MHz. Longer transistors give more gain, so why doesn't
   making them longer work here?
3. Look at **How the tail current is shared**. The middle is nearly straight. How large a
   difference between the inputs can you apply before the curve bends? Now lower gm/ID
   to 10 and look again.
