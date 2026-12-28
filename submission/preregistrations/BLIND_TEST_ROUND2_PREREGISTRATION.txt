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

**Variable candidates (as amended by Amendment 1, below).** DR4 sources in either of two classes, joined to `gaiadr4.gaia_source`, with `phot_rp_mean_mag` between 12 and 15, absolute galactic latitude ≥ 10 degrees:

- **long-period variables**: rows of `gaiadr4.vari_long_period_variable` whose G-band amplitude is **≥ 2.5 mag**, the amplitude being the epoch peak-to-peak 2.5 log10(`phot_g_flux_max` / `phot_g_flux_min`) from `gaiadr4.all_source_photometry` (with `phot_g_flux_min` > 0);
- **young stellar objects**: rows of `gaiadr4.vari_yso` with `amplitude_g` ≥ **1.0 mag**.

The class is recorded per target. If fewer than 24 variables pass the checks, the test runs with fewer and says so.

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
- Gaia DR4 was queried for the structure of its tables and for RW Aur only. No list of round-2 candidates was read. A first catalogue count on 13 December 2026 failed with server errors. After Amendment 1, COUNT queries only were run on 14 December 2026 ([`round2_catalogue_counts.json`](../submission/evidence/round2_catalogue_counts.json)); they return numbers, not sources, and no row was read.

## Amendment 1 (14 December 2026, before any draw)

Made on the owner's decision, before the draw script was run and with no candidate list read. It replaces the variable rule above; nothing else changes.

**What changes.** The variable pool is (a) DR4 long-period variables with a G-band amplitude of at least **2.5 mag**, or (b) DR4 young stellar objects with `amplitude_g` of at least **1.0 mag**. The earlier rule (any long-period variable with amplitude ≥ 1.0 mag, then Cepheids and RR Lyrae) is withdrawn.

**Why 2.5 mag.** Round 1 found that near-infrared changes smaller than about ×1.5 are not reliably detectable with 4 or 5 same-wavelength epochs ([`METHOD_V2.md`](METHOD_V2.md)), and variables are optically selected while SPHEREx observes at 0.75 to 5 µm. For Mira variables the near-infrared amplitude is a fraction of the optical one: Smith, Leisawitz, Castelaz and Luttermoser (2002, arXiv:astro-ph/0111151, COBE DIRBE) report on average 0.20 ± 0.01 mag at 1.25 µm and 0.14 ± 0.01 mag at 4.9 µm for each magnitude of variation in V. Applied to G ≥ 2.5 mag this gives about 0.5 mag at 1.25 µm (a flux ratio of about ×1.58, just above the ×1.5 limit) and about 0.35 mag at 4.9 µm (about ×1.38, below it). Applied to G ≥ 1.0 mag it gives about 0.2 mag (about ×1.2, below the limit). **Stated assumptions:** the relation is for V-band amplitudes of Miras, and G is treated as V; the sample here is not restricted to Miras; the relation is a mean, with scatter. So even at 2.5 mag a quiet outcome at the longer wavelengths is expected for some variables, and the test says so. The YSO class has no such published relation and its 1.0 mag threshold is the owner's choice, not derived.

**Correction to how the long-period amplitude is read.** In `gaiadr4.vari_long_period_variable` the column `model_g_amplitude` is an array (`real[]`); the archive refuses a comparison on it and ADQL has no index into it. The amplitude is therefore taken from the epoch flux range above. The rule and the runner use that definition.

**Counts (queries returning only numbers; [`round2_catalogue_counts.json`](../submission/evidence/round2_catalogue_counts.json)).** At RP 12 to 15, the archive returned for long-period variables with G amplitude ≥ 2.5 mag **at least 185** (9 of 12 sky windows answered; the other three returned server errors, which can only raise the count) and for young stellar objects with `amplitude_g` ≥ 1.0 mag **415**. Quota of 24 variables: filled by counts. **The magnitude range stays RP 12 to 15; it is not widened to 11 to 15.** Whether 24 survive the sky-cell, isolation, coverage and never-measured checks is decided at selection and is not known now.

**Secondary verdicts (added).** Besides the statistical, conservative-floor (10.0%) and v2.1 verdicts, two secondary verdicts are computed from the central floor over each star's pairs: Benjamini-Hochberg at q = 0.05, and Benjamini-Hochberg at the tail probability of the 5σ rule. The first is **more liberal** than the 5σ any-pair rule on the calibration tables (28.1% against 15.6% of stable stars flagged at 66 pairs, [`multiplicity_by_pairs.json`](../submission/evidence/multiplicity_by_pairs.json)), so it is not a correction; the second is the stricter one (9.4%). Both are information only; the primary verdict is unchanged.

**If the archive fails again.** If the TAP service cannot be reached when the owner runs the selection, the run stops and says so; that is the first owner step, and nothing is drawn.

## Deviations

None yet.
