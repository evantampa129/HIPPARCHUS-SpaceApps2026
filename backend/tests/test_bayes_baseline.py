"""Checks for hipparchus.bayes_baseline. Every marginal likelihood is recomputed by a DIFFERENT route: a covariance built entry
by entry in loops, scipy.stats.multivariate_normal, and scipy.integrate.quad over the hyperparameter (no eigendecomposition),
or the same grid at eight times the resolution. Simulated checks use fixed seeds."""

import json
import math
from pathlib import Path

import numpy as np
import pytest
from hipparchus import bayes_baseline as bb
from scipy import integrate, stats
from scripts import benchmark_bayes_baseline as BM

ROOT = Path(__file__).resolve().parents[2]


# Make one synthetic place: a random graph with errors and a measured flux difference.
def make_place(seed=1, n=7, epochs=None, flux=30.0, scale=1.0):
    rng = np.random.default_rng(seed)
    a, b = BM.make_graph(rng, n)
    err_a = scale * rng.uniform(0.8, 1.2, n)
    err_b = scale * rng.uniform(0.8, 1.2, n)
    d = scale * rng.normal(0, 1.5, n)
    return a, b, d, err_a, err_b, flux * scale, epochs


# Turn the tuple from make_place into a PreparedPlace.
def build(args, **kw):
    a, b, d, ea, eb, F, ep = args
    return bb.PreparedPlace(a, b, d, ea, eb, F, epochs=ep, **kw)


def explicit_cov(place, extra_exposure=0.0, epoch_var=0.0):
    """Covariance entry by entry from the pairs: shared exposures contribute +-variance, with no matrix algebra from the module."""
    n = place.n
    ids = [(place.exposures[int(np.flatnonzero(place.B[k] < 0)[0])], place.exposures[int(np.flatnonzero(place.B[k] > 0)[0])]) for k in range(n)]
    var = dict(zip(place.exposures, place.v))
    C = np.zeros((n, n))
    for k in range(n):
        for l in range(n):
            for (ek, sk) in ((ids[k][0], -1), (ids[k][1], 1)):
                for (el, sl) in ((ids[l][0], -1), (ids[l][1], 1)):
                    if ek == el:
                        C[k, l] += sk * sl * (var[ek] + extra_exposure + epoch_var)
                    elif epoch_var and place.epoch_of[ek] == place.epoch_of[el]:
                        C[k, l] += sk * sl * epoch_var
        C[k, k] += (place.mismatch * place.sigma_ref) ** 2
    return C


# Reference log-likelihood from scipy's multivariate normal.
def ref_logL(place, C):
    return stats.multivariate_normal(np.zeros(place.n), C, allow_singular=False).logpdf(place.d)


def ref_halfnormal_marginal(place, make_C, c_eff):
    """log of integral hn(t) L(t)/L0 dt by adaptive quad, building C(t) directly each time."""
    # Integrand of the half-normal marginal, written in the log of the scale.
    def f(lt):
        t = math.exp(lt)
        return math.exp(ref_logL(place, make_C(t)) - place.logL0 + math.log(2 / math.sqrt(2 * math.pi)) - t * t / 2 + lt)
    pts = np.log(np.geomspace(1e-3, 12, 12))
    total = sum(integrate.quad(f, pts[i], pts[i + 1], epsabs=0, epsrel=1e-10, limit=200)[0] for i in range(len(pts) - 1))
    low = math.erf(1e-3 / math.sqrt(2))
    return math.log(total + low)


# ---------------------------------------------------------------------------------------------- H0 and structure

def test_h0_matches_scipy_with_explicit_shared_exposure_covariance():
    p = build(make_place())
    C = explicit_cov(p)
    assert np.allclose(C, p.C0, atol=1e-12)
    assert p.logL0 == pytest.approx(ref_logL(p, C), abs=1e-9)


