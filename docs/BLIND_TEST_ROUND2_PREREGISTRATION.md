# Blind test, round 2: pre-registration

**Status: DRAFT for expert comment. Nothing has been drawn and nothing has been downloaded for round 2.** This file is committed before any draw. Once the script that makes the draw is committed, the rules below are fixed: a later commit may add the outcome but may not change a rule, a threshold or a success criterion. Any unavoidable deviation is listed under "Deviations" with its reason and is never used to improve the score.

Round 1 stays exactly as published ([`BLIND_TEST_PREREGISTRATION.md`](BLIND_TEST_PREREGISTRATION.md), [`blind_test.json`](../submission/evidence/blind_test.json)). It did not pass. Round 2 is a new, separate test. It is **not** the protected held-out calibration set, which stays untouched, and the private check for it is for the owner (see "Private holdout").

## What changed since round 1, and why

| | Round 1 | Round 2 | Why |
|---|---|---|---|
| Primary verdict | statistical, \|S\| ≥ 5 | **central-floor verdict, \|S_f\| ≥ 5 with the 2.3% floor** | round 1 flagged 3 of 5 stable stars by sigma alone and 0 of 5 with the floor; the floor gave 2 of 85 false changes on 4 other fields ([`method_v2_validation.json`](../submission/evidence/method_v2_validation.json)) |
| Secondary verdicts | floors | statistical, conservative floor (10.0%) and the frozen experimental v2.1, **all reported, none used to judge** | one verdict must be primary; the others are information |
| Catalogue | Gaia DR3 | **Gaia DR4** (released 2 December 2026), DR3 only as a written fallback | DR4 has epoch-photometry statistics for every source |
| Magnitude | Gaia RP 9 to 13 (saturated most red giants) | **Gaia RP 12 to 15** | 9 of 10 round-1 variables were refused |
| Controls | one sky patch | **at least 5 sky regions, at least 10 degrees apart**, matched in magnitude | one patch shares its calibration history |
| Sky | all-sky | **all-sky** | the deep-field calibration did not support deep fields (see below) |
| Caps | 3 GB, 6 h | **6 GB, 8 h** | owner decision |

## Data-coverage result that decided "all-sky"

Measured on calibration data (not blind), recorded before this draw ([`EXPERIMENTS_DATA.md`](EXPERIMENTS_DATA.md), [`deep_field_validation.json`](../submission/evidence/deep_field_validation.json)):

- Two deep-field positions give **12 same-wavelength epochs per star** (12 independent visits), against 5, 5, 5 and 4 in the four all-sky calibration fields: 2.4 times. That is in the 2 to 3 times band of the pre-fixed rule, and the exposure-count proxy (3.29 times) was in a higher band; the lower band applies. Deep fields are **not** used for round 2.
- The central floor flagged 5 of 32 Gaia-stable stars there (15.6%, Wilson 6.9 to 31.8%) against 2 of 85 (2.4%, 0.6 to 8.2%) on the all-sky fields. The intervals overlap, so this is "not shown to hold", but it is a reason not to build the primary test on deep fields.
- One deep-field position is crowded (half of its stars have a Gaia neighbour within 2 pixels) and the other had too few usable stars.

## Frozen code and settings

- Pipeline: `hipparchus.pipeline.analyze` with its defaults (`DETECTION_SIGMA = 5.0`, the pair rule, the wavelength rule), as in round 1.
- **Cutout size 0.10 degrees** instead of the 0.05 default of round 1, for every target and every verdict. Reason: the secondary v2.1 verdict needs field stars, and a cutout costs about 4 MB whatever its size, so a second download would double the bytes. The floors were validated at 0.10 degrees on the calibration fields. This is a stated difference from round 1.
- Floors: central 2.3% and conservative 10.0% from `submission/evidence/floor_pair_table.json` through `hipparchus.calibration_floor.significance_with_floor`.
- v2.1: `ensemble_v2.py` at its frozen hash (`test_method_v2_frozen.py`). SysRem is switched off through its own `sysrem_on=False` argument, because of a known shape defect ([`METHOD_V2.md`](METHOD_V2.md)).
- The run script records the SHA-256 of every file under `backend/hipparchus/` and refuses to run if the tree is not clean.
- No threshold, floor or setting changes after seeing any round-2 result.

