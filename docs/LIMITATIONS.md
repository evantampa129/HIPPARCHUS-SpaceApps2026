# Limitations and root causes

Status: everything below is EXPERIMENTAL or NEGATIVE unless stated otherwise. Passing tests is engineering verification, not independent scientific
acceptance. A cause is listed as a hypothesis unless an experiment isolates it. No result here is described as resolved, and no detection, calibrated
significance or Planet X claim is made.

## Results that failed, were inconclusive or were not adopted

| # | Result | What was measured | Most likely cause | What would resolve it |
|---|---|---|---|---|
| 1 | Native-grid photometry (negative) | Failed its pre-registered acceptance on five standard stars; bias changes were mixed. | Hypothesis: an undersampled PSF and wavelength smearing of the linear variable filter on 29x29 px cutouts limit any resampling gain. Not isolated. | Wider cutouts with more stars, to separate PSF-model error from noise. |
| 2 | Field-star adequacy (insufficient sample) | Review revised adequacy to INSUFFICIENT_SAMPLE; 0-6 usable stars per small cutout. | The star count is measured. That the count limits the result is a hypothesis. | About 100x100 px cutouts with more fit stars. |
| 3 | Retired 12.5% field-star floor and its follow-up (blocked) | Several validation checks failed. A wavelength-dependent floor and a detector-row floor cannot be told apart: none of 291 exposures discriminates. | Measured: the data do not identify the floor. Physical origin unknown (hypothesis: pixel-level systematics of the filter). | Repeat observations of one calibrator field across detectors. |
| 4 | Candidate extraction under stress (negative) | No tested threshold met the target of 0.25 false positives per image (0.338 on the candidate test, 1.00 on the null stress test). A calibration from the development null did not transfer to the stress null. | Supported: the calibration does not transfer across noise models. Hypothesis: real residuals are correlated and synthetic ones are not, so the method over-extracts on real cutouts. | Null fields with real noise; a noise model fitted to real residuals. |
| 5 | Radon streak flag (negative) | Two attempts. Clean-image flag rate 22-72%, streak recall 19-62%, and the mask removed about 20% of real detections. No further tuning was done, because that would be tuning on the outcome. | Hypothesis: correlated residuals and point sources dominate the line statistic. | Remove point sources before the line search; real streak examples (the test images contain none). |
| 6 | Registration diagnostic on 29x29 px cutouts (inconclusive) | 11 same-detector pairs, 2 usable, at most 3 matched stars. A 3-star affine fit has no degrees of freedom. | Measured: the cutouts hold too few stars. | Larger cutouts (see the update below). |
| 7 | Set-packing selection (negative) | Packing correct on brute-force instances, but the retained set fell from 31/50 to 5/38 on the full grid. | The objective as configured is unsuitable, not the solver. | An objective redesign and a comparison with other association methods; no new data needed. |
| 8 | Edge-pixel change (not promoted) | A half-pixel rim affects 57 px on one tested pair, none inside aperture or annulus, but changes the set of null-test positions (7 to 4). The stored null cannot be recomputed from the stored products. | A change-control issue, not a failure of physics. | Owner decision and re-review; new data to recompute the null. |
| 9 | Blind test round 1 (failed its pre-registered criteria) | Only 1 of 10 variables had a valid pair (sensitivity criterion inconclusive); 3 of 5 stable stars with a valid pair were flagged by the statistical rule (the criterion allows at most 25%: not met); 0 of 5 with the 2.3% central floor (secondary). | Two separate reasons. The stable stars failed because formal errors miss a calibration systematic (the controls came from one sky patch). The variables could not be judged because 9 of 10 were saturated bright red giants that the pipeline refuses. | [Round 2](BLIND_TEST_STATUS.md) was drawn once. The control rule failed. No measurements or result. |
| 10 | Many epochs need a multiplicity correction (open) | The any-pair 5σ rule with the 2.3% central floor flagged 5.3% to 15.6% of the same deep-field stable stars as the epochs grew from 3 to 12 (3 to 66 pairs). A Benjamini-Hochberg step at q = 0.05 over each star's pairs flags 28.1% (more liberal); at the 5σ tail probability 9.4%. The three cases have 8, 0 and 27 pairs and are not affected. | Hypothesis: the number of tests; neighbour confusion in the same fields may add to it and cannot be separated with these data. | Round 2 secondary verdicts; more epochs on isolated stars. |
| 11 | The published central floor is probably too low (open) | EXPERIMENTAL, pre-registered, not blind: 24 control stars gave a pooled floor of 3.1% (68% interval 3.0% to 3.3%), above the published 2.3% ([`control_floor.json`](../submission/evidence/control_floor.json)). | All 24 stars occupy one 1.1° patch. The estimate cannot represent the whole sky. Five errors are 9–10%. Removing the precise ratio 0.974 ± 0.012 widens the 68% interval to 0–10.3%. | A new pre-registered floor under a new method version; the published number and verdicts stay until then. |
| 12 | The verdict words come from a rule changed after results were seen (open) | The thresholds, the pair checks and the floors were fixed before the runs they judge. The display rule that turns pairs into Changed, Likely changed or No clear change was revised after the stored results had been examined. | A display rule is easier to tune to results than a threshold; it was not pre-registered. | A future blind test that fixes the display rule before any data. |

