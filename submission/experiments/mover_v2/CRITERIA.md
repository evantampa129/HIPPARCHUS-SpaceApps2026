# mover_stack 2.0: pass marks one by one

All movers are SYNTHETIC, injected into real SPHEREx cutouts. "Old" and "new" are the two preregistered definitions of a usable
frame and an eligible trial; v2 had to pass under both. The finder is not connected to the app or the API.

**Then, on real asteroids (2026-12-28): FAILED.** The locked known-asteroid test (`known_asteroids/RESULT.md`): time-shuffled runs
gave a track in 188 of 1650 (limit 0.05), and 6 of 33 targets had a track matching no listed object (limit 0.10). Read every pass
on synthetic sources in this table together with this.

| Mark | Limit | Definition | Result | 95% Wilson (per trial) | 95% by position (POST HOC) | Independent positions | Worst position |
|---|---|---|---|---|---|---|---|
| C1: recovered at S/N 12 and 25 | at least 0.80 | old | 0.981 (568/579) | 0.966 to 0.989 | 0.956 to 0.997 | 11 | 0.773 |
| | | new | 0.965 (612/634) | 0.948 to 0.977 | 0.923 to 0.988 | 11 | 0.755 |
| C2: recovered at S/N 8 | at least 0.50 | old | 0.965 (278/288) | 0.937 to 0.981 | 0.883 to 1.000 | 11 | 0.182 |
| | | new | 0.913 (285/312) | 0.877 to 0.940 | 0.805 to 0.977 | 11 | 0.333 |
| F1: time-shuffled runs with a track | at most 0.05 | old | 0.005 (5/1050) | 0.002 to 0.011 | 0.000 to 0.011 | 11 (3 had one) | 0.040 |
| | | new | 0.005 (5/1100) | 0.002 to 0.011 | 0.000 to 0.010 | 11 (3 had one) | 0.020 |
| F2: noise-only runs with a track | at most 0.01 | old | 0.000 (0/630) | 0.000 to 0.006 | no events to resample | 11 (none) | 0.000 |
| | | new | 0.000 (0/660) | 0.000 to 0.006 | no events to resample | 11 (none) | 0.000 |
| F3: injection trials with a spurious track | at most 0.10 | old | 0.030 (43/1444) | 0.022 to 0.040 | 0.018 to 0.050 | 11 (11 had one) | 0.130 |
| | | new | 0.024 (37/1577) | 0.017 to 0.032 | 0.013 to 0.041 | 11 (10 had one) | 0.120 |

- The marks apply to the pooled value. "Worst position" shows that single positions can be far below (C2) or above (F3) it.
- 11 positions are few. The by-position intervals are themselves rough, and they say nothing about positions off the ecliptic.
- With no noise-only event in 11 positions, a per-position rate up to roughly 3/11 cannot be excluded from positions alone.

## Did anything change after the validation data were seen?

| Item | Changed? |
|---|---|
| Finder, comparator, motion and quality code, tests | No. SHA-256 equal to the preregistered list, also for the copy in this repository |
| Evaluator, summary script, sample rule, manifest | No. SHA-256 equal |
| Pass marks, thresholds, definitions | No |
| Number of runs | One. No second version |
| Added afterwards, outside the preregistration | Depth table (RESULT.md), by-position intervals (this file), the position count correction |

Thresholds and the flux test were chosen on development data, which included the real asteroid Kleopatra.
