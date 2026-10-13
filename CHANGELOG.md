# Changelog

All notable changes to HIPPARCHUS are listed here. Scientific status labels
(M0 blocked, M1 experimental, M2 not calibrated, M3 experimental, M4
experimental, M5 implemented experimental) are unchanged by this file.

## [1.2.0] - OWNER-TO-FILL (not released)

A redesigned interface, stronger checks of what the app says, and material for testers.
No scientific status label changes and no detection or Planet X claim is made. The version
number in CITATION.cff and .zenodo.json changes only on release day, together with the dates and the tag.

- New interface: Explore and Science layouts built from the approved mockups, three guided cases read from the stored evidence, a four-column footer, the cut-out logos. The AI-generated symbol carries a visible "AI-generated" watermark in the app, Judge Mode, deck and film end card; wordmarks are typeset text.
- Plain-language explanations (sigma, epoch, wavelength, calibration floor, refused pair), a "Why not?" drawing for every refused pair, and an empty or error state that says what to try next. The app is English only.
- One floor definition everywhere: central 2.3%, conservative 10.0%, N = 6 control ratios (poorly constrained).
- Display rule (owner decision 2026-12-16; thresholds, method v2.1 and frozen evidence unchanged): the chip "Changed" or "Likely changed" needs at least one valid pair that passes the 5-sigma rule with the central floor. Pairs that reach 5 sigma on photon noise alone, with none passing the central floor, give "No clear change" and say the difference is within the calibration allowance. Reason: WASP-18, a stable star, had been called "Likely changed" with 0 pairs passing any floor. RW Aur stays "Likely changed" (7 of 8 pairs pass the central floor). Round 2 starts with this rule in force (docs/BLIND_TEST_ROUND2_DISPLAY_RULE_NOTE.md).
- Planet X challenge panel and feasibility slider; short-gap diagnostic (all 66 close pairs refused by the wavelength rule alone).
- External check of the RW Aurigae brightening on ASAS-SN Sky Patrol V3: consistent in direction and order of magnitude.
- docs/NUMBERS.md (every public number with its source), CLAIMS.md, a registry of the checks and a link check.
- Public Space: privacy note, a salted hash instead of the raw address in the rate limiter, an outbound host allowlist; live re-test TR-2026-04 and the repeatable live check backend/scripts/live_qa.py (26 of 27 checks pass; the one finding is recorded).
- Tester kit, expert page, classroom worksheet, and a feedback summary script (backend/scripts/summarise_feedback.py).
- One public film (29-second, English subtitles burned in, .vtt and .srt alongside); the longer cuts are kept out of the public repository.
- The original first-generation logo files stay at their original paths, and a test protects every original file name.
- Faster tests: the backend suite runs in parallel and one analysis asks for each verdict once.
- Blind test, round 1, reported as it came out: overall FAILED (S1 inconclusive; S2 not met, 3 of 5 stable stars flagged by the statistical rule, 0 of 5 with the 2.3% central floor, secondary). Round 2 is pre-registered as a design only (Gaia DR4 selection, central-floor primary verdict, secondary Benjamini-Hochberg verdicts); no draw has been made.
- Multiple comparisons: the false-change rate of the central floor rises from 5.3% (3 pairs per star) to 15.6% (66 pairs) from existing calibration tables (backend/scripts/multiplicity_by_pairs.py). Benjamini-Hochberg at q = 0.05 is more liberal than the 5-sigma rule, so it is reported as a secondary verdict, not as a correction.
- Gaia DR4 recorded as a stored comparison for RW Aurigae; the DR4 DOI is noted as resolving through the Gaia@AIP mirror.
- A planned, unreleased fix note for the SysRem shape defect in the frozen ensemble v2.1 (docs/METHOD_V2_2_PLAN.md); v2.1 itself is unchanged.
- Distant-body feasibility (Makemake, Haumea plausibly detectable in one exposure; Eris marginal; Sedna not): listings and ephemerides only, no download, EXPERIMENTAL (docs/DISTANT_BODIES_FEASIBILITY.md).
- SUBMISSION.md with a test that every statement in it is true.

## [1.1.0] - OWNER-TO-FILL (not released)

Adds EXPERIMENTAL results on stored data only; no status label changes and no
detection or Planet X claim is made. Each item has an evidence file listed in
`REPRODUCE.md`.

- Proper motion from per-epoch centroids, compared with Gaia DR3 or a published value.
- One verdict per target, computed from the stored evidence.
- Pixel-level plain differencing as a baseline (detections on refused pairs called unreliable, not false).
- A 2MASS zero-point attempt that found no usable star in the 2MASS wavelength range, so M2 stays NOT_CALIBRATED.
- A graph-based association variant, compared with the default linking on simulated fields (default stays default).
- A live Docker Space configuration with an outbound host allowlist (now deployed on Hugging Face, cpu-basic).
- The registration offset range is corrected to 0.07 to 0.22 px.

## [1.0.0] - OWNER-TO-FILL (not released)

Planned v1.0 baseline. Contents are filled from the verified release notes
once the full integration regression of the exact candidate has passed.

- Reproducible SPHEREx cutout retrieval, evidence manifests and hashes.
- Experimental detection, photometry, motion linking and Bayesian comparison
  modules, each documented with its limitations.
- No detection or Planet X claim is made.
