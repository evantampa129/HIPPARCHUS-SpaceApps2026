# Synthetic mover injection: result

All movers are SYNTHETIC, injected into real stored SPHEREx frames. Finder: `mover_search.search` unchanged.
Plan: PLAN.md. Deviation and rerun: AMENDMENT.md. Numbers: results.json (run 2, 897 s).

## Question
Completeness and false-track rate of the finder as shipped.

## Method
6 within-days sequences passed the inclusion rule (1 of the RW Aur field, 5 of the WISE 0855 field), 29 x 29 pixel frames (about 3 arcmin), app flag mask.
1800 trials (6 sequences x 5 S/N x 4 speeds x 15), one mover each; 1071 were geometrically eligible (in the field in at least 3 visits).
Nulls: 100 frame-time permutations and 50 Gaussian-noise runs per sequence. Intervals are Wilson 95% and ignore clustering by sequence.

## Pass marks
| Mark | Result | k/n | 95% interval | Verdict |
|---|---|---|---|---|
| C1: completeness, S/N 12 and 25, >= 0.80 | 0.728 | 313/430 | 0.684-0.768 | FAIL |
| C2: completeness, S/N 8, >= 0.50 | 0.624 | 133/213 | 0.558-0.687 | pass |
| F1: permuted runs with a track, <= 0.05 | 0.005 | 3/600 | 0.002-0.015 | pass (weak, see limits) |
| F2: noise-only runs with a track, <= 0.01 | 0.000 | 0/300 | 0.000-0.013 | pass on the point estimate; interval reaches above the mark |
| F3: injection trials with a spurious track, <= 0.10 | 0.005 | 5/1071 | 0.002-0.011 | pass |

## Completeness by per-frame S/N and speed (recovered/eligible)
| S/N | 1.5-4 "/h | 4-12 | 12-40 | 40-120 | all |
|---|---|---|---|---|---|
| 4 | 0/90 | 0/75 | 0/48 | none eligible | 0.000 (0/213) |
| 6 | 21/90 | 9/75 | 6/50 | none eligible | 0.167 (36/215) |
| 8 | 63/90 | 45/75 | 25/48 | none eligible | 0.624 (133/213) |
| 12 | 71/90 | 46/75 | 28/49 | none eligible | 0.678 (145/214) |
| 25 | 71/90 | 62/75 | 35/51 | none eligible | 0.778 (168/216) |

All eligible trials, all S/N: 0.450 (482/1071).
Completeness is conditional on eligibility. Over all random draws the eligible fraction was 0.10-0.79 for 1.5-4 "/h, 0-0.45 for 4-12, 0-0.016 for 12-40
and 0 for 40-120 (no eligible mover in 2000 draws in any trial). The 40-120 "/h part of the shipped speed range is therefore UNTESTED, and
in these 3-arcmin sequences practically unreachable.

## Per sequence
| Field | Start MJD | Span h | Usable frames / visits | Completeness, all | S/N 12+25 | Permuted runs with a track |
|---|---|---|---|---|---|---|
| RW Aur | 60919.42 | 63.6 | 11 / 6 | 0.12 (27/225) | 0.30 | 3/100 |
| WISE 0855 | 60989.30 | 16.3 | 6 / 3 | 0.56 (84/150) | 0.92 | 0/100 |
| WISE 0855 | 60993.51 | 9.7 | 6 / 3 | 0.52 (118/225) | 0.74 | 0/100 |
| WISE 0855 | 61151.20 | 53.8 | 10 / 3 | 0.68 (51/75) | 0.93 | 0/100 |
| WISE 0855 | 61156.09 | 9.8 | 5 / 3 | 0.50 (113/225) | 0.83 | 0/100 |
| WISE 0855 | 61168.99 | 50.7 | 5 / 5 | 0.52 (89/171) | 0.87 | 0/100 |

The RW Aur sequence (bright central star, 74 detections, 72 of them static) is far worse than the others and drives the C1 failure (post hoc, not a pass mark: without it S/N 12+25 gives 286/340 = 0.84).
The cause was not investigated. All 5 spurious injection trials are also from it. No sequence had a track without injection.

## Frames the shipped path refuses (found while building the sequences)
`Epoch.usable` rejects a frame when pixels at the field centre are flagged, and `search()` drops it even though a mover elsewhere could be measured.
- Barnard's Star field: 0 of 58 frames usable (OVERFLOW on 56), so the search cannot run there at all.
- RW Aur field: 18 of 56 usable.
- Kleopatra example: 5 of 7 usable (2 rejected for OUTLIER), leaving 2 visits.

## Real asteroid (secondary, single case)
Kleopatra example through the shipped `search()`: 5 usable frames, 2 visits, 15 detections, **0 tracks**. The asteroid is not recovered; at least 3 visits are needed.
The app's example button uses a different loader (mover_example.py) that keeps OUTLIER pixels, so it does not show what the field search does on these frames.

## Limitations
- Injected sources carry no OUTLIER flags. The SPHEREx pipeline flags real movers as OUTLIER and the shipped mask removes those frames or pixels,
  so completeness for real bright movers may be much lower than above (the one Kleopatra case is consistent with this). These numbers are optimistic.
- Gaussian PSF of the same width the finder assumes, no source photon noise, constant flux, no spectral change with detector position, linear motion.
- S/N is the nominal value from the VARIANCE plane; detect() may rescale S/N downwards by the measured noise width.
- Two fields only, one detector each; 5 of 6 sequences are one field with almost no detections (0 to 8). The permutation and spurious-track rates therefore say
  little about crowded fields: only the RW Aur sequence offers material for chance alignments.
- No sequence had a confirmed-empty sky; recovery is scored against injected truth only.
- Run 1 timed out in the evaluator; run 2 is beyond the plan's 30-minute total (AMENDMENT.md). No finder setting or pass mark changed.
- Other files in the repository changed during the session (not by this experiment); mover_search.py, motion.py and quality.py have the same SHA-256 before and after.

## Reproduce
```
cd /home/evantampa129/hipparchus-ultimate-global-audit/experiments/mover_injection
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/home/evantampa129/HIPPARCHUS-next/backend HIPPARCHUS_OFFLINE=1 \
HIPPARCHUS_RUNTIME_MANIFEST_DIR=/tmp/claude-1000/s/476723141970/scratchpad/inj OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
timeout 1800 /home/evantampa129/.venvs/hipparchus-audit/bin/python -u run_injection.py
```
This overwrites results.json and checkpoint.jsonl.
