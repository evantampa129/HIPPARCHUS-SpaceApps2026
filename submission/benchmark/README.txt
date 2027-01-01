# Benchmark and follow-up experiments

The original 32-object benchmark is recorded in `manifest.json` and `results.json`.
`pairs.json` contains the compact measurements for the archive-scored stable
controls and known variables. `stats.json` reports a secondary analysis of
those pairs. It uses the originally published detection rule and resamples
whole objects because pairs can share exposures.

With the backend installed, run these commands from `backend/`.

| Command | Purpose |
|---|---|
| `python scripts/run_benchmark.py --only rw_aur` | Run a subset without overwriting the published results. Add `--online` to retrieve missing archive data. |
| `python scripts/benchmark_stats.py` | Rebuild the published statistics offline using the checked-in pair measurements. |
| `python scripts/benchmark_stats.py --export-cached-pairs /tmp/benchmark-pairs.json` | Export the matching pair measurements from retained local archive results and check that they reproduce the secondary statistics. |
| `python scripts/reproduce_native_injections.py` | Repeat the simulated injections on one checked-in real RW Aur pair. The injection happens on the later native pixel grid before the production reprojection and measurement. |
| `python scripts/run_calibration_followup.py --online` | Acquire and measure the new D1 standards and nonlinearity challenge from the fixed follow-up manifest. Omit `--online` to score only fully cached targets. |
| `python scripts/diagnose_stable_false_alarms.py` | Rebuild `stable_false_alarm_diagnostics.json` (P177D and G191-B2B tests, floor sweep) from retained results and cutouts. |
| `python scripts/run_injection_completeness.py` | Rebuild `injection_completeness.json`: SIMULATED completeness over 100 real D1 pairs and the real-data null. |
| `python scripts/diagnose_reprojection_bias.py` | Rebuild `reprojection_bias.json`: role-swap test of the stable-pair flux bias, production versus native-grid photometry. |
| `python scripts/diagnose_aperture_errors.py` | Rebuild `aperture_error_blank_sky.json`: quoted aperture error against the real scatter on blank sky, in cutouts of at least 60 px and at least 15 px from the target. |
| `python scripts/diagnose_field_sources.py` | Rebuild `field_source_diagnosis.json`: why field stars on the injection grid reach abs(z) >= 5 (wavelength, brightness, and post hoc the offset from the aperture centre, also per unique position). |
| `python scripts/audit_release_mixing.py` | Rebuild `release_mixing.json`: DR1-QR3 against DR1-DR1 pairs of stable stars, within stars and on matched baselines. Post hoc. |
| `python scripts/diagnose_pixel_area.py` | Rebuild `pixel_area_native.json`: pixel-area correction of native photometry against its acceptance test (failed). |
| `python scripts/audit_cadence.py` | Rebuild `cadence_audit.json`: visits and the longest same-wavelength series per object. |
| `python scripts/diagnose_native_v2.py` | Rebuild `native_photometry_v2.json`: native-grid photometry v2 (centroid, exact aperture overlap, clipped sky) against production and v1 (failed). |
| `python scripts/diagnose_field_recentred.py` | Rebuild `field_recentred.json`: field-star false alarms with re-centred apertures (post hoc, inconclusive). |
| `python scripts/run_epsf_matched_snr.py` | Rebuild `injection_epsf_matched_snr.json`: the ePSF comparison at an equal expected S/N, with a convention control (about 12 min). |
| `python scripts/build_gaia_field_star_dataset.py` | Rebuild `field_star_gaia_dataset.json`: Gaia-defined isolated field stars in the large cutouts (selection only, needs network on the first run). |
| `python scripts/run_epsf_injection.py` | Rebuild `injection_epsf.json`: SIMULATED completeness with the SPHEREx ePSF and source shot noise on the published 100 pairs (about 11 min). |
| `python scripts/reproduce_track_false_alarm.py` | Repeat the visit-shuffle pilot using the checksum-verified cached Kleopatra cutouts. |

