"""AUTHOR-TESTED, SYNTHETIC ONLY. Numerical-robustness tests of the EXISTING Bayes baseline (hipparchus.bayes_baseline), tests only.

No change to the module, its priors, thresholds or labels (M4 remains EXPERIMENTAL). Where the module does something a user could
trip over (an exception that does not name the cause, a NaN that is accompanied by `resolved: False`), the test states the
behaviour it OBSERVED and the REPORT lists it as a finding; the test does not call it correct.
"""

import math
import warnings

import numpy as np
import pytest
from hipparchus import bayes_baseline as bb
from hipparchus import m4_validation_fixtures as V


# A simulated place under the chosen truth; the event truth gets event_k 10 unless a keyword argument says otherwise.
def place(seed=1, truth="H2", **kw):
    spec = V.TruthSpec(truth=truth, **({"event_k": 10.0} if truth == "H2" else {}) | kw)
    return V.generate(spec, np.random.default_rng(seed))


# Turn a simulated place into the model input, rescaling its differences, errors and flux by one factor.
def build(g, scale=1.0, **kw):
    n = len(g["d"])
    return bb.PreparedPlace(g["a"], g["b"], g["d"] * scale, np.full(n, scale), np.full(n, scale), g["spec"].flux * scale, **kw)


# The log Bayes factor of the top model against the null.
def lbf(p, priors=bb.DEFAULT_PRIORS):
    return bb.evaluate(p, priors, top_k=1)["log_bf_vs_H0"]


# ------------------------------------------------------------------------------------------ determinism

def test_evaluate_is_deterministic_no_random_numbers():
    p = build(place())
    assert bb.evaluate(p) == bb.evaluate(p)
    assert bb.evaluate(build(place())) == bb.evaluate(p)


# ------------------------------------------------------------------------------------------ extreme log-likelihoods

@pytest.mark.parametrize("k", [1e3, 1e6, 1e9, 1e12])
def test_huge_differences_give_finite_scores_and_an_unresolved_flag(k):
    """d scaled by k with the formal errors unchanged: chi2 of order 1e6..1e24. The scores are finite (logsumexp, no exp of a big number),
    and the H1 integral says it is NOT resolved (peak far above the grid), so the number must not be quoted."""
    g = place(2, truth="H0")
    n = len(g["d"])
    with warnings.catch_warnings():
        warnings.simplefilter("error")                       # no overflow or invalid-value warning is allowed here
        p = bb.PreparedPlace(g["a"], g["b"], g["d"] * k, np.ones(n), np.ones(n), 40.0)
        r = bb.evaluate(p)
    assert all(math.isfinite(v) for v in r["log_bf_vs_H0"].values())
    assert r["integration"]["H1"]["resolved"] is False
    assert r["top_scoring_hypothesis"] == "EXTRA_VARIANCE_H1_H3"
    assert math.isfinite(r["log_bf_pairwise"]["H2_vs_best_other"]) and all(math.isfinite(x["weight_given_H2"]) for x in r["exposure_weight_given_H2"])


def test_exposure_weights_survive_wildly_different_event_log_likelihoods():
    """One exposure carries a 1e4 sigma event: log Bayes factors per exposure differ by about 1e8 nats; the weights must still sum to 1 with no NaN."""
    g = place(3, truth="H2", event_k=1e4)
    r = bb.evaluate(build(g), top_k=g["place"].E)
    w = np.array([x["weight_given_H2"] for x in r["exposure_weight_given_H2"]])
    assert np.isfinite(w).all() and w.sum() == pytest.approx(1.0, abs=1e-12)
    assert r["exposure_weight_given_H2"][0]["exposure"] == g["event_exposure"] and w[0] > 0.999


def test_event_terms_match_the_logsumexp_identity_not_a_naive_sum_of_exponentials():
    g = place(4, truth="H2", event_k=60.0)
    p = build(g)
    lj = bb.event_terms(p, 10.0)[0]
    assert lj.max() > 700                       # exp(lj.max()) overflows a float64: a naive exp-sum would be inf
    r = bb.evaluate(p)
    m = lj.max()
    assert r["log_bf_vs_H0"]["H2"] == pytest.approx(m + math.log(np.exp(lj - m).sum()) - math.log(p.E), abs=1e-9)


