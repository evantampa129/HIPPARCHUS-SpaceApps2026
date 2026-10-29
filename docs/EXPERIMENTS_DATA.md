# Experiments on calibration data: metrics, baseline and go/no-go rules

Written and committed BEFORE any experiment below was run. Everything here uses **calibration data only**. Nothing is blind.
Round 1 stays as published. The frozen evidence, `DETECTION_SIGMA = 5.0` and method **ensemble-v2.1** are not changed.

All intervals are Wilson 95% intervals. **An improvement counts only if its 95% interval does not overlap the baseline interval.**
If the intervals overlap, the result is reported as "no demonstrated difference", whatever the point estimates are.

## Metrics

| # | Metric | Definition |
|---|---|---|
| M1 | Same-wavelength epochs per star | Size of the largest wavelength-compatible group (the pipeline's half-channel rule, |Δλ| ≤ 0.5 × the smaller bandwidth). Reported per field. |
| M2 | Comparison stars per field | Median number of field stars of similar brightness that v2.1 uses per target. |
| M3 | False changes on Gaia-stable stars | Stars without a Gaia variable flag or variability classifier that a verdict calls "changed". Reported for the statistical, central-floor (2.3%), conservative-floor (10.0%) and v2.1 verdicts. |
| M4 | Recovery at ×1.2 and ×1.5 | SIMULATED step change applied to the later half of the epochs at photometry level; share called "changed". Same procedure and same star subset rule as the baseline (stars v2.1 evaluated). |
| M5 | Refusal rate | v2.1 refusals among stars; pair-level refusals of the unchanged pipeline among stars. |
| M6 | Source confusion | Stars with a neighbour within 2 pixels (reported, not scored). |

## Baseline (from `submission/evidence/method_v2_validation.json`, 4 fields, 91 Gaia-stable stars)

| Metric | Baseline | Wilson 95% |
|---|---|---|
| M1 epochs per field | 5, 5, 5, 4 (4–5 wavelength-matched epochs) | – |
| M2 comparison stars (median per field) | 17, 23, 11, 25 | – |
| M3 central floor false changes | 2 of 85 (2.4%) | 0.6–8.2% |
| M3 statistical false changes | 5 of 85 (5.9%) | 2.5–13.0% |
| M3 conservative floor false changes | 1 of 85 (1.2%) | 0.2–6.4% |
| M3 v2.1 false changes | 2 of 43 (4.7%) | 1.3–15.5% |
| M4 ×1.2 central / statistical / conservative / v2.1 | 3 / 3 / 1 / 3 of 43 | 6.9% [2.4–18.6] for 3 of 43 |
| M4 ×1.5 central | 15 of 43 (34.9%) | 22.4–49.8% |
| M4 ×1.5 statistical | 17 of 43 (39.5%) | 26.4–54.4% |
| M4 ×1.5 conservative | 2 of 43 (4.7%) | 1.3–15.5% |
| M4 ×1.5 v2.1 | 9 of 43 (20.9%) | 11.4–35.2% |
| M5 v2.1 refusal rate | 48 of 91 (52.7%) | 42.6–62.7% |
| M5 pipeline pair refusal rate | 6 of 91 (6.6%) | 3.1–13.6% |

For reference, ×2.0: central 40 of 43 (93.0%, 81.4–97.6%), v2.1 16 of 43 (37.2%, 24.4–52.1%).

## Phases and go/no-go rules

**Phase 1: coverage check (listings only, no cutouts).**
6 positions inside the SPHEREx deep fields (NEP near Dec +66.6°, SEP near Dec −71.4°, spread across each field; 3 per field) and 6 all-sky positions at similar absolute galactic latitude (matched to the deep-field positions within ±10°; positions chosen from a fixed grid before the listing is read, none within 1° of a repository position).
Report: exposures per position and per wavelength group (M1).
**GO to phase 3 if the deep-field median of the largest same-wavelength group is at least 3 times the all-sky median** (the median of the number of exposures per position is reported too, but the rule uses the wavelength group). Otherwise the all-sky design stays and phase 3 is not run.

**Phase 2: download route.**
Fetch the same 5 cutouts through the cutout service and through the IRSA AWS open-data bucket (no-sign-request; paths from the IRSA documentation). Report time, bytes and whether the pixels are identical (SHA-256 or maximum difference).
**Use AWS only if it is faster per cutout without downloading whole full-frame images.** Otherwise keep the cutout service. This phase changes only the route, not the pipeline.

**Phase 3 (only if phase 1 is GO).**
Choose 2 deep-field calibration positions with isolated Gaia stars at RP 11–16, record them in a file before downloading, and run the same validation as `method_v2_validation.json` with frozen v2.1, the statistical verdict and both floors. Report M1–M6 and write `submission/evidence/deep_field_validation.json` with a one-table comparison with the baseline.
Cap: 3 GB and 3 hours.
**Deep fields are chosen for round 2 only if** M1 is at least 3 times the baseline AND the v2.1 refusal rate (M5) has a Wilson interval entirely below the baseline interval AND the central-floor false-change rate (M3) has an upper bound not above 8.2% (the baseline upper bound). A better recovery (M4) is reported but cannot rescue a failed condition. Any failure keeps the all-sky design.

**Phase 4: decision.**
The decision (deep fields or all-sky) and the numbers behind it are written into the round-2 pre-registration and `docs/ROUND2_PLAN_FOR_EXPERTS.md`, then committed. PAUSE before any round-2 download.

**Phase 5: roadmap (not implemented).**
Spectral-model comparison across wavelengths; Gaia DR4 epoch photometry as ground-truth labels when public (expected December 2026); ZTF, ASAS-SN and NEOWISE as external checks.

**Phase 6: bookkeeping.**
New evidence in the manifest, NUMBERS.md, claims and drift tests; full suites; before/after table per metric.

## Rules that do not change

- Local commits only. Frozen evidence, thresholds, the protected holdout and method v2.1 are untouched.
- No parameter is tuned on the deep-field data; the deep-field run is a validation of the frozen method.
- A negative result is published as a negative result.

## Amendment 1 (2026-12-13): the owner's refined decision rules

Made after the first phase-1 listing (`submission/experiments/coverage_check.json`, 12 positions, exposures on the best detector: deep median 286.5, all-sky median 87, ratio 3.29) had already been run and read. The rules below are the owner's and were not derived from that result. They apply to everything from here on, and the earlier "phase 1" rule above is superseded by them.

- **Coverage rule (on same-wavelength epochs per star).** Deep-field median at least 3× the all-sky median: run phase 3 and consider deep fields for round 2. 2× to 3×: run phase 3 only to measure the calibration floor from more stars; round-2 targets stay all-sky. Below 2×: skip phase 3 and record the result.
- **What a listing can and cannot give.** The SIA listing carries only the wavelength range of the whole detector, so the same-wavelength group at a star cannot be computed from listings. The listing-level report (`coverage_check_detail.json`) gives exposures per position, per detector, DR1 and QR3 separately, the time span, and the fraction of epochs within 1 day of another. The same-wavelength group size is measured in phase 3 on real cutouts. The proxy used for the first decision (exposures on the best detector) is recorded as a proxy, and the baseline group-to-exposure ratio (4–5 of 64–86) is the only link between the two. If phase 3 finds a group-size ratio in a lower band than the proxy suggested, the lower band applies to the round-2 decision.
- **Phase 3 additions.** The same-visit null test on clustered epochs (stated as partly correlated, because close epochs share systematics), and source confusion reported as stars with a neighbour within 2 pixels. Cap 3 GB and 3 hours.
- **Round-2 design.** If the coverage rule does not select deep fields, round 2 stays all-sky.


## Results (2026-12-13)

Evidence: `submission/evidence/deep_field_validation.json` (frozen v2.1, same code as the baseline), `submission/evidence/dr4_relabel_calibration.json`, `submission/experiments/coverage_check.json`, `coverage_check_detail.json`, `coverage_visits.json`, `route_comparison.json`. Wilson 95% intervals in brackets or after the percentage.

**Phase 1, coverage (listings).** Exposures on the best detector: deep median 286.5 against 87 all-sky (3.29×). Independent visits (exposures chained within 1 day): 59 against 11.5 (5.13×).

**Phase 3, measured same-wavelength groups.** Both deep-field positions give 12 same-wavelength epochs per star, each from a different visit (12 independent visits), against 5, 5, 5 and 4 in the baseline fields (median 5): **2.4×**. The listing proxy (3.29× and 5.13×) overstated the gain because most exposures of a visit sit at other wavelengths. Applying Amendment 1: the measured ratio is in the **2× to 3×** band, the proxies are in the "3× or more" band, they disagree, so the lower band applies: **round-2 targets stay all-sky**; the deep-field run is used only to measure the floor.

**Phase 2, route.** The AWS bucket read the same pixels (max difference 0) but took about 38 s and 8.4 MB per cutout against about 12 s and 4.0 MB. The cutout service stays.

**Before/after, per metric.**

| Metric | Baseline (4 calibration fields) | Deep fields (2 positions) |
|---|---|---|
| M1 same-wavelength epochs per star | 5, 5, 5, 4 | 12, 12 (12 independent visits each) |
| Pairs per star | 10, 10, 10, 6 | 66, 66 |
| M2 comparison stars (median per position) | 17, 23, 11, 25 | 25 (SEP-2), 8 (NEP-3) |
| Stars measured / Gaia DR3-stable | 113 / 91 | 40 / 34 |
| M3 central-floor false changes | 2 of 85 (2.4%, 0.6-8.2%) | 5 of 32 (15.6%, 6.9-31.8%) |
| M3 statistical false changes | 5 of 85 (5.9%, 2.5-13.0%) | 5 of 32 (15.6%, 6.9-31.8%) |
| M3 conservative-floor false changes | 1 of 85 (1.2%, 0.2-6.4%) | 1 of 32 (3.1%, 0.6-15.7%) |
| M3 v2.1 false changes | 2 of 43 (4.7%, 1.3-15.5%) | 0 of 20 (0.0%, 0.0-16.1%) |
| M4 recovery x1.2, central floor | 3 of 43 (7.0%, 2.4-18.6%) | 7 of 20 (35.0%, 18.1-56.7%) |
| M4 recovery x1.5, central floor | 15 of 43 (34.9%, 22.4-49.8%) | 14 of 20 (70.0%, 48.1-85.5%) |
| M4 recovery x1.5, v2.1 | 9 of 43 (20.9%, 11.4-35.2%) | 1 of 20 (5.0%, 0.9-23.6%) |
| M5 v2.1 refusals | 48 of 91 (52.7%, 42.6-62.7%) | 14 of 34 (41.2%, 26.4-57.8%) |
| M6 stars with a Gaia neighbour (RP < 18) within 2 pixels | not counted | 20 of 40 measured (19 of 31 at SEP-2, 1 of 9 at NEP-3) |

Reading: nothing in the deep fields meets the "improvement" rule (intervals that do not overlap the baseline). The central-floor false-change rate is 6 times higher in the point estimate (15.6% against 2.4%) but the intervals overlap, so it is reported as "no demonstrated difference", not as a failure of the floor. Plausible causes, not tested: 66 pairs per star instead of 10 (a star is flagged if any pair passes), the crowded SEP-2 field (it lies about 1.5 degrees from the centre of the Large Magellanic Cloud; half of its measured stars have a Gaia neighbour within 2 pixels) and long-term variability. The 2.3% floor was calibrated on pairs from few epochs and is **not** shown to hold for 12-epoch groups. The same-visit null test could not be run: a same-wavelength group has no two epochs from one visit. NEP-3 gave only 9 measured stars, and v2.1 refused all 5 of its stable stars. SysRem was switched off for these runs: the frozen v2.1 has a shape defect in its SysRem branch (reached only with 10 or more epochs and 20 or more stars, never reached in the baseline). The frozen file was not edited. The JSON field `sysrem_applied_stars` counts stars where SysRem was applicable, not applied.

**Gaia DR3 against DR4 labels (false changes among stars with a valid pair; v2.1 among evaluated stars).**

| Set | Label | Central floor | Statistical | Conservative floor | v2.1 |
|---|---|---|---|---|---|
| 4 calibration fields | DR3-stable | 2 of 85 (2.4%, 0.6-8.2%) | 5 of 85 (5.9%, 2.5-13.0%) | 1 of 85 (1.2%, 0.2-6.4%) | 2 of 43 (4.7%, 1.3-15.5%) |
| 4 calibration fields | DR4 not variable | 1 of 72 (1.4%, 0.2-7.5%) | 3 of 72 (4.2%, 1.4-11.5%) | 1 of 72 (1.4%, 0.2-7.5%) | 1 of 33 (3.0%, 0.5-15.3%) |
| 4 calibration fields | DR4 not variable, scatter <= 1% | 1 of 37 (2.7%, 0.5-13.8%) | 2 of 37 (5.4%, 1.5-17.7%) | 1 of 37 (2.7%, 0.5-13.8%) | 1 of 18 (5.6%, 1.0-25.8%) |
| 2 deep-field positions | DR3-stable | 5 of 32 (15.6%, 6.9-31.8%) | 5 of 32 (15.6%, 6.9-31.8%) | 1 of 32 (3.1%, 0.6-15.7%) | 0 of 20 (0.0%, 0.0-16.1%) |
| 2 deep-field positions | DR4 not variable | 4 of 18 (22.2%, 9.0-45.2%) | 4 of 18 (22.2%, 9.0-45.2%) | 1 of 18 (5.6%, 1.0-25.8%) | 0 of 13 (0.0%, 0.0-22.8%) |
| 2 deep-field positions | DR4 not variable, scatter <= 1% | 0 of 1 (0.0%, 0.0-79.3%) | 0 of 1 (0.0%, 0.0-79.3%) | 0 of 1 (0.0%, 0.0-79.3%) | none evaluated |

DR4 covers mid-2014 to early 2020, before SPHEREx: a DR4 label is evidence of long-term behaviour, not of the SPHEREx epochs. The DR4 scatter is the fractional robust scatter of the G-band epoch flux (1.4826 × MAD / mean flux). Only 14 baseline stars and 1 deep-field star have scatter of 0.5% or less, so the scatter cut cannot be set tighter than 1% with this sample.
