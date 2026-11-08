"""EXPERIMENTAL prior-sensitivity analysis for the M4 Bayes baseline (hipparchus.bayes_baseline), read-only use of that module.

Pipeline stage: CHALLENGE (M4, experimental).
Inputs : one prepared place and a grid of prior hyperparameters.
Outputs: log Bayes factor ranges and label flips per hyperparameter.

Question answered: for ONE prepared place, how far does each log Bayes factor move when ONE prior hyperparameter is swept over a
stated grid (the others held at `base`), and at which grid values does the top-scoring label flip?

  H1 depends only on floor_scale, H3 only on offset_scale, H2 only on event_scale, HT only on tail_scale (their Bayes factors
  are computed from separate integrals); the top-scoring label and the pairwise score H2-vs-best-other depend on several.
  The sweep therefore reports, per hyperparameter, the range of every log Bayes factor and the flips of the label.

What it is: a deterministic table (no random numbers; bisection to locate a flip is deterministic). What it is NOT: a way to pick a
prior, a posterior sensitivity analysis over a prior on the priors, or a calibration. A flip means "this label is a function of the
prior you chose here"; the reader reports the range, never one number. Only the stated grids are explored: between grid points the
log Bayes factors are continuous in the hyperparameter, but outside the grid nothing is claimed. SYNTHETIC checks only
(tests/test_m4_prior_sensitivity.py); this is not a validation on the real sky and changes no status (M4 remains EXPERIMENTAL).
"""

from __future__ import annotations

import math
from dataclasses import asdict

from hipparchus import bayes_baseline as bb

# Which log Bayes factor each hyperparameter drives, by construction of the module (checked by the tests, not assumed there).
DRIVES = {"floor_scale": "H1", "offset_scale": "H3", "event_scale": "H2", "tail_scale": "HT"}
DEFAULT_GRIDS = {
    "floor_scale": (0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5),
    "offset_scale": (0.3, 1.0, 3.0, 10.0, 30.0, 100.0),
    "event_scale": (1.0, 3.0, 10.0, 30.0, 100.0, 1e3, 1e4),
    "tail_scale": (0.5, 1.0, 2.0, 3.0, 5.0, 8.0),
}
LOG_BF_COLUMNS = ("H1", "H2", "H3", "HT")
_SPAN_TOL = 1e-9          # a log Bayes factor that moves by less than this over the grid is reported as independent of the parameter


# Check the hyperparameter name and turn its grid into a tuple of floats.
def _validate_grid(name: str, grid) -> tuple:
    if name not in DRIVES:
        raise KeyError(f"unknown hyperparameter {name!r}; known: {sorted(DRIVES)}")
    g = tuple(float(v) for v in grid)
    if len(g) < 2:
        raise ValueError(f"grid for {name} needs at least two values to say anything about sensitivity")
    if not all(math.isfinite(v) and v > 0 for v in g):
        raise ValueError(f"grid for {name} must be positive and finite")
    if any(b <= a for a, b in zip(g, g[1:])):
        raise ValueError(f"grid for {name} must be strictly increasing")
    return g


# Copy of the base priors with one hyperparameter replaced.
def _priors(base: bb.Priors, name: str, value: float) -> bb.Priors:
    return bb.Priors(**{**asdict(base), name: value})


def top_label(place: bb.PreparedPlace, priors: bb.Priors) -> str:
    """The module's own top-scoring label at these priors (a sorting label, not a decision, not a probability)."""
    return bb.evaluate(place, priors, top_k=1)["top_scoring_hypothesis"]


# Evaluate one place at one hyperparameter value and keep the log Bayes factors.
def _row(place, base, name, value):
    r = bb.evaluate(place, _priors(base, name, value), top_k=1)
    return {"value": value, "log_bf": {h: float(r["log_bf_vs_H0"][h]) for h in LOG_BF_COLUMNS},
            "log_bf_h2_vs_best_other": float(r["log_bf_pairwise"]["H2_vs_best_other"]), "top": r["top_scoring_hypothesis"],
            "integration_resolved": bool(r["integration"]["H1"]["resolved"] and r["integration"]["H3"]["resolved"])}