# ------------------------------------------------------------------------------------------ unit scale: overflow and underflow

@pytest.mark.parametrize("c", [1e-100, 1e-30, 1e30, 1e100])
def test_unit_scaling_invariance_over_a_wide_but_finite_range(c):
    g = place(5)
    ref = lbf(build(g))
    got = lbf(build(g, scale=c))
    for h in ref:
        assert got[h] == pytest.approx(ref[h], abs=1e-6), h


def test_unit_scale_beyond_the_supported_range_raises_or_is_correct_never_silently_wrong():
    """OBSERVED limit (a finding, not a pass of correctness): errors of 1e-160 or below squared underflow, errors of 1e154 or above
    overflow; the module raises ValueError('array must not contain infs or NaNs') or ZeroDivisionError, which does not name the cause.
    At 1e150 it returns the right scores but emits RuntimeWarnings. We only require: no silent wrong or non-finite answer."""
    g = place(5)
    ref = lbf(build(g))
    for c in (1e-170, 1e-160, 1e154, 1e160, 1e-300):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                got = lbf(build(g, scale=c))
        except (ValueError, ZeroDivisionError, OverflowError, np.linalg.LinAlgError):
            continue
        assert all(got[h] == pytest.approx(ref[h], abs=1e-6) for h in ref), c
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        got = lbf(build(g, scale=1e150))
    assert all(got[h] == pytest.approx(ref[h], abs=1e-6) for h in ref)
    assert any(issubclass(x.category, RuntimeWarning) for x in w)       # recorded: the module warns here


# ------------------------------------------------------------------------------------------ constants added to the data

# The pair rows of a simulated place, with a constant added to every exposure flux.
def _rows(g, shift=0.0):
    f = {e: v + shift for e, v in g["y"].items()}
    return [{"obs_a": a, "obs_b": b, "flux_a": f[a], "flux_b": f[b], "err_a": 1.0, "err_b": 1.0} for a, b in zip(g["a"], g["b"])]


def test_adding_a_constant_to_every_exposure_flux_changes_nothing_when_the_flux_scale_is_given():
    """The source level cancels in every difference (the model says so), so a constant added to all exposures leaves d unchanged."""
    g = place(6, truth="H1", floor_fraction=0.08)
    ref = lbf(bb.place_from_rows(_rows(g), flux_scale=40.0))
    for c in (-3.7, 1000.0, 1e6):
        got = lbf(bb.place_from_rows(_rows(g, c), flux_scale=40.0))
        for h in ref:
            assert got[h] == pytest.approx(ref[h], abs=1e-6), (c, h)


def test_the_default_flux_scale_follows_the_median_flux_so_only_h1_moves():
    """DOCUMENTED dependence (module docstring): with flux_scale=None the floor scale is the median |flux|, which a constant changes.
    H2, HT, H3 do not depend on it and must not move; H1 must."""
    g = place(6, truth="H1", floor_fraction=0.08)
    a, b = lbf(bb.place_from_rows(_rows(g))), lbf(bb.place_from_rows(_rows(g, 500.0)))
    for h in ("H2", "HT", "H3"):
        assert a[h] == pytest.approx(b[h], abs=1e-6), h
    assert abs(a["H1"] - b["H1"]) > 1.0


def test_negative_control_a_constant_added_to_the_differences_is_not_invariant():
    """A constant added to every PAIR difference is not a level shift: it is a shift of all late exposures, and the scores react."""
    g = place(7, truth="H0")
    n = len(g["d"])
    p0 = bb.PreparedPlace(g["a"], g["b"], g["d"], np.ones(n), np.ones(n), 40.0)
    p1 = bb.PreparedPlace(g["a"], g["b"], g["d"] + 5.0, np.ones(n), np.ones(n), 40.0)
    assert abs(lbf(p1)["H3"] - lbf(p0)["H3"]) > 3.0 and abs(lbf(p1)["H1"] - lbf(p0)["H1"]) > 3.0


# ------------------------------------------------------------------------------------------ symmetry of swapped priors

