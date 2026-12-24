# Step 12: more filters

The filter in step 4c has one stage. It falls 100 times for every 10 times in frequency, and it only keeps slow
signals. This step puts stages in a row to fall faster, and turns them around to keep fast signals.

## Stages in a row

Two stages multiply what they do, so together they fall 10,000 times for every 10 times in frequency. Each stage
adds 2 to the **order** of the filter: two stages make order 4, and three make order 6.

You can't just use the same stage twice. A stage with a Q of 0.707 lets 71% through at its cutoff, so two of them let
through 71% of 71%, which is only 50%. The corner gets soft. Instead, one stage gets a low Q and drops early, and
another gets a high Q and makes a peak just there. Multiplied, they come out flat.

## Three shapes

There is no single best answer, so filter books list a few well-known ones:

| Shape | What it is good at | What it costs |
|---|---|---|
| Butterworth | The flattest gain | Some overshoot after a step |
| Bessel | The cleanest step, because it delays all slow signals equally | The gain drops early, and the corner is soft |
| Chebyshev | The sharpest corner | The gain ripples by 0.5 dB (6%), and the output rings after a step |

Each shape is a list of frequencies and Q values, one pair for each stage. The app works out Butterworth and
Chebyshev from their formulas and takes Bessel from a table.

## Fast signals, and bands

Swap the resistors and capacitors of a stage, and it does the opposite: it keeps fast signals and removes slow
ones. That is a **high-pass** stage. The capacitors are now equal, and Q decides the ratio of the resistors.

A high-pass followed by a low-pass keeps the band in between, which makes a **band-pass**. This only works if the
edges are well apart. Closer than about 4 times, each half bends the other's edge, so the app asks for more room. Radios need
narrow bands, and those use a different circuit.

## Try it on paper

Design a Butterworth low-pass filter of order 4 with a cutoff of 100 kHz. The smaller capacitor in each stage is 1 pF.

1. The Q values of a Butterworth filter of order 4 are 1 / (2 sin 67.5°) and 1 / (2 sin 22.5°). What are they?
2. Multiply them. What does the filter let through at the cutoff? (At its own frequency, a stage lets through Q.)
3. In a low-pass stage the larger capacitor is 4 × Q² × the smaller one. How large is it in each stage?
4. The resistors are 1 / (2π × frequency × √(C1 × C2)). What are they in the sharp stage?
5. How much gets through at 1 MHz, 10 times the cutoff?

<details>
<summary>Answers</summary>

1. 0.541 and 1.307.
2. 0.541 × 1.307 = 0.707. The filter is 71% at the cutoff, even though no stage is.
3. 4 × 0.541² × 1 pF = 1.17 pF, and 4 × 1.307² × 1 pF = 6.83 pF.
4. 1 / (2π × 100 kHz × √(6.83 pF × 1 pF)) = 609 kΩ.
5. 1 / 10,000.

Choose **Two stages** on the page to compare. The simulation lets through about 1 / 6,000 at 1 MHz. The op-amps
are too slow there to hold their outputs still, so a little of the signal slips past through the larger capacitor.

</details>

## Cascode op-amps

Under **Op-amps inside** you can choose cascode op-amps, which step 4c explains. Each stage then loads the one before
it with resistors or capacitors that the op-amp has to push current through.

For a low-pass filter of order 4 at 100 kHz, they let through about 1 / 39,000 at 1 MHz, where the two-stage op-amps let through 1 / 6,000.
A perfect filter lets through 1 / 10,000. The power goes up to 667 uW.

A high-pass stage has a catch. The op-amp's input has some capacitance, which takes part of the signal away. In a low-pass stage
the app hides it inside the smaller capacitor, but a high-pass stage has no capacitor there. A larger op-amp follows its
input better, but it also has a larger input. So there is a best size, and some accurate filters can't be made this way.

## Things to try

1. Choose **Sharpest corner** and look at the power. It is over 100 times more than **Two stages** needs. One of its stages has a Q of 2.9,
   so it needs a large capacitor and a fast op-amp to drive it.
2. Then choose **Cleanest step**. It has no sharp stage, so it needs the least power of the three.
3. Look at **What if the other parts are off?** The resistors and capacitors move the edges by up to 30%. A steeper filter
   doesn't help with that.
4. Choose **Cascode op-amps**. Which stage gets an added capacitor?
5. Open the op-amp of one stage to see how it was sized.

From the command line, `python cascade.py --help` shows the same choices.
