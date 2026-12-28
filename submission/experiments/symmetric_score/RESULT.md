# Result: order independent, no demonstrated improvement

`run.py` under `RULE.md` (`result.json`). Calibration data, not blind; steps and noise SIMULATED.

| Stars | Floor | False changes: per star / pairwise | Step x1.5 found: per star / pairwise |
|---|---|---|---|
| 4 calibration fields | none | 5 / 5 of 85 | 19 / 17 of 43 |
| 4 calibration fields | central | 2 / 2 of 85 | 17 / 15 of 43 |
| 4 calibration fields | conservative | 1 / 1 of 85 | 1 / 2 of 43 |
| 2 deep fields | none | 6 / 5 of 32 | 16 / 15 of 20 |
| 2 deep fields | central | 4 / 5 of 32 | 16 / 14 of 20 |
| 2 deep fields | conservative | 0 / 1 of 32 | 5 / 1 of 20 |

Every difference is inside overlapping Wilson intervals: under the rule it is not "better". The deep-field excess of false changes (5 of 32
pairwise) is not removed by changing the statistic, so the order of the epochs does not explain it. Gaussian noise alone: 0 of 100000 flagged.
The score stays an experiment; the app is unchanged. The blind test in `RULE.md` is planned, not run.

**Correction.** The first output counted the step recovery over all stable stars, against the rule, which names the stars the stored method
evaluated. The script was corrected to the rule and run again; the first output is kept as `result_first_wrong_denominator.json`. The
false-change counts are the same in both.
