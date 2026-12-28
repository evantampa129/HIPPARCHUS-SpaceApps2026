# Moving-object finder v2: result

All injected movers are SYNTHETIC. Preregistration: PREREGISTRATION.md (SHA-256 a04d543b...97ccdf), sample rule: SAMPLE_RULE.md.
One validation run on synthetic sources (2026-12-27/28, 7604 s). All preregistered hashes still matched after the run. No tuning after it.

## Verdict
`mover_stack` 2.0 passes all five original pass marks under both the old and the new definition of usable frame and eligible trial.
The shipped finder (v1) fails C1 and C2 on the same validation trials. The result holds for synthetic sources in this sample (below);
it is not a measured completeness for real asteroids.

**Then, on real asteroids (2026-12-28): FAILED.** The locked known-asteroid test (`known_asteroids/RESULT.md`): time-shuffled runs
gave a track in 188 of 1650 (limit 0.05), and 6 of 33 targets had a track matching no listed object (limit 0.10). Read every pass
on synthetic sources below together with this.

## Why v1 failed (development data, the six old sequences, the same 1071 trials)
Each miss is assigned to the first stage that loses it (causes.py, causes_dev.json).

| Misses | flagged pixels at the source in too many visits | below the 5 sigma per-frame detection | removed as static | linking |
|---|---|---|---|---|
| S/N 12+25 (117) | 71 (61%) | 22 (19%) | 24 (21%) | 0 |
| S/N 8 (80) | 31 (39%) | 48 (60%) | 1 | 0 |
| S/N 4+6 (392) | 123 (31%) | 267 (68%) | 2 | 0 |

Misses of eligible trials: 117 of 430 (S/N 12+25), 80 of 213 (S/N 8), 392 of 428 (S/N 4+6), recounted from causes_dev.json.

- RW Aur (bright static sources): 63 of its 90 bright trials were missed (21 flags, 22 detection, 20 static). It gives 20 of the 24 static removals.
- Flags: OUTLIER is 439 of 816 masked pixels (54%) in the WISE development frames; in RW Aur it is 35 of 545 (HALO and CROSSTALK dominate) (flags_dev.py).
- Field-centre gate (`Epoch.usable`): usable frames are Barnard 0/58 (OVERFLOW on 56), RW Aur 18/56, WISE 37/45, Kleopatra 5/7. Confirmed.
- OUTLIER on a real mover: Kleopatra has OUTLIER within one pixel of the Horizons position in 5 of 7 frames; two frames are rejected for it, leaving 2 visits.
  The old injections carried no such flags, so this cause had no share in the old 0.728.

## What v2 does
Static reference from other visits subtracted; PSF matched filter on a sub-pixel grid with noise inflated on bright static sky; trial linear
trajectories from weak peak pairs; signal summed along each; thresholds on combined S/N, leave-strongest-visit-out S/N and flux agreement between
visits. Per-pixel masks only (no field-centre gate); OUTLIER not masked. No machine learning, no catalogue.

## Validation on synthetic sources
22 sequences, 398 cutouts (1.58 GB) at 11 ecliptic positions, none used in development (see Corrections). 4300 injection trials, 3021 eligible; 1760 null runs.
Wilson 95% intervals; they ignore clustering by sequence, so they are too narrow.

### Old definition (21 sequences; v1-usable frames define eligibility; 1444 eligible)
| Mark | v1 (shipped) | v2 (all frames) | v2use (v1-usable frames only) |
|---|---|---|---|
| C1 S/N 12+25, >= 0.80 | 0.720 (417/579) [0.682, 0.755] FAIL | 0.981 (568/579) [0.966, 0.989] pass | 0.964 (558/579) [0.945, 0.976] pass |
| C2 S/N 8, >= 0.50 | 0.476 (137/288) [0.419, 0.533] FAIL | 0.965 (278/288) [0.937, 0.981] pass | 0.944 (272/288) [0.912, 0.966] pass |
| F1 permuted, <= 0.05 | 0.005 (5/1050) [0.002, 0.011] pass | 0.005 (5/1050) [0.002, 0.011] pass | 0.009 (10/1050) [0.005, 0.017] pass |
| F2 noise only, <= 0.01 | 0.000 (0/630) [0.000, 0.006] pass | 0.000 (0/630) [0.000, 0.006] pass | 0.000 (0/630) [0.000, 0.006] pass |
| F3 spurious, <= 0.10 | 0.016 (23/1444) [0.011, 0.024] pass | 0.030 (43/1444) [0.022, 0.040] pass | 0.023 (33/1444) [0.016, 0.032] pass |

### New definition (22 sequences; all frames define eligibility; 1577 eligible)
| Mark | v1 (shipped) | v2 |
|---|---|---|
| C1 | 0.527 (334/634) [0.488, 0.565] FAIL | 0.965 (612/634) [0.948, 0.977] pass |
| C2 | 0.359 (112/312) [0.308, 0.414] FAIL | 0.913 (285/312) [0.877, 0.940] pass |
| F1 | 0.004 (5/1100) [0.002, 0.011] pass | 0.004 (5/1100) [0.002, 0.011] pass |
| F2 | 0.000 (0/660) [0.000, 0.006] pass | 0.000 (0/660) [0.000, 0.006] pass |
| F3 | 0.017 (27/1577) [0.012, 0.025] pass | 0.024 (37/1577) [0.017, 0.032] pass |

