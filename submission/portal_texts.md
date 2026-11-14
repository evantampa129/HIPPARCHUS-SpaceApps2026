# Space Apps 2026 — portal submission texts (HIPPARCHUS, Team AETHENOVA)

Copy each block into the matching field. Check each field's character limit in the portal.

These are the texts as submitted on 15 Nov 2026 (test counts and the single-pair injection result are from that version).
After the hackathon we changed only the ePSF wording, the Planet X paragraphs and the AI-use section. Later results are in the README
section "What was submitted and what came later".

---

## Project name

HIPPARCHUS

## Team name

AETHENOVA

## Challenge

Planet X and SPHEREx

---

## High-level project summary

HIPPARCHUS answers a simple question with real NASA SPHEREx data: has this star really changed? It finds every
SPHEREx exposure of a position in the NASA/IPAC IRSA archive, checks each one (wavelength at the star, saturation and
quality flags, noise), compares only pairs that are truly comparable, measures the change with formal and systematic
errors, and then tries to break its own result. When a comparison cannot be trusted, it refuses and says why. On three
real targets it measured RW Aurigae 2.56× brighter in a year (371 days; likely, not confirmed, because a comparison star differs by 14% ± 9%, so a calibration shift cannot be ruled out), refused Barnard's Star (saturated in all 58 epochs) and
found no clear change in WISE 0855−0714. We also validated a moving-object search on known asteroids (Kleopatra, Tamriko, Eros and Agnes in two tests), matching JPL Horizons to 0.15–0.18″ for
(216) Kleopatra. That search looks for main-belt speeds. A distant planet would move far more slowly and leave the
small cutouts between visits, so it is not tested. HIPPARCHUS has not found Planet X.

---

## Link to project demo (video / slides)

- 29-second film: https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#film
- Seven-slide presentation (PDF): https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/presentation/HIPPARCHUS_AETHENOVA_FINAL.pdf

## Link to final project

https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/

## Link to code repository

https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026

---

## Detailed project description

**What it does.** SPHEREx maps the whole sky every six months in 102 infrared colours, which makes it a natural place
to look for things that change or move, out to a distant planet. But two SPHEREx images of the same star are rarely
directly comparable: the linear variable filters put the star at a different wavelength in each visit, bright stars
saturate, and zodiacal light changes with the season. Subtract two images naively and you get "variability" that is
only the instrument. HIPPARCHUS checks first, measures second, and then challenges its own result.

**How it works (Observe → Verify → Challenge → Explain).**
1. *Observe:* live IRSA SIA v2 search of SPHEREx DR1 and QR3; small server-side cutouts; a SHA-256 checksum for every
   archive answer and cutout.
2. *Verify:* for each epoch we subtract the zodiacal model, read the wavelength at the star, check 18 flag planes and the
   variance. Two epochs are compared only if they come from the same detector and differ by at most half a channel in
   wavelength; otherwise the pair is refused with a reason.
3. *Challenge:* the measurement is repeated with other apertures, sky annuli, masks, calibrations and wavelength rules,
   and with each pair left out (a "stability fingerprint"). A second measurement fits the SPHEREx effective PSF
   to the native pixels (experimental). It uses the same pixels, so it checks the method but is not independent evidence.
4. *Explain:* each result comes with formal and systematic errors, refusal reasons, and an evidence file that rebuilds
   it and links every number back to its cutout checksum and dataset DOI.

**Results on real data.**
- RW Aurigae: likely 2.56× brighter in a year (371 days) at 0.76 µm, not confirmed: a comparison star differs by 14% ± 9%; 8 of 1540 pairs pass the checks; 175σ statistical, 25.7σ with the central
  calibration floor (2.3%) and 6.1σ with the conservative one (10.0%; N=6, poorly constrained); "≥1.5× at ≥5σ" holds in 25/25 analysis settings. RW Aur is a known variable young binary
  that SPHEREx does not resolve, so this is a measurement, not a discovery.
- Barnard's Star: comparison refused; 0 of 58 epochs usable because of saturation flags on the star.
- WISE 0855−0714: no clear change (27 valid pairs, largest 1.9σ); too faint to prove it is constant.

**Validation.** Blank-sky null tests (scatter 0.91, ideal 1); SIMULATED injection-recovery (44% at S/N 5, 99% at S/N 7);
control stars stay within ×0.86–1.07; SIMBAD and Gaia DR3 position matches. IRSA's own Source Discovery Tool, run
unmodified on the same exposures, gives RW Aur fluxes within 0.02% of ours and the same verdict on all 8 pairs, and
IRSA's Moving Object Search Tool lists 36 Kleopatra images, all among the 38 exposures of our blind search, and 31 of those 36 carry our own measurement; the other 2 exposures are not on its list and we did not measure them, because the asteroid is too close to the edge of the detector there. Our pairing rule was also checked
against the spectral response it stands for. 183 automated tests (159 for the pipeline, most on real SPHEREx cutouts, and 24 for the animated scenes).

**What we found about the data.** Our audit against the official SPHEREx CWAVE/CBAND calibration showed that astropy
applies the celestial SIP distortion to the spectral lookup table, shifting wavelengths by up to 18 nm. We proved the
cause on 280 cutouts and added a corrected mode; no published conclusion changes. We also found that the SPHEREx
pipeline flags a moving asteroid as OUTLIER in 35 of 38 exposures, so static-star masks erase it.

