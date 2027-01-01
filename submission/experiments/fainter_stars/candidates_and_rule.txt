# Fainter gallery stars: candidates and selection rule

Written 2026-12-16 BEFORE any SPHEREx cutout of these stars was downloaded and before any result for them was seen.

## Candidate list (fixed, in this order)

Names only. Positions and magnitudes come from CDS Sesame/SIMBAD and Gaia DR3 at selection time; I type no coordinate or magnitude myself.
Mixed on purpose: a known variable and a well-studied stable star alternate.

1. T Tau (variable)
2. WASP-18 (stable host star)
3. RU Lup (variable)
4. WASP-12 (stable host star)
5. SU Aur (variable)
6. HAT-P-7 (stable host star)
7. RY Tau (variable)
8. WASP-4 (stable host star)
9. UX Ori (variable)
10. WASP-19 (stable host star)
11. GM Aur (variable)
12. HAT-P-13 (stable host star)

## Selection rule (applied in list order, outcome-blind)

A candidate is kept only if ALL hold; otherwise it is dropped and the reason is written down:
1. Sesame resolves the name.
2. Gaia DR3 G magnitude of the nearest source within 3 arcsec is between 9 and 13 (inclusive).
3. SPHEREx listings (IRSA SIA, collections spherex_dr1 and spherex_qr3) cover the position with at least 2 observations in one detector.
4. The kept observations of the star's best detector have 2 or more visits at least 30 days apart (otherwise no pair could exist; this uses dates only, never fluxes).

Take the first 5 kept candidates. Stop there. Never reorder, swap or add a star after seeing any pipeline result.

## Download caps

- Only SPHEREx cutouts of the kept stars, same cutout size and service as the existing presets.
- At most 1.5 GB in total, into the git-ignored cache. The download stops at the cap and the stars not reached are listed as "not downloaded: cap".

## Processing

The unchanged pipeline (method v2.1, DETECTION_SIGMA = 5.0, no threshold touched).

## Reporting rule

- A star becomes a stored preset only if the pipeline gives at least one valid pair.
- Otherwise it is listed as "We can't tell" with the pipeline's own reason.
- Every kept star is reported, whatever the outcome. The result of one star never changes which others are used.