The calibration protocol fits only the fit stars. It requires at least five
eligible stars on each side, at least three positive high-S/N pairs per star,
and disjoint fit and holdout exposures. The saturation challenge requires an
explicit aperture flag for overflow or nonlinearity and refusal of the pairs.
The follow-up is scoped to D1. Any change to the science rule would also need
a fresh variable-star sample to measure its effect on sensitivity. The
recorded connectivity probe returned incomplete downloads or DNS failures
for all three sampled targets, so it provides no science score.

## Calibration-aware uncertainty (v2), fixed 23 Nov 2026 before the follow-up report was read

Diagnostics on the frozen benchmark, descriptive only:

- The retired 12.5% field-star floor (historical, not a current value) comes from `robustness.systematic_floor()` on the RW Aur
  field. Many of its per-pair ensemble medians rest on a single field star,
  so the noise of faint field stars is counted as calibration error.
- After a smooth quadratic fit of log flux against log wavelength, each
  exposure of the five well-sampled stable stars (P330E, P177D, G191-B2B,
  GD 71, GD 153; 283 exposures) scatters by 1.8 to 2.5%. The formal error is
  about 0.9%.
- Two explanations were tested and rejected:
  - Spectral slope across the wavelength offset within a pair. A colour
    correction leaves P177D at 1 flagged pair and moves G191-B2B from 3 to 4.
  - Sub-pixel phase of the source. The pooled correlation with distance from
    the pixel centre is 0.00 (n = 283).
- Common mode is untestable with these cutouts: the median number of usable
  field stars per pair is 0 (maximum 3). This means insufficient evidence,
  not that a calibration change has been ruled out.
- None of six pair-quality metrics separates the 5 flagged pairs from the
  other 376 after the Bonferroni correction (smallest p = 0.023, background
  change, against 0.0083).
- Formal errors are wrong in both directions. They are too small for P177D
  and G191-B2B (0.9% against about 2% scatter) and too large for P330E (3.8%
  against 2.1%). A floor that only adds error cannot fix the second case.
- A sweep over floor values on the held-out pairs shows that any floor from
  1.5% to 4% gives 0/248 stable pairs flagged and 3/3 variables detected.
  At 5% and above DG Tau is lost. The sweep uses held-out data, so it is
  **not** used to choose a value.

Rule fixed in advance:

1. The floor is the value `run_calibration_followup.py` fits on the
   follow-up **fit** stars only (median |z| = 0.6745).
2. Coverage is checked on the follow-up **holdout** stars. The floor passes
   if their median |z| lies between 0.55 and 0.80 and at most 1% of their
   pairs reach |z| >= 5.
3. Only then is the floor applied to the frozen held-out pairs, as method C
   next to A (formal errors) and B (the retired 12.5% floor of the first submission, historical). The detection threshold
   stays |significance| >= 5. The published results stay unchanged and the
   comparison is reported as secondary.
4. If acquisition fails or the coverage check fails, v2 is reported as not
   validated.

