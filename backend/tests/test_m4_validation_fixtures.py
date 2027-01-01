"""AUTHOR-TESTED, SYNTHETIC ONLY. Model-comparison validation fixtures for hipparchus.bayes_baseline (read-only use).

Data are generated under each hypothesis with known truth (hipparchus.m4_validation_fixtures). The rates below are label
agreement of a RULE on synthetic places with fixed seeds; they are not error rates, not probabilities, not calibration.
"""
import math

import numpy as np
import pytest
from hipparchus import bayes_baseline as bb
from hipparchus import m4_validation_fixtures as V
from scipy.special import logsumexp

SEEDS = list(range(30))


# Share of seeds whose label equals `label`, plus the full label counts.
def agree(spec, label):
    c = V.label_agreement(spec, SEEDS)["counts"]
    return c.get(label, 0) / len(SEEDS), c


def test_h2_wins_where_it_must_a_large_event_is_found_and_the_right_exposure_named():
    for k in (10.0, 15.0):
        rate, c = agree(V.TruthSpec(truth="H2", event_k=k), "H2")
        assert rate == 1.0, c
    for s in SEEDS[:10]:
        g = V.generate(V.TruthSpec(truth="H2", event_k=12.0), np.random.default_rng(s))
        r = bb.evaluate(g["place"])
        assert r["exposure_weight_given_H2"][0]["exposure"] == g["event_exposure"]
        assert r["log_bf_pairwise"]["H2_vs_HT"] > 2.0


def test_regime_where_h2_cannot_be_told_from_a_tail_point():
    """Below about 6 sigma (module docstring) the event is not separable from heavy tails: H2 does not beat HT or H0 reliably."""
    vals = []
    for s in SEEDS:
        g = V.generate(V.TruthSpec(truth="H2", event_k=3.0), np.random.default_rng(s))
        r = bb.evaluate(g["place"], top_k=1)
        vals.append(r["log_bf_pairwise"]["H2_vs_HT"])
    assert max(vals) < 0.5                      # HT is at least as good as H2 on every seed at 3 sigma
    rate, c = agree(V.TruthSpec(truth="H2", event_k=3.0), "H2")
    assert rate < 0.6, c                        # the generating label is NOT recovered reliably (observed 11/40 on other seeds)


def test_null_places_mostly_stay_h0_and_tail_truth_is_never_named_ht():
    rate, c = agree(V.TruthSpec(), "H0")
    assert rate >= 0.8, c
    rate_ht, c_ht = agree(V.TruthSpec(truth="HT", event_k=2.0), "HT")
    assert rate_ht == 0.0 and "HT" not in bb.HYPOTHESES          # HT is a comparison hypothesis, never a top label


def test_h1_truth_is_labelled_with_the_merged_label_and_h3_truth_with_h3():
    rate, c = agree(V.TruthSpec(truth="H1", floor_fraction=0.1), "EXTRA_VARIANCE_H1_H3")
    assert rate == 1.0, c
    assert "H3" not in c and "H1" not in c       # never H1 or H3 as a label when every exposure is its own epoch
    rate3, c3 = agree(V.TruthSpec(truth="H3", tau_over_sigma=5.0), "H3")
    assert rate3 == 1.0, c3


# The documented labelling rule written out again, so the module's own version can be checked against it.
def independent_label(lbf, identity_epochs):
    """The documented rule, re-implemented: argmax over H0..H3, ties to the simpler; H1/H3 win merge when epochs are exposures."""
    best = max(("H0", "H1", "H2", "H3"), key=lambda h: (lbf[h], -("H0", "H1", "H2", "H3").index(h)))
    return "EXTRA_VARIANCE_H1_H3" if best in ("H1", "H3") and identity_epochs else best


def test_merge_label_logic_is_consistent_with_an_independent_reimplementation():
    specs = [V.TruthSpec(), V.TruthSpec(truth="H1", floor_fraction=0.05), V.TruthSpec(truth="H2", event_k=8.0),
             V.TruthSpec(truth="H3", tau_over_sigma=3.0), V.TruthSpec(truth="H3", tau_over_sigma=3.0, epoch_size=3)]
    seen = set()
    for spec in specs:
        for s in range(12):
            p = V.generate(spec, np.random.default_rng(100 + s))["place"]
            r = bb.evaluate(p, top_k=1)
            lab = independent_label(r["log_bf_vs_H0"], p.identity_epochs)
            assert r["top_scoring_hypothesis"] == lab
            assert r["h1_h3_distinguishable"] == (not p.identity_epochs)
            if p.identity_epochs:
                assert r["top_scoring_hypothesis"] not in ("H1", "H3")
            rivals = [0.0, r["log_bf_vs_H0"]["H1"], r["log_bf_vs_H0"]["HT"]] + ([r["log_bf_vs_H0"]["H3"]] if not p.identity_epochs else [])
            assert r["log_bf_pairwise"]["H2_vs_best_other"] == pytest.approx(r["log_bf_vs_H0"]["H2"] - max(rivals), abs=1e-12)
            seen.add(r["top_scoring_hypothesis"])
    assert "EXTRA_VARIANCE_H1_H3" in seen and "H3" in seen


