# WISE / NEOWISE positions of WISE 0855: result

Criterion: [PREREGISTRATION.md](PREREGISTRATION.md), committed before the first query. Nothing in it was changed afterwards.
Numbers: [result.json](result.json). Rerun without a network: `python backend/scripts/neowise_positions.py`.

**Barnard's Star was dropped.** AllWISE gives W1 = 4.36 and W2 = 3.66 mag, far past the saturation onset (8.0 and 7.0).

**WISE 0855: consistency check, partly circular; it met the criterion.** This is not a confirmation of the motion. 252 single-exposure detections in 21 visits over about 10 years.

| | this check | published | difference |
|---|---|---|---|
| pmRA (arcsec/yr) | -8.128 +/- 0.010 | -8.1237 +/- 0.0013 | 0.4 sigma |
| pmDec (arcsec/yr) | 0.658 +/- 0.013 | 0.6732 +/- 0.0013 | 1.1 sigma |

The same selection on four tracks shifted by 30 arcsec found 7, 2, 7 and 4 detections (criterion: under 25 on average).

![Two panels. Left or top: the 21 visit positions follow the published track of WISE 0855 westward across about 80 arcsec.
Right or bottom: after the published motion is removed, the positions swing east and west once a year by about 0.4 arcsec,
in step with the published parallax.](figure_wide.png)

Narrow layout: [figure_phone.png](figure_phone.png). The same numbers as a table: the `visits` list in [result.json](result.json).

## What this does and does not show

- Detections were kept only within 3 arcsec of the predicted track, so the agreement is pulled toward the published value.
  It shows the archive positions are consistent with that motion. It is not an independent discovery or measurement of it.
- The parallax was fixed at the published value, not fitted.
- It does not use SPHEREx and says nothing about the accuracy of the SPHEREx motion fit or of any brightness verdict.
- Some visits sit more than 2 sigma from the track; all were kept.

Data: AllWISE (table allwise_p3as_psd) and NEOWISE-R single exposures (neowiser_p1bs_psd), served by IRSA. This uses data
products of WISE and NEOWISE, projects of JPL/Caltech and the University of Arizona funded by NASA.