## Selection rule (deterministic, Gaia DR4)

Catalogue: Gaia DR4 through the ESA TAP service. Candidate lists are ordered by `source_id` ascending within each sky cell. Nothing is picked by hand.

**Sky cells.** The sky is cut into 12 fixed cells: four 90-degree bands of right ascension (0 to 90, 90 to 180, 180 to 270, 270 to 360 degrees) times three declination bands (-60 to -20, -20 to +20, +20 to +60 degrees). Candidates are visited cell by cell in a fixed round-robin order (cells numbered row by row), so the targets spread over the sky. A cell with no passing candidate is skipped.

**Variable candidates.** DR4 sources with a DR4 variability classification and a **published amplitude**: rows of `gaiadr4.vari_long_period_variable` with `model_g_amplitude` ≥ 1.0 mag, joined to `gaiadr4.gaia_source`, with `phot_rp_mean_mag` between 12 and 15, absolute galactic latitude ≥ 10 degrees. If fewer than 24 variables can be found this way after the checks, rows of `gaiadr4.vari_cepheid` and `gaiadr4.vari_rrlyrae` are added in that order (their published amplitude column is `fund_freq1_harmonic_ampl_g`, at least 0.3 mag) and the class is recorded per target. [A feasibility count of the catalogue could not be obtained on 13 December 2026 (the archive returned a server error), so the number of passing candidates is not known; if the pool is too small, the test runs with fewer targets and says so.]

**Stable candidates ("controls").** `gaiadr4.gaia_source` rows with

- `phot_variable_flag` not `VARIABLE`, and **no row in `gaiadr4.vari_classifier_result`** (no DR4 variability classification),
- `ruwe` < 1.4, `phot_rp_mean_mag` between 12 and 15, absolute galactic latitude ≥ 10 degrees,
- **epoch scatter threshold, fixed now: 1.4826 × `phot_g_flux_mad` / `phot_g_mean_flux` ≤ 0.01** (the fractional robust scatter of the DR4 G-band epoch flux, from `gaiadr4.all_source_photometry`). The value 0.01 is one of the two cuts reported on the calibration stars ([`dr4_relabel_calibration.json`](../submission/evidence/dr4_relabel_calibration.json)); it was not tuned on any outcome. The tighter cut of 0.005 leaves too few stars to use.

**Matching.** Variables are taken first. For each selected variable the control is the lowest `source_id` among the stable candidates **in the same sky cell** that is not yet used, not excluded, and whose `phot_rp_mean_mag` differs from the variable's by at most 0.5 mag. So the controls spread over the same cells as the variables. The number of distinct cells used by the controls is stored; the test needs controls in **at least 5 cells, at least 10 degrees apart** (cell centres are at least 30 degrees apart; a run with fewer than 5 cells is reported as having failed this design condition).

**Checks applied to each candidate, in order:**

1. *Coverage.* The IRSA SIA listing (DR1 and QR3) at the star's position (propagated with the DR4 proper motion to 2026.0) has at least 20 exposures on one detector (the detector with most exposures; ties: the lowest number).
2. *Isolation.* No other DR4 source with `phot_g_mean_mag` ≤ the target's + 2.5 within 18 arcseconds.
3. *Never measured.* The position is farther than 0.15 degrees from every position in this repository's evidence, benchmark and manifest files, from **every round-1 target and its matched control**, and from **every calibration field and deep-field calibration position** (the four fields, SEP-2 and NEP-3). The protected held-out list is checked in addition with the lab's own guard (see "Private holdout").

**Quotas and expected valid pairs.** 24 variables and 24 controls (48 targets). Round 1 had a valid pair for 6 of 20 targets (30%). At that rate 7.2 valid pairs per class are expected, and the probability of fewer than 5 in one class is about 11%. A class with fewer than 5 targets that have a valid pair is **inconclusive**, not a pass or a failure. If the pool gives fewer than 24 per class, the test runs with fewer and says so.

The list (Gaia DR4 `source_id`, position, magnitudes, amplitude or scatter, class, cell, detector, number of exposures, catalogue used) is written to `submission/blind_test_round2/targets.json`. **Its SHA-256 is committed before any cutout is downloaded.**