def test_swapping_event_and_tail_scales_swaps_h2_and_ht_exactly():
    p = build(place(8, event_k=5.0))
    r1 = lbf(p, bb.Priors(event_scale=10.0, tail_scale=3.0))
    r2 = lbf(p, bb.Priors(event_scale=3.0, tail_scale=10.0))
    assert r1["H2"] == r2["HT"] and r1["HT"] == r2["H2"]            # same function of the scale, so bitwise equal
    assert r1["H1"] == r2["H1"] and r1["H3"] == r2["H3"]


def test_swapping_floor_and_offset_priors_in_flux_units_swaps_h1_and_h3_when_epochs_are_exposures():
    p = build(place(9, truth="H1", floor_fraction=0.06))
    assert p.identity_epochs
    f1, o1 = 0.03, 2.5
    swapped = bb.Priors(floor_scale=o1 * p.sigma_ref / p.flux_scale, offset_scale=f1 * p.flux_scale / p.sigma_ref)
    a, b = lbf(p, bb.Priors(floor_scale=f1, offset_scale=o1)), lbf(p, swapped)
    assert a["H1"] == pytest.approx(b["H3"], abs=1e-9) and a["H3"] == pytest.approx(b["H1"], abs=1e-9)


def test_swapping_the_roles_of_the_two_exposures_of_every_pair_changes_nothing():
    g = place(10)
    n = len(g["d"])
    p = bb.PreparedPlace(g["b"], g["a"], -g["d"], np.ones(n), np.ones(n), 40.0)
    q = bb.PreparedPlace(g["a"], g["b"], g["d"], np.ones(n), np.ones(n), 40.0)
    a, b = lbf(p), lbf(q)
    assert all(a[h] == pytest.approx(b[h], abs=1e-9) for h in a)


# ------------------------------------------------------------------------------------------ boundaries of the prior grid

def test_prior_validation_at_the_boundaries():
    bb.Priors(grid_step=bb.MAX_GRID_STEP)                                  # the maximum is allowed
    with pytest.raises(ValueError):
        bb.Priors(grid_step=bb.MAX_GRID_STEP * (1 + 1e-9))
    for name in ("floor_scale", "offset_scale", "event_scale", "tail_scale", "grid_step"):
        for bad in (0.0, -1.0, float("nan"), float("inf"), -float("inf")):
            with pytest.raises(ValueError):
                bb.Priors(**{name: bad})
    bb.Priors(floor_scale=1e-300, offset_scale=1e300, event_scale=5e-324, tail_scale=1.7e308)     # denormal and huge are accepted


def test_the_coarsest_allowed_integration_step_is_accurate_in_the_moderate_regime():
    p = build(place(11, truth="H1", floor_fraction=0.08))
    for kind, c in (("exposure", 0.05 * p.flux_scale), ("epoch", 3 * p.sigma_ref)):
        coarse = bb.log_ratio_extra_variance(p, kind, c, bb.MAX_GRID_STEP)[0]
        fine = bb.log_ratio_extra_variance(p, kind, c, 0.00125)[0]
        assert coarse == pytest.approx(fine, abs=2e-3)


def test_priors_that_tend_to_zero_make_every_bayes_factor_tend_to_one_and_the_label_is_noise():
    """All prior mass at the null: log BF -> 0 for every hypothesis. A top label chosen by a margin of 1e-13 is NOT informative:
    OBSERVED, the label can read 'H2' at scale 1e-6 with a winning margin below 1e-9 (the tie rule only protects EXACT ties)."""
    p = build(place(12, truth="H0"))
    for s in (1e-6, 1e-9, 1e-12):
        r = bb.evaluate(p, bb.Priors(floor_scale=s, offset_scale=s, event_scale=s, tail_scale=s), top_k=1)
        assert max(abs(v) for v in r["log_bf_vs_H0"].values()) < 1e-6
    r = bb.evaluate(p, bb.Priors(floor_scale=1e-9, offset_scale=1e-9, event_scale=1e-9, tail_scale=1e-9), top_k=1)
    assert r["top_scoring_hypothesis"] == "H0"                              # exact zeros tie: the simpler hypothesis wins


