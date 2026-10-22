# Changelog

All notable changes to HIPPARCHUS are listed here. Scientific status labels
(M0 blocked, M1 experimental, M2 not calibrated, M3 experimental, M4
experimental, M5 implemented experimental) are unchanged by this file.

## [1.2.0] - OWNER-TO-FILL (not released)

A redesigned interface, stronger checks of what the app says, and material for testers.
No scientific status label changes and no detection or Planet X claim is made. The version
number in CITATION.cff and .zenodo.json changes only on release day, together with the dates and the tag.

- New interface: Explore and Science layouts built from the approved mockups, three guided cases read from the stored evidence, a four-column footer, the cut-out logos with one disclosure ("Logos are AI-generated.").
- Plain-language explanations (sigma, epoch, wavelength, calibration floor, refused pair), a "Why not?" drawing for every refused pair, and an empty or error state that says what to try next. The app is English only.
- One floor definition everywhere: central 2.3%, conservative 10.0%, N = 6 control ratios (poorly constrained).
- Planet X challenge panel and feasibility slider; short-gap diagnostic (all 66 close pairs refused by the wavelength rule alone).
- External check of the RW Aurigae brightening on ASAS-SN Sky Patrol V3: consistent in direction and order of magnitude.
- docs/NUMBERS.md (every public number with its source), CLAIMS.md, a registry of the checks and a link check.
- Public Space: privacy note, a salted hash instead of the raw address in the rate limiter, an outbound host allowlist; live re-test TR-2026-04 and the repeatable live check backend/scripts/live_qa.py (26 of 27 checks pass; the one finding is recorded).
- Tester kit, expert page, classroom worksheet, and a feedback summary script (backend/scripts/summarise_feedback.py).
- New films (29.4 s, 80.8 s and 18.0 s) recorded from the current app, with English subtitles (.vtt and .srt).
- The original first-generation logo files stay at their original paths, and a test protects every original file name.
- Faster tests: the backend suite runs in parallel and one analysis asks for each verdict once.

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
