# Zero-point calibration: pre-registration

**Status: reviewed (self-review of the owner's day run). NOT RUN: open points O1 and O2 below need the owner's decision first. Nothing has been downloaded and no data has been looked at for this test.** The method, the data rule, the acceptance criteria and the definition of failure below are fixed when this file is committed. A later commit may add the outcome and a Deviations entry; it may not change a rule.

> **Status note added after the run (the text above and the rules below are unchanged).** The test was run. Attempts and outcomes: (1) 2MASS interpolation on the cached cutouts: no usable star in range, NOT RELIABLE ([`zero_point.json`](../submission/evidence/zero_point.json)). (2) Gaia DR3 XP on the cached cutouts: no usable star ([`zero_point_gaia_xp.json`](../submission/evidence/zero_point_gaia_xp.json)). (3) This pre-registered run ([`zero_point_run.json`](../submission/evidence/zero_point_run.json)): the Gaia band is NOT TESTED (no qualifying sky region); the 2MASS band was tested and is NOT RELIABLE on detectors 2 and 3 (check A3 failed on both, A5 also on detector 3). No zero point is established and no limiting magnitude is given.

## Question

Can the empirical scale of HIPPARCHUS' own aperture photometry (the ratio of what we measure to what a reference catalogue predicts for the same star) be measured reliably, per SPHEREx detector, so that a limiting magnitude can be stated beside the limits in flux-error units? Today none can: the README says no zero point exists.

## What was already tried, and why it failed

Both attempts are stored and unchanged ([`zero_point.json`](../submission/evidence/zero_point.json), [`zero_point_gaia_xp.json`](../submission/evidence/zero_point_gaia_xp.json)).

- **2MASS (J, H, Ks interpolated):** no usable star fell inside the 1.15 to 2.30 µm range where 2MASS can be interpolated. The result was "NOT RELIABLE".
- **Gaia DR3 XP synthetic photometry (0.75 to 0.90 µm):** no usable star either. The usable stars in the cached cutouts were observed at 4.4 to 5.0 µm.

In both cases the stored cutouts held no usable star at the wavelengths the reference covers. This test therefore chooses its exposures by wavelength first.

## Frozen code and settings

- Photometry: `photometry_v2` with the **2-pixel aperture** radius used by the two earlier attempts, the sky annulus and the bad-flag rule of `hipparchus.pipeline` at their defaults. Nothing in `pipeline.py`, `compare.py`, `DETECTION_SIGMA` or any threshold is touched.
- Expected flux and reliability rule: the code of [`zero_point_gaia_xp.py`](../backend/scripts/zero_point_gaia_xp.py) (SHA-256 `6c10643f3872c85bb0cad063f0fc19e8a1f8a5c129a08ad9ed27328fcc0c8b6e`) and [`zero_point_2mass.py`](../backend/scripts/zero_point_2mass.py) (SHA-256 `a5977baaa14d435d8f64af2c09a2d44beea76fcad1d96e19947fc02c8a76b9cb`), run unchanged. If a change is needed to read the new files, it is made in a new script and the old two stay as they are.
- The run script records the SHA-256 of every file under `backend/hipparchus/` and refuses to run on a dirty tree.

## Data rule (written before any listing is read)

1. **Listings only first.** The IRSA SIA listing (DR1 and QR3) is queried for exposures; no cutout is downloaded in this step. The wavelength at a given sky position depends on where the position falls on the detector, so the rule works on the listing's own wavelength information for the position, as the app does.
2. **Reference stars.** Gaia DR3 sources with an XP sampled spectrum, G ≤ 17, not flagged VARIABLE, no other Gaia source with G < 20.5 within 20 arcseconds (the rule of the earlier attempt), for the 0.75 to 0.90 µm band. 2MASS point sources with quality flag "AAA" in J, H and Ks, no 2MASS neighbour within 20 arcseconds, for the 1.15 to 2.30 µm band.
3. **Fields.** Three sky regions at least 10 degrees apart, each chosen as the first one, in order of right ascension from 0 degrees, whose centre has absolute Galactic latitude between 20 and 60 degrees and in which at least 40 reference stars of a band fall in exposures of that band. The first three that qualify are used for each band. Nothing is chosen by hand.
4. **Exposures.** For each field and band, the exposures whose wavelength at the star lies inside the band, at most 12 per field, taken in order of observation start.
5. **Budget.** At most **1.5 GB** of cutouts in total and at most 4 hours of download time, cutouts of 0.05 degrees only. A limit that is reached stops the download; what was measured is published and the stop is recorded. The running total is written to a file beside the results.

## What is measured

For every reference star and exposure with S/N ≥ 10 (S/N = aperture flux / aperture flux error from `photometry_v2`): ratio = measured aperture flux / expected flux, where the expected flux is the reference spectrum or interpolation averaged over the exposure's channel at the star. The ratio folds in the aperture loss, so it is an empirical scale for **our** aperture, not a bare zero point. Per detector and band: median ratio, 1.4826 × MAD scatter, N, the median ratio in the two halves of the wavelength range, and the median ratio in each field.

## Acceptance criteria (fixed now)

A detector's scale is **RELIABLE** only if all of the following hold. The first three are the rule of the two earlier attempts.

- A1: N ≥ 20 star-exposure ratios.
- A2: scatter (1.4826 × MAD of the ratio) ≤ 15%.
- A3: the median ratios of the two halves of the wavelength range (split at the median wavelength, short half ≤ median, long half above it) differ by at most 2 × sem × √2, where sem = 1.25 × scatter / √N (the formula of `zero_point_2mass.py`).
- A4: (largest field median − smallest field median) / the overall median ≤ 0.15.
- A5: the ratio does not trend with star brightness: the ordinary least-squares slope of the ratio against the reference magnitude (Gaia G for the Gaia band, 2MASS H for the 2MASS band), with its 95% interval of ± 1.96 standard errors, includes zero.

## What counts as failure

Any criterion not met for a detector means "NOT RELIABLE" for that detector, and it is published as such. No limiting magnitude is then given for that detector, and nothing in the app, README or Judge Mode changes except a sentence naming the result. A band with fewer than three qualifying fields, or with fewer than 20 star-exposures in total, is "NOT TESTED" and is reported as that. There is no second attempt with changed criteria: a different method is a new pre-registration.

## If it succeeds

This run reports the scale and RELIABLE or NOT RELIABLE per detector, and nothing else. **No limiting magnitude is computed in this run**: a formula for it is not fixed here, and a formula chosen after the numbers would be a free choice. A limiting magnitude needs its own pre-registered formula. The result changes no verdict, no threshold and no frozen file, and is not a calibration of the SPHEREx instrument.

## What this test cannot show

- The scale is for a 2-pixel aperture on point sources, in two bands. It says nothing about extended sources, other apertures or the wavelengths between the bands.
- Reference catalogues have their own errors (Gaia XP synthetic photometry at red wavelengths, 2MASS interpolation between bands); they are part of the scatter and are not separated out.
- A star that varies between the catalogue epoch and the SPHEREx epoch adds scatter; the rule removes only stars flagged variable.

## Open points found in the self-review (not decided here)

- **O1, the wavelength at the star is not in the listing.** The SIA listing gives only the wavelength range of the whole detector; the wavelength at a star's pixel is read from the cutout (the app does the same). Data rule steps 1 and 4 ("listing only first", "exposures whose wavelength at the star lies inside the band") therefore cannot be applied without downloading cutouts, and the budget must count the exposures that turn out to lie outside the band.
- **O2, the fields cannot supply 40 stars with 0.05 degree cutouts.** A 0.05 degree cutout holds a few catalogue stars, and the isolation rule (no Gaia G < 20.5 neighbour within 20 arcseconds) removes most of them. The geometry of a "sky region", the grid of candidate centres and the cutout size are not defined, so the choice of fields is not yet fixed by rule.

The run script that applies the rule is also not yet written; it will be a new script, committed before the run with its SHA-256 recorded in the run log before the first measurement.

## Amendment, before any data were opened

Owner decision: larger cutouts are used (0.25 degrees for the Gaia band; the second amendment below sets 0.80 degrees for the 2MASS band), so that the pre-registered number of stars (at least 40 reference stars per field and band) can be reached.

- **Cutout size.** Data rule step 5 ("cutouts of 0.05 degrees only") is replaced by **cutouts of 0.25 degrees (900 arcseconds) on a side**. Why: a 0.05 degree cutout (180 arcseconds) holds only a few catalogue stars, and the isolation rule removes most of them, so 40 reference stars per field and band cannot be reached. A 0.25 degree cutout is 25 times the area. The size was chosen from the expected density of Gaia stars with G ≤ 17 away from the Galactic plane, which is of the order of 1,000 per square degree, without reading any catalogue row or listing for this test.
- **Size of the files.** The cutouts of the control-star run were 58 by 58 pixels and 4,000,320 bytes each, of which about 3.8 MB is the ePSF table, which does not grow with the cutout. A 0.25 degree cutout is expected to be about 5 MB. This is an expectation, not a measurement; the real size is recorded when the first file arrives.
- **Budget.** The budget of step 5 is unchanged: at most 1.5 GB of cutouts in total and at most 4 hours of download time. It is also kept inside the project cap (5 GB in total, of which 2,878,669,440 bytes were already used before this run). If the estimate made from the listings exceeds what is left, nothing is downloaded and the result is "NOT TESTED".
- **Geometry of a "sky region" (not defined in the first text, open point O2; fixed here before any data are opened).** A sky region is the 0.25 degree square cutout around a candidate centre. Candidate centres are visited in this order: right ascension 0, 5, 10, ... 355 degrees; for each right ascension, declination -85, -80, ... +85 degrees, upward. A centre qualifies when its absolute Galactic latitude is between 20 and 60 degrees, it is at least 10 degrees from every region already chosen, and the Gaia DR3 catalogue (or 2MASS, for the second band) lists at least 40 reference stars of that band inside the square after the isolation rule. This counts catalogue stars, not exposures; the wavelength at a star is not known before a cutout is read (open point O1), so the number of star-exposures that really fall inside a band is only counted afterwards, against criterion A1 and the budget, and exposures that turn out to lie outside the band are counted in the budget and are not used in the measurement.
- **Nothing else changes.** The photometry, the aperture, the reference code, the exposure rule (at most 12 per field in order of observation start), the measured quantities, criteria A1 to A5, the meaning of failure and "NOT TESTED", and the statement that no limiting magnitude is computed are exactly as written above.

### Second amendment, still before any data were opened: the 2MASS band needs a larger cutout

The first amendment sized the cutout from the density of Gaia stars. The 2MASS band (1.15 to 2.30 µm) uses only stars with J < 13, quality "AAA" in J, H and Ks and no neighbour within 20 arcseconds, which are about a hundred per square degree or fewer away from the Galactic plane. A 0.25 degree square (0.0625 square degrees) therefore cannot hold 40 of them. This is known from the general density of the 2MASS catalogue, not from any row read for this test. The cutout of the **2MASS band is 0.80 degrees (2,880 arcseconds) on a side** (0.64 square degrees, which holds 40 such stars in a typical field); the cutout of the Gaia band stays at 0.25 degrees. The sky region of the 2MASS band is the 0.80 degree square, with the same order of candidate centres, the same latitude rule and the same 10 degree separation. The service allows cutouts up to 7,200 arcseconds on a side (IRSA cutout service documentation), so both sizes are allowed. The expected size of a 0.80 degree cutout file is about 7 MB (the ePSF table of about 3.8 MB does not grow). Nothing else changes: the budget of 1.5 GB, the cap, the criteria and the rule that a band with fewer than three qualifying fields is "NOT TESTED" stand as written.

## Disclosure

The two earlier attempts and their stored results were read before writing this file. No listing, cutout or catalogue row for this test has been read.

## Deviations

- **A first run of the region selection was stopped for speed and its result was not used.** The selection stage of the run script read the catalogue counts one candidate at a time (about 25 seconds each). After 31 candidates of the Gaia band (right ascension 0 to 10 degrees, 9 to 20 isolated reference stars each, none reaching 40) it was stopped by hand and restarted with the same candidate order, the same rules and the same thresholds, reading four counts at a time. No rule, size or threshold was changed, no cutout was downloaded and no measurement was made. The counts of the stopped run are not used to choose anything.
- **The selection stage was sped up and made to repeat after a server error; no rule changed.** Catalogue counts were read six at a time instead of one at a time, replayed in the written order, and a query that failed with a server error (HTTP 503) was repeated after a wait; one run ended on such an error and was started again from the beginning. The candidate order, the isolation rule, the 40-star threshold and the three-region rule are those written above.
- **No maximum number of candidate regions is fixed in this text (a gap of the pre-registration).** None was invented: the Gaia band read the whole written grid (1,404 candidate regions with the latitude rule applied) and no region reached 40 isolated reference stars (the most was 28), so the Gaia band is NOT TESTED and nothing was downloaded for it. The 2MASS band qualified at its first three candidate centres.
- **The size estimate and the cap.** The estimate for the three 2MASS regions was 799.2 MB expected and 4.49 GB if every listed exposure on an overlapping detector were downloaded; the run takes at most 12 exposures per field and stops at 1.5 GB, so it could not pass the 2.12 GB left in the project cap. 418,098,240 bytes were downloaded (59 files, the SHA-256 of each is in `zero_point_run_files.json`), which brings the project total to 3,296,767,680 bytes.

## Outcome

The run was made once, exactly as written above and in its two amendments. The Gaia band is NOT TESTED (no region with 40 isolated reference stars). The 2MASS band was tested on three fields (36 exposures kept, 2,648 star-exposures at S/N 10 or more): both detectors are NOT RELIABLE. Detector 2: scatter 3.7%, median ratio 1.001, A1, A2, A4 and A5 passed, A3 failed (median ratios of the short and long half 0.984 and 1.014). Detector 3: scatter 3.9%, median ratio 0.984, A1, A2 and A4 passed, A3 and A5 failed. Per this text no limiting magnitude is given, no scale is claimed, and no verdict, threshold or frozen file changes. The numbers are in `submission/evidence/zero_point_run.json`.
