# HIPPARCHUS roadmap (refreshed after the v1.0 freeze, 3 Dec 2026)

Status of work that is not finished. Everything here is experimental or planned; none of it changes the scientific labels
(M0 BLOCKED, M1 EXPERIMENTAL, M2 NOT_CALIBRATED, M3 EXPERIMENTAL, M4 EXPERIMENTAL, M5 IMPLEMENTED_EXPERIMENTAL).
Passing tests is engineering verification, not independent scientific acceptance.

## Planned methods

| Item | Status | What it needs |
|---|---|---|
| Planet X detectability (P2) | planned | A detection limit versus magnitude and sky-motion rate for the SPHEREx cadence, compared with published Planet Nine estimates, each checked by DOI |
| Registration comparison (A4) | planned | The current method compared with triangle-invariant RANSAC on the wide cutouts |
| PSF-aware deblending (ADV-08) | planned, experimental | A simultaneous linear PSF fit of Gaia sources at fixed positions, compared with single-source forced photometry |
| Shift-and-stack slice (ADV-17) | planned | A velocity-grid stack on simulated movers injected into real cutouts |
| Proper-motion astrometry (ADV-05) | partial | The proper-motion part is planned; the parallax term needs a new Gaia query, because the stored cones carry no parallax (D-39) |
| Graph association (ADV-16) | partial | The synthetic comparison exists; the real-field comparison needs stored detections and Horizons ephemerides (D-41) |
| Provenance chain (ADV-03) | partial | The chain exists; wiring it into every new evidence file needs a safe call site (D-40) |
| Baselines for ADV-11 and ADV-14 | blocked | A definition of the minimal baseline from the owner (D-36) |
| Shared mask contract (ADV-02) | blocked | A decision on how unnamed quality-flag bits are treated (D-25, D-30) |
| Artifact flagging (Radon streak filter) | blocked | A redesign before another attempt (D-33) |

## Calibration and review

| Item | Status | What it needs |
|---|---|---|
| M0 identifiability | open | The fit-only study is a PARTIAL result (it stopped at its runtime budget); a complete run with a larger budget, written to a new versioned output (D-17) |
| M2 calibration | open | A data request, a pre-registration with a statistician and seed holder, and the machinery findings in the false-alarm module (D-22, D-23, D-24) |
| M3 and M1 review fixes | open | The remaining review items, in a dedicated run that does not touch frozen evidence, holdouts or thresholds (D-42) |
| Frozen-profile proposals | open | A decision on each proposed threshold or prior change; a changed threshold is a proposal, never a silent edit (D-04) |

## Data and reproducibility

| Item | Status | What it needs |
|---|---|---|
| More cutouts for Epsilon Indi B and R Draconis (D-12), live FOV analysis (D-11) | blocked | A new, bounded data authorisation |
| Fully offline report reproduction | open | The report scripts still need archive listings (D-35) |
| Public evidence package and redistribution terms | open | An owner decision on redistribution (D-07) |
| Cross-site embedding of the app | open | A change to the frame-ancestors policy (D-10) |

## Engineering

| Item | Status | What it needs |
|---|---|---|
| Pipeline code health (S4) | partial | The pipeline diagram is done; refactoring the most complex functions into smaller named ones, with identical outputs |
| Code-comment pass (S3) | partial | Module headers are done; inline reasoning comments in the scientific core remain |
| Test coverage | planned | Tests for the lowest-coverage modules, with no production code change |
| Ruff findings | open | Only the safe automatic fixes are applied; the remaining style findings are to be fixed in batches, each with a full regression (D-21) |
| Literature grounding and TeX citation audit | in progress | A primary citation at the point of use for every method used, compared or rejected |

Open decisions are tracked in the private development repository.
