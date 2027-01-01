# WISE / NEOWISE positions: criterion written before any position was fetched

Scope: positions only. No brightness verdict, no new detection claim, no change to any published result or threshold.
Status when this file was written: no AllWISE or NEOWISE row had been requested for either target.

## Step 1. Is Barnard's Star usable?

Take the brightest (in W2) AllWISE source within 60 arcsec of (RA 269.450, Dec +4.720). Barnard is **not usable** if either holds:

- saturated: w1mpro < 8.0 or w2mpro < 7.0 (the onset of saturation given in the NEOWISE Explanatory Supplement, section II.1.c.iv.a);
- blended: another AllWISE source lies within 8 arcsec of it.

If it is usable, apply step 2 to it. If not, apply step 2 to WISE 0855 and report why Barnard was dropped.

## Step 2. The measurement (WISE 0855)

Published reference (Kirkpatrick et al. 2021, ApJS 253, 7, arXiv:2011.11616): RA 133.780984, Dec -7.243932 at MJD 57633.39;
pmRA = -8123.7 +/- 1.3 mas/yr (includes cos Dec), pmDec = 673.2 +/- 1.3 mas/yr, parallax 439.0 +/- 2.4 mas.

Selection of NEOWISE single-exposure detections (table neowiser_p1bs_psd):

- within 3 arcsec of the position predicted from the reference at the time of the exposure, parallax included;
- qual_frame > 0, saa_sep > 0, W2 entry of cc_flags = "0", W2 entry of moon_masked = "0", nb = 1;
- a finite W2 magnitude, sigra and sigdec.

Detections separated by less than 30 days form one visit. A visit counts if it has at least 3 detections; its position is the
inverse-variance weighted mean. Fit: hipparchus.motion_parallax.fit_motion with the parallax fixed at the published value.

**Pass**, all of:

1. at least 8 counted visits (otherwise the result is "not measurable");
2. pmRA and pmDec each within 3 sigma of the published value (compare_catalogue);
3. chance matches: the same selection run on tracks shifted 30 arcsec north, south, east and west finds, on average, fewer than
   10 percent as many detections as on the real track.

The radius, cuts and limits above are not changed after the data are seen. A failure is reported as a failure.

## Limit known in advance

Keeping only detections near the predicted track pulls the result toward the published motion. A pass shows that the archive
positions are consistent with that motion. It is not an independent discovery of it, and it does not test the SPHEREx pipeline.
