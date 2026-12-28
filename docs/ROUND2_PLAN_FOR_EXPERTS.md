# HIPPARCHUS: plan for blind round 2 (two pages for expert comment)

HIPPARCHUS compares SPHEREx exposures of the same star at the same wavelength and says "changed" or "not changed" only when it can, with a calibration floor that stops small systematic differences from counting as change. Where it cannot compare, it refuses and says why. This historical plan predates [the single draw and its deviations](BLIND_TEST_STATUS.md). Round 2 was not run. Full rules: [`BLIND_TEST_ROUND2_PREREGISTRATION.md`](BLIND_TEST_ROUND2_PREREGISTRATION.md).

## Round 1 (published as it ran; it did not pass)

We pre-registered a blind test and ran the unchanged pipeline once on 10 Gaia DR3 long-period variables and 10 unflagged stars of similar brightness (Gaia RP 9 to 13, one patch of sky).

- **Variables: inconclusive.** 1 of 1 variables with a valid pair was flagged; 9 of 10 were refused (mostly bright red giants with flagged pixels). The criterion needed at least 5 with a valid pair.
- **Unflagged stars: not met.** 3 of 5 with a valid pair were flagged by the statistical verdict alone (12 to 24σ); 0 of 5 with the 2.3% floor. 5 of 10 were refused.

## What we did after round 1 (calibration data, not blind)

- **The floor on 4 other fields.** The 2.3% central floor was set on RW Aur only. On 91 Gaia-stable stars in 4 other fields it flagged 2 of 85 stars with a valid pair (2.4%, Wilson 95% 0.6 to 8.2%) against 5 of 85 without a floor, and it recovered 40 of 43 SIMULATED ×2 steps.
- **An experimental ensemble verdict (v2.1)**, built from Honeycutt (1992), Sokolovsky et al. (2017) and Tamuz et al. (2005), frozen before this plan. It did **not** beat the floor: 2 of 43 false changes, 16 of 43 SIMULATED ×2 steps recovered, 48 of 91 stars refused.
- **A sensitivity limit.** With 4 to 5 same-wavelength epochs per star, changes below about ×1.5 are not reliably detectable by any of the verdicts (central floor: 15 of 43 SIMULATED ×1.5 steps).
- **Data coverage.** In the SPHEREx deep fields a star has 12 same-wavelength epochs (12 independent visits) against 5, a factor of 2.4. The central floor flagged 5 of 32 stable stars there (6.9 to 31.8%); not shown to hold, one position is crowded. So round 2 stays all-sky.
- **Gaia DR4** (released 2 December 2026) re-labels the same stars with epoch-photometry scatter; the false-change rates move little (central floor 1 of 72 on DR4-not-variable stars). RW Aur: both bright Gaia sources are flagged variable and classed YSO. DR4 epochs (2014 to 2020) predate SPHEREx, so this is a check that the star is strongly variable, not of the SPHEREx change.

## Round 2 design (all fixed before any draw)

- **Primary verdict:** the central-floor verdict (|S_f| ≥ 5 with 2.3%). **Secondary, all reported:** statistical, conservative floor (10.0%), v2.1.
- **Targets:** Gaia DR4, RP 12 to 15, isolated. 24 variables (Amendment 1: DR4 long-period variables with a G amplitude of at least 2.5 mag, or DR4 young stellar objects with an amplitude of at least 1 mag) and 24 controls (no DR4 classification, fractional epoch scatter ≤ 1%), controls matched within 0.5 mag in the same sky cell as their variable; controls in at least 5 cells at least 10 degrees apart.
- **Size:** 48 targets, at most 30 exposures each, cutouts of 0.10 degrees. Expected valid pairs: about 7 per class at round 1's rate; fewer than 5 gives "inconclusive", not a pass.
- **Criteria:** S1, at least 70% of valid variables detected; S2, at most 25% of valid controls detected; refusals listed and counted in neither.
- **Exclusions:** every round-1 target, every repository position, every calibration field and deep-field position, and the protected holdout.
- **Procedure:** SHA-256 of the list committed before any download; one run; caps of 6 GB and 8 hours; the outcome published whatever it is, next to round 1.
- **Limit:** DR4 labels describe 2014 to 2020, before SPHEREx.

## One open question

**Is the amplitude cut of 2.5 mag for long-period variables a sensible stand-in for a near-infrared change of at least ×1.5?** We derived it from Smith et al. (2002, arXiv:astro-ph/0111151), who find about 0.20 mag at 1.25 µm per magnitude in V for Miras, treating G as V and assuming Miras; at 2.5 mag that is about ×1.58 at 1.25 µm and about ×1.38 at 4.9 µm. Catalogue counts (numbers only) show at least 185 long-period variables and 415 young stellar objects at RP 12 to 15, so the quota is filled and the magnitude range stays 12 to 15. We also pre-registered two secondary Benjamini-Hochberg verdicts over each star's pairs; the q = 0.05 one is more liberal than the 5σ rule on our calibration tables, so it is information only.

**Is a catalogue variability label from 2014 to 2020 a fair truth label for stars observed by SPHEREx in 2025 to 2026, and if not, what is the least-bad stand-in?** Alternatives we considered: (a) using only classes with large amplitudes at near-infrared wavelengths (long-period variables), at the price of few targets; (b) requiring overlapping ground-based light curves (ZTF, ASAS-SN, NEOWISE), at the price of far fewer targets; (c) accepting the label as a consistency check only, as written. We would value an expert's view on which of these makes the test most informative.

Contact: [NAME], [LINK].
