# Known-asteroid test of mover version 2: result

**Verdict: FAIL.** One run, 2026-12-28, under `../KNOWN_ASTEROID_TEST_PLAN.md` and `ADDENDUM.md`. Selection, empty fields and file list
were committed (5c1d60a) before the search. No threshold, target or rule was changed afterwards, and there is no second run.

Sample: 33 targets (number blocks 10000: 13, 1000: 8, 50000: 6, 100000: 6) and 15 empty fields. 520 files, 2.18 GB, no download errors.

| Mark | What it asks | Result | 95% interval | Limit | Met |
|---|---|---|---|---|---|
| R1 | recovery, V <= 16 | 1 of 1 | 0.207 to 1.000 | at least 0.80 | not measurable |
| R2 | recovery, V 16 to 17.5 | 4 of 4 | 0.510 to 1.000 | at least 0.50 | not measurable |
| F1 | time-shuffled runs that still give a track | 188 of 1650 (0.114) | 0.099 to 0.130 | at most 0.05 | **no** |
| F3 | targets with a track matching no listed object | 6 of 33 (0.182) | 0.086 to 0.344 | at most 0.10 | **no** |
| E1 | empty fields with any track | 0 of 15 | 0.000 to 0.204 | at most 0.10 | yes |
| Against v1 | targets recovered, v2 and v1 | 12 and 0 of 33 | | v2 above v1 | yes |

Fainter or unknown brightness (V above 17.5, no mark set): version 2 recovered 7 of 28.

Version 2 reported 22 tracks on the targets' data. Tracks matching no listed object: numbers 1138 (3), 10071 (2), 50071 (1), 50123 (1),
100031 (2), 100061 (1). An unmatched track is counted as false here; it is not a discovery and is not treated as a candidate.

## What this shows and does not show

- Version 2 finds more known asteroids than version 1 in this sample, and reported nothing in 15 empty fields.
- It also reports a track on shuffled times about twice as often as the limit allows, so a track alone is not evidence of motion.
- The bright-object marks have 1 and 4 targets, too few to judge either way. The empty-field sample is small (upper bound 0.20).
- The F1 interval treats runs as independent; runs of one target are not.

## Consequence

Published as is. Version 2 is not wired into the app and is not offered as EXPERIMENTAL. It is not tuned on this data.

Full numbers per target: `results.json`. Finished units: `checkpoint.jsonl`.