The gate is coded as `coverage_gate()` in `run_calibration_followup.py`.
It was coded and tested before the follow-up report contained a floor or
any holdout z value. That is a local record: the follow-up measurement files
already existed when the protocol and the gate reached the private remote
together (push event 2026-11-23T11:23:39Z; this event is not in the public repository's activity log). The stop rule that ended the test
(five holdout stars, disjoint exposures) was pushed earlier, at 10:52:55Z
(commit 150016b), before the acquisition started. Like the fit, it gives each holdout star one vote: the statistic is the
median over stars of each star's median |z|. The 1% tail limit applies to all
holdout pairs pooled. Per-star values are reported next to it. Method C scales
the floor by the mean pair flux, as the fit does (`floor_sig_mean` in
`benchmark_stats.py`). Method B keeps its published scaling by the earlier
flux. Commit dates in this repository are set by a local hook and do not
show when the work happened. Only the push events above are external records.

## Follow-up outcome (23 Nov 2026): v2 not validated

`calibration_followup_result.json` is the follow-up report as written by
`run_calibration_followup.py`.

- The acquisition finished with all targets live.
- All five fit stars were measured, with 14 to 1361 eligible pairs each.
- Only three of the five holdout stars could be used. The archive returned
  no D1 exposures for CALSPEC 1743045 or CALSPEC 1757132.
- The fit and holdout stars also share 40 exposures, because they lie in the
  same deep field.

The pre-registered rule needs five holdout stars and disjoint exposures. The
script therefore stopped before fitting a floor. Under rule 4 above, v2 is
**not validated**. The floor was not fitted, the coverage gate was not
evaluated, and method C was not run on the held-out pairs. The published
results are unchanged.

A valid test needs more holdout standards in fields away from the fit stars.
We did not loosen the rule after seeing the outcome.

The saturation challenge passed. 48 of the 51 BD+29 2091 exposures carry an
explicit nonlinearity or overflow flag, and no pair was scored.

## Reprojection bias (measured 23 Nov 2026)

On the well-sampled stable stars the later epoch comes out fainter: the median
ratio - 1 is between -0.2% and -1.5% per star. `reprojection_bias.json` runs
the production comparison twice, once in each direction. A real change of the
star would flip sign when the epochs are swapped. Four of the five stars stay
negative (-0.6% to -1.9%), and GD 71 goes to +0.2%. So most of the deficit
comes from interpolating whichever epoch is resampled, not from the stars.
The size varies by star and direction, so it is not one constant 1%. This
agrees with the 98.8–99.1% recovery of injected flux, which has no noise term.

The experimental `native_photometry()` maps the target through the two WCSs
and measures each epoch on its own pixels. Its per-star medians are -0.6% to
+0.5%, and it flags 3 stable pairs where production flags 5. It does not yet
meet our acceptance test: per-star |median| below 0.3% and a robust z spread
no worse than production. It has no centroiding and uses whole-pixel
apertures on undersampled pixels. It stays EXPERIMENTAL, and production is
unchanged. All five stars include held-out data, so these numbers are
descriptive only.

## Completeness over many pairs (SIMULATED injections, measured 23 Nov 2026)

`injection_completeness.json` (schema 2) repeats the native injection on 100
real D1 pairs, 20 per stable star (seed 20261123).

The main curve uses only empty-sky positions: |S/N| < 3 in both epochs and an
uninjected |z| below 5, which leaves 575 positions per level. The injected
S/N is in units of the formal comparison error, not a calibrated depth.
Completeness for the |significance| >= 5 rule:

| Formal S/N | Recovered |
|---|---|
| 4 | 6.6% |
| 5 | 38% |
| 6 | 94% |
| 7 | 99.5% |
| 8 and above | 100% |

Per-star counts are in the file. The Wilson intervals treat positions as
independent, and the pair bootstrap ignores exposures shared between pairs, so
both understate the uncertainty. The curve over all positions, field stars
included, is kept as `completeness_all_positions`.

The null at the same positions before injection is real data.

- **Empty sky** (|S/N| < 3 in both epochs, 575 positions): no position reaches
  |z| >= 3. The robust spread is 0.37 and the SD 0.65, so on empty sky the
  formal errors are larger than the scatter they describe.
- **Field sources** (62 positions with earlier-epoch S/N >= 5): 22 positions
  reach |z| >= 5. The grid offsets are fixed relative to the target, so these
  are a few field stars measured in many pairs, not 62 independent sources.
  - One possible cause, not yet tested: the wavelength check runs only at the
    target, and SPHEREx wavelength varies across the detector.
  - This does not affect the benchmark targets. It matters for any search
    across the whole field, moving objects included.

Limitations:

- The injected profile is a Gaussian, not the ePSF.
- No shot noise is added, so the 99.2% flux recovery spread reflects pixel
  phase only.
- Both are tested in `injection_epsf.json` (below); this curve is unchanged.
- The study covers D1 only, on five fields.

## Injection pilot

What the injection pilot does and does not measure (checked 23 Nov 2026): the
injected flux comes back at 98.8% of nominal at every position and S/N level,
so reprojection and aperture photometry lose about 1.2% of a point source.
Every injection reuses the same pair, so the same noise realisation sits under
all of them. The recovered fractions per S/N level therefore reflect the
baseline significance at those ten positions rather than a completeness. A
completeness curve needs many independent pairs or noise realisations.

The asteroid estimator compares each candidate against the strongest result
in each control field using the production linker settings. Supply
`--controls /path/to/fields.json` with a list of field records containing
`id` and the equal-length arrays `mjd`, `xi`, `eta`, `error`, and `epoch`.
Use MJD for time and arcseconds for positions and their errors. Control fields
need comparable cadence, area and detection density and independent exposures.
The checked-in shuffle pilot reuses one field. With 19 shuffles its smallest
resolvable exceedance estimate is 1/20.

The scripts write rerun outputs under `data/cache/` by default. The current
science rule and the original benchmark remain the reference for published claims.

## ePSF and shot noise in the injections (SIMULATED, 24 Nov 2026)

`injection_epsf.json` reruns the injections on the same 100 pairs and seed,
on 424 empty-sky positions thinned so that no exposure and grid cell repeats.
Completeness for |significance| >= 5:

| Injected profile | S/N 5 | S/N 6 | S/N 7 |
|---|---|---|---|
| Gaussian | 39.4% | 94.6% | 99.5% |
| ePSF | 39.4% | 94.3% | 99.3% |
| ePSF, shot noise in image | 39.4% | 93.4% | 98.6% |
| ePSF, shot noise in image and variance | 35.6% | 91.5% | 98.6% |

At S/N 5 the last variant is 3.8 points lower than the Gaussian on the same
positions (star bootstrap -6.4 to -0.6). This difference comes from the S/N
convention, not from the ePSF: the injected amplitude is set from the error
before injection, and the source shot variance then raises the error in the
detection statistic by a median 1.1% (0.04 to 3.6% by position). A reviewer
rescaled the amplitude to an expected S/N of 5.00 under the updated variance
and found -0.2 points (-3.1 to +2.7), which is no effect; that rerun is in the
reviewer's scratch, not in the JSON. Other limits (details in
`interpretation_after_review`):

