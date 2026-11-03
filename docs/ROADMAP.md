# HIPPARCHUS roadmap (draft, 2 Dec 2026)

Status of work that is not finished. Everything here is experimental or planned; none of it changes the scientific labels
(M0 BLOCKED, M1 EXPERIMENTAL, M2 NOT_CALIBRATED, M3 EXPERIMENTAL, M4 EXPERIMENTAL, M5 IMPLEMENTED_EXPERIMENTAL).
Passing tests is engineering verification, not independent scientific acceptance.

| Item | Status | Next step |
|---|---|---|
| Planet X detectability (P2) | planned | Derive detection limit vs magnitude and sky-motion rate for the SPHEREx cadence; compare with published Planet Nine estimates, verified by DOI |
| Registration comparison (A4) | planned | Compare the current method with triangle-invariant RANSAC on the wide cutouts |
| PSF-aware deblending (ADV-08) | planned, experimental | Simultaneous linear PSF fit of Gaia sources at fixed positions; compare with single-source forced photometry |
| Proper-motion astrometry (ADV-05) | planned | Gaia epoch propagation tested against Gaia's own propagation for a few stars |
| Graph association (ADV-16) | planned | Hungarian / min-cost-flow association against the current linking |
| Shift-and-stack slice (ADV-17) | planned | Velocity-grid stack on simulated movers injected into real cutouts |
| Provenance chain (ADV-03) | planned | Attach exposure -> cutout -> header -> QC -> measurement to every new evidence JSON |
| Literature grounding and TeX citation audit | in progress | Primary citation for every method used, compared or rejected |
| Clean-clone frontend test (A1) | partial | Backend passed in a clean clone; the frontend half needs npm install |
| Code-comment pass (S3) | partial | Module headers done; inline reasoning comments in the scientific core remain |
| Test coverage | planned | Tests for the lowest-coverage modules, no production code change |
| M0 identifiability, M2 calibration, M3/M1 review fixes | open | Outstanding review items that do not touch frozen evidence, holdouts or thresholds |
| More cutouts for Epsilon Indi B (D-12), live FOV analysis (D-11) | blocked | Needs a new, bounded data authorisation |
| Artifact flagging (D-33), ADV-11/ADV-14 baselines (D-36) | blocked | Needs a redesign or a definition from the owner |

Open decisions are tracked in docs/decisions/INDEX.md.