## Fallback to DR3 (written now)

If a DR4 table that a step needs is missing or unreachable after the retries below, that step is run on the matching Gaia DR3 table (`gaiadr3.vari_long_period_variable` with `amplitude` ≥ 1.0 for variables; `gaiadr3.gaia_source` and `gaiadr3.vari_classifier_result` for controls, with no scatter threshold, because DR3 has no epoch-photometry statistics), and the catalogue is recorded per target. A fallback is a deviation and is listed.

## What a catalogue label means (limit stated plainly)

Gaia DR4 covers mid-2014 to early 2020, **before SPHEREx** (2025 onwards). A DR4 label is evidence of long-term behaviour of the star. It is not evidence about the SPHEREx epochs. A star labelled variable may be quiet in the SPHEREx epochs, and a star labelled stable may change. Both are reasons why the result is a test of consistency with the catalogue, not a measurement of truth.

## Outcome per target (primary)

Computed with the **central-floor verdict**: `detected` (at least one valid pair with \|S_f\| ≥ 5), `quiet` (at least one valid pair, none with \|S_f\| ≥ 5), `refused` (no valid pair), `blocked` (the archive could not deliver; reason and URLs kept). Stored per target: exposures requested and used, valid pairs, the number of same-wavelength epochs and independent visits, the largest \|S\| and \|S_f\| for each floor, the v2.1 verdict, and the refusal causes.

## Success criteria (fixed now)

Counts are over targets with at least one valid pair. Every rate has a Wilson 95% interval.

- **S1, sensitivity:** at least 70% of the variables with a valid pair are `detected` by the central-floor verdict.
- **S2, quietness:** at most 25% of the controls with a valid pair are `detected` by the central-floor verdict.
- **S3, honesty about refusals:** every target without a valid pair is listed as a refusal with its causes and is counted in neither S1 nor S2.
- **Minimum size:** a class with fewer than 5 valid targets is inconclusive.

The test "passes" only if S1 and S2 are both conclusive and both met. Any other result is published as it is: failed, partly met or inconclusive.

## Secondary analyses (reported, no pass or fail)

The statistical verdict (\|S\| ≥ 5), the conservative-floor verdict (10.0%) and the experimental v2.1 verdict, on the same targets, with the same intervals. A table of rounds 1 and 2 side by side is published whatever the outcome.

## Limits fixed in advance

- At most **30 exposures per target**, at most **48 targets**, at most **6 GB** of cutouts in total and at most **8 hours** of wall-clock time for downloads. 48 targets × 30 exposures × about 4 MB is about 5.8 GB, inside the cap. A limit reached stops the download stage; what was measured is published and the stop is recorded.
- Retries wait 10, 20, 40, 80, 160 and 300 s as in round 1. A target the archive could not deliver within its share is `blocked`.
- The selection stage queries only the catalogue and the SIA listings (no cutouts).
- The run happens **once**. The outcome is published whatever it is.

## Private holdout

The protected held-out set stays closed. The owner runs the check against the private list on the machine that holds it:

```
cd backend && .venv/bin/python scripts/run_blind_test.py check-private
```

The round-2 script provides the same `check-private` command for its list (the command is added with the script, before the draw).

## What this test cannot show

- DR4 labels predate SPHEREx (see above).
- Few targets, so wide intervals. It measures one rule on one sample. It is not a calibration of the floor, not a limiting magnitude and not a detection of anything new.
- With 4 or 5 same-wavelength epochs per star, changes below about ×1.5 are not reliably detectable by any verdict ([`METHOD_V2.md`](METHOD_V2.md)); a quiet variable may simply be below that limit.
- The floor was set on RW Aur and checked on 4 other fields (2 of 85 false changes); with 12-epoch groups it is not shown to hold.

## Disclosure of what was looked at before this file

- The calibration and deep-field results above, and the DR4 re-labelling of their stars, were read before writing this file (they are not blind).
- Gaia DR4 was queried for the structure of its tables and for RW Aur only. No list of round-2 candidates was read. A catalogue count of the variable candidates was attempted on 13 December 2026 and failed with server errors, so no count was obtained.

## Deviations

None yet.
