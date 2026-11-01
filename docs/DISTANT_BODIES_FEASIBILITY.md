# Distant bodies in single SPHEREx exposures: feasibility (EXPERIMENTAL)

Evidence: [`distant_bodies_feasibility.json`](../submission/evidence/distant_bodies_feasibility.json), written by `backend/scripts/distant_bodies_feasibility.py` (listings and ephemerides only; no cutout was downloaded or opened).

| Body | Apparent V (Horizons model) | Verdict | Reason |
|---|---|---|---|
| Makemake | about 17.1 | yes | S/N ≥ 5 at 0.80 µm even with half the assumed reflectance and the conservative depth |
| Haumea | about 17.2 | yes | same |
| Eris | about 18.6 | marginal | S/N about 3 to 6, depends on reflectance and true depth |
| Sedna | about 20.8 | no | S/N < 5 even with twice the reflectance and the optimistic depth |

Inputs: JPL Horizons positions (observer at SPHEREx), IRSA SIA listings (DR1 and QR3), the pre-launch single-visit 5σ depth of Crill et al. 2025 (arXiv:2505.24856, 18.5 to 19 AB at 0.75 to 3.8 µm; verified against the abstract), solar AB magnitudes from Willmer 2018 (arXiv:1804.07788), and published size or albedo (Haumea, Sedna, Eris checked against their abstracts; the Makemake size and albedo are Ortiz et al. 2012 as quoted in Alvarez-Candal et al. 2020, arXiv:2008.01472; title and the quoted sentence checked against the paper on 2026-12-14).

Limits: the depth is a simulation, not an on-orbit measurement; reflectance is assumed; a footprint test takes the polygon edge at face value.

**Decision:** the download was *not* made. Two bodies pass the plausibility test, but the existing Kleopatra motion pipeline (`reproduce_motion.py`) does not work unchanged for them: its blind search is fixed for rates of 1.5 to 120 arcsec/h and treats slower sources as static, while Makemake and Haumea cross about 3 degrees in 14 months (about 1 arcsec/h on average, parallax loops included), and a track over many months is not a quadratic track over days. What is missing is a forced-position measurement at the Horizons position in each exposure, with a null from offset apertures and a rule fixed before looking. That is new code and was not written in this finishing run. The depth is also a pre-launch figure. The step is left for the owner. A detection of Makemake or Haumea would validate the method on a known body; it would not be a discovery.
