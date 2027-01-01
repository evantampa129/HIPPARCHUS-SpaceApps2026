# HIPPARCHUS for an astronomer: one page

Placeholders to fill before sending: **[FORM LINK]** and **[YOUR NAME]**.

## The question

Can two SPHEREx exposures of the same star be compared at all, and if they can, did the star change? SPHEREx uses linear variable filters, so the wavelength at the star differs from visit to visit; saturated or flagged pixels, the zodiacal light and the calibration add differences that are not in the sky. HIPPARCHUS refuses a pair unless it passes explicit checks, then measures the change and challenges it with other reasonable analysis choices. It does not search for Planet X and has not found one.

## Method in five lines

1. Cutouts of SPHEREx DR1 and QR3 from NASA/IPAC IRSA, with SHA-256 checksums, and a per-epoch record of the detector, the wavelength at the star and the flag planes.
2. A pair is used only if both exposures are on the same detector, the wavelength at the star differs by at most half a channel, and neither has a flagged or saturated pixel in the aperture.
3. Aperture photometry with a sky annulus, zodiacal light removed, with formal errors from the variance plane.
4. A 5σ rule on the formal error, plus a calibration floor measured from control stars: a central and a conservative value (2.3% and 10.0%). EXPERIMENTAL: a later run on 24 control stars measured a pooled floor of 3.1% (68% interval 3.0% to 3.3%), beside the published 2.3%; no verdict changed ([`control_floor.json`](../submission/evidence/control_floor.json)). All 24 stars occupy one 1.1° patch. The estimate cannot represent the whole sky.
5. Self-challenge: the result is repeated with other apertures, sky annuli, masks, calibration choices and wavelength rules, and each pair is dropped in turn. The fraction of settings in which a claim holds is reported.

## Results (all from stored evidence in `submission/evidence/`)

| Target | Epochs | Usable | Valid pairs | Outcome |
|---|---|---|---|---|
| RW Aurigae | 56 | 18 | 8 | likely changed, not confirmed (a control star differs by 14% ± 9%), up to ×2.56 at 0.76 µm |
| WISE 0855 | 45 | 37 | 27 | no clear change (largest 1.93σ) |
| Barnard's Star | 58 | 0 | 0 | refused: flagged pixels on the star in every epoch |

RW Aurigae, the 8 valid pairs at 5σ: 8 of 8 on the statistical error, 7 of 8 with the central floor (2.3%), 2 of 8 with the conservative floor (10.0%). The floor rests on only six control ratios and is poorly constrained. The claim "RW Aur brightened by at least ×1.5 at 5σ in some pair" holds in 24 of 24 settings; "brighter in every valid pair" holds in 18 of 24.

## Limits we know about

- The calibration floor has N = 6 control ratios, all from one field: poorly constrained, labelled EXPERIMENTAL.
- On a held-out benchmark fixed in advance, 3 of 3 known variables were found, but 2 of 4 stable stars were also flagged: the formal errors miss a calibration systematic.
- RW Aurigae is a multiple system; the brightening cannot be assigned to one component.
- One independent check exists and is EXPERIMENTAL: ASAS-SN g-band photometry within ±10 days of the three SPHEREx epoch groups also brightens (about ×1.34 from September 2025 to March 2026, then about ×1.98 from September 2025 to September 2026), and the rule fixed before the data were seen calls this consistent. It confirms direction and order of magnitude only (another band, an 8″ pixel with both stars and 57% neighbour light) and does not test the 5σ rule.
- The three cases open at once from the baked image; any other target downloads its cutouts (about 7 minutes for a large one) and its live analysis is capped at 30 epochs, so it can show fewer valid pairs than the published all-epoch result.
- Everything here is described in `docs/LIMITATIONS.md` and in the technical report AETHENOVA-TR-2026-01.

## Three questions we would like you to answer

1. Is a floor from six control ratios a defensible way to express a calibration systematic, or would you require more independent stars before using it at all?
2. Is "at most half a channel" the right wavelength-match rule for a linear variable filter, or would you use a different criterion for comparing two epochs?
3. The ASAS-SN check confirms only direction and order of magnitude. Which further independent data would you accept as a check of the RW Aurigae brightening, and what agreement would you call a pass?

## How to look at it in the app (two minutes)

Open the live app (link below). The Home page has three cards; press **Open the case →** on **A young star that likely brightened** (RW Aurigae): a split view of the two exposures with the measurement aperture, and one number with its sentence. Press **Science view** for the trust map (all 1,540 pairs of the 56 epochs: 8 compared, 1,532 refused, each with its reason on hover), the wavelength and flux charts, the error-model table and the evidence and LaTeX links. The card **Why we say no** (Barnard's Star) shows a refusal.

![The RW Aurigae result](img/tester/02_rw_aur_result.png)
![The trust map of RW Aurigae](img/tester/04_trust_map.png)

## Links

- Live app: <https://evantampa129-hipparchus.hf.space>
- Judge Mode (static, stored results): <https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/>
- Code, evidence and reports: <https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026>
- Answers, corrections and criticism, please: **[FORM LINK]**

Independent project, not endorsed by NASA. Data: SPHEREx via NASA/IPAC IRSA. Thank you for your time. [YOUR NAME], Team AETHENOVA.
