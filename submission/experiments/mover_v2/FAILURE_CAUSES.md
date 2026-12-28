# Why version 1 misses movers: confirmed denominators

SYNTHETIC movers, development data, the six sequences of `../mover_injection`, seed unchanged. Produced by `causes.py`; the counts below
were recounted from `causes_dev.json` (1071 eligible trials, 482 recovered, 589 missed). Each miss is counted once, at the first stage
that loses it.

| S/N | Eligible | Missed | Flagged pixels at the source in too many visits | Below the 5 sigma per-frame detection | Removed as static | Linking |
|---|---|---|---|---|---|---|
| 12 and 25 | 430 | 117 | 71 (61%) | 22 (19%) | 24 (21%) | 0 |
| 8 | 213 | 80 | 31 (39%) | 48 (60%) | 1 (1%) | 0 |
| 4 and 6 | 428 | 392 | 123 (31%) | 267 (68%) | 2 (1%) | 0 |

These are causes on synthetic sources in two fields. They are not a measured cause list for real asteroids. Version 2 was designed from
them and then run once on other positions (`RESULT.md`); it is frozen and there is no version 3.