## Common thread (hypothesis, not proven)

Rows 1, 2, 4, 5 and 6 point at the same limit: 29x29 px cutouts with very few stars, correlated real residuals and an undersampled filter PSF.
This is a pattern in the evidence, not a single tested cause. Rows 3, 7 and 8 have different causes (identifiability, objective, change control).

## Update from the wider cutouts (EXPERIMENTAL)

- Registration, 7 same-detector pairs, each with at least 7 matched stars (median 9): residual RMS 0.16-0.24 px; offset beyond the WCS median 0.10 px,
  maximum 0.22 px. The earlier inconclusive result was therefore a cutout-size limit. Offsets of 0.1 px or more appear in about half of the pairs, so a
  registration correction is worth testing. It is not implemented or validated, and no bias correction is claimed.
- Forced photometry at Gaia DR3 positions: 6 of 14 cutouts usable; median Spearman correlation between -G and flux 0.63 (minimum 0.32). This is a
  recovery check, not a calibration or a detection. One target (R Draconis) has every epoch saturated or flagged and stays an abstention. Why four
  epochs of the other target also fail has not been diagnosed.

## Bayes-factor result for epsilon Indi B (EXPERIMENTAL, not independently reviewed)

lnB(proper motion vs static) ranges from +4.7 to +157.7 over systematic-floor choices of 0.5 to 3.0 arcsec; the sign is positive in every resample.
The intervals are lower bounds on the real spread: only two epoch clusters exist, so resampling is within clusters and treats epochs as independent,
although they share WCS systematics. The cutouts were centred on the predicted position, so the test is not blind. These numbers are not a calibrated
significance.

## Closure-estimator and tail-rival simulations (synthetic only)

- An event is reliably separated from a heavy-tail rival only from about 8σ (82% at 6σ, 48% at 5σ). The result depends strongly on the
  assumed tail scale, which is a real sensitivity.
- The simulated variability was a per-epoch exposure offset, which cancels in loops. The closure estimator is therefore not shown to absorb real
  per-pair variability. This is open.

## General caveats

- Agreement between methods that share the same pixels is not independent confirmation.
- Review-pending methods keep their experimental labels; thresholds are never changed silently.
- Data are limited to the SPHEREx cutouts retrieved so far; conclusions about other fields are not supported.

## Direction matters for the floor

In the limit of negligible statistical error the frozen statistic is (R − 1)/(f R).
With f = 0.1003, a factor of 1.8 gives 4.4σ for brightening and −8.0σ for fading.
The 5σ limits are factors of 2.01 up and 1.50 down. See the [future proposal](METHOD_V2_2_PLAN.md).
