# What each check did in the three stored preset runs

Generated from `backend/hipparchus/ui_checks.py` and the stored evidence in `submission/evidence/`; `backend/tests/test_ui_checks.py` fails if this table and the evidence differ.

**ran** = on how many items (epochs, pairs of epochs, or comparisons) the check was evaluated; **tripped** = how many of them it flagged or refused. A check that did not run is shown as **not possible**, with the reason the interface gives; it is never counted as passed.

| Check | Scope | RW Aurigae | Barnard's Star | WISE 0855-0714 |
|---|---|---|---|---|
| `epoch_off_edge` | epoch | ran 56, tripped 0 | ran 58, tripped 0 | ran 45, tripped 0 |
| `epoch_flagged_pixels` | epoch | ran 56, tripped 38 | ran 58, tripped 58 | ran 45, tripped 8 |
| `epoch_calibration_warning` | epoch | ran 56, tripped 0 | ran 58, tripped 0 | ran 45, tripped 0 |
| `epoch_nan_pixels` | epoch | ran 56, tripped 0 | ran 58, tripped 1 | ran 45, tripped 0 |
| `epoch_bad_variance` | epoch | ran 56, tripped 0 | ran 58, tripped 1 | ran 45, tripped 0 |
| `epoch_bad_wavelength` | epoch | ran 56, tripped 0 | ran 58, tripped 0 | ran 45, tripped 0 |
| `epoch_wavelength_fallback` | epoch | ran 56, tripped 0 | ran 58, tripped 0 | ran 45, tripped 0 |
| `pair_wavelength_rule` | pair | ran 1540, tripped 1480 | ran 1653, tripped 1579 | ran 990, tripped 952 |
| `pair_flagged_refusal` | pair | ran 1540, tripped 1387 | ran 1653, tripped 1653 | ran 990, tripped 324 |
| `pair_nan_refusal` | pair | ran 1540, tripped 0 | ran 1653, tripped 57 | ran 990, tripped 0 |
| `pair_variance_refusal` | pair | ran 1540, tripped 0 | ran 1653, tripped 57 | ran 990, tripped 0 |
| `significance_5_sigma` | comparison | ran 8, tripped 8 | not possible | ran 27, tripped 0 |
| `control_star` | comparison | ran 6 | not possible | not possible |
| `centroid_shift` | comparison | ran 8 | not possible | ran 27 |
| `same_visit_null_test` | run | not possible | not possible | not possible |

Reasons shown when a check could not run:

- `significance_5_sigma`: Not possible because no pair of exposures passed the checks, so there is no comparison to test.
- `control_star`: Not possible because no control star was measured on the frames of this target.
- `centroid_shift`: Not possible because there is no comparison to measure a shift on.
- `same_visit_null_test`: Not possible because exposures of one visit see the star at different wavelengths, so they fail the half-channel wavelength rule and cannot be compared.
