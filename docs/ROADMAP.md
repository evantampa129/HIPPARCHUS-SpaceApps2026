# HIPPARCHUS roadmap (refreshed after the v1.0 freeze, 3 Dec 2026)

Status of work that is not finished. Everything here is experimental or planned; none of it changes the scientific labels
(M0 BLOCKED, M1 EXPERIMENTAL, M2 NOT_CALIBRATED, M3 EXPERIMENTAL, M4 EXPERIMENTAL, M5 IMPLEMENTED_EXPERIMENTAL).
Passing tests is engineering verification, not independent scientific acceptance.

## Planned methods

| Item | Status | What it needs |
|---|---|---|
| Planet X detectability (P2) | planned, inputs checked 4 Dec 2026 | A detection limit versus magnitude and sky-motion rate for the SPHEREx cadence. Both published inputs now exist and their DOIs resolve (Crossref, read-only): Linder & Mordasini 2016, A&A 589, A134, doi:10.1051/0004-6361/201628350 (model planet of 10 Earth masses at 700 AU: WISE W1 = W2 = 20.1, W3 = 18.6; reflected-light V of 22.6 to 24.3 near aphelion for 50 to 5 Earth masses), and Bock et al. 2026, ApJ 999, doi:10.3847/1538-4357/ae2be2 (SPHEREx 5σ depth of 19.5 to 19.9 AB mag at 0.75 to 3.8 µm and 17.8 to 18.8 AB mag at 3.8 to 5.0 µm). The README figure (recovery against flux error) is not changed. Still missing: a calibrated zero point for our photometry (M2 NOT_CALIBRATED; a 2MASS cross-calibration was tried on 5 Dec 2026 and found no usable star in the 2MASS wavelength range, see `zero_point.json`), the conversion of the WISE Vega magnitudes to AB with a cited source, the motion of the planet between visits (shift-and-stack), and a check that the mission-paper depth applies to our 6.15″ aperture photometry on single exposures. The Fortney et al. 2016 albedo paper was not checked. The Linder and Mordasini numbers are a model prediction for assumed parameters, not a measurement. |
| Registration comparison (A4) | planned | The current method compared with triangle-invariant RANSAC on the wide cutouts |
| PSF-aware deblending (ADV-08) | planned, experimental | A simultaneous linear PSF fit of Gaia sources at fixed positions, compared with single-source forced photometry |
| Shift-and-stack slice (ADV-17) | done, EXPERIMENTAL | `shift_stack_real.json`: a velocity-grid stack with SIMULATED movers injected into the stored RW Aur cutouts. The pair-check-accepted pairs cannot test Planet-X-like rates (182 to 371 days apart against a 21 to 48 day crossing time), and the false-alarm rate on the real field is not controlled (the static residual of RW Aur stacks at zero velocity). Open: a field without a bright variable star, and a SPHEREx ePSF in place of the assumed Gaussian |
| Proper-motion astrometry (ADV-05) | partial | The proper-motion part is done as an EXPERIMENTAL centroid fit (`proper_motion.json`); the parallax term is now checked for ε Indi B only (`eps_ind_b_systematics.json`, one Gaia parallax query), not built into the fit |
| Graph association (ADV-16) | partial | EXPERIMENTAL `assoc_graph.py`, compared on 15 simulated fields (`assoc_graph_comparison.json`): the graph-pruned variant finds 43/45 movers like the default (about 30% faster here), the chains-only variant finds 0/45, neither makes a false tracklet. The default linking stays default; the real-field comparison needs stored detections and Horizons ephemerides (D-41) |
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
| Cross-site embedding of the app | done for huggingface.co and *.hf.space | frame-ancestors policy (D-10); other sites stay refused |

## Engineering

| Item | Status | What it needs |
|---|---|---|
| Pipeline code health (S4) | partial | The pipeline diagram is done; one of the longest functions (`deploycheck.check`, 124 lines) is split into four named helpers, with identical findings on 4,000 random environments; the other long functions (`api_jobs.build_router`, `target_evidence._build`, `jobs._operator_main`) are not refactored yet |
| Code-comment pass (S3) | partial | Module headers are done; inline reasoning comments in the scientific core remain |
| Test coverage | planned | Tests for the lowest-coverage modules, with no production code change |
| Ruff findings | open | Only the safe automatic fixes are applied; the remaining style findings are to be fixed in batches, each with a full regression (D-21) |
| Literature grounding and TeX citation audit | in progress | A primary citation at the point of use for every method used, compared or rejected |

Open decisions are tracked in the private development repository.
