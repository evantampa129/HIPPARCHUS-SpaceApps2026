# Performance

Measured on the development machine (4 cores), offline, from the cached cutouts in `data/cache`. Medians of three runs. No network was used.

## Backend test suite (F1)

| Run | Wall time |
|---|---|
| Before: `pytest backend/tests` (one process) | 1181 s (19 min 41 s) |
| After: `pytest -n 4 --dist loadfile backend/tests` | 645 s (10 min 45 s) |

CI runs the same command with `-n auto --dist loadfile`. `--dist loadfile` keeps the tests of one file in one worker, so module-level fixtures and monkeypatches behave as before.

## One analysis, where the time goes (F2)

| | Preset (RW Aur, detector D1, every cached epoch) | Live-style (same position, capped to 12 epochs) |
|---|---|---|
| Epochs loaded | 56 | 12 |
| Pairs | 1540 | 66 |
| Pairs that reach reprojection | 8 | 1 |
| Load epochs (verify cutout checksum, read FITS, build WCS, wavelength at the star) | 5.36 s | 1.16 s |
| Pair loop (compatibility for every pair, full comparison for the comparable ones) | 0.16 s | 0.02 s |
| of which reprojection | 0.06 s | 0.008 s |
| of which `compare()` for the comparable pairs | 0.09 s | 0.012 s |

**Reading it.** About 97% of an offline analysis is loading epochs. Roughly 0.1 s per epoch goes into astropy's FITS header parsing and WCS construction (two WCS objects per file: the celestial one and the spectral one). It is CPU work, so the six loader threads do not add much; the checksum verification of the 56 cutouts is about 1 s of that. The pair comparison is already cheap.

## What F3 changed and what it did not

- **Cheap checks before reprojection.** Already the case: `compatibility()` (same detector, wavelength within half a channel, flagged pixels at the star, same-visit rule) runs for every pair first, and only the comparable pairs reproject. In the preset 1532 of 1540 pairs never touch pixels. The change made now: `compare()` takes the verdict the pair loop has already computed instead of computing it a second time. Same rule, same answer, asked once.
- **One reprojection per epoch.** Not possible without changing results, so not done. Epoch b is put on epoch a's pixel grid, so the reprojection depends on the pair, not on the epoch. Reprojecting every epoch onto one common grid would interpolate twice for some pairs and change the numbers. The three arrays of a pair (image, variance, bad-pixel map) are already reprojected in one call (`reproject_epoch`).
- **One HTTP session.** Not changed. The offline path makes no requests. The live path makes two archive listing requests per position plus one stream per cutout; a shared client would save one connection set-up per query. The tests replace `httpx.get` and `httpx.stream` in `archive`, `cutouts`, `catalogs` and `api_explore`, so moving to a shared client means rewriting that mock seam in several test files. Left as an owner decision (see NEEDS OWNER).
- **Loading epochs in processes.** Tried on paper, not done: a test replaces `quality.load` with a lambda that a worker process cannot receive, and the gain (about 3x on four cores) matters only for the first view of a position.

## Results are unchanged (proof)

`backend/tests/test_analysis_matches_stored_evidence.py` recomputes every pair of the stored RW Aur result from the cached cutouts and compares it field by field with `submission/evidence/rw_aur_spherex-d1.json`: refused-pair counts, flux, flux error, significance, ratio, control star, centroid shift, to a relative tolerance of 1e-6.

One field does not match, and it did not match before any speed change either (checked on the unmodified code): `max_abs_z`, the largest pixel of a per-pixel significance map. The frozen file holds 67.7, 90.4, 85.6, 131.5, 48.6, 68.2, 95.7, 111.6 for the eight pairs; a fresh computation gives 71.4, 138.5, 128.5, 209.5, 54.1, 90.8, 142.9, 145.9. It is not a verdict number (the verdicts use the aperture significance, which matches exactly: all eight pairs), and the frozen evidence is not edited. The test names it as a known difference.