def test_closure_flag_follows_the_injected_pair_mismatch():
    exact = [V.generate(V.TruthSpec(n_pairs=30, n_side=8), np.random.default_rng(s))["place"] for s in range(8)]
    bad = [V.generate(V.TruthSpec(n_pairs=30, n_side=8, mismatch_sd=1.0), np.random.default_rng(s))["place"] for s in range(8)]
    for p in exact:
        assert p.closure["loop_dof"] >= 3 and not p.closure["inconsistent"] and p.closure["mismatch_estimate_sigma_ref"] < 1e-8
        assert p.mismatch == bb.MISMATCH_FLOOR
    for p in bad:
        assert p.closure["inconsistent"] and p.closure["estimated_from_closure"]
        assert p.closure["mismatch_estimate_sigma_ref"] == pytest.approx(1.0, rel=0.4)


def test_bayes_factors_are_not_probabilities():
    g = V.generate(V.TruthSpec(truth="H2", event_k=6.0), np.random.default_rng(3))
    pseudo = {}
    for s in (3.0, 1e4):
        r = bb.evaluate(g["place"], bb.Priors(event_scale=s), top_k=1)
        l = np.array([0.0] + [r["log_bf_vs_H0"][h] for h in ("H1", "H2", "H3")])
        pseudo[s] = float(np.exp(l - logsumexp(l))[2])
    # the same data and the same truth: an arbitrary prior scale moves the 'normalised' H2 share from >0.9 to <0.3, so it is no probability of H2
    assert pseudo[3.0] > 0.9 and pseudo[1e4] < 0.3

    # Collect every dict key of a nested result into `acc`.
    def keys(o, acc):
        if isinstance(o, dict):
            for k, v in o.items():
                acc.add(str(k)); keys(v, acc)
        elif isinstance(o, list):
            for v in o:
                keys(v, acc)
        return acc
    allk = keys(bb.evaluate(g["place"]), set())
    assert not [k for k in allk if "prob" in k.lower() or "posterior" in k.lower()]
    # exposure weights sum to 1 conditional on H2, even on a null place where H2 is NOT supported
    null = V.generate(V.TruthSpec(), np.random.default_rng(4))["place"]
    r = bb.evaluate(null, top_k=null.E)
    assert sum(x["weight_given_H2"] for x in r["exposure_weight_given_H2"]) == pytest.approx(1.0, abs=1e-12)
    assert r["log_bf_vs_H0"]["H2"] < 2.0


# ---------------------------------------------------------------- independent quadrature of marginal likelihoods

# Covariance rebuilt from the pair lists without the module's own matrix, to cross-check it.
def own_cov(place, extra=0.0):
    """Covariance from the pair lists, built without the module's B: sum over exposures of variance * g g^T plus the mismatch term."""
    n = place.n
    ids = {}
    cols = {e: np.zeros(n) for e in place.exposures}
    for k, (a, b) in enumerate(zip(place._a, place._b)):
        cols[a][k] -= 1.0; cols[b][k] += 1.0
    C = sum((place.v[i] + extra) * np.outer(cols[e], cols[e]) for i, e in enumerate(place.exposures))
    return C + (place.mismatch * place.sigma_ref) ** 2 * np.eye(n), cols


# Gaussian log density of `d` under covariance `C`, computed directly with slogdet.
def own_logpdf(d, C):
    s, ld = np.linalg.slogdet(2 * math.pi * C)
    return -0.5 * (ld + d @ np.linalg.solve(C, d))


# Build a prepared place from simulated truth for the marginal-likelihood checks.
def _prepared(seed, truth, **kw):
    g = V.generate(V.TruthSpec(truth=truth, **kw), np.random.default_rng(seed))
    p = bb.PreparedPlace(g["a"], g["b"], g["d"], np.ones(len(g["d"])), np.ones(len(g["d"])), 40.0, mismatch=0.05)
    p._a, p._b = g["a"], g["b"]
    return p


def test_h1_marginal_by_gauss_legendre_in_t_matches_the_module():
    p = _prepared(5, "H1", floor_fraction=0.08, n_pairs=10)
    c_eff = 40.0 * 0.05
    L0 = own_logpdf(p.d, own_cov(p)[0])
    x, w = np.polynomial.legendre.leggauss(60)
    total = 0.0
    for lo, hi in zip(np.arange(0, 12, 1.0), np.arange(1, 13, 1.0)):       # 12 panels on [0, 12], not a log grid
        t = 0.5 * (hi - lo) * x + 0.5 * (hi + lo)
        vals = np.array([math.exp(own_logpdf(p.d, own_cov(p, (c_eff * tt) ** 2)[0]) - L0) for tt in t])
        total += 0.5 * (hi - lo) * float(np.sum(w * vals * 2 / math.sqrt(2 * math.pi) * np.exp(-t * t / 2)))
    got = bb.evaluate(p)["log_bf_vs_H0"]["H1"]
    assert got == pytest.approx(math.log(total), abs=5e-4)


def test_h2_marginal_by_dense_delta_quadrature_matches_the_module():
    p = _prepared(6, "H2", event_k=9.0, n_pairs=8)
    C, cols = own_cov(p)
    L0 = own_logpdf(p.d, C)
    terms = []
    for i, e in enumerate(p.exposures):
        s = 10.0 * math.sqrt(p.v[i])
        dl = np.linspace(-14 * s, 14 * s + 1e-9, 40001)
        ll = np.array([own_logpdf(p.d - x * cols[e], C) for x in dl[::20]])      # density evaluated on a 2001-point grid, trapezoid below
        grid = dl[::20]
        integrand = np.exp(ll - L0) * np.exp(-grid ** 2 / (2 * s * s)) / (s * math.sqrt(2 * math.pi))
        terms.append(math.log(np.trapezoid(integrand, grid)))
    ref = float(logsumexp(terms) - math.log(p.E))
    assert bb.evaluate(p)["log_bf_vs_H0"]["H2"] == pytest.approx(ref, abs=1e-4)
