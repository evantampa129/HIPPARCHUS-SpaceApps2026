# Changelog

All notable changes to HIPPARCHUS are listed here. Scientific status labels
(M0 blocked, M1 experimental, M2 not calibrated, M3 experimental, M4
experimental, M5 implemented experimental) are unchanged by this file.

## [1.1.0] - OWNER-TO-FILL (not released)

Adds EXPERIMENTAL results on stored data only; no status label changes and no
detection or Planet X claim is made. Each item has an evidence file listed in
`REPRODUCE.md`.

- Proper motion from per-epoch centroids, compared with Gaia DR3 or a published value.
- One verdict per target, computed from the stored evidence.
- Pixel-level plain differencing as a baseline (detections on refused pairs called unreliable, not false).
- A 2MASS zero-point attempt that found no usable star in the 2MASS wavelength range, so M2 stays NOT_CALIBRATED.
- A graph-based association variant, compared with the default linking on simulated fields (default stays default).
- A live Docker Space configuration with an outbound host allowlist (now deployed on Hugging Face, cpu-basic).
- The registration offset range is corrected to 0.07 to 0.22 px.

## [1.0.0] - OWNER-TO-FILL (not released)

Planned v1.0 baseline. Contents are filled from the verified release notes
once the full integration regression of the exact candidate has passed.

- Reproducible SPHEREx cutout retrieval, evidence manifests and hashes.
- Experimental detection, photometry, motion linking and Bayesian comparison
  modules, each documented with its limitations.
- No detection or Planet X claim is made.