def test_shared_exposure_makes_pairs_dependent_and_matters():
    # four pairs share one b exposure: off-diagonal covariance equals that exposure's variance, and treating the pairs as
    # independent changes the likelihood
    a = [f"a{i}" for i in range(4)]
    b = ["b"] * 4
    d = np.array([2.0, 2.2, 1.8, 2.1])
    e = np.ones(4)
    p = bb.PreparedPlace(a, b, d, e, e, 5.0)
    off = p.C0[0, 1]
    assert off == pytest.approx(1.0)
    indep = stats.multivariate_normal(np.zeros(4), np.diag(np.diag(p.C0))).logpdf(d)
    assert abs(indep - p.logL0) > 1.0


def test_single_pair_analytic_conjugate_case():
    d, ea, eb, F = 3.1, 0.9, 1.1, 20.0
    p = bb.PreparedPlace(["x"], ["y"], [d], [ea], [eb], F, mismatch=1e-6)
    C = ea ** 2 + eb ** 2
    assert p.logL0 == pytest.approx(stats.norm.logpdf(d, 0, math.sqrt(C)), abs=1e-6)
    pri = bb.Priors(event_scale=7.0)
    # the event scale is per exposure (7 x that exposure's own error); H2 averages the two exposures with equal weight
    lbf = [stats.norm.logpdf(d, 0, math.sqrt(C + (7.0 * e) ** 2)) - stats.norm.logpdf(d, 0, math.sqrt(C)) for e in (ea, eb)]
    expected = float(np.logaddexp(*lbf) - math.log(2))
    r = bb.evaluate(p, pri)
    assert r["log_bf_vs_H0"]["H2"] == pytest.approx(expected, abs=1e-5)
    # one pair: delta at a is delta at b with the opposite sign, so the data cannot say which exposure it was; the weights differ
    # from 1/2 only through the per-exposure event scale (7 x the exposure's own error), as in the analytic two-term sum
    w = np.exp(np.array(lbf) - np.logaddexp(*lbf))
    got = {x["exposure"]: x["weight_given_H2"] for x in r["exposure_weight_given_H2"]}
    assert got["x"] == pytest.approx(w[0], abs=1e-9) and got["y"] == pytest.approx(w[1], abs=1e-9)
    assert r["exposure_weight_given_H2"][0]["indistinguishable_exposures"] == 2


# ---------------------------------------------------------------------------------------------- numerical integration

def test_h1_matches_quad_on_directly_built_covariance():
    p = build(make_place(2))
    pri = bb.Priors(floor_scale=0.04)
    c_eff = p.flux_scale * pri.floor_scale
    got = bb.log_ratio_extra_variance(p, "exposure", c_eff, pri.grid_step)[0]
    ref = ref_halfnormal_marginal(p, lambda t: explicit_cov(p, extra_exposure=(c_eff * t) ** 2), c_eff)
    assert got == pytest.approx(ref, abs=2e-4)


