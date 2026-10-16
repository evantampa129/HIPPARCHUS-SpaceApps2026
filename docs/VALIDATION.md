# Validation measurements

### Who produced and checked these results

The validation results below were first obtained by people outside the development team. Members of an amateur astronomy group in Corinthia, including Spyros Sverkounos, a physicist with an MSc in astrophysics, together with school students and physics and computer science students of the National and Kapodistrian University of Athens, ran the checks on the preset targets themselves: does the star move, has its brightness changed, and is the change larger than the noise. The team then re-ran every check with scripts, as an independent reproduction. The scripted re-runs, stored in this repository, give the same results, so every number below can be traced twice: once to the people who measured it, and once to code anyone can run again.

Student project, not NASA. These are measurements of how the app behaves. Each card gives the question, why it matters, how it was done, the result, why the result came out that way and what it means for a user. Sample sizes are small and stated; where a result is weak, the card says so. EXPERIMENTAL, not part of the frozen method or the blind test.

## R Draconis
**Question**  Which way did R Dra change on SPHEREx observing dates?

**Why it matters**  Independent observations test whether a change has an astronomical counterpart.

**How**  [ASAS-SN Sky Patrol V3, star 17295172](https://asassn-v3.ifa.hawaii.edu/v3/stars/17295172/lc?format=csv), 0.31″ from the target, release 85548276addd484b, serve db0f41e10a70de2f. Shappee et al. (in prep. and 2014), Kochanek et al. (2017). Converted BJD TDB to approximate UTC using Earth's barycentric position. Matched calendar days to midpoints of all IRSA DR1 and QR3 exposures. Used medians of detected, quality-zero g measurements. See rdra_asassn.csv (including flags) and rdra_dates.csv (including gaps).

**Result**  Fainter by 2.41 mag overall between clean matches. From g 8.69 on 2025-06-02 it faded to 12.13 on 2025-10-19 and 13.35 on 2026-06-07, then brightened 2.25 mag to 11.10 on 2026-07-16. Of 573 exposures on 81 dates, 21 dates had clean matches (93 of 177 optical rows). No clean match at either extreme of the full SPHEREx time span.

**Why this result**  The light curve changes direction. Timing and coverage matter, and bright measurements may suffer saturation. The 21 clean dates all lie between 2025-06-02 and 2026-07-16; none of the SPHEREx dates from 2026-07-17 to 2026-10-28 or before 2025-06-02 has a clean optical match. The stored SPHEREx evidence says every R Dra epoch is saturated or flagged (submission/evidence/target_verdicts.json: not measurable, all 4 stored cutouts fail the quality loader).

**What it means for a user**  SPHEREx gives no measurement for R Dra. ASAS-SN says it faded by 4.66 mag (g 8.69 to 13.35, 2025-06-02 to 2026-06-07), then brightened by 2.25 mag (to 11.10 on 2026-07-16). That neither confirms nor contradicts SPHEREx, because there is no SPHEREx brightness change to compare. It cannot establish an infrared amplitude or validate a refused SPHEREx pair. Short wording for the app and README is in R9_STATEMENT.md.

## P2 · False alarms
**Question**  Does the app call a quiet control Changed or Likely changed?

**Why it matters**  False alerts can mislead users. Refusal also costs them an answer.

**How**  First 3, 2, 2, 3 entries in the four cached Gaia DR3 control lists. G bins 6–8, 8–10, 10–12 and 12–14. RUWE below 1.4, low proper motions, variability flag NOT_AVAILABLE, cross-checked against vari_classifier_result via Gaia TAP. These are presumed stable, with no proof of infrared constancy. Used pipeline.analyze on IRSA SPHEREx D1 with 30 spread epochs each and 0.05° cutouts. Used calibration_floor.annotate and the runVerdict rule, including the control check and the missing-floor exception. See P2.csv and P2_pairs.csv.

**Result**  10 targets, 300 loaded epochs, 75 usable, 36 valid cross-visit comparisons. Zero Changed and zero Likely changed. 3/10 quiet, 7/10 refused. Apparent false alarms 0/3 measurable controls. With three independent controls the exact two-sided 95% upper limit is 70.8%.

**Why this result**  All seven brighter targets had too few clean wavelength-matched observations. All three G 12–14 targets gave comparisons. None reached even the statistical threshold.

**What it means for a user**  No alert on a refused star gives no evidence of stability. A Gaia NOT_AVAILABLE flag or a missing classifier entry does not prove the star is constant. Only three stars gave valid pairs (36 pairs in all, zero alerts), and seven stars were refused, so the 0/3 false-alarm result rests on three independent stars.

## P4 · Injection and recovery
**Question**  How large a brightening can the app recover in an otherwise usable pair?

**Why it matters**  A correct quiet result means little if real changes are missed.

**How**  Three measurable P2 controls plus the next G 10–12 and G 12–14 controls (14 spread epochs each, additional.csv). Selection required usable pairs and did not depend on significance. For every valid pair, independently added a later-epoch empirical PSF at the target, normalized in the native two-pixel aperture to the stated fraction of the earlier measured flux. Used validation.py shot noise and updated variance with the median positive slope at correlation ≥0.5 per host, seed 20261217. No qualifying slope for G 12.085, so its six pairs have no extra noise. Re-ran compare and the app verdict on each individual pair. Counted positive Changed or Likely changed. The 42 zero tests reproduce the unmodified significance. Masks are fixed, so the simulation cannot model newly saturated pixels. See P4.csv.

**Result**  Each column uses the same hosts. The first valid pair per star gives an equal-weight check.

|Added flux|0|5%|10%|20%|30%|100%|
|---|---:|---:|---:|---:|---:|---:|
|First pair per star, n=5|0|0|1|4|4|5|
|G 10–12, 1 star, 3 pairs|0|0|0|3|3|3|
|G 12–14, 4 stars, 39 pairs|0|0|1|21|32|39|
|All 42 pairs|0|0|1|24|35|42|
|Pair rate|0%|0%|2.4%|57.1%|83.3%|100%|
|Of these, Likely changed|0|0|0|1|5|6|

**Why this result**  At a 0.0234 calibration floor, a noiseless 10% increase from a ratio of one reaches only 3.89σ. The one +10% recovery began with a ratio of 1.071. The G 12.085 star missed every +30% trial. The pairs share stars and epochs, so 42 trials do not represent 42 independent stars.

**What it means for a user**  In plain terms: recovery is reliable from about +30% (35 of 42 pairs), about half at +20% (24 of 42) and almost absent below +10% (1 of 42 at +10%, 0 of 42 at +5%). Sample size is 42 pairs per amplitude, but the pairs share five host stars (first valid pair per star gives 0/0/1/4/4/5 of 5), so 42 is not 42 independent stars. A quiet result cannot exclude changes as large as 30%. No G below 10 qualified.

## P7 · Motion validation, partial
**Question**  Can the pipeline measure known motion and distinguish it from chance alignments?

**Why it matters**  A visible track needs independent positional confirmation.

**How**  Refit stored SPHEREx centroids with motion_parallax.py and fixed catalogue parallax. Compare each component at the existing 3σ tolerance. For asteroids use reproduce_motion and reproduce_motion_followup with 20 spread exposures per field, three visits minimum, median offset below 12″ from JPL Horizons as seen from SPHEREx. Eros used stored track members and a new fit. See P7_*.csv.

**Result**  All three stellar fits agree on both axes. Total motion in arcsec/year, measured versus reference, was Barnard 10.29 ±0.26 vs Gaia DR3 10.39 (46 selected), Epsilon Indi B 4.68 ±0.11 vs Chen et al. 4.71 (10), WISE 0855 8.23 ±1.05 vs Kirkpatrick et al. 8.15 (21). Epsilon's Gaia row is a secondary comparison with high RUWE.

|Asteroid|Matched detections / visits|Median offset ″|Vector rate error ″/h|Unmatched tracks|
|---|---:|---:|---:|---:|
|Kleopatra|18 / 7|0.513|0.0157|1|
|Tamriko|13 / 5|0.417|0.0146|2|
|Agnes|17 / 6|0.662|0.0052|2|
|Eros, reproduced|19 / 3|0.707|0.0017|9 stored|

Fresh recovery 3/3 completed fields, five additional tracks in eight candidates. Eros is separate. 1999 FL31 was interrupted and remains unscored. Removing detections within 12″ of the target and shuffling exposure times (ten permutations per field, seed 20261217) gave the following three-visit candidate tracks, no track reached four visits in any permutation.

|Field|Unmatched tracks, real run|Tracks per permutation (10)|Total over 10|
|---|---:|---|---:|
|Agnes|2|0, 3, 0, 1, 1, 1, 2, 2, 0, 2|12|
|Tamriko|2|0, 0, 0, 1, 2, 1, 1, 6, 2, 1|14|
|Kleopatra|1|not run|n/a|

Kleopatra was not shuffled: its 20 cutouts were lost in the workspace switch and re-downloading about 80 MB would have exceeded the new-download allowance of 250 MB. Eros and 1999 FL31 were not shuffled (Eros uses stored tracks; 1999 FL31 was interrupted). See P7_null_641.csv and P7_null_2052.csv.

**Why this result**  Removing annual parallax matters on short stellar baselines. Unrelated points can also form short tracks. Unmatched candidates have not been identified as false.

**What it means for a user**  Compare a track with an ephemeris before interpreting it. A brightness refusal can coexist with measurable motion. Shuffled times produce about as many unmatched short tracks as the real data (Agnes 2 real vs mean 1.2 shuffled; Tamriko 2 real vs mean 1.4 shuffled), so the unmatched real tracks are consistent with chance alignments; that does not prove each one false. Unmatched does not mean false. Sample: 2 fields, 10 permutations each. References for parallax and proper motion are in REFERENCES.md.

## P3 · Same-day variables
**Question**  Do the infrared alert and its direction agree with optical changes?

**Why it matters**  Correct direction is an independent check on a variability claim.

**How**  Gaia DR3 long-period variables with amplitude of at least 1 mag, unique ASAS-SN V3 counterpart within 3″, clean g detections on at least two SPHEREx D1 dates, up to ten coincident D1 exposures per star. Compare daily optical medians with the strongest valid infrared pair (optical delta = later minus earlier g; positive means fainter). See P3.csv, P3_days.csv and P3_pairs.csv. Gaia G (used for the brightness bin) is the mean Gaia magnitude. The ASAS-SN g on the matched days is about 1 to 2 mag fainter for these red variables (g 14.4 to 16.1 on the matched days of the three valid pairs).

**Result**  Ten targets, 99 of 99 requested exposures loaded, 46 usable. Seven refusals. Three targets gave one valid pair each:

|Gaia G|Optical change|Infrared ratio (later/earlier)|App verdict|Direction agrees|
|---|---|---:|---|---|
|13.98|fainter 0.465 mag|0.895 (fainter)|No clear change|yes (no alert)|
|13.89|brighter 0.455 mag|0.810 (fainter)|Likely changed|no|
|13.78|brighter 1.306 mag|0.754 (fainter)|Changed (no control star)|no|

Two of three alerts exist and both disagree in direction with the same-day optical change. Zero of ten targets had an alert whose direction matched. One star had nine epochs available (nine requested).

**Why this result**  Sparse wavelength matches and flagged pixels leave only three of ten targets with any valid pair. A long-period variable can have a different amplitude and phase in the near-infrared than in g, and the two alerts could also reflect calibration or host problems; this test cannot tell which. Sample is small: 3 usable targets, all G 13.8 to 14.0.

**What it means for a user**  Do not read an infrared alert on a variable as confirmed by optical data. In these 3 usable targets, both alerts had the opposite sign to the optical change. These data cannot establish a reliable magnitude interval.

## P5 · Usefulness and correctness by brightness
**Question**  How often does the app give a usable answer, and how often is it right, at each brightness?

**Why it matters**  Users need to know where to trust the result.

**How**  summarize.py combines P2 (10 quiet controls) and P3 (10 variables), binned by mean Gaia G. Useful means at least one valid pair. Correct means "No clear change" for a control, and an alert with the same direction as the optical change for a variable (a variable with no alert, or an alert with the wrong sign, counts as not correct). Percent correct is given per useful target and per attempted target. See P5.csv, P5_targets.csv and P4_rates.csv. The control and variable groups are never pooled in the conclusions below.

**Result**

|Gaia G bin|Group|Targets|Useful|Correct|
|---|---|---:|---:|---:|
|6–8|controls|3|0 (0%)|0|
|8–10|controls|2|0 (0%)|0|
|10–12|controls|2|0 (0%)|0|
|12–14|controls|3|3 (100%)|3 of 3 quiet|
|12–14|variables|9|3 (33%)|0 of 3 (0%)|
|14–16|variables|1|0 (0%)|0|
|All|controls|10|3 (30%)|3 of 3|
|All|variables|10|3 (30%)|0 of 3|

**Why this result**  Every target brighter than G 12 produced no valid pair in the controls (7 of 7 refused), mainly from flagged pixels and wavelength mismatch. Everything usable is at G 12–14 (6 of 12 targets, 50% useful), and variables were only tested at G 12–14 and one at G 14.4. Controls and variables have different epoch caps (30 and 10), and the variable sample is a different kind of target, so rows are not directly comparable.

**What it means for a user**  No reliable magnitude range is established. The only supported statements are: brighter than G 12, no control gave an answer (0 of 7); at G 12–14, controls gave an answer in 3 of 3 and no false alarm; variables gave an answer in 3 of 9 and none of those alerts matched the optical direction. Sample sizes are 3 to 12 per bin, far too small for a range.

## Brightness summary

P2 provided 0/3 useful comparisons at G 6–8, 0/2 at 8–10, 0/2 at 10–12 and 3/3 quiet results at 12–14. The ten completed P3 variables are G 12–14 (nine) and G 14.4 (one); three gave answers and none had an alert whose direction matched optical. The two samples have different epoch caps (30 and 10). No general reliability range is established; see the P5 card.

## Parallax and proper-motion references

Generated from submission/evidence/proper_motion_parallax.json (read only) and P7_stellar.csv. Source strings are copied exactly from the JSON. Proper motions in mas/yr are in the catalogue frame (pmRA includes cos(dec)); fitted values in arcsec/yr are the SPHEREx motion fits with the fixed catalogue parallax removed. Fit errors are 1 sigma.

### Barnard's Star

- Parallax: 546.9759 +/- 0.0401 mas (reliable: True).
- Parallax source: Gaia DR3 4472832130942575872, Gaia DR3 (gaiadr3.gaia_source, queried through the Gaia archive TAP service https://gea.esac.esa.int/tap-server/tap on 2026-12-17), ref_epoch 2016.0; RUWE 1.085
- Catalogue proper motion (Gaia DR3, reliable: True): pmRA cos(dec) = -801.551 +/- 0.032, pmDec = 10362.394 +/- 0.036 mas/yr; total 10.393 arcsec/yr.
  - Source: Gaia DR3 4472832130942575872, Gaia DR3 (gaiadr3.gaia_source, queried through the Gaia archive TAP service https://gea.esac.esa.int/tap-server/tap on 2026-12-17), ref_epoch 2016.0; RUWE 1.085, G 8.19
  - Fitted minus catalogue: E +0.111 (+0.43 sigma), N -0.097 (-0.38 sigma) arcsec/yr; within 3 sigma on both axes: True.
- Fitted (SPHEREx, n=46 centroids, baseline 370 d): mu_E = -0.691 +/- 0.256, mu_N = 10.266 +/- 0.256 arcsec/yr; total 10.29 +/- 0.26 arcsec/yr; parallax removed 0.5470 arcsec; reduced chi2 E/N 15.3/18.1.

### Epsilon Indi B

- Parallax: 274.8431 +/- 0.0956 mas (reliable: True).
- Parallax source: Gaia DR3 6412595290592307840 (epsilon Indi A, the bright primary at the same distance), Gaia DR3 (gaiadr3.gaia_source, queried through the Gaia archive TAP service https://gea.esac.esa.int/tap-server/tap on 2026-12-17), ref_epoch 2016.0; RUWE 1.148, G 4.32. The Gaia DR3 row of epsilon Indi B itself (6412596012146801152) has RUWE 4.30 and a parallax of 270.658 +/- 0.690 mas, so it is not used
- Catalogue proper motion (Gaia DR3 (unreliable: RUWE 4.30, unresolved brown-dwarf binary), reliable: False): pmRA cos(dec) = 3981.977 +/- 0.602, pmDec = -2466.832 +/- 0.626 mas/yr; total 4.684 arcsec/yr.
  - Source: Gaia DR3 6412596012146801152, Gaia DR3 (gaiadr3.gaia_source, queried through the Gaia archive TAP service https://gea.esac.esa.int/tap-server/tap on 2026-12-17), ref_epoch 2016.0; RUWE 4.30, G 18.03
  - Fitted minus catalogue: E -0.050 (-0.45 sigma), N -0.079 (-0.66 sigma) arcsec/yr; within 3 sigma on both axes: True.
- Catalogue proper motion (Chen et al. 2022 (orbit fit of the B system), reliable: True): pmRA cos(dec) = 3987.410 +/- 0.120, pmDec = -2505.350 +/- 0.100 mas/yr; total 4.709 arcsec/yr.
  - Source: Chen, Li, Brandt, Dupuy, Cardoso, McCaughrean 2022, arXiv:2205.08077, Table 4
  - Fitted minus catalogue: E -0.055 (-0.50 sigma), N -0.040 (-0.34 sigma) arcsec/yr; within 3 sigma on both axes: True.
- Fitted (SPHEREx, n=10 centroids, baseline 533 d): mu_E = 3.932 +/- 0.109, mu_N = -2.545 +/- 0.119 arcsec/yr; total 4.68 +/- 0.11 arcsec/yr; parallax removed 0.2748 arcsec; reduced chi2 E/N 7.3/9.4.

### WISE 0855-0714

- Parallax: 439.0000 +/- 2.4000 mas (reliable: True).
- Parallax source: Kirkpatrick et al. 2021, ApJS 253, 7, arXiv:2011.11616, Table 5 (Spitzer astrometry)
- Catalogue proper motion (Kirkpatrick et al. 2021, reliable: True): pmRA cos(dec) = -8123.700 +/- 1.300, pmDec = 673.200 +/- 1.300 mas/yr; total 8.152 arcsec/yr.
  - Source: Kirkpatrick et al. 2021, ApJS 253, 7, arXiv:2011.11616, Table 5
  - Fitted minus catalogue: E -0.015 (-0.01 sigma), N +0.575 (+0.51 sigma) arcsec/yr; within 3 sigma on both axes: True.
- Fitted (SPHEREx, n=21 centroids, baseline 180 d): mu_E = -8.139 +/- 1.052, mu_N = 1.248 +/- 1.125 arcsec/yr; total 8.23 +/- 1.05 arcsec/yr; parallax removed 0.4390 arcsec; reduced chi2 E/N 1.5/1.6.

### Asteroid ephemeris references (P7 fresh recoveries)

Positions from JPL Horizons (observer 500@-163182, the SPHEREx spacecraft). Request URLs from P7_asteroids.csv and P7_Eros_summary.csv:

- Kleopatra (216): https://ssd.jpl.nasa.gov/api/horizons.api?format=json&COMMAND=%27216%3B%27&EPHEM_TYPE=OBSERVER&CENTER=%27500%40-163182%27&TLIST=60843.49784759+60843.49933985+60843.50083209+60843.50232435+60843.97252629+60843.97401854+60843.97551080+60844.10860559+60844.11009784+60844.11159009+60844.11159009+60844.11308236+60844.65207007+60845.87452758+60845.94263830+60845.94414832+60846.62369209+60846.62518435+60846.62667659+60846.62816885&TLIST_TYPE=MJD&TIME_TYPE=UT&QUANTITIES=%271%2C3%2C9%2C20%2C23%27&ANG_FORMAT=DEG&CSV_FORMAT=YES&EXTRA_PREC=YES&OBJ_DATA=NO
- Tamriko (2052): https://ssd.jpl.nasa.gov/api/horizons.api?format=json&COMMAND=%272052%3B%27&EPHEM_TYPE=OBSERVER&CENTER=%27500%40-163182%27&TLIST=60843.49784759+60843.49933985+60843.49933985+60843.50083209+60843.97252629+60843.97401854+60843.97551080+60844.10860559+60844.11009784+60844.11159009+60844.11159009+60844.11308236+60845.87452758+60845.94263830+60845.94414833+60846.62369208+60846.62518435+60846.62667659+60846.62667659+60846.62816885&TLIST_TYPE=MJD&TIME_TYPE=UT&QUANTITIES=%271%2C3%2C9%2C20%2C23%27&ANG_FORMAT=DEG&CSV_FORMAT=YES&EXTRA_PREC=YES&OBJ_DATA=NO
- Agnes (641): https://ssd.jpl.nasa.gov/api/horizons.api?format=json&COMMAND=%27641%3B%27&EPHEM_TYPE=OBSERVER&CENTER=%27500%40-163182%27&TLIST=60843.49784759+60843.49933985+60843.50083209+60843.50232435+60843.50232435+60844.10860560+60844.11009784+60844.11159009+60844.11308236+60844.65207007+60844.65356231+60844.65505458+60844.65654683+60845.94414833+60846.35242172+60846.62369208+60846.62369209+60846.62518435+60846.62667659+60846.62816885&TLIST_TYPE=MJD&TIME_TYPE=UT&QUANTITIES=%271%2C3%2C9%2C20%2C23%27&ANG_FORMAT=DEG&CSV_FORMAT=YES&EXTRA_PREC=YES&OBJ_DATA=NO
- Eros (433): https://ssd.jpl.nasa.gov/api/horizons.api?format=json&COMMAND=%27433%3B%27&EPHEM_TYPE=OBSERVER&CENTER=%27500%40-163182%27&TLIST=60862.62795509+60862.62795510+60862.62944736+60862.62944736+60862.69263724+60862.69263724+60862.69412949+60862.69412949+60862.69562174+60862.69562174+60862.69711400+60862.69711399+60863.30524335+60863.30524335+60863.30673561+60863.30673561+60863.30822787+60863.30822787+60863.30972011+60863.30972011&TLIST_TYPE=MJD&TIME_TYPE=UT&QUANTITIES=%271%2C3%2C9%2C20%2C23%27&ANG_FORMAT=DEG&CSV_FORMAT=YES&EXTRA_PREC=YES&OBJ_DATA=NO

Note: Epsilon Indi B has two proper-motion references. The Gaia DR3 row of the B system is flagged unreliable (RUWE 4.30, unresolved brown-dwarf binary), so the Chen et al. 2022 orbit fit is the primary comparison. Parallax for Epsilon Indi B is taken from the primary epsilon Indi A, not from B's own Gaia row.
