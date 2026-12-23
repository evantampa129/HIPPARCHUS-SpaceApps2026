# Ensemble v2.2: a planned fix, NOT RELEASED, not used by any number

Status: **a note for a future version.** Ensemble v2.1 (`backend/hipparchus/ensemble_v2.py`) is frozen and is not edited ([`METHOD_V2.md`](METHOD_V2.md), `tests/test_method_v2_frozen.py`). Nothing below is implemented in the repository, and no result in the README, the report or Judge Mode depends on it.

## The defect (found on 13 December 2026 on the 12-epoch deep-field tables)

In `_series`, when SysRem is applicable (at least 20 used comparison stars and at least 10 epochs), `sysrem()` is fitted on the used subset only, `res[:, zp["use"]]`, and returns `c` with one entry per used star. The next line, `res = res - a[:, None] * c[None, :]`, subtracts it from **all** comparison columns, so the shapes differ (for example (12, 30) against (12, 26)) and numpy raises a `ValueError`. The branch was never reached on the four all-sky calibration fields (4 to 5 epochs), so every committed v2.1 number is unaffected. The deep-field runs use the frozen function's own argument `sysrem_on=False` (`dr4_relabel.sysrem_off()`); the evidence field `sysrem_applied_stars` counts stars where SysRem was applicable, not applied.

## The proposed fix (to be validated before any use)

Fit the effect `a[e]` on the used subset as now, then give every column its own coefficient from that `a`:

```
c_all[s] = sum_e w[e,s] * r[e,s] * a[e] / max(sum_e w[e,s] * a[e]^2, eps)
res      = res - a[:, None] * c_all[None, :]
```

so that a correction exists for each column and the shapes agree. This changes what the used columns are corrected by only through their own `c` (identical to the fitted `c` for used stars), and gives excluded columns a correction from the same systematic. It is a behavioural change, so it is a new version.

## What a release of v2.2 needs (none of it done)

1. A new version name (`ensemble-v2.2`), the fix in a new file or a new tagged code path, and the owner's decision.
2. A synthetic unit test with at least 25 stars and 12 epochs with an injected common-mode trend: the shapes agree, the trend is removed, a star with an injected step is still flagged.
3. A new validation on the same calibration fields and deep fields as v2.1, reported next to v2.1, with the same false-change and injection-recovery tables, before any claim.
4. A new pre-registration if it is to be a round-2 verdict (round 2 keeps the central floor as the primary verdict and v2.1, with SysRem switched off, as a secondary one).

SysRem is Tamuz, Mazeh and Zucker 2005, MNRAS 356, 1466.

## Proposed checks for a future method

No verdict uses these proposals. Before any new measurements, register the
sample, uncertainty model, decision limits and treatment of shared epochs.

Compare log flux ratios for positive, well-measured fluxes. Reversing the
epochs changes the sign of ln R and leaves its absolute value unchanged.
Propagate errors and covariance in log space. Test false alarms separately
for brightening and fading.

For the comparison star, compare an uncertainty interval with a registered
calibration tolerance. Return inconclusive when it overlaps the boundary.
Report agreement only when the interval is wholly within tolerance and a
possible shift only when it lies wholly outside. Validate coverage on
independent fields before considering adoption.
