# Step 2: sizing a transistor from a target

Step 1 went from a transistor to its gain. Real design runs the other way: you know
the gain and speed you need, and want the transistor. The square-law equations can't
do this well, because they go wrong at low current. The gm/ID method can.

## The idea

**gm/ID** is how much transconductance you get for each amp you spend.

- It depends on how hard the transistor is driven, and hardly at all on its width.
- It runs from about 25 per volt (weak inversion: efficient, but wide) down to a few
  per volt (strong inversion: small and fast, but power-hungry).

So you can simulate a transistor once, store the results in a table, and scale the
width to fit any current. That table is `models/nfet_table.json`.

## Do one by hand

The target is a gain of 10 and a bandwidth of 20 MHz into 1 pF. The supply is 1.8 V,
and the resistor drops half of it, 0.9 V.

These three numbers come from the table, for a transistor 0.18 um long. The app aims
2% above the target, so the gain here is 10.2 and the bandwidth is 20.4 MHz.

- gm/ID = 15.2 per volt
- gds/ID = 0.376 per volt (gds is 1/ro)
- ID/W = 9.16 uA per um

1. **Check the gain.** gm x RD = (gm/ID) x 0.9 V = 13.7. The transistor's own
   resistance lowers that: 13.7 / (1 + 0.376 x 0.9) = **10.2**
2. **Find the resistance from the bandwidth.** 1 / (2 x pi x 20.4 MHz x 1.004 pF) =
   **7.77 kohm**. That is RD in parallel with ro.
3. **Find RD.** RD = 7.77 kohm x (1 + 0.376 x 0.9) = **10.4 kohm**
4. **Find the current.** ID = 0.9 V / 10.4 kohm = **86.6 uA**
5. **Find the width.** W = 86.6 / 9.16 = **9.45 um**

Simulating that design gives a gain of 10.2 and a bandwidth of 20.4 MHz.

## Things to try in the app

1. Ask for a gain of 20 at 1 MHz. It works, but the transistor is 431 um wide. Now
   ask for 18. What happens to the width?
2. Ask for a gain of 30. Why can't any transistor do it? (Look at the highest gm/ID on
   the chart, and multiply by 0.9 V.)
3. Size something with high gm/ID, then choose **Check this size by hand**. How far off
   is the square law?
