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

## WASP-18: a stable star the app used to call "Likely changed"

Numbers are in `submission/evidence/fainter_stars.json` (made by `backend/scripts/make_fainter_stars_evidence.py` from the app's own live search, same cutouts), registered as claims `fainter.*`.

| | Valid pairs | Reach 5 sigma, no floor | Central floor (2.3%) | Conservative floor (10%) | App verdict and chip |
|---|---|---|---|---|---|
| WASP-18 | 92 | 21 | 0 | 0 | before 2026-12-16: "likely fainter - not confirmed", chip "Likely changed"; now: "No clear change" |
| WASP-12 | 64 | 0 | 0 | 0 | "WASP-12: no clear change", chip "No clear change" |

- WASP-18's strongest pair (ratio 0.894, 15.6 sigma on photon noise) falls to 4.8 sigma with the central floor and 1.2 sigma with the conservative floor. Its comparison star in the same two photos differs by more than the floor, so a calibration shift cannot be ruled out; with the display rule of 2026-12-16 the app says "No clear change" for WASP-18.
- Of the 21 flagged pairs, 9 have a comparison star outside the floor, 3 within it, and 9 have no comparison star.
- Until 2026-12-16 the page called this stable star "Likely changed": a false alarm of the photon-noise rule, the same type as in the first blind test. Owner decision of 2026-12-16 (a display rule only): the chip needs at least one pair that passes the central floor, so the page now says "No clear change". The row in "How we can be wrong" is type Fixed and keeps both outcomes. No threshold or method was changed. RW Aur is unchanged (7 of 8 pairs pass the central floor).
- Not baked: neither WASP-18 nor WASP-12 is a stored preset in this round.

### Can the known transit explain it?

No. The 21 flagged pairs differ by 3.8% to 10.6% (median 5.3%) in flux. A transit about 1% deep (the figure given by the owner; its source was not opened here) is at least 3.8 times smaller than the smallest flagged change, so it cannot make any of them. The Spitzer secondary eclipse of WASP-18b is 0.30 to 0.41% at 3.6 to 8 micron (Nymeyer et al. 2011, doi:10.1088/0004-637X/742/1/35, abstract read), smaller still. Whatever moves these pairs is not the planet.

## Not done here

No star was baked into the app as a stored preset in this round. A stored preset needs its cutouts pinned in `deploy/cutouts_manifest.json` and uploaded to the cutouts dataset, and only the owner's script publishes. WASP-18 and WASP-12 are NOT to be baked in this round (owner, 2026-12-16).
Nothing here is a claim about the stars changing. These pairs are two-epoch comparisons across different wavelengths and are not confirmed variability.