Paired, S/N 12+25: old definition, v2 only 152, v1 only 1, both 416, neither 10; new definition, v2 only 280, v1 only 2, both 332, neither 20.

### Completeness by per-frame S/N
| S/N | 4 | 6 | 8 | 12 | 25 |
|---|---|---|---|---|---|
| v1, old | 0.004 | 0.135 | 0.476 | 0.695 | 0.746 |
| v2, old | 0.737 | 0.920 | 0.965 | 0.973 | 0.990 |
| v1, new | 0.000 | 0.122 | 0.359 | 0.495 | 0.558 |
| v2, new | 0.695 | 0.853 | 0.914 | 0.956 | 0.975 |

Within 6 arcsec instead of 12, v2 loses at most 0.021.

### Worst case with OUTLIER flags on the mover (no pass mark)
v1 recovers 0 of all eligible trials when every frame carries the flag. This is an extreme case, not an estimate for real objects.
v2 does not read that plane, so its numbers are unchanged.

### Sequences
v2 S/N 12+25 by sequence: median 1.00, lowest 0.77 (old) and 0.69 (new), both L285_D4; that one is below 0.80.

### Depth (POST HOC, posthoc_depth.py), S/N 12+25 by visits that see the mover
| Visits | v1 old | v2 old | v1 new | v2 new |
|---|---|---|---|---|
| 3 | 0.630 | 0.976 (n=246) | 0.315 | 0.950 (n=337) |
| 4 | 0.644 | 0.977 (n=177) | 0.631 | 0.965 (n=141) |
| 5+ | 0.949 | 0.994 (n=156) | 0.891 | 1.000 (n=156) |

### Real known asteroids (no pass mark, 0.2 deg cutouts, rule fixed beforehand)
| Asteroid | Frames / v1-usable / visits | v1 | v2 |
|---|---|---|---|
| (514), D3, 2025-10-10 | 10 / 9 / 3 | not recovered (3 tracks, none on it) | recovered, median 0.86 arcsec, 2 tracks |
| (518), D3, 2025-10-30 | 16 / 12 / 4 | recovered, 0.47 arcsec, 3 tracks | recovered, 0.49 arcsec, 1 track |

The other returned tracks (v1: 5, v2: 1) were not identified. Two objects, probably bright: this shows the pipeline works on real data, not how often.
On the 22 uninjected validation sequences neither finder returned a track, so there was nothing to send to JPL sb_ident.

## Not shown / limitations
- Completeness for real faint objects. Injections use a Gaussian PSF of the width v2's matched filter assumes, constant flux, straight motion and
  no source photon noise. This favours a matched filter; the real undersampled SPHEREx PSF and real colour changes will lower the numbers.
- The flux-agreement test allows 30% variation between visits plus noise. Objects that vary more (rotation, wavelength) may be rejected. Not tested.
- Validation sequences were chosen for the most visits (8 to 20 frames, mostly 18 to 20; 7 to 9 visits), deeper than the old ones (5 to 11 frames,
  3 to 6 visits). The development run of v2 gave C1 0.81 to 0.86, far nearer the mark than validation. The margin should not be assumed on short sequences.
- Completeness is conditional on eligibility. At 40-120 arcsec/h only 72 of 525 (old) and 95 of 550 (new) draws were eligible in 3-arcmin cutouts.
- Settings (thresholds, flux test) were chosen on development data, including Kleopatra and the old sequences.
- One set of positions, one cutout size for the pass marks, one instrument. Runtime is roughly seconds per 29x29 search, slower than v1; not benchmarked.
- v2 is not wired into the app or API.

## Deviations
- A network outage made the first cutout download lose four sequences. The same chosen files were requested again before preregistration
  (fetch_attempt1.log, validation_manifest_attempt1.json). Nothing had been searched.
- The asteroid fetch first counted network errors as "did not qualify" (numbers 506-512). It was stopped and repeated from 506 with retries
  (fetch_ast_attempt1.log).
- No evaluator or finder change after preregistration.

## Corrections
- An earlier version of this file said 12 ecliptic positions. The sample rule lists 12, but the 22 sequences come from 11: the last
  position (longitude 345 deg) had qualifying exposures and was left out by the rule's 400-cutout limit (fetch.log, 398 used).
  PREREGISTRATION.md carries the same wrong count and is left unchanged, because its hash is the record. No result or mark changes.

## Added after the run
- CRITERIA.md: one table per pass mark, with intervals that resample whole positions (cluster_bootstrap.py, POST HOC).
- KNOWN_ASTEROID_TEST_PLAN.md: a test on real known asteroids. Run once on 2026-12-28: failed (known_asteroids/RESULT.md).

## Reproduce
```
cd /home/evantampa129/hipparchus-ultimate-global-audit/experiments/mover_v2; . ./env.sh
$PY evaluate.py validation validation.json --trials 5 --perm 50 --noise 30 --procs 2   # overwrites validation.json
$PY summarize.py validation.json summary.json
HIPPARCHUS_OFFLINE=0 $PY asteroid_check.py validation.json; $PY posthoc_depth.py
```