**Moving objects, and what this means for Planet X.** A distant planet would appear as a source that moves between
epochs. As a first check of the machinery we validated a blind moving-object search on the known asteroid (216) Kleopatra in 38 real SPHEREx exposures:
it was linked across 7 visits, and its positions match JPL Horizons computed from SPHEREx's own orbit to 0.15″/0.18″
rms; the fitted rates agree within 0.8σ. The same search, run blind, also found two more known asteroids: the fainter
(2052) Tamriko (0.54″/0.56″ rms, at the field-star measurement floor) and the fast near-Earth asteroid (433) Eros
(about 72″/h, 0.15″/0.20″ rms). SIMULATED movers at S/N ≥ 7 are recovered in 75–100% of trials. A second candidate
track in the Kleopatra field turned out to be two faint static stars and a detector hit, and we added a vetting step
that catches this. The search looks for asteroid speeds (at least 1.5″/h). A planet a few hundred AU away moves far more slowly
and leaves our small cutouts between visits, so this work does not test the Planet X hypothesis. HIPPARCHUS has not
found Planet X, and we do not claim it.

**Benefits.** Anyone can ask SPHEREx whether a star changed and get an answer that respects the instrument, or a clear
refusal with reasons. Every number is reproducible from public data.

**Reproducibility.** Each published case has a downloadable bundle (evidence, every cutout URL with its SHA-256,
settings, environment and a stand-alone checker), a one-page report and a notebook. Experimental work that did not pass
its pre-set rule (PSF-matched/ZOGY subtraction, a joint fit of RW Aur A and B, which SPHEREx cannot separate) is
documented and not used for any result.

**Tools.** Python (Astropy, NumPy, SciPy, reproject, astroquery, Matplotlib), FastAPI, React/TypeScript/Vite, Aladin
Lite, Manim, LaTeX, python-pptx, Remotion and FFmpeg for the film. MIT licence.

---

## Use of Artificial Intelligence (AI)

We used generative AI tools (called Super Intelligence, SI, in the 2026 Space Apps rules, which ask every team to
describe how it used them). The use was as follows:

- **Images.** The HIPPARCHUS and AETHENOVA logos are AI-generated. The app and Judge Mode say so once, in the
  footer credits ("Logos are AI-generated."). No NASA insignia appears with them.
- **Video.** An AI coding assistant helped write the Remotion code that assembles the film. The footage is real screen
  recordings of the app and real SPHEREx images. Illustration scenes are labelled. The audio is synthesised with
  FFmpeg from sine tones and noise. There is no AI-generated voice, music or video footage.
- **Code.** An AI coding assistant helped write, refactor and comment code, tests and build scripts. It was also
  consulted on specific techniques, for example WCS mapping, Wilson intervals and bootstraps.
- **Science.** AI was used to brainstorm, to weigh methodological alternatives, to review methods and check
  references, and to draft text for the README, report and slides.

AI did not produce any measurement and did not validate the science. Every number comes from running our code on real
SPHEREx images. The validation consists of the automated tests, the null tests, the SIMULATED injection-recovery tests,
the stability checks and the pre-registered benchmark, all run on our machines. An AI review agent also audited the
methods. We treated its findings as suggestions and checked each one by rerunning the code before acting on it. We
reviewed and ran all code before using it, and we are responsible for every claim.

---

## NASA data

- SPHEREx DR1 Spectral Images, NASA/IPAC Infrared Science Archive (IRSA), doi:10.26131/IRSA678
- SPHEREx Quick Release QR3 Spectral Images, NASA/IPAC IRSA, doi:10.26131/IRSA662
- SPHEREx Spectral WCS calibration (CWAVE/CBAND), cal-swcs-v5-2026-191, via IRSA
- JPL Horizons ephemerides (observer: SPHEREx) and JPL Small-Body Identification API
- AllWISE and 2MASS catalogues (via IRSA/VizieR), used only to identify static sources

## Space agency partner and other data

- ESA Gaia DR3 (Gaia Collaboration 2023, doi:10.1051/0004-6361/202243940), used only to check positions and identify
  field stars
- SIMBAD (CDS, Strasbourg), used only for target identification

## References

- Doré et al. 2014, Cosmology with the SPHEREx All-Sky Spectral Survey, arXiv:1412.4872
- Hui et al. 2026, Spectral Response of SPHEREx, ApJS, doi:10.3847/1538-4365/ae522c
- Zackay, Ofek & Gal-Yam 2016, Proper Image Subtraction, doi:10.3847/0004-637X/830/1/27
- Rodriguez et al. 2013, RW Aur A occultation, doi:10.1088/0004-6256/146/5/112
- Luhman 2014, WISE 0855−0714, doi:10.1088/2041-8205/786/2/L18
- Trujillo & Sheppard 2014, doi:10.1038/nature13156; Batygin & Brown 2016, doi:10.3847/0004-6256/151/2/22
- Astropy Collaboration 2013/2018/2022; NumPy (Harris et al. 2020); SciPy (Virtanen et al. 2020)
- IRSA SPHEREx archive documentation and tutorials: https://caltech-ipac.github.io/spherex-archive-documentation/
- Full bibliography: report/HIPPARCHUS_AETHENOVA_REFERENCES.bib in the repository

## Tags

#SPHEREx #PlanetX #infrared #variability #timedomain #asteroids #reproducibility #openscience #astropy
