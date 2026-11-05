# Method v2 (ensemble-v2.1): development record, frozen

**Status: EXPERIMENTAL and FROZEN at `ensemble-v2.1`.** No parameter changes any more. It is an additional verdict next to the statistical and floor verdicts. It is never the primary verdict, and it does not change `DETECTION_SIGMA = 5.0` or any frozen evidence. All data on this page are calibration data, not blind.

The code is [`backend/hipparchus/ensemble_v2.py`](../backend/hipparchus/ensemble_v2.py). A test pins its SHA-256, its constants and the stored counts ([`test_method_v2_frozen.py`](../backend/tests/test_method_v2_frozen.py)).

## What it does

For a target it uses the other stars of the same cutouts as comparison stars:

1. **Zero points** by inhomogeneous ensemble photometry on ln flux, with iterative clipping of comparison stars that scatter too much (Honeycutt 1992).
2. **Empirical errors:** the formal error is inflated by brightness bin from the scatter of the comparison stars (Sokolovsky et al. 2017).
3. **Indices:** reduced chi-square against a constant, IQR and 1/eta of the residual series (Sokolovsky et al. 2017).
4. **Verdict "changed":** at least one comparable pair with |z_emp| of at least 5 AND the target's reduced chi-square beats all but `RANK_ALPHA = 0.10` of the matched field stars (a rank p-value). Otherwise "quiet", or "refused" when there are too few epochs or too few comparison stars.
5. A Benjamini and Hochberg (1995) false-discovery rate across pairs is reported but not used to decide.
6. **SysRem** (Tamuz, Mazeh and Zucker 2005) is applicable only with at least 20 stars and 10 epochs. It was never reached on the calibration fields (4 to 5 epochs). See "Known defect" below.

## Every development step

| # | Step | Why | Before and after | Saved run |
|---|---|---|---|---|
| 1 | **Calibration fields chosen** (attempt 1: Gaia RP 11 to 15, abs(b) 8 to 35, at least 45 stars) | A field needs enough field stars | No field passed (at most 21 stars). Nothing was downloaded | [`calibration_fields_attempt1_no_field_passed.json`](../submission/method_v2/calibration_fields_attempt1_no_field_passed.json) |
| 2 | **Field selection widened** to RP 11 to 16, abs(b) 4 to 35, at least 55 stars, before any cutout was downloaded | Attempt 1 left no field | 4 fields chosen: (90, +10), (290, +25), (310, +25), (270, -10); 4 or 5 same-wavelength epochs each | [`calibration_fields.json`](../submission/method_v2/calibration_fields.json) |
| 3 | **v2.0 run** (all 113 measured stars) | First test of the method | v2.0 refused 94 of 113 stars; 19 evaluated, 0 called changed; recovery of SIMULATED steps by v2.0: 2 of 19 at x1.5 and 6 of 19 at x2 (central floor: 8 of 19 and 17 of 19); false flags on all 105 stars with a valid pair: statistical 7, central floor 4, conservative floor 3 | [`validation_run1_ensemble-v2.0.json`](../submission/method_v2/validation_run1_ensemble-v2.0.json) |
| 4 | **v2.1 changes:** `MIN_POINTS_STAR` 5 to 3, `MATCH_DLN` 0.7 to 1.0 (factor 2 to factor e in flux), `MIN_MATCHED` 10 to 8; `METHOD_VERSION` set to `ensemble-v2.1` | v2.0 refused almost every star because a 5-epoch group cannot give a comparison star 5 valid points, and few stars had 10 similar field stars | These are the only three constants changed. The intermediate v2.1 run on all 113 stars was not saved as a separate file; the saved results after this step are those of step 5 | the constants in the code and in the evidence |
| 5 | **Switch to Gaia-stable stars** | "False change" is only meaningful on stars that are really stable. A Gaia DR3 cross-match (within 3 arcsec; variable flag or variability classifier) defines them | 113 measured stars: 93 matched to Gaia, 2 of those are Gaia variables (class SOLAR_LIKE), 20 not matched. **91 Gaia-stable stars** remain; 85 have a valid pair | [`method_v2_validation.json`](../submission/evidence/method_v2_validation.json) |

The order in the table is the order the work was done: the field widening came before the first measurement, so the v2.0 run already used the widened fields.

## Final numbers (frozen v2.1, 91 Gaia-stable stars, 4 fields)

False changes: central floor 2 of 85 (2.4%), statistical 5 of 85 (5.9%), conservative floor 1 of 85 (1.2%), v2.1 2 of 43 evaluated (4.7%); v2.1 refused 48 of 91. SIMULATED steps recovered, of the 43 stars v2.1 evaluated:

| Step | Central floor | Statistical | Conservative floor | v2.1 |
|---|---|---|---|---|
| x1.2 | 3 | 3 | 1 | 3 |
| x1.5 | 15 | 17 | 2 | 9 |
| x2.0 | 40 | 40 | 13 | 16 |

**Reading, as it is:**

- The central 2.3% floor, set on RW Aur only, is independently supported on 4 other fields (2 of 85 false changes; 40 of 43 x2 steps).
- **v2.1 does not beat the central floor** (2 of 43 false changes, 16 of 43 at x2) and refuses 48 of 91 stars. It stays EXPERIMENTAL.
- With 4 or 5 same-wavelength epochs per star, changes below about x1.5 are not reliably detectable by any of the verdicts. This is a sensitivity limit of the data, not of one method.

## After the freeze (deep fields, Gaia DR4)

Two deep-field positions give 12 same-wavelength epochs per star. On them the central floor flagged 5 of 32 Gaia-stable stars, which is not shown to hold (the interval overlaps the baseline, one position is crowded). The Gaia DR4 re-labelling of the same stars is in [`dr4_relabel_calibration.json`](../submission/evidence/dr4_relabel_calibration.json). See [`EXPERIMENTS_DATA.md`](EXPERIMENTS_DATA.md). None of this changed a v2.1 parameter.

## Known defect (not fixed, by the freeze)

The SysRem branch of `_series` corrects all comparison columns with a correction fitted on the used subset only, which raises a shape error when SysRem is applicable (at least 20 used stars and 10 epochs). It was never reached on the 4 calibration fields. The deep-field runs call the frozen function with its own argument `sysrem_on=False`, so the file is unedited; the field `sysrem_applied_stars` in the deep-field evidence counts stars where SysRem was applicable, not applied. A fix would change the frozen hash and needs a new version name, a new validation and the owner's decision. The planned, unreleased fix is described in [`METHOD_V2_2_PLAN.md`](METHOD_V2_2_PLAN.md).

## References

- Honeycutt, R. K. 1992, "CCD ensemble photometry on an inhomogeneous set of exposures", PASP 104, 435.
- Sokolovsky, K. V. et al. 2017, "Comparative performance of selected variability detection techniques in photometric time series data", MNRAS 464, 274.
- Tamuz, O., Mazeh, T. and Zucker, S. 2005, "Correcting systematic effects in a large set of photometric light curves", MNRAS 356, 1466.
- Benjamini, Y. and Hochberg, Y. 1995, "Controlling the false discovery rate", JRSS B 57, 289.
- Wilson, E. B. 1927, "Probable inference, the law of succession, and statistical inference", JASA 22, 209 (the Wilson interval used for every rate).
