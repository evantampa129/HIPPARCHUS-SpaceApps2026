# One symmetric check per star: rule, written before the run

EXPERIMENTAL. Written knowing the stored result it is compared with (5 of 32 Gaia-stable stars flagged on the deep fields), so it is not blind.

- Pairwise test today: |F_b - F_a| / sigma >= 5 on any pair, and with a floor the error scales with F_a, so the order of the two epochs matters.
- New score: one test per star. m = inverse-variance mean of the epoch fluxes; variance of epoch i = err_i^2 + (f m)^2; chi2 = sum (F_i - m)^2 / var_i
  with n-1 degrees of freedom (m and the variances are iterated 3 times). Flag if the chi2 p-value is at most 5.73e-7 (two-sided 5 sigma).
  It does not depend on the order of the epochs. f = 0, the central floor and the conservative floor, as stored.
- Data: the stored flux tables of the 4 calibration fields and the 2 deep fields. Stars: the stored Gaia-stable columns. No new measurement.
- Reported: false changes on stable stars, and recovery of a SIMULATED step (x1.2, x1.5, x2.0 on the later half of the epochs, the stars the
  stored method evaluated), each next to the pairwise result, with Wilson 95% intervals. Also Gaussian noise only, 100000 SIMULATED stars.
- "Better" only if the intervals of both false changes and recovery allow it: false changes not higher and recovery higher with intervals
  that do not overlap. Whatever the result, nothing in the app changes. A new blind test is only planned (below), not run.

## Blind test plan (not run)
New positions chosen by a rule that does not read any flux; this file's score and thresholds frozen by hash; at least 100 Gaia-stable stars
with 12 same-wavelength epochs; one run; pass if false changes have a 95% upper limit of at most 0.05 and recovery of x1.5 is above the pairwise test.
It needs the owner's approval, because it needs new downloads and a new preregistration.