- All variants share the flux inside the r = 2 px aperture. The ePSF holds
  0.974 of its flux there, the Gaussian 0.999, so the ePSF source has about
  2.5% more total flux at the same formal S/N.
- Completeness at S/N 5 sits on the threshold and counts positions with a
  positive baseline noise term. A 1% change of amplitude moves it by 6 to 15
  points. A curve shift is the defined quantity; this table is not.
- The star bootstrap has five clusters and under-covers. The five per-star
  differences are -5.3, -5.4, +2.0, -8.1 and -4.2 points (t interval -8.9 to
  +0.5), so zero is not excluded.
- Thinning removes repeats of an (exposure, 5 px cell) key; 38 of 424 positions
  still have a neighbour in the same exposure closer than 4 px.
- Distance and sky-brightness trends follow the baseline noise of the
  positions and also appear with the Gaussian. Distance bins are terciles.
- The shot-noise slope is the median over 44 files; the fit rejected 40 of 84,
  33 for too few unflagged pixels. It is the same without that cut. The ePSF
  table is 6.6 px wide, so wings in the annulus are not tested.

### Matched expected S/N (version 2, `injection_epsf_matched_snr.json`)

`run_epsf_matched_snr.py` sets the aperture flux from the error the comparison
uses after the shot variance is added, so the S/N label is the expected S/N
(achieved 4.998 to 5.001 at label 5). Same 100 pairs, same shot-noise slope and
the same 424 positions as version 1, deterministic seeds. Each profile is run
with and without shot noise. Questions, written in the script before the run:

- **Q1, profile effect** (ePSF minus Gaussian, both with shot noise): -0.5
  points at S/N 5 (exposure bootstrap -3.8 to +3.1) and -1.7 points at S/N 6
  (-3.8 to +0.5). The effect needs the exposure bootstrap, the star bootstrap
  and the t interval over five stars to exclude zero at both levels. At S/N 6
  the star bootstrap and t interval exclude zero, the exposure bootstrap does
  not, and at S/N 5 none do, so it is **not supported**.
- **Q2, convention control** (Gaussian with minus without shot noise): +2.4 points
  at S/N 5 (-0.5 to +5.2) and 0.0 at S/N 6. It passes.
- **Q3, S/N at 50% completeness:** Gaussian 5.19, ePSF with shot noise 5.17;
  difference -0.02 (-0.07 to +0.02).

