# Mover injection experiment: plan (written before any finder run)

All injected sources are SYNTHETIC.

## Question
Completeness and false-track rate of `hipparchus.mover_search.search` exactly as shipped (no parameter change), on real stored SPHEREx frames with synthetic movers added.

## Code under test
HIPPARCHUS-next at HEAD 9fd2048 with its working tree (SHA-256: mover_search.py 0bbcc351..., motion.py a3f38f3f..., quality.py 029193c5...). Read only.
The whole of `search()` is called: detect, flag_static, link, max 10 tracks. Frames are loaded with `quality.load(path, obs_id, field_ra, field_dec)`
with its default mask (OUTLIER masked), as the app does. `HIPPARCHUS_OFFLINE=1`.

## Data and inclusion rule (mechanical)
- Only the files listed in deploy/cutouts_manifest.json (public presets), read from the stored cache. No calibration, holdout or blind-test data.
- Group by field (cutout URL centre), sort by time, split where the gap is more than 2 days.
- Keep a sequence if its USABLE frames (Epoch.usable) cover at least 3 visits (motion.visits, 0.5 h gap). All such sequences are used.
- Known before the run: only frame times, shapes and detector numbers (no detection or linking has been run).

## Injection
- One synthetic mover per trial, one full `search()` per trial.
- Gaussian with the header PSF_FWHM (`motion.inject_point_source`), amplitude from `motion.amplitude_for_snr` so that each usable frame has the stated
  nominal matched-filter S/N computed from its VARIANCE plane. No source photon noise; flags unchanged; constant flux; straight line at constant rate.
- Per-frame S/N: 4, 6, 8, 12, 25.
- Speed bins (arcsec/h), log-uniform inside the bin: [1.5,4), [4,12), [12,40), [40,120].
- Draw: anchor = random usable frame; position uniform in that frame (3 px from the edges); position angle uniform. Redraw until ELIGIBLE: the source lies
  at least 3 px inside usable frames of at least 3 distinct visits. Up to 2000 draws; if none is eligible the trial is recorded as "not geometrically possible".
  The acceptance fraction is reported.
- 15 trials per (sequence, S/N, speed bin).

## Definitions
- Recovered: some returned track whose fitted position, over its frames marked detected, has median separation from the injected truth at most 12 arcsec
  and whose detected frames within 12 arcsec of truth cover at least 3 visits.
- Completeness = recovered / eligible trials, with Wilson 95% interval. Pooled intervals ignore clustering by sequence; per-sequence range is also reported.
- Baseline tracks: tracks returned on the uninjected sequence (unverified: real movers or false).
- Spurious track in an injection trial: a returned track that does not match the injection and does not match any baseline track
  (match = median separation at most 12 arcsec over the shared detected frames, at least 2 shared).

## Null tests
- N1 time permutation: 100 random permutations of the frame times among the usable frames of each sequence (seeded), no injection. Count runs with >= 1 track.
- N2 noise only: 50 runs per sequence of Gaussian noise drawn from each VARIANCE plane (real mask and WCS, no sources).
- Sequences that hold a known real mover (the Kleopatra example) are reported separately as well as in the pool.

## Secondary, real data
Kleopatra example through the shipped `search()` (OUTLIER masked): does any track lie within 12 arcsec (median) of the stored Horizons positions? Single case, no pass mark.

## Pass marks (fixed; judged on the point estimate, interval also reported)
- C1: completeness, S/N 12 and 25 pooled, all speed bins: >= 0.80
- C2: completeness, S/N 8, all speed bins: >= 0.50
- F1: N1 fraction of runs with >= 1 track, pooled over sequences: <= 0.05
- F2: N2 fraction of runs with >= 1 track, pooled: <= 0.01
- F3: fraction of injection trials with >= 1 spurious track, pooled: <= 0.10

## Seeds
numpy default_rng([20261227, arm, sequence_index, snr_index, speed_index]); arm 1 = injection, 2 = permutation, 3 = noise (indices 0 where unused).

## Rules
One run. No change to the finder or to the marks after results. An evaluator bug may be fixed and must be recorded in RESULT.md.
Parallel over 4 processes; if total computing would exceed 30 minutes the run is stopped and that is reported.