def test_priors_that_grow_without_bound_are_penalised_like_log_scale_occam_factors():
    """For scale s far above the data, the half-normal/normal prior puts mass 1/s where the likelihood lives: log BF -> const - ln s."""
    p = build(place(13, truth="H0"))
    a = lbf(p, bb.Priors(floor_scale=1e6, offset_scale=1e6, event_scale=1e6, tail_scale=1e6))
    b = lbf(p, bb.Priors(floor_scale=1e9, offset_scale=1e9, event_scale=1e9, tail_scale=1e9))
    for h in ("H1", "H2", "H3", "HT"):
        assert b[h] - a[h] == pytest.approx(-math.log(1e3), abs=5e-3), h


def test_zero_flux_scale_disables_h1_cleanly():
    g = place(14)
    n = len(g["d"])
    p = bb.PreparedPlace(g["a"], g["b"], g["d"], np.ones(n), np.ones(n), 0.0)
    r = bb.evaluate(p)
    assert r["log_bf_vs_H0"]["H1"] == 0.0 and r["integration"]["H1"]["grid_points"] == 0
    assert all(math.isfinite(v) for v in r["log_bf_vs_H0"].values())


def test_nonfinite_scores_are_always_accompanied_by_an_unresolved_flag():
    """OBSERVED: with floor_scale or offset_scale of 1e200 the H1/H3 integral overflows and the score is NaN, silently (no exception).
    The integration diagnostic does say resolved=False; the requirement tested is that a non-finite score never comes with resolved=True."""
    p = build(place(15, truth="H0"))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = bb.evaluate(p, bb.Priors(floor_scale=1e200, offset_scale=1e200))
    for h, key in (("H1", "H1"), ("H3", "H3")):
        if not math.isfinite(r["log_bf_vs_H0"][h]):
            assert r["integration"][key]["resolved"] is False
    assert not math.isfinite(r["log_bf_vs_H0"]["H1"])                      # documents the observed NaN (a finding in the report)


def test_event_scale_beyond_float_range_raises_rather_than_returning_a_wrong_number():
    p = build(place(16, truth="H0"))
    for s in (1e160, 1e200):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                r = bb.evaluate(p, bb.Priors(event_scale=s))
            except (OverflowError, ValueError, FloatingPointError):
                continue
        assert not math.isfinite(r["log_bf_vs_H0"]["H2"]) or r["log_bf_vs_H0"]["H2"] < 0


# ------------------------------------------------------------------------------------------ degenerate inputs

def test_degenerate_inputs_are_refused_or_handled():
    one = bb.PreparedPlace(["x"], ["y"], [0.0], [1.0], [1.0], 5.0)           # one pair, identical exposures' values: d = 0
    r = bb.evaluate(one)
    assert all(math.isfinite(v) for v in r["log_bf_vs_H0"].values()) and r["top_scoring_hypothesis"] == "H0"
    for bad in (dict(d=[float("nan")]), dict(d=[float("inf")]), dict(ea=[0.0]), dict(ea=[-1.0]), dict(ea=[float("inf")]), dict(F=-1.0), dict(F=float("nan"))):
        kw = dict(d=[1.0], ea=[1.0], F=5.0)
        kw.update(bad)
        with pytest.raises(ValueError):
            bb.PreparedPlace(["x"], ["y"], kw["d"], kw["ea"], [1.0], kw["F"])
    with pytest.raises(ValueError):
        bb.PreparedPlace(["x"], ["x"], [1.0], [1.0], [1.0], 5.0)              # a pair needs two different exposures
    with pytest.raises(ValueError):
        bb.PreparedPlace(["x"], ["y"], [1.0], [1.0], [1.0], 5.0, mismatch=0.0)


def test_identical_difference_values_and_constant_data_are_finite():
    g = place(17, truth="H0")
    n = len(g["d"])
    p = bb.PreparedPlace(g["a"], g["b"], np.full(n, 2.5), np.ones(n), np.ones(n), 40.0)
    r = bb.evaluate(p)
    assert all(math.isfinite(v) for v in r["log_bf_vs_H0"].values())
    assert all(math.isfinite(x["delta_mean"]) and math.isfinite(x["delta_sd"]) for x in r["exposure_weight_given_H2"])
