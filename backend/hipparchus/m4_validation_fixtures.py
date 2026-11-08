"""TEST-SUPPORT ONLY: synthetic places generated under each M4 hypothesis, with the truth recorded, for validating model comparison.

Pipeline stage: CHALLENGE (M4 test support).
Inputs : a numpy Generator, hypothesis name and generator parameters.
Outputs: synthetic places with recorded truth.

GENERATOR CONTRACT
  One place = n_pairs pairs between an early set A and a late set B of exposures (own graph builder, each exposure in about two
  pairs, so pairs share exposures and loops exist). Exposure fluxes are  y_e = flux + sigma * eps_e  with eps_e ~ N(0, 1) and a
  constant true source level, then the hypothesis adds ONE thing:
    H0  nothing.
    H1  extra independent variance per exposure, sd = floor_fraction * flux  (an unmodelled error floor).
    H2  one exposure (chosen by the generator, recorded) is shifted by  event_k * sigma  (sign recorded): an additive deviation.
    HT  the same structure with a small shift; its natural use is event_k of order 1 to 3 ("a tail point").
    H3  a free offset per epoch, u_g ~ N(0, (tau_over_sigma * sigma)^2); exposures of one epoch share it (epochs of
        `epoch_size` consecutive exposures within A and within B).
  The formal errors given to the analysis are exactly sigma for every exposure (the analyst is told the truth about the noise).
  d_k = y_b(k) - y_a(k) EXACTLY (no pair mismatch) unless mismatch_sd > 0, in which case an independent N(0, (mismatch_sd sigma)^2)
  is added to every pair (a model of reprojection mismatch that breaks loop closure).
  Everything is seeded through the numpy Generator passed in. What this does NOT model: heavy tails of the noise, time trends,
  per-exposure mis-stated errors, non-Gaussian events, real SPHEREx pairs. Synthetic only; it validates nothing about the real sky.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from hipparchus import bayes_baseline as bb

TRUTHS = ("H0", "H1", "H2", "HT", "H3")


# Settings for a synthetic set of pairs generated under one known truth.
@dataclass(frozen=True)
class TruthSpec:
    truth: str = "H0"
    n_pairs: int = 24
    flux: float = 40.0
    sigma: float = 1.0
    floor_fraction: float = 0.0       # H1: extra sd per exposure = floor_fraction * flux
    event_k: float = 0.0              # H2/HT: shift of one exposure in units of sigma
    tau_over_sigma: float = 0.0       # H3: sd of the epoch offsets in units of sigma
    epoch_size: int = 2               # H3: exposures per epoch (within the early set and within the late set)
    n_side: int = 0                   # exposures per side (early / late); 0 = n_pairs / 2. Fewer exposures per pair count adds loops
    mismatch_sd: float = 0.0          # per-pair mismatch in units of sigma (0 = loops close exactly)

    # Reject settings that cannot describe a valid synthetic set.
    def __post_init__(self):
        if self.truth not in TRUTHS:
            raise ValueError(f"truth must be one of {TRUTHS}")
        if self.n_pairs < 2 or self.epoch_size < 1 or self.sigma <= 0 or self.flux < 0:
            raise ValueError("need n_pairs >= 2, epoch_size >= 1, sigma > 0, flux >= 0")


def make_graph(rng, n_pairs: int, n_side: int = 0):
    """Early-by-late pairs, each exposure in about n_pairs / n_exposures pairs, no pair repeated (the permutation is seeded)."""
    # We permute the exposures with the seeded generator so that each exposure appears in about the same number of pairs.
    n_a = n_b = n_side or max(2, int(round(n_pairs / 2)))
    pa, pb = rng.permutation(n_a), rng.permutation(n_b)
    k = np.arange(n_pairs)
    a, b = pa[k % n_a], pb[(k + k // n_a) % n_b]
    # We refuse repeated pairs, because a duplicated pair would silently add a non-independent difference.
    if len({(x, y) for x, y in zip(a, b)}) != n_pairs:
        raise ValueError("too many pairs for the number of exposures")
    return [f"A{x:02d}" for x in a], [f"B{y:02d}" for y in b]


def generate(spec: TruthSpec, rng) -> dict:
    """Returns {"place": PreparedPlace, "spec", "truth", "event_exposure", "event_sign", "y", "a", "b", "d", "epochs"}.

    The truth label is the generating hypothesis; a place generated under H2 with a small event_k is STILL labelled H2 (the label
    records how the data were made, not what the analysis can recover).
    """
    a, b = make_graph(rng, spec.n_pairs, spec.n_side)
    exps = sorted(set(a) | set(b))
    s = spec.sigma
    # We draw one latent flux per exposure; every pair difference is later built from these, so loops close by construction.
    y = {e: spec.flux + s * rng.standard_normal() for e in exps}
    epochs = {e: e[0] + f"{int(e[1:]) // spec.epoch_size:02d}" for e in exps}
    event_exposure, sign = None, 0
    if spec.truth == "H1":
        for e in exps:
            y[e] += spec.floor_fraction * spec.flux * rng.standard_normal()
    elif spec.truth in ("H2", "HT"):
        event_exposure = exps[int(rng.integers(len(exps)))]
        sign = 1 if rng.random() < 0.5 else -1
        y[event_exposure] += sign * spec.event_k * s
    elif spec.truth == "H3":
        u = {g: spec.tau_over_sigma * s * rng.standard_normal() for g in sorted(set(epochs.values()))}
        for e in exps:
            y[e] += u[epochs[e]]
    # We form the early-minus-late differences only after all injected effects, so the label records how the data were made.
    d = np.array([y[q] - y[p] for p, q in zip(a, b)])
    if spec.mismatch_sd > 0:
        d = d + spec.mismatch_sd * s * rng.standard_normal(len(d))
    err = np.full(len(d), s)
    use_epochs = epochs if spec.truth == "H3" else None
    place = bb.PreparedPlace(a, b, d, err, err, spec.flux if spec.flux > 0 else 1.0, epochs=use_epochs)
    return {"place": place, "spec": spec, "truth": spec.truth, "event_exposure": event_exposure, "event_sign": sign,
            "y": y, "a": a, "b": b, "d": d, "epochs": epochs}


def label_agreement(spec: TruthSpec, seeds, priors: bb.Priors = bb.DEFAULT_PRIORS) -> dict:
    """Run the analysis on the same generator for each seed; return counts of top-scoring labels and of the generating hypothesis' label.

    This is a rate of a RULE on SYNTHETIC places (label agreement), not an error rate, not a calibration and not a probability.
    """
    seeds = list(seeds)
    counts: dict = {}
    for s in seeds:
        r = bb.evaluate(generate(spec, np.random.default_rng(s))["place"], priors, top_k=1)
        counts[r["top_scoring_hypothesis"]] = counts.get(r["top_scoring_hypothesis"], 0) + 1
    return {"truth": spec.truth, "n": len(seeds), "counts": counts}
