# Fainter gallery stars: results (unchanged pipeline, method v2.1, 5-sigma)

Selection and downloads follow `candidates_and_rule.md`. Every kept star is listed, whatever the outcome. All cutouts are in the git-ignored cache; their urls, sizes and sha256 are in `downloads.tsv` (309 files, 1,229,281,920 bytes, cap 1.5 GB, not reached).

| Star | Kind | Gaia G | Detector | Epochs | Usable | Valid pairs | Pairs flagged changed | Outcome |
|---|---|---|---|---|---|---|---|---|
| RU Lup | variable | 10.71 | SPHEREx-D1 | 60 | 1 | 0 | 0 | We can't tell: no valid pair (usable epochs 1 of 60; main refusal flagged_pixels: 1767 pairs) |
| SU Aur | variable | 9.25 | SPHEREx-D5 | 58 | 0 | 0 | 0 | We can't tell: no valid pair (usable epochs 0 of 58; main refusal flagged_pixels: 1653 pairs) |
| T Tau | variable | 9.67 | SPHEREx-D3 | 55 | 0 | 0 | 0 | We can't tell: no valid pair (usable epochs 0 of 55; main refusal flagged_pixels: 1485 pairs) |
| WASP-12 | stable | 11.50 | SPHEREx-D5 | 58 | 56 | 64 | 0 | Stored-preset candidate (at least one valid pair) |
| WASP-18 | stable | 9.17 | SPHEREx-D5 | 78 | 66 | 92 | 21 | Stored-preset candidate (at least one valid pair) |

## Valid-pair detail
- WASP-12: 64 valid pairs; flux ratio median 0.987, range 0.926-1.046; 0 flagged changed.
- WASP-18: 92 valid pairs; flux ratio median 0.980, range 0.894-1.049; 21 flagged changed.

Caution: WASP-18 is a stable star, yet 21 of its 92 valid pairs are flagged changed. For a bright star this is a reminder that the 5-sigma flag alone is not proof of change; the pipeline's own control-star and wavelength checks apply. This was not investigated further and no threshold was touched.

## Not done here

No star was baked into the app as a stored preset in this round. A stored preset needs its cutouts pinned in `deploy/cutouts_manifest.json` and uploaded to the cutouts dataset, and only the owner's script publishes. The two candidates (WASP-18, WASP-12) are ready for that step.
Nothing here is a claim about the stars changing. These pairs are two-epoch comparisons across different wavelengths and are not confirmed variability.
