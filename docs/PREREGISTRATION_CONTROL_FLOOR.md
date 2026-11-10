# Calibration floor from 24 control stars: pre-registration

**Status: DRAFT, waiting for the owner's "approved".** The method, the data rule, the acceptance criteria and the definition of failure below are fixed when this file is committed. A later commit may add the outcome and a Deviations entry; it may not change a rule. The cutouts of the 24 stars are downloaded and their SHA-256 recorded before approval, but they are not measured and no flux, light curve or ratio is looked at until the owner writes "approved".

## Question

The published error floor is 0.0234 (68 % interval 0.0088 to 0.0588, one-sided 95 % upper limit 0.1003). It comes from six flux ratios of control stars in one field (RW Aurigae), so it is poorly constrained and not shown to hold elsewhere ([`calibration_floor.json`](../submission/evidence/calibration_floor.json)). This test measures the floor again on 24 quiet stars spread over the sky, chosen by a rule fixed beforehand, and says whether the published floor still stands.

## Stars

Exactly the 24 stars of [`submission/control_stars/targets.json`](../submission/control_stars/targets.json), drawn by the rule in [`CONTROL_STARS_SELECTION_RULE.md`](CONTROL_STARS_SELECTION_RULE.md). No star is added, replaced or removed except by rule 6 of that file (fewer than 20 exposures on one detector), and every removed star is listed with its reason.

## Data

- One detector per star: the detector with the most exposures listed by the IRSA SIA service at the star's position; a tie goes to the lowest detector name (the rule of the blind test).
- Up to 30 epochs per star (the oldest 30 by the pipeline's own order), cutouts of 0.10 degrees, as in the blind test round 2.
- Cutouts only, never full images. The total stays within the 5 GB cap of this work; the download stops before the cap is passed.
- The SHA-256 of every downloaded file is written to `local/` before measurement. Files are not committed.

## Measurement (frozen code, nothing new)

1. For each star, run the unchanged pipeline (`pipeline.analyze`, method v2.1, the frozen detection threshold) with the star as the target.
2. Take every epoch pair the pipeline accepts. Because the star is assumed quiet, each pair gives d = R - 1, where R is the flux ratio, and sigma = |d / S|, where S is the pair's own statistical significance.
3. Pairs the pipeline refuses are not used and are counted.
4. Pool all pairs of all stars and apply `calibration_floor.estimate()` unchanged: maximum-likelihood f on the 0.0001 grid, 68 % profile interval, one-sided 95 % upper limit.
5. Also report f per star (stars with at least 10 usable pairs) and the median of those.
6. The pairs share epochs, so the interval is optimistic; this is stated beside the result.

## Acceptance criteria (all fixed now)

- **Measurable:** at least 15 of the 24 stars each give at least 10 usable pairs, and the pooled fit has at least 150 pairs.
- **The published floor stands** if it is measurable and the published floor 0.0234 lies inside the new 68 % interval.
- **The published floor is too low** if the new 68 % interval lies entirely above 0.0234. Then the new floor is reported beside the old one on every page that shows the floor, and the old value is not hidden.
- **The published floor is too high** if the new 68 % interval lies entirely below 0.0234. Same reporting.
- **Stars differ** if per-star floors of at least 5 stars span more than a factor of 3 (largest over smallest, using only stars whose f is above 0.001). Then one number for the whole sky is not supported, and this is said.

## What counts as failure

- Fewer than 15 stars are usable, or fewer than 150 pooled pairs: the result is "not measurable", nothing is replaced, and the published floor stays as it is with its caveat.
- A download that is blocked, truncated or fails its checksum: the star is counted as unusable, not retried with other settings.
- Any change to the pipeline, the threshold or the star list after approval invalidates the run.
- If any pooled or per-star result is reported without the other criteria, or the criteria are changed after the first measurement, the run is invalid.

## Run rules

- The run happens once, after "approved", with the SHA-256 of this file written to the run log first.
- Whatever the outcome, it is published as it comes out, EXPERIMENTAL, beside the published floor. Nothing is rerun to improve it.
