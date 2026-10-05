# Distant bodies in single SPHEREx exposures: feasibility (EXPERIMENTAL)

Evidence: [`distant_bodies_feasibility.json`](../submission/evidence/distant_bodies_feasibility.json), written by `backend/scripts/distant_bodies_feasibility.py` (listings and ephemerides only; no cutout was downloaded or opened).

| Body | Apparent V (Horizons model) | Verdict | Reason |
|---|---|---|---|
| Makemake | about 17.1 | yes | S/N ≥ 5 at 0.80 µm even with half the assumed reflectance and the conservative depth |
| Haumea | about 17.2 | yes | same |
| Eris | about 18.6 | marginal | S/N about 3 to 6, depends on reflectance and true depth |
| Sedna | about 20.8 | no | S/N < 5 even with twice the reflectance and the optimistic depth |

Inputs: JPL Horizons positions (observer at SPHEREx), IRSA SIA listings (DR1 and QR3), the pre-launch single-visit 5σ depth of Crill et al. 2025 (arXiv:2505.24856, 18.5 to 19 AB at 0.75 to 3.8 µm; verified against the abstract), solar AB magnitudes from Willmer 2018 (arXiv:1804.07788), and published size or albedo (Haumea, Sedna, Eris checked against their abstracts; the Makemake source, Alvarez-Candal et al. 2020, arXiv:2008.01472, was not re-verified).

Limits: the depth is a simulation, not an on-orbit measurement; reflectance is assumed; a footprint test takes the polygon edge at face value.

**Decision:** the download was *not* made. Two bodies pass the plausibility test, but the repository has no moving-target path, so the existing motion-track and pair checks would not apply "unchanged" to a body that moves against the stars, and the depth is a pre-launch figure. The step is left for the owner. A detection of Makemake or Haumea would validate the method on a known body; it would not be a discovery.
