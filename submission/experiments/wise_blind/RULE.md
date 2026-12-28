# WISE 0855 without its known track: rule, written before the run

Question: does the motion of WISE 0855 come out of the stored cutouts if no predicted position is used?

- Input: every stored detector-6 cutout centred on 133.76, -7.2424. The centre itself was chosen from the known object, so this is blind
  to the track inside the cutout, not to the field.
- Detection: `motion.detect` at 5 sigma over the whole cutout, the pipeline's flag mask. No position is preferred.
- Groups: epochs split at the largest gap in time (two groups). In each group, detections closer than 4 arcsec are one source; a source
  needs at least 3 detections; its position is the median.
- Match: each source of the first group with the nearest source of the second within 15 arcsec.
- A source moves if its displacement exceeds 3 times the combined standard error of the two median positions and exceeds 2 arcsec.
- **Recovered** only if exactly one moving source exists, it lies within 10 arcsec of the cutout centre, and its yearly rate is within
  2 standard errors of 8.1 arcsec per year (Luhman 2014, doi:10.1088/2041-8205/786/2/L18). Anything else is **not recovered**.
- Run once. No setting is changed after seeing the result. One object gives no general accuracy.
