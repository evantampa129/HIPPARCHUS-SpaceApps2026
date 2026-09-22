# HIPPARCHUS for an astronomer: one page

Placeholders to fill before sending: **[FORM LINK]** and **[YOUR NAME]**.

## The question

Can two SPHEREx exposures of the same star be compared at all, and if they can, did the star change? SPHEREx uses linear variable filters, so the wavelength at the star differs from visit to visit; saturated or flagged pixels, the zodiacal light and the calibration add differences that are not in the sky. HIPPARCHUS refuses a pair unless it passes explicit checks, then measures the change and challenges it with other reasonable analysis choices. It does not search for Planet X and has not found one.

## Method in five lines

1. Cutouts of SPHEREx DR1 and QR3 from NASA/IPAC IRSA, with SHA-256 checksums, and a per-epoch record of the detector, the wavelength at the star and the flag planes.
2. A pair is used only if both exposures are on the same detector, the wavelength at the star differs by at most half a channel, and neither has a flagged or saturated pixel in the aperture.
3. Aperture photometry with a sky annulus, zodiacal light removed, with formal errors from the variance plane.
4. A 5σ rule on the formal error, plus a calibration floor measured from control stars: a central and a conservative value (2.3% and 10.0%).
5. Self-challenge: the result is repeated with other apertures, sky annuli, masks, calibration choices and wavelength rules, and each pair is dropped in turn. The fraction of settings in which a claim holds is reported.

## Results (all from stored evidence in `submission/evidence/`)

| Target | Epochs | Usable | Valid pairs | Outcome |
|---|---|---|---|---|
| RW Aurigae | 56 | 18 | 8 | changed, up to ×2.56 at 0.76 µm |
| WISE 0855 | 45 | 37 | 27 | no significant change (largest 1.93σ) |
| Barnard's Star | 58 | 0 | 0 | refused: flagged pixels on the star in every epoch |

RW Aurigae, the 8 valid pairs at 5σ: 8 of 8 on the statistical error, 7 of 8 with the central floor (2.3%), 2 of 8 with the conservative floor (10.0%). The floor rests on only six control ratios and is poorly constrained. The claim "RW Aur brightened by at least ×1.5 at 5σ in some pair" holds in 24 of 24 settings; "brighter in every valid pair" holds in 18 of 24.

## Limits we know about

- The calibration floor has N = 6 control ratios, all from one field: poorly constrained, labelled EXPERIMENTAL.
- On a held-out benchmark fixed in advance, 3 of 3 known variables were found, but 2 of 4 stable stars were also flagged: the formal errors miss a calibration systematic.
- RW Aurigae is a multiple system; the brightening cannot be assigned to one component.
- No independent photometry (for example AAVSO or ASAS-SN) has been compared with these epochs yet.
- A live analysis on the free server is capped at 30 epochs, so it can show fewer valid pairs than the published all-epoch result.
- Everything here is described in `docs/LIMITATIONS.md` and in the technical report AETHENOVA-TR-2026-01.

## Three questions we would like you to answer

1. Is a floor from six control ratios a defensible way to express a calibration systematic, or would you require more independent stars before using it at all?
2. Is "at most half a channel" the right wavelength-match rule for a linear variable filter, or would you use a different criterion for comparing two epochs?
3. Which independent data would you accept as a check of the RW Aurigae brightening, and what agreement would you call a pass?

## Links

- Live app: <https://huggingface.co/spaces/evantampa129/hipparchus>
- Judge Mode (static, stored results): <https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/>
- Code, evidence and reports: <https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026>
- Answers, corrections and criticism, please: **[FORM LINK]**

Independent project, not endorsed by NASA. Data: SPHEREx via NASA/IPAC IRSA. Thank you for your time. [YOUR NAME], Team AETHENOVA.
