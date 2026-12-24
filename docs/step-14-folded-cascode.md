# Step 14: the folded-cascode op-amp

The two-stage op-amp gets its gain by amplifying twice. This one amplifies once, and loses almost nothing on the way.

## Where the gain goes

A stage's gain is its gm times its output resistance. The differential pair's resistance is low, because its transistors
leak: their current changes a little with the output voltage. You can make them longer, but that only helps so much.

A **cascode** is a second transistor between the output and the one that leaks. Its gate stays at a fixed voltage, so
its source hardly moves either. The lower transistor no longer notices the output, and its leak looks tens of times smaller.

## Why it is folded

The pair already has a tail under it. With cascodes and their current sources above it too, too many transistors would share
1.8 V. So the pair's current is **folded**: PMOS current sources at the top feed both the pair and two separate stacks. The source's
current is fixed, so when the pair takes 1 µA more, the stack gets 1 µA less. The signal has moved over to the stack.

The mirror at the bottom then brings both halves of the signal to the one output.

## Try it on paper

The starting design has a gain of 1000, a speed of 10 MHz and a load of 1 pF. The app aims 7% above that.

1. What gm does the pair need? 95% of its signal goes down the stack.
2. The pair's gm/ID is 15. How much current does each side take, and how much does the stack get at 1.2 times that?
3. A current source and one side of the pair leak 5.9 µS together. What resistance is that?
4. The PMOS cascode has a gm of 87 µS, 19 µS more from its body, and a g<sub>ds</sub> of 1.06 µS. It multiplies that
   resistance by about (87 + 19) / 1.06. How high does it get?
5. The lower side has 148 MΩ. What are the output resistance and the gain?

<details>
<summary>Answers</summary>

1. 2π × 10.7 MHz × 1.01 pF / 0.95 = 71 µS. The app gets 72, because it rounds the widths up.
2. 72 / 15 = 4.8 µA, and 5.8 µA for the stack.
3. 1 / 5.9 µS = 170 kΩ.
4. 100 × 170 kΩ = 17 MΩ. The app gets 18, because it doesn't leave out the small terms.
5. 18 and 148 MΩ in parallel are 16 MΩ. The gain is 72 µS × 0.95 × 16 MΩ = 1,100.

The simulation gives 1,106.

</details>

## Compared with the two-stage op-amp

Both starting designs have the same targets, and both take about 20 µA, not counting the references.

| | Two-stage | Folded cascode |
|---|---|---|
| Lowest gain, hot or cold, fast or slow | 355 | 884 |
| Phase margin with the planned 1 pF | 65° | 84° |
| Phase margin if the load turns out to be 5 pF | 37° | 92° |
| Gate area | 22 µm² | 215 µm² |
| Highest gain at 10 MHz | About 9,500 | About 3,000 |

The load is the only slow point in the folded cascode. More of it makes the op-amp slower, but steadier. In the
two-stage op-amp, the load slows the second stage, and that uses up the phase margin.

It has two weaknesses. It drives resistors badly, because they undo the high output resistance. It can still work inside a
filter, but it takes far more current there, as [step 4c](step-4c-active-filter.md) shows. And it needs
more gate voltages: the four reference transistors take about as much current again. On a real chip, many
circuits would share them.

## Things to try

1. Choose **Heavy load**. The current goes up ten times. The phase margin stays about the same.
2. Choose **High speed**. Now the fold's own speed limit starts to matter.
3. Choose **Small offset**. Which transistors matter besides the pair? Why don't the cascodes?
4. Tick **Reach the targets everywhere** here and on the two-stage page. Compare how much extra power each needs.

From the command line, `python folded.py --help` shows the same choices.