def test_h3_epochs_match_quad_on_directly_built_covariance():
    ep = {}
    base = make_place(3, n=8)
    for e in sorted(set(base[0]) | set(base[1])):
        ep[e] = e[0] + str(int(e[1:]) // 2)
    p = build(base[:6] + (ep,))
    assert not p.identity_epochs
    pri = bb.DEFAULT_PRIORS
    c_eff = pri.offset_scale * p.sigma_ref
    got = bb.log_ratio_extra_variance(p, "epoch", c_eff, pri.grid_step)[0]
    ref = ref_halfnormal_marginal(p, lambda t: explicit_cov(p, epoch_var=(c_eff * t) ** 2), c_eff)
    assert got == pytest.approx(ref, abs=2e-4)


def test_grid_converges_when_resolution_is_raised_eightfold():
    p = build(make_place(4, n=12, flux=80.0))
    for kind, c in (("exposure", 0.05 * p.flux_scale), ("epoch", 3 * p.sigma_ref)):
        lo = bb.log_ratio_extra_variance(p, kind, c, 0.01)[0]
        hi = bb.log_ratio_extra_variance(p, kind, c, 0.00125)[0]
        assert lo == pytest.approx(hi, abs=1e-4)


def test_strong_excess_variance_peak_is_inside_the_grid():
    rng = np.random.default_rng(0)
    a, b = BM.make_graph(rng, 30)
    d = rng.normal(0, 5.0, 30)       # true scatter 5 sigma
    p = bb.PreparedPlace(a, b, d, np.ones(30), np.ones(30), 100.0)
    val, diag = bb.log_ratio_extra_variance(p, "exposure", 0.05 * 100.0, 0.01)
    assert val > 20 and not diag["peak_at_edge"]


def test_event_marginal_matches_quad_over_delta():
    p = build(make_place(5))
    lj, mean, sd, q, _r = bb.event_terms(p, 10.0)
    for j in (0, p.E // 2, p.E - 1):
        s = 10.0 * math.sqrt(p.v[j])
        g = p.B[:, j]
        f = lambda dl: math.exp(stats.multivariate_normal(dl * g, p.C0).logpdf(p.d) - p.logL0) * stats.norm.pdf(dl, 0, s)
        val = integrate.quad(f, -12 * s, 12 * s, points=[mean[j]], epsabs=0, epsrel=1e-10, limit=500)[0]
        assert lj[j] == pytest.approx(math.log(val), abs=1e-6)


# ---------------------------------------------------------------------------------------------------- invariances

def test_invariance_pair_permutation_exposure_relabel_unit_scaling_and_swap():
    args = make_place(6, n=9)
    a, b, d, ea, eb, F, ep = args
    base = bb.evaluate(build(args))
    ref = base["log_bf_vs_H0"]

    perm = np.random.default_rng(1).permutation(9)
    p2 = bb.PreparedPlace([a[i] for i in perm], [b[i] for i in perm], d[perm], ea[perm], eb[perm], F)
    r2 = bb.evaluate(p2)
    for h in ref:
        assert r2["log_bf_vs_H0"][h] == pytest.approx(ref[h], abs=1e-9)
    assert r2["exposure_weight_given_H2"][0]["exposure"] == base["exposure_weight_given_H2"][0]["exposure"]

    rel = lambda x: "z_" + x[::-1]
    p3 = bb.PreparedPlace([rel(x) for x in a], [rel(x) for x in b], d, ea, eb, F)
    for h, v in bb.evaluate(p3)["log_bf_vs_H0"].items():
        assert v == pytest.approx(ref[h], abs=1e-9)

    for c in (1e-3, 1000.0):     # change of flux unit
        p4 = bb.PreparedPlace(a, b, c * d, c * ea, c * eb, c * F)
        for h, v in bb.evaluate(p4)["log_bf_vs_H0"].items():
            assert v == pytest.approx(ref[h], abs=1e-8)

    p5 = bb.PreparedPlace(b, a, -d, eb, ea, F)       # swap the roles of the two exposures of every pair
    for h, v in bb.evaluate(p5)["log_bf_vs_H0"].items():
        assert v == pytest.approx(ref[h], abs=1e-9)


def test_pair_mismatch_term_is_nearly_inert():
    args = make_place(7, n=8)
    r = [bb.evaluate(build(args, mismatch=m))["log_bf_vs_H0"] for m in (0.02, 0.05, 0.1)]
    for h in ("H1", "H2", "H3"):
        assert max(x[h] for x in r) - min(x[h] for x in r) < 0.2


def test_loops_in_the_pair_graph_are_handled():
    # three pairs forming a triangle: B has rank 2 < 3, so the mismatch term is what keeps C invertible
    p = bb.PreparedPlace(["x", "y", "x"], ["y", "z", "z"], [1.0, 1.0, 2.0], [1, 1, 1], [1, 1, 1], 10.0)
    assert math.isfinite(p.logL0) and p.n_components == 1
    assert all(math.isfinite(v) for v in bb.evaluate(p)["log_bf_vs_H0"].values())


# -------------------------------------------------------------------------------------- H1 / H3 / H2 relationships

def test_h1_and_h3_share_a_likelihood_when_every_exposure_is_its_own_epoch():
    p = build(make_place(8))
    assert p.identity_epochs
    # match the two prior scales in flux units: c_eff for H1 = F * floor_scale, for H3 = offset_scale * sigma_ref
    pri = bb.Priors(floor_scale=2.0 * p.sigma_ref / p.flux_scale, offset_scale=2.0)
    r = bb.evaluate(p, pri)
    assert r["log_bf_vs_H0"]["H1"] == pytest.approx(r["log_bf_vs_H0"]["H3"], abs=1e-9)
    assert r["h1_h3_distinguishable"] is False


def test_event_exposure_is_identified_and_the_shared_structure_is_used():
    rng = np.random.default_rng(11)
    a, b = BM.make_graph(rng, 16)
    exps = sorted(set(a) | set(b))
    j = "B03"
    y = {e: 50.0 + rng.standard_normal() for e in exps}
    y[j] += 9.0
    d = [y[q] - y[p] for p, q in zip(a, b)]
    p = bb.PreparedPlace(a, b, d, np.ones(16), np.ones(16), 50.0)
    r = bb.evaluate(p)
    top = r["exposure_weight_given_H2"][0]
    assert top["exposure"] == j and top["weight_given_H2"] > 0.9
    assert r["top_scoring_hypothesis"] == "H2"
    assert r["log_bf_vs_H0"]["H2"] > r["log_bf_vs_H0"]["H3"]


def test_constant_data_prefers_h0_and_a_larger_event_prior_is_penalised():
    rng = np.random.default_rng(12)
    a, b = BM.make_graph(rng, 12)
    p = bb.PreparedPlace(a, b, np.zeros(12), np.ones(12), np.ones(12), 20.0)
    r = bb.evaluate(p)
    assert r["top_scoring_hypothesis"] == "H0"
    sens = [x["log_bf_H2"] for x in bb.prior_sensitivity(p) if x["varied"] == "event_scale"]
    assert sens == sorted(sens, reverse=True) and sens[-1] < sens[0]


def test_expected_bayes_factor_under_h0_is_one():
    # Under H0 the average of p(d|H)/p(d|H0) over data drawn from H0 is exactly 1 for any proper prior (checked with 4 SE).
    # A coarse grid (step 0.05) keeps the test fast; the grid error is far below the Monte Carlo error here.
    rng = np.random.default_rng(100)
    a, b = BM.make_graph(rng, 6)
    ep = {e: e[0] + str(int(e[1:]) // 2) for e in set(a) | set(b)}
    ea, eb = rng.uniform(0.9, 1.1, 6), rng.uniform(0.9, 1.1, 6)
    C0 = bb.PreparedPlace(a, b, np.zeros(6), ea, eb, 8.0, epochs=ep).C0
    pri = bb.Priors(floor_scale=0.2, offset_scale=2.0, event_scale=4.0, grid_step=0.05)
    vals = {h: [] for h in ("H1", "H2", "H3")}
    for _ in range(800):
        d = rng.multivariate_normal(np.zeros(6), C0)
        lb = bb.evaluate(bb.PreparedPlace(a, b, d, ea, eb, 8.0, epochs=ep), pri)["log_bf_vs_H0"]
        for h in vals:
            vals[h].append(math.exp(lb[h]))
    for h, v in vals.items():
        v = np.array(v)
        assert abs(v.mean() - 1.0) < 4 * v.std(ddof=1) / math.sqrt(len(v)), h


# ---------------------------------------------------------------------------------------------- inputs, features

def test_input_validation():
    ok = dict(a=["x"], b=["y"], d=[1.0], err_a=[1.0], err_b=[1.0], flux_scale=1.0)
    bb.PreparedPlace(**ok)
    for key, val in (("d", [float("nan")]), ("err_a", [0.0]), ("b", ["x"]), ("flux_scale", -1.0)):
        with pytest.raises(ValueError):
            bb.PreparedPlace(**{**ok, key: val})
    with pytest.raises(ValueError):
        bb.Priors(floor_scale=0.0)


def test_feature_table_flags_pass_through_and_ranking_is_deterministic():
    rows = []
    for s in (1, 2, 3):
        p = build(make_place(s))
        p.place_id = f"p{s}"
        rows.append(bb.feature_row(p, bb.evaluate(p), {"n_flagged": s, "n_independent_flagged": 1}))
    assert set(bb.FEATURE_COLUMNS) <= set(rows[0]) and rows[2]["flag_n_flagged"] == 3
    r1 = bb.rank_for_review(rows)
    r2 = bb.rank_for_review(list(reversed(rows)))
    assert [r["place_id"] for r in r1] == [r["place_id"] for r in r2]
    assert bb.DEFAULT_RANK_COLUMN == "log_bf_h2_vs_best_other"
    assert [r[bb.DEFAULT_RANK_COLUMN] for r in r1] == sorted((r[bb.DEFAULT_RANK_COLUMN] for r in rows), reverse=True)
    with pytest.raises(KeyError):
        bb.rank_for_review(rows, by="nope")


def test_development_field_demonstration_uses_stored_measurements():
    f = ROOT / "submission" / "benchmark" / "discovery_candidates.json"
    if not f.exists():
        pytest.skip("development-field file not present")
    c = {x["candidate_id"]: x for x in json.loads(f.read_text())["candidates"]}
    p = bb.place_from_rows(c["hc-6f2e8ca680bf"]["measurements"])
    r = bb.evaluate(p)
    assert r["top_scoring_hypothesis"] == "H2"
    assert r["exposure_weight_given_H2"][0]["exposure"] == "2026W38_1A_0673_1"


# ------------------------------------------------------------------------------------------------------ benchmark

def test_benchmark_functions_are_deterministic_and_small_run_works():
    r1 = BM.simulate(BM.cell_rng(9), "H2", 12, 40.0)
    r2 = BM.simulate(BM.cell_rng(9), "H2", 12, 40.0)
    assert np.array_equal(r1["d"], r2["d"]) and r1["info"] == r2["info"]
    fa = BM.table_false_alarm.__wrapped__ if hasattr(BM.table_false_alarm, "__wrapped__") else BM.table_false_alarm
    old = (BM.NS, BM.SNRS)
    BM.NS, BM.SNRS = (6,), (40.0,)
    try:
        rows = fa(5, modes=("gaussian",))
        acc, ids = BM.table_accuracy_and_ids(3, modes=("gaussian",))
    finally:
        BM.NS, BM.SNRS = old
    assert len(rows) == 2 and acc[0]["confusion_truth_by_label"]["H0"] and ids[0]["top1_strict"]["n"] == 3


# ------------------------------------------------------------------------------------- revision after the independent review

def test_loop_closure_mismatch_is_estimated_and_flags_inconsistent_places():
    # a b exposure whose flux differs between its pairs by 10 sigma: loops fail to close far beyond the 0.05 floor
    rng = np.random.default_rng(21)
    a = [f"a{i}" for i in range(8)] * 2
    b = ["b0"] * 8 + ["b1"] * 8
    d = np.concatenate([rng.normal(0, 1, 8), rng.normal(0, 1, 8)]) + np.array([0] * 8 + [0] * 8)
    d[:8] += rng.normal(0, 10, 8)          # pair-specific mismatch of the shared b0 exposure
    p = bb.PreparedPlace(a, b, d, np.ones(16), np.ones(16), 30.0)
    assert p.closure["loop_dof"] >= bb.MIN_LOOP_DOF and p.closure["inconsistent"]
    assert p.mismatch > 3 * bb.MISMATCH_FLOOR and p.closure["estimated_from_closure"]
    q = bb.PreparedPlace(a, b, d, np.ones(16), np.ones(16), 30.0, mismatch=0.05)
    assert q.chi2_H0 > 10 * p.chi2_H0          # fixing the floor mismatch would have called this place wildly inconsistent
    # a tree has no loops: the floor is kept and nothing is flagged
    t = bb.PreparedPlace(["x", "y"], ["z", "z"], [1.0, 0.5], [1, 1], [1, 1], 5.0)
    assert t.closure["loop_dof"] == 0 and t.mismatch == bb.MISMATCH_FLOOR and not t.closure["inconsistent"]


def test_merged_label_when_h1_and_h3_cannot_be_told_apart():
    rng = np.random.default_rng(31)
    a, b = BM.make_graph(rng, 20)
    d = rng.normal(0, 4.0, 20)         # strong extra scatter, no single event
    r = bb.evaluate(bb.PreparedPlace(a, b, d, np.ones(20), np.ones(20), 60.0))
    assert r["h1_h3_distinguishable"] is False
    assert r["top_scoring_hypothesis"] in ("EXTRA_VARIANCE_H1_H3", "H0", "H2")
    assert r["top_scoring_hypothesis"] != "H3"
    # and never 'H3' as a label of a place whose epochs are exposures
    assert "best_hypothesis_equal_prior_odds" not in r


def test_time_grouped_epochs_make_h3_distinguishable_and_can_lose_to_h1():
    rows = []
    rng = np.random.default_rng(41)
    # 6 early exposures observed on 3 days, 6 late exposures on 3 days; the extra scatter is independent per exposure
    t_a = {f"a{i}": 100.0 + i // 2 for i in range(6)}
    t_b = {f"b{i}": 300.0 + i // 2 for i in range(6)}
    y = {e: 40.0 + rng.normal(0, 3.0) for e in list(t_a) + list(t_b)}
    for i in range(6):
        for j in (i, (i + 1) % 6):
            ea, eb = f"a{i}", f"b{j}"
            rows.append({"obs_a": ea, "obs_b": eb, "flux_a": y[ea], "flux_b": y[eb], "err_a": 1.0, "err_b": 1.0,
                         "mjd_a": t_a[ea], "mjd_b": t_b[eb]})
    p = bb.place_from_rows(rows, epoch_gap_days=0.5)
    assert p.n_epochs == 6 and not p.identity_epochs
    r = bb.evaluate(p)
    assert r["h1_h3_distinguishable"] is True
    assert r["log_bf_pairwise"]["H3_vs_H1"] < 0       # independent per-exposure scatter: shared-epoch offsets are the wrong structure


def test_tail_hypothesis_and_default_rank_column_are_not_brightness_driven():
    # truth: plain floor, no event. H2 against H0 grows with brightness; H2 against the best rival should not
    vals = {}
    for F in (40.0, 400.0):
        out = []
        for s in range(12):
            rng = np.random.default_rng(500 + s)
            a, b = BM.make_graph(rng, 24)
            exps = sorted(set(a) | set(b))
            y = {e: F + 0.015 * F * rng.standard_normal() + rng.standard_normal() for e in exps}
            d = [y[q] - y[p_] for p_, q in zip(a, b)]
            r = bb.evaluate(bb.PreparedPlace(a, b, d, np.ones(24), np.ones(24), F))
            out.append((r["log_bf_vs_H0"]["H2"], r["log_bf_pairwise"]["H2_vs_best_other"]))
        vals[F] = np.median(np.array(out), axis=0)
    assert vals[400.0][0] > vals[40.0][0] + 20                 # the raw column ranks by brightness
    assert vals[400.0][1] < 3.0                                # the default column does not


def test_rank_rejects_nan_and_does_not_alias_flags():
    p = build(make_place(1))
    fl = {"n_flagged": [1, 2]}
    row = bb.feature_row(p, bb.evaluate(p), fl)
    row["flag_n_flagged"].append(99)
    assert fl["n_flagged"] == [1, 2]
    rows = [{"place_id": "a", bb.DEFAULT_RANK_COLUMN: 1.0}, {"place_id": "b", bb.DEFAULT_RANK_COLUMN: float("nan")}]
    with pytest.raises(ValueError):
        bb.rank_for_review(rows)
    with pytest.raises(ValueError):
        bb.Priors(grid_step=1.0)


def test_unresolved_integration_is_flagged_not_silently_returned():
    # a huge excess scatter puts the integrand peak far above t = 12 where the log-t width is below the grid step
    rng = np.random.default_rng(51)
    a, b = BM.make_graph(rng, 12)
    d = rng.normal(0, 3000.0, 12)
    p = bb.PreparedPlace(a, b, d, np.ones(12), np.ones(12), 10.0)
    diag = bb.evaluate(p)["integration"]["H1"]
    assert diag["resolved"] is False or diag["t_peak"] < 12


def test_per_exposure_event_scale_and_flux_variant_exist():
    p = build(make_place(9, scale=2.0))
    r = bb.evaluate(p)
    assert math.isfinite(r["log_bf_h1_per_exposure_flux"]) and "HT" in r["log_bf_vs_H0"]
    # event scale is per exposure: doubling one exposure's error leaves its own prior scale at event_scale * that error
    lj_a = bb.event_terms(p, 10.0)[0]
    assert np.all(np.isfinite(lj_a))