Completeness at expected S/N 5 / 6 / 7: Gaussian 39.4 / 94.6 / 99.5%, ePSF
without shot noise 39.4 / 94.3 / 99.3%, Gaussian with shot noise 41.7 / 94.6 /
99.8%, ePSF with shot noise 41.3 / 92.9 / 99.5%. The ePSF keeps 0.974 of its
flux in the aperture, the Gaussian 0.9995; at equal total flux instead of equal
aperture flux the ePSF curve would move by a factor 1.026 in S/N (derived, not
simulated).

What this does and does not show (independent review of 24 Nov 2026):

- The label is the expected S/N on the native grid, 4.998 to 5.001 by
  construction. After reprojection and the whole-pixel aperture the pipeline
  measures about 0.99 of it (reviewer: 0.9918 for the Gaussian, 0.9902 for the
  ePSF), so the effective S/N at label 5 is about 4.96. Completeness at
  label 5 moves by 6 to 15 points per 1% of amplitude.
- The design has low power. At S/N 5 the t interval over five stars is +-7.3
  points and about 10 points would be detectable at 80% power; the exposure
  bootstrap is +-3.5 points. Each profile draws its own noise, so the paired
  difference is dominated by noise draws. No profile effect of that size is
  detected. This is not a demonstration that there is none: the continuous
  statistic shows a 0.17% lower recovered flux for the ePSF, and the -1.7
  points at S/N 6 are not excluded.
- The agreement with the reviewer's rescaled rerun (-0.2 points, -3.1 to +2.7)
  is not numerical: the like-for-like contrast there is ePSF with shot noise
  minus Gaussian without, +1.9 points here.
- Five stars, D1 only, Gaussian shot noise with one slope for all files, and
  an ePSF table that does not reach the sky annulus. `injection_epsf.json`
  is unchanged.

## Native-grid photometry v2 (24 Nov 2026): failed

`native_photometry_v2.json`. v2 adds a Gaussian centroid, exact sub-pixel
aperture weights and a clipped, neighbour-masked sky. Against the same
acceptance test as v1 it fails on all five stars: the median is within 0.3%
on three, and the z spread is larger than production's on all five. Its flux
ratios scatter as little as v1's; its formal errors are 1.2 to 3.2 times
smaller than that scatter, which inflates z. Centroiding moves the target by
0.03 to 0.05 px and does not reduce the scatter. The width of the centroid
Gaussian was fixed at 0.5 px after the first run, in which a free width hit
its 0.4 px bound (the core is 0.35 to 0.39 px); 0.37 and 0.7 px give the same
verdict. The test compares z spreads with production, whose P330E error is
over-estimated by unclipped annulus variance; we note this and keep the test.

## Field stars with re-centred apertures (24 Nov 2026): not answerable

`field_recentred.json` re-centres the aperture on the field stars that reach
|z| >= 5 on the injection grid. The result is inconclusive and the design
cannot answer the question. A fixed grid pixel is a different place on the
sky in pairs with different pointings, so the 14 "positions" are 10 sky
sources; re-centring changes the flux in the aperture by x0.06 to x28; and only
2 positions are free of neighbours. A test needs catalogue-defined isolated
field stars, one unit per source.

## Performance of the comparison (24 Nov 2026)

On real stable-star epochs (p330e: 85 epochs, 3570 pairs, 144 compatible), the
pair filter `compatibility()` costs 9.7 microseconds per pair, 34 ms in total,
and 4% of the pairs are compatible. `compare()` on a compatible pair took 19.7 ms,
of which 87% was inside `reproject_interp` (three calls per pair) and 91% of
that inside the WCS pixel-to-pixel transform, which is identical in the three
calls. `compare.reproject_epoch` stacks the three arrays and reprojects once:
9.0 ms per pair, 2.19 times faster (median of 5 interleaved runs over 60 pairs).
The outputs are bit-identical on 150 real pairs and on synthetic cases with
NaN, flagged pixels and a shifted footprint, and `reprojection_bias.json` is
reproduced exactly (49 values). Indexing the pairs by detector and wavelength
would save at most the 34 ms of the filter. The calibration split search now
uses a subset-sum (G groups, N stars: O(G*N)), checked against exhaustive search
on 1500 random cases.
