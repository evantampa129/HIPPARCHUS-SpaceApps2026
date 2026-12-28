# Plan: mover_stack 2.0 on real known asteroids (NOT RUN)

Status: written only. No listing, ephemeris or image has been requested for any target below. Running it needs the owner's approval.

## Question
How often does the finder recover a real known asteroid, and how often does it report something that is not one?

## Locked targets
Asteroid numbers, tried in increasing order, in four blocks: from 1000, from 10000, from 50000, from 100000. In each block the
first 25 numbers that qualify are the targets (100 in all); at most 200 numbers are tried per block. Kleopatra, Tamriko and Agnes
(development data) and numbers 500 to 518 (already searched) are excluded. A target is never replaced after its images are fetched.

## Qualifying (geometry only; no image is opened)
- Reference days 2025-08-01, 2025-08-11, ... (12 days); the first day that qualifies is used.
- JPL Horizons position as seen from SPHEREx; exposures within 0.75 day, one detector; the position of every exposure within
  0.08 deg of the listing position on both axes; at least 3 visits and 5 frames; the earliest 20 frames.
- Cutouts of 0.2 deg. A network error is retried and recorded, never counted as "did not qualify".

## Freeze before the search
Manifest of files, Horizons positions and predicted V magnitude, with SHA-256 of the manifest, the finder, the comparator and the
scoring script. One run. No tuning afterwards.

## Scoring
Recovered: a track within 12 arcsec (median) of Horizons over at least 3 visits. v1 and v2 on the same files.

## Pass marks (chosen now, before any data)
| Mark | Subset | Limit |
|---|---|---|
| R1 recovered | predicted V <= 16.0 | at least 0.80 |
| R2 recovered | 16.0 < V <= 17.5 | at least 0.50 |
| F1 time-shuffled runs with a track (50 per target) | all targets | at most 0.05 |
| F3 targets with a track that matches no known object (JPL sb_ident) | all targets | at most 0.10 |
| Against v1 | all targets | v2 recovers at least as many as v1 |

Fainter than V 17.5: reported, no mark. A subset with fewer than 20 targets is "not measurable". One target is one independent
field. Intervals: Wilson, 95%. The V limits are a guess about SPHEREx depth, not a measurement.

## Cost
At most 2000 cutouts, about 8 GB (the two earlier asteroids averaged 4 MB per cutout). At most 4 requests at a time. Stop if free
disk falls below 10 GB. Search time on 0.2 deg cutouts has not been measured.

## What a pass would still not show
Objects fainter than the subsets, fast near-Earth movers, fields far from the ecliptic, and anything not already catalogued.
