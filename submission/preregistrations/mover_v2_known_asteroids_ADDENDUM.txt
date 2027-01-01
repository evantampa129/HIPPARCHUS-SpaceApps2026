# Addendum to the known-asteroid test plan (locked before any listing, ephemeris or image was requested)

The plan `../KNOWN_ASTEROID_TEST_PLAN.md` (SHA-256 in `../KNOWN_ASTEROID_TEST_PLAN.sha256`) is unchanged and applies. The owner approved
running it once, with at most 10 GB of downloads. This file only fixes what the plan left open and adds two things. Code: `run.py`.

## Added: empty fields (mark E1)
Candidates: for each target in fetch order, the point 1.0 degree further in ecliptic longitude, same reference day and the same
qualifying geometry (exposures within 0.75 day, one detector, at least 3 visits and 5 frames, earliest 20). It is empty if JPL sb_ident
(observer SPHEREx, V <= 19) lists no object in a 0.2 degree box at the time of the first and of the last frame. The first 15 are used.
**E1: empty fields in which version 2 reports any track: at most 0.10.** Fewer than 10 empty fields: not measurable.

## Added: what failure means
The test **fails** if any measurable mark (R1, R2, F1, F3, Against v1, E1) is not met. It **passes** only if R1, F1, F3, Against v1 and E1
are all measurable and every measurable mark is met. Anything else is **inconclusive**, and is reported as not passed. A pass would
allow the finder to be wired in as EXPERIMENTAL on a branch; a fail or an inconclusive result changes nothing in the app. All results are
published either way. No threshold, target or rule is changed after the first request, and there is no second run.

## Fixed where the plan was silent
- Reference time: 12:00 UT on each reference day. Days with a solar elongation (seen from SPHEREx) outside 60 to 120 degrees are not
  listed: SPHEREx does not observe there.
- "One detector": the lowest detector number that qualifies.
- A network error is retried 5 times; a number that still cannot be resolved is recorded as "unresolved" and reported.
- Fetch order: empty fields first, then targets one per block in turn (1000, 10000, 50000, 100000, 1000, ...). Downloads stop before
  9.5 GB in total; targets not fetched are reported and are not replaced.
- A target or empty field is searched if at least 5 frames from at least 3 visits were fetched; otherwise it is reported as not fetched.
- F1: 50 permutations of the frame times per target, numpy default_rng([20261228, target number]). F1 is the pooled fraction of runs with a track.
- F3: a version 2 track that is not the target (not within 12 arcsec median) matches a known object if sb_ident (observer SPHEREx,
  V <= 23) lists one within 30 arcsec of the track position at its reference time. A query that fails after retries counts as no match.
- Recovered: `score` in `../asteroid_check.py`, against JPL Horizons at each frame's MJD-AVG.
- Intervals: Wilson 95% per target or field. The F1 interval is per run and the runs of one target are not independent.
- An interrupted run may be continued: finished units are kept in a checkpoint file and are not computed again.
