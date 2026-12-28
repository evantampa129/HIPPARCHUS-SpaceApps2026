# Blind test: pre-registration

Written and committed **before** the target list was drawn and before any SPHEREx cutout of the new targets was downloaded. This is a new test. It is **not** the protected held-out calibration set, which stays untouched.

Status of this file: the rules below are fixed. A later commit may add the outcome (in `submission/blind_test/` and the documents that quote it) but may not change a rule, a threshold or a success criterion. Any deviation that could not be avoided is listed under "Deviations" at the end, with the reason, and is never used to improve the score.

## Question

Does the unchanged HIPPARCHUS pipeline flag a change in stars that are catalogued as strongly variable, and stay quiet on stars with no variability flag, on stars that were never used to build or tune it? When the pipeline cannot compare any pair of exposures it must refuse, and a refusal is reported as a refusal, not as a pass or a miss.

## Code and settings that are frozen

- The pipeline is `hipparchus.pipeline.analyze`, called as in `backend/scripts/run_benchmark.py`, with its defaults: cutout size 0.05 degrees, default wavelength source, pair rule and detection rule `DETECTION_SIGMA = 5.0` (`backend/hipparchus/compare.py`).
- The code under `backend/hipparchus/` at the commit that contains this file is the code that is run. The run script records the SHA-256 of every file there and refuses to run if the tree is not clean.
- The calibration floors are the current ones in `submission/evidence/floor_pair_table.json`: central 2.3%, conservative 10.0%, resting on N = 6 control ratios (poorly constrained). They are applied only in the secondary analysis (below) through `hipparchus.calibration_floor.significance_with_floor`.
- No threshold, floor or setting is changed after seeing any result of this test.

## Selection rule (deterministic, from Gaia DR3)

Catalogue: Gaia DR3 through the ESA TAP service (`https://gea.esac.esa.int/tap-server/tap`). Both candidate lists are ordered by `source_id` ascending. The first targets that pass every check below are taken, in that order; nothing is picked by hand.

**Variable candidates.** Rows of `gaiadr3.vari_long_period_variable` joined to `gaiadr3.gaia_source` with

- published amplitude `amplitude` >= 1.0 (the catalogue column "Amplitude of the LPV variability", in magnitudes),
- `phot_rp_mean_mag` between 9 and 13 (bright enough for signal, below the saturation range),
- absolute galactic latitude `|b|` >= 10 degrees (less crowding).

**Stable candidates ("no variability flag").** Rows of `gaiadr3.gaia_source` with

- `phot_variable_flag` not equal to `VARIABLE`, and no row in `gaiadr3.vari_classifier_result`,
- `ruwe` < 1.4,
- `phot_rp_mean_mag` between 9 and 13, `|b|` >= 10 degrees.

**Matching in magnitude.** Variables are taken first (up to 10). Then, for each selected variable in `source_id` order, the stable star taken is the lowest `source_id` among the stable candidates not yet used and not excluded whose `phot_rp_mean_mag` differs from the variable's by at most 0.5 mag. Both classes use the same checks below.

**Checks applied to each candidate, in `source_id` order, stopping when the quota is filled or after 300 candidates of one class have been evaluated:**

1. *Coverage and epochs.* The IRSA SIA listing of the SPHEREx DR1 and QR3 collections at the position of the star (propagated with the Gaia proper motion from epoch 2016.0 to 2026.0) must contain at least 20 exposures on one detector. The detector used is the one with the most exposures (ties: the lowest detector number).
2. *Isolation.* No other Gaia DR3 source with `phot_g_mean_mag` <= the target's `phot_g_mean_mag` + 2.5 within 18 arcseconds (three SPHEREx pixels).
3. *Never measured.* The position is farther than 0.15 degrees (the radius the lab already uses) from every sky position recorded in this repository's evidence, benchmark and manifest files (targets, field stars, calibration stars, fields). The protected held-out list is checked in addition with the lab's own position guard, which reads a private file that is never printed or copied. On a machine where that private file is absent the guard cannot run; the run records that the check was **not performed there** and the script has a `--check-private` mode for the owner to repeat it where the file exists. No name or position of the protected set is ever written to a file.

