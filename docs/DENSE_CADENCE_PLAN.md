# Plan: what cadence would let SPHEREx catch a slowly moving distant body

**Status (7 December 2026): PLAN ONLY. Nothing here has been run, downloaded or measured, and no number in the project depends on it. It is built on the numbers of the Planet X feasibility illustration (R2, `frontend/src/feasibility.ts`), which are geometry and a stored simulation, not a detection limit.**

## The question

The feasibility illustration says a body 400 to 1000 AU away moves by parallax about 1.4 to 0.6 pixels per day (6.15 arcsec pixels), so it leaves a 29-pixel cutout in 20 to 50 days. The 8 accepted RW Aur pairs are 182 to 371 days apart, so a mover of that kind is long gone from the cutout in the second frame and the pair check cannot test it. What spacing of visits would be needed, and how often does the stored data have it?

## What the R2 numbers give (all computed from the illustration's formula)

A body must stay inside the cutout, taken here as moving less than half of it (14.5 pixels), to be followed across two exposures. The longest gap that allows this:

| Distance | Motion (px/day) | Longest gap (days) |
|---|---|---|
| 200 AU | 2.9 | 5.0 |
| 400 AU | 1.4 | 10.1 |
| 700 AU | 0.82 | 17.6 |
| 1000 AU | 0.58 | 25.1 |
| 1500 AU | 0.38 | 37.7 |

The formula neglects the body's own orbital motion (about 5% of the reflex motion at 400 AU). Brightness is a separate condition: in the simulation a source at 3 local flux errors is recovered a third of the time and at 10 or more every time, and reflected light is assumed to fall as the inverse fourth power of the distance, so a body at 1000 AU is about 39 times fainter than at 400 AU.

## What the stored RW Aur data already offer

Of the 18 usable RW Aur epochs, 66 of the 153 pairs are 10 days apart or less (all inside the first visit group, which spans about 3 days), and none of them is among the 8 valid pairs. The valid pairs are 182 to 371 days apart. The reasons for the refusals are in `submission/evidence/refused_pairs.csv`; the largest group is a wavelength mismatch, because SPHEREx's filters change wavelength across the detector. So the data have the short gaps a slow mover needs, but the pair check, which requires one wavelength, does not use them.

## The plan (not started)

1. **Count, offline, on the stored cutouts.** For each target, how many exposures lie within the longest gap of each distance in the table, and at what wavelengths. No download.
2. **State what would be asked of a future observation.** From the table and the count: how many visits within how many days, at what wavelength spacing, would let a shift-and-stack follow a mover at 400 to 1000 AU. This is a requirement written from our own numbers, not a prediction of what SPHEREx will do.
3. **Rule fixed in advance.** The 5 sigma rule and the stored evidence stay unchanged. The result is labelled EXPERIMENTAL and says "needs" and "would need", never "will find".

## Limits already known

- The illustration is geometry and a stored simulation in flux-error units; there is no calibrated zero point, so no limiting magnitude.
- The shift-and-stack false-alarm level is not controlled on the RW Aur field (README, Known limits), so a stack is not a detection claim.
- The cutout is 3 arcmin wide; a longer baseline needs a larger cutout, which is a new download and is not approved.

## WAITING FOR OWNER

Decide whether to run step 1 (offline, stored cutouts, no download) or leave this as a plan.
