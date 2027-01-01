# Plan: what cadence would let SPHEREx catch a slowly moving distant body

**Status (7 December 2026): PLAN ONLY. Nothing here has been run, downloaded or measured, and no number in the project depends on it. It is built on the numbers of the Planet X feasibility illustration (R2, `frontend/src/feasibility.ts`), which are geometry and a stored simulation, not a detection limit.**

## The question

A body at about 400 to 1000 AU moves by at most about 0.6 to 1.5 pixels per day. At the earliest it is outside the 2-pixel measuring aperture after 2 to 4 days, outside a 29-pixel cutout centred on its first position after 10 to 25 days, and has moved a whole cutout width after 19 to 50 days. The 8 accepted RW Aur pairs are 182 to 371 days apart, so a mover of that kind is long gone from the cutout in the second frame and the pair check cannot test it. What spacing of visits would be needed, and how often does the stored data have it?

## What the R2 numbers give (all computed by backend/hipparchus/distant_displacement.py)

A body must stay inside the cutout, taken here as moving less than half of it (14.5 pixels), to be followed across two exposures. The longest gap that allows this:

| Distance | Motion, upper limit (px/day) | Longest whole number of days (at the earliest exit) |
|---|---|---|
| 200 AU | 3.14 | 4 |
| 400 AU | 1.54 | 9 |
| 700 AU | 0.87 | 16 |
| 1000 AU | 0.61 | 24 |
| 1500 AU | 0.40 | 36 |

The values include the largest parallax of each gap on Earth's eccentric orbit and the body's own circular orbital motion (about 5% of the parallax at 400 AU). Brightness is a separate condition: in the simulation a source at 3 local flux errors is recovered a third of the time and at 10 or more every time, and reflected light is assumed to fall as the inverse fourth power of the distance, so a body at 1000 AU is about 39 times fainter than at 400 AU.

## What the stored RW Aur data already offer

Of the 18 usable RW Aur epochs, 66 of the 153 pairs are 10 days apart or less (all inside the first visit group, which spans about 3 days), and none of them is among the 8 valid pairs. The valid pairs are 182 to 371 days apart. The reasons for the refusals are in `submission/evidence/refused_pairs.csv`; the largest group is a wavelength mismatch, because SPHEREx's filters change wavelength across the detector. So the data have the short gaps a slow mover needs, but the pair check, which requires one wavelength, does not use them.

## The plan (not started)

1. **Count, offline, on the stored cutouts.** For each target, how many exposures lie within the longest gap of each distance in the table, and at what wavelengths. No download.
2. **State what would be asked of a future observation.** From the table and the count: how many visits within how many days, at what wavelength spacing, would let a shift-and-stack follow a mover at 400 to 1000 AU. This is a requirement written from our own numbers, not a prediction of what SPHEREx will do.
3. **Rule fixed in advance.** The 5σ rule and the stored evidence stay unchanged. The result is labelled EXPERIMENTAL and says "needs" and "would need", never "will find".

## Limits already known

- The illustration is geometry and a stored simulation in flux-error units; there is no calibrated zero point, so no limiting magnitude.
- The shift-and-stack false-alarm level is not controlled on the RW Aur field (README, Known limits), so a stack is not a detection claim.
- The cutout is 3 arcmin wide; a longer baseline needs a larger cutout, which is a new download and is not approved.

## Step 1: pre-registration (written 7 December 2026, before the run)

The owner approved running step 1, offline, on the cached cutouts, with no download. This is a diagnostic only: no validity rule, threshold or the 5σ rule is changed.

**The exact question.** For the 66 pairs of the 18 usable RW Aur epochs that are 10 days apart or less, which validity rule refuses each one, and how many pairs are refused for each reason?

**Method, fixed now.**
1. The 66 pairs are the pairs of usable epochs with a gap of at most 10 days (the count is checked: it must be 66).
2. For each pair, the reason codes are taken two ways: from the stored `submission/evidence/refused_pairs.csv`, and by running the unchanged `compatibility()` of `backend/hipparchus/compare.py` on the cached cutouts, offline.
3. Counts are reported per exact set of reason codes, per single code (a pair with two codes counts once under each), and per "only this code". For the wavelength rule the shift is also given as a multiple of the allowed shift (median, smallest, largest).

**Success criterion (informative result).** Every one of the 66 pairs is accounted for exactly once: it is either refused with at least one code, or valid. The two ways of getting the codes agree for all 66 pairs. If either fails, the result is reported as a discrepancy and nothing is concluded from the counts.

**How the result is reported.** Whatever the counts are, including a negative one (for example all 66 refused by the wavelength rule alone, or none refused for pixel flags), in `submission/evidence/short_gap_refusals.json` (EXPERIMENTAL) and in this file. No reading of the counts as a recommendation to change a rule is made here.

## Step 1: result (run 7 December 2026, offline, cached cutouts, no download)

All 66 pairs were accounted for, and the stored refusal list and the unchanged `compatibility()` gave the same codes for every pair, so the pre-registered criterion is met.

- **66 of 66 pairs are refused, and every one is refused by the wavelength rule alone** (`wavelength_mismatch`). No pair is refused by a pixel flag, by the aperture, or by any other rule, and none is valid.
- The wavelength shift between the two epochs is 1.8 to 40.0 times the allowed shift (median 12.1).

**What this means.** The short-gap pairs are not lost to the quality rules. They are lost because SPHEREx's linear variable filter puts the same star at a different wavelength in two nearby epochs, and the pair check only compares epochs at about the same wavelength. This is a limit of the data, not a rule that could be loosened without changing what the check means. No rule or threshold was changed, and this result is no recommendation to change one. The result is a limiting one for the dense-cadence idea: more short-gap pairs from the cached data would be refused for the same reason. Steps 2 and 3 stay a plan.

Evidence: `submission/evidence/short_gap_refusals.json` (EXPERIMENTAL), `backend/scripts/make_short_gap_refusals.py`, `backend/tests/test_short_gap_refusals.py`.

## WAITING FOR OWNER

None for step 1. Steps 2 and 3 stay a plan.