def locate_flip(place: bb.PreparedPlace, name: str, lo: float, hi: float, label_lo: str, label_hi: str, *,
                base: bb.Priors = bb.DEFAULT_PRIORS, rel_tol: float = 1e-6, max_iter: int = 80) -> dict:
    """Bisection in log(value) between a grid pair whose top labels differ. Deterministic.

    We keep the invariant "label at lo is label_lo, label at hi is label_hi". Where the label changes more than once inside
    (lo, hi) the bisection lands on ONE of the changes, so `monotone_in_between` is False when the bracket ends up holding a third
    label; the value is then a flip, not necessarily the only one.
    """
    a, b = math.log(lo), math.log(hi)
    seen = {label_lo, label_hi}
    for _ in range(max_iter):
        if (b - a) < rel_tol:
            break
        m = 0.5 * (a + b)
        lab = top_label(place, _priors(base, name, math.exp(m)))
        seen.add(lab)
        if lab == label_lo:
            a = m
        else:
            b = m
    return {"value": math.exp(0.5 * (a + b)), "bracket": (math.exp(a), math.exp(b)), "monotone_in_between": seen <= {label_lo, label_hi}}


def sweep(place: bb.PreparedPlace, grids: dict | None = None, *, base: bb.Priors = bb.DEFAULT_PRIORS, refine: bool = True) -> dict:
    """Sweep each hyperparameter in `grids` (default DEFAULT_GRIDS) one at a time away from `base`.

    Returns {"base": priors, "base_top": label, "parameters": {name: {...}}} where each parameter entry holds
      grid, rows (value, log_bf per hypothesis, log_bf_h2_vs_best_other, top, integration_resolved),
      log_bf_range[h] = {min, max, span, at_min, at_max}, depends_on_parameter[h] (span above a tiny tolerance),
      top_labels_seen, flips = [{between, from, to, refined_value, refined_bracket, monotone_in_between}],
      unresolved_values (grid values where an H1 or H3 integral was flagged resolved=False: the score must not be quoted there).
    """
    grids = DEFAULT_GRIDS if grids is None else grids
    out = {"base": asdict(base), "base_top": top_label(place, base), "parameters": {},
           "note": "ranges are over the stated grids only; a flip means the label depends on the prior, not that either label is right"}
    for name, grid in grids.items():
        g = _validate_grid(name, grid)
        rows = [_row(place, base, name, v) for v in g]
        rng = {}
        for h in LOG_BF_COLUMNS:
            vals = [r["log_bf"][h] for r in rows]
            i_lo, i_hi = min(range(len(vals)), key=vals.__getitem__), max(range(len(vals)), key=vals.__getitem__)
            rng[h] = {"min": vals[i_lo], "max": vals[i_hi], "span": vals[i_hi] - vals[i_lo], "at_min": g[i_lo], "at_max": g[i_hi]}
        flips = []
        for r0, r1 in zip(rows, rows[1:]):
            if r0["top"] != r1["top"]:
                f = {"between": (r0["value"], r1["value"]), "from": r0["top"], "to": r1["top"], "refined_value": None,
                     "refined_bracket": None, "monotone_in_between": None}
                if refine:
                    loc = locate_flip(place, name, r0["value"], r1["value"], r0["top"], r1["top"], base=base)
                    f.update(refined_value=loc["value"], refined_bracket=loc["bracket"], monotone_in_between=loc["monotone_in_between"])
                flips.append(f)
        out["parameters"][name] = {"grid": g, "rows": rows, "log_bf_range": rng,
                                   "depends_on_parameter": {h: rng[h]["span"] > _SPAN_TOL for h in LOG_BF_COLUMNS},
                                   "top_labels_seen": sorted({r["top"] for r in rows}), "flips": flips,
                                   "unresolved_values": [r["value"] for r in rows if not r["integration_resolved"]]}
    return out


def label_is_prior_dependent(report: dict) -> bool:
    """True when ANY swept hyperparameter changes the top label somewhere on its grid: do not quote a label alone in that case."""
    return any(p["flips"] for p in report["parameters"].values())