Quotas: 10 variables and up to 10 matched stable stars. If fewer pass, the test runs with fewer and says so.

The list (Gaia `source_id`, position, magnitudes, amplitude, detector, number of exposures, class) is written to `submission/blind_test/targets.json`, and the SHA-256 of that file is committed (in the commit message and in `submission/blind_test/targets.sha256`) **before** any cutout is downloaded.

## Prediction per class

- **Known variables:** at least one valid pair of exposures is compared and at least one valid pair is flagged as changed (`changed`, the pipeline's own flag: |significance| >= 5).
- **Stable stars:** if pairs can be compared, none is flagged.
- **Either class:** a target with no comparable pair is a *refusal*. A refusal is neither a success nor a failure of the detection rule.

## Outcome per target (primary)

`detected` (at least one valid pair, at least one flagged), `quiet` (at least one valid pair, none flagged), `refused` (no valid pair), `blocked` (the archive could not deliver; the reason and URLs are kept). Also stored per target: number of exposures requested and used, valid pairs, flagged pairs, the largest |significance|, the refusal causes.

## Success criteria (fixed now)

Counts are over targets with at least one valid pair. Every rate is given with its Wilson 95% interval.

- **S1, sensitivity:** at least 70% of the variables with a valid pair are `detected`.
- **S2, quietness:** at most 25% of the stable stars with a valid pair are `detected` (the frozen first benchmark flagged 2 of 4 stable stars, so this is a real test).
- **S3, honesty about refusals:** every target without a valid pair is listed as a refusal with its causes, and none is counted in S1 or S2.
- **Minimum size:** a class with fewer than 5 targets that have a valid pair is reported as *inconclusive* for S1 or S2. It is not called a pass or a failure.

The test "passes" only if S1 and S2 are both conclusive and both met. Any other result is published as it is: failed, partly met or inconclusive.

## Secondary analysis (no pass or fail)

The same pairs with the calibration floors added in quadrature: a pair counts as flagged if |significance with floor| >= 5, for the central (2.3%) and the conservative (10.0%) floor. Reported next to the primary result, not used to judge it.

## Limits fixed in advance

- At most 30 exposures per target (the epoch cap the live app uses), at most 24 targets downloaded, at most 3.0 GB of cutouts in total, at most 6 hours of wall-clock time for downloads. A limit reached stops the download stage only; what was measured is published and the stop is recorded.
- Retries wait 10 s, 20 s, 40 s, 80 s, 160 s and 300 s as in `run_benchmark.py`; a target the archive could not deliver within its share of the budget is `blocked`.
- The selection stage queries only the catalogue and the SIA listings (no cutouts).

## What this test cannot show

- Ordering by `source_id` follows the sky position of the stars, so the targets lie in a small patch of sky. One patch shares its observing history and calibration conditions; the result does not speak for the whole sky.
- Gaia's long-period variables are red giants. Their amplitude in the SPHEREx bands is unknown here; "large published amplitude" is a Gaia G-band number.
- Few targets, so wide intervals. The test measures sensitivity and false alarms of this one rule on this one sample. It is not a calibration of the floor, not a limiting magnitude and not a detection of anything new.
- The protected held-out set stays closed. This test cannot say anything about it.

## Disclosure of what was looked at before this file

Before writing this file the feasibility of the rule was checked with catalogue counts only (no list of stars was read): 3015 long-period variables with amplitude >= 1.0, `phot_rp_mean_mag` 9 to 13 and `|b|` >= 10 degrees over the whole sky, and a count of 74 and 121 stable candidates in two low-`source_id` ranges. No SPHEREx data of any candidate were read.

## Deviations

1. *Technical, before any target was drawn.* The single ADQL query for the stable candidates over the whole catalogue did not return within the TAP service's time limit. The same query, with the same conditions and the same ascending `source_id` order, is run in consecutive `source_id` windows of 3e14 until at least 400 rows are in hand. The rows and their order are those of the single query; no condition, threshold or quota changed. No SPHEREx data and no target list had been read.
