"""AUTHOR-TESTED, SYNTHETIC ONLY. Independent null-model checks of the existing M2 statistics (read-only use).

Nothing here changes an M2 function, threshold or label. We run the EXISTING functions of hipparchus.falsealarm and
scripts.m2_feasibility_simulations on synthetic null data with a known generator (hipparchus.m2_null_fixtures) and compare
with independent references and the calibration checker of hipparchus.m2_calibration_tests. Passing says the code agrees with
the closed forms on Gaussian synthetic nulls; it is NOT real-sky validation and does not calibrate M2.

Seeds are fixed. The checker splits a family level of 1e-3 over its checks (Bonferroni; see its docstring), so a correct
procedure fails a run with probability about 1e-3 for a NEW seed; with the seeds used here the outcome is deterministic.
"""

import math

import numpy as np
import pytest
from hipparchus import falsealarm as F
from hipparchus import m2_calibration_tests as C
from hipparchus import m2_null_fixtures as X
from scipy import stats
from scripts import m2_feasibility_simulations as S

TABLE = S.RangeCdfTable(18)


# ============================================================================================ (a) references vs scipy

@pytest.mark.parametrize("z", [0.0, 0.3, 1.0, 1.96, 3.0, 5.0, 8.0])
def test_normal_tail_closed_form_matches_scipy(z):
    assert C.normal_two_sided_p(z) == pytest.approx(2 * stats.norm.sf(z), rel=1e-12)
    assert C.normal_upper_p(z) == pytest.approx(stats.norm.sf(z), rel=1e-12)
    assert C.normal_two_sided_p(-z) == C.normal_two_sided_p(z)


@pytest.mark.parametrize("dof", [2, 4, 8, 18, 40])
@pytest.mark.parametrize("x", [0.01, 1.0, 5.0, 20.0, 60.0, 150.0])
def test_even_dof_chi2_closed_form_matches_scipy(dof, x):
    assert C.chi2_sf_even_dof(x, dof) == pytest.approx(stats.chi2.sf(x, dof), rel=1e-9, abs=1e-300)


def test_fisher_combination_closed_form_matches_scipy_and_the_script_helper():
    for n_places, n_pairs in ((14, 1), (14, 9), (3, 9), (56, 4)):
        got = S.fisher_disjoint_pairs_min_p(n_places, n_pairs)
        ref = C.fisher_combined_p([1.0 / n_places] * n_pairs)
        assert got == pytest.approx(ref, rel=1e-9)
    ps = np.random.default_rng(3).random(7)
    assert C.fisher_combined_p(ps) == pytest.approx(stats.combine_pvalues(ps, method="fisher")[1], rel=1e-9)


def test_per_pair_fisher_matches_explicit_loops_on_a_small_array():
    z = np.random.default_rng(4).standard_normal((3, 5, 4))       # trials, places, disjoint pairs
    got = S.per_pair_fisher(z)
    for t in range(3):
        for i in range(5):
            ps = [sum(1 for j in range(5) if abs(z[t, j, k]) >= abs(z[t, i, k])) / 5 for k in range(4)]
            assert got[t, i] == pytest.approx(C.fisher_combined_p(ps), rel=1e-9)


def test_clopper_pearson_three_routes_agree():
    """falsealarm.clopper_pearson (beta quantiles), the checker's interval (beta quantiles), and bisection on exact binomial sums."""
    for n in (1, 7, 40, 300):
        for k in sorted({0, 1, n // 3, n // 2, n - 1, n}):
            lo, hi = F.clopper_pearson(k, n)
            blo, bhi = C.clopper_pearson_bisect(k, n)
            assert (lo, hi) == pytest.approx((blo, bhi), abs=1e-9)
            assert C.exact_binomial_interval(k, n, 0.05) == pytest.approx((lo, hi), abs=1e-12)


def test_clopper_pearson_boundaries_are_the_closed_forms():
    # k = 0: upper limit 1 - (alpha/2)^(1/n); k = n: lower limit (alpha/2)^(1/n)
    for n in (1, 10, 1000):
        assert F.clopper_pearson(0, n)[1] == pytest.approx(1 - 0.025 ** (1 / n), rel=1e-9)
        assert F.clopper_pearson(n, n)[0] == pytest.approx(0.025 ** (1 / n), rel=1e-9)


@pytest.mark.parametrize("n", [2, 5, 18, 60])
@pytest.mark.parametrize("r", [0.3, 1.0, 2.0, 3.5, 5.0])
def test_range_cdf_trapezoid_matches_adaptive_quadrature(n, r):
    assert S.range_cdf(r, n)[0] == pytest.approx(C.range_cdf_quad(r, n), abs=1e-10)


def test_range_cdf_upper_tail_is_limited_by_cancellation_not_by_the_formula():
    # 1 - range_cdf is a difference of two numbers near 1: its absolute error is about 1e-16, so a tail probability below
    # about 1e-10 carries a relative error of 1e-6 or more. We check the absolute accuracy (what the code can deliver) and record
    # the relative one: this bounds the usable p-value resolution of range_isf. NOT a defect of the model, a float limit.
    for r in (6.0, 7.0, 8.0):
        sf_quad = 1.0 - C.range_cdf_quad(r, 18)
        sf_code = 1.0 - S.range_cdf(r, 18)[0]
        assert abs(sf_quad - sf_code) < 1e-12


def test_range_isf_round_trips_through_the_independent_cdf():
    for p in (0.5, 0.05, 1e-3, 1e-6):
        r = S.range_isf(p, 18)
        assert 1.0 - C.range_cdf_quad(r, 18) == pytest.approx(p, rel=1e-6)


def test_range_table_matches_exact_cdf_in_the_upper_tail():
    for r in (2.5, 3.5, 4.5, 5.5, 6.5):
        assert 1.0 - TABLE(r) == pytest.approx(1.0 - C.range_cdf_quad(r, 18), rel=2e-3, abs=1e-9)


def test_rank_p_references_agree_with_the_existing_implementation():
    rng = np.random.default_rng(5)
    controls = np.round(rng.standard_normal(40), 1)       # rounded on purpose: many ties, which count AGAINST the test
    for t in (-3.0, 0.0, 0.5, 1.1, 5.0, float(controls[7])):
        ref = C.rank_p_bruteforce(t, controls)
        assert F.place_pvalue(t, controls) == ref
        assert F.place_pvalues([t], controls)[0] == ref
    null = np.append(controls, [np.nan, np.inf, -np.inf])
    for t in (0.0, 1.2, -2.0, float(controls[3])):
        assert F.empirical_pvalues([t], null)[0] == C.empirical_p_bruteforce(t, null)


def test_rank_p_null_cdf_is_the_exact_discrete_law_by_enumeration():
    # K + 1 exchangeable continuous values: the test's rank among them is uniform, so P(p = (1+g)/(K+1)) = 1/(K+1) for g = 0..K
    for k in (1, 4, 19):
        support = [(1 + g) / (k + 1) for g in range(k + 1)]
        for t in (0.0, 0.5 / (k + 1), 1 / (k + 1), 0.05, 0.3, 1.0):
            assert C.rank_p_null_cdf(t, k) == pytest.approx(sum(1 for s in support if s <= t * (1 + 1e-12)) / (k + 1))


def test_robust_scale_reference_and_the_normal_constant():
    z = np.random.default_rng(6).standard_normal(1001)
    assert F.robust_scale(z) == pytest.approx(C.robust_scale_reference(z), rel=1e-12)
    # population value: 1.4826 * MAD of N(0,1) = 1.4826 * Phi^-1(3/4); the constant 1.4826 is rounded, relative bias about 1.5e-6
    assert 1.4826 * stats.norm.ppf(0.75) == pytest.approx(1.0, abs=2e-6)


def test_certification_and_zero_exceedance_helpers_by_brute_force():
    for p in (0.1, 0.01, 1e-3):
        n = S.n_null_for_zero_exceedance(p)
        assert (1 - p) ** n <= 0.05 < (1 - p) ** (n - 1)          # smallest N whose zero-exceedance upper limit is <= p
    # the inflation root: the tail at z is inflated by `inflation` when the true scale is r times the assumed one
    for z, infl in ((3.0, 2.0), (4.0, 3.0)):
        r = S.scale_error_for_inflation(z, infl)
        assert stats.norm.sf(z / r) / stats.norm.sf(z) == pytest.approx(infl, rel=1e-9)
        lo, hi = 1.0, 3.0
        for _ in range(80):
            mid = 0.5 * (lo + hi)
            lo, hi = (mid, hi) if C.normal_upper_p(z / mid) / C.normal_upper_p(z) < infl else (lo, mid)
        assert r == pytest.approx(0.5 * (lo + hi), rel=1e-9)


# ============================================================================================ (b) the checker itself

def test_checker_passes_a_true_uniform_and_is_deterministic_in_the_seed():
    draw = lambda rng, n: rng.random(n)
    r1 = C.run_null_calibration(draw, lambda s: s, n_trials=20000, seed=11)
    r2 = C.run_null_calibration(draw, lambda s: s, n_trials=20000, seed=11)
    assert r1.calibrated and r1 == r2
    assert "Bonferroni" in r1.caveat and r1.per_check_alpha == pytest.approx(1e-3 / 6)
    r3 = C.run_null_calibration(draw, lambda s: s, n_trials=20000, seed=12)
    assert r3.checks != r1.checks


@pytest.mark.parametrize("bad", [lambda u: u ** 1.15, lambda u: np.minimum(1.0, 1.1 * u), lambda u: 0.5 + 0.5 * u, lambda u: u ** 0.9])
def test_checker_flags_non_uniform_p_values(bad):
    rep = C.run_null_calibration(lambda rng, n: rng.random(n), bad, n_trials=20000, seed=11)
    assert not rep.calibrated and rep.flagged


def test_checker_family_false_alarm_rate_is_small_for_a_correct_procedure():
    flagged = sum(not C.run_null_calibration(lambda rng, n: rng.random(n), lambda s: s, n_trials=3000, seed=s).calibrated for s in range(300))
    # family level 1e-3: expect 0.3 flags in 300 runs; allow 3 (P(X >= 4) is about 4e-5 for a Poisson(0.3))
    assert flagged <= 3


def test_checker_discrete_rank_p_values_use_the_exact_discrete_null():
    k = 19
    draw = lambda rng, n: rng.integers(0, k + 1, n)            # g = number of controls >= test: uniform on 0..K under exchangeability
    rep = C.run_null_calibration(draw, lambda g: (1.0 + g) / (1.0 + k), n_trials=20000, seed=2, alphas=(0.05, 0.1, 0.5), discrete_k=k)
    assert rep.calibrated, rep.checks
    shifted = C.run_null_calibration(lambda rng, n: np.minimum(rng.integers(0, k + 1, n) + (rng.random(n) < 0.15), k),
                                     lambda g: (1.0 + g) / (1.0 + k), n_trials=20000, seed=2, alphas=(0.05, 0.1, 0.5), discrete_k=k)
    assert not shifted.calibrated


def test_checker_rejects_nan_p_values_instead_of_dropping_them():
    with pytest.raises(ValueError):
        C.check_uniformity(np.array([0.1, np.nan, 0.5]), alpha=0.01)


def test_checker_interval_coverage_modes():
    draw = lambda rng: rng.standard_normal(30)
    mean_ci = lambda x: (x.mean() - stats.t.isf(0.025, 29) * x.std(ddof=1) / math.sqrt(30), x.mean() + stats.t.isf(0.025, 29) * x.std(ddof=1) / math.sqrt(30))
    assert C.check_interval_coverage(draw, mean_ci, 0.0, n_trials=3000, seed=1).ok          # exact t interval: coverage 0.95
    narrow = lambda x: (x.mean() - 0.5 * stats.t.isf(0.025, 29) * x.std(ddof=1) / math.sqrt(30), x.mean() + 0.5 * stats.t.isf(0.025, 29) * x.std(ddof=1) / math.sqrt(30))
    bad = C.check_interval_coverage(draw, narrow, 0.0, n_trials=3000, seed=1)
    assert not bad.ok and bad.value < 0.85                                               # half-width interval: about 0.71
    wide = lambda x: (x.mean() - 3.0, x.mean() + 3.0)
    assert not C.check_interval_coverage(draw, wide, 0.0, n_trials=3000, seed=1).ok       # over-coverage is flagged in exact mode...
    assert C.check_interval_coverage(draw, wide, 0.0, n_trials=3000, seed=1, conservative_ok=True).ok     # ...and allowed for exact intervals


def test_detectable_tail_ratio_states_the_power_limit():
    assert C.detectable_tail_ratio(20000, 0.01) < 1.6
    assert C.detectable_tail_ratio(20000, 0.01) < C.detectable_tail_ratio(2000, 0.01)
    assert C.detectable_tail_ratio(10 ** 6, 0.01) < 1.1


# ============================================================================================ fixtures: the contract

def test_fixture_empirical_moments_match_the_stated_covariance():
    spec = X.NullSpec(n_exposures=6, flux=10.0, sigma=(1.0, 2.0, 0.5, 1.5, 1.0, 3.0), shared_sd=1.5, rho=0.3)
    y = X.draw_exposure_sets(spec, np.random.default_rng(1), 200000)
    cov = np.cov(y.T)
    assert np.allclose(y.mean(0), 10.0, atol=0.03)
    assert np.allclose(cov, spec.covariance(), rtol=0.02, atol=0.02)
    # the shared term cancels in differences; the equicorrelated errors do not
    for a, b in ((0, 1), (2, 5), (3, 4)):
        assert np.var(y[:, b] - y[:, a]) == pytest.approx(spec.pair_difference_variance(a, b), rel=0.02)
    assert spec.pair_difference_variance(0, 1) == pytest.approx(1 + 4 - 2 * 0.3 * 2)


def test_fixture_is_reproducible_by_seed_and_validates_its_contract():
    spec = X.NullSpec(shared_sd=0.7, rho=0.2)
    a, b = (X.draw_exposure_sets(spec, np.random.default_rng(9), 50) for _ in range(2))
    assert np.array_equal(a, b)
    assert not np.array_equal(a, X.draw_exposure_sets(spec, np.random.default_rng(10), 50))
    for bad in (dict(rho=1.0), dict(rho=-0.5), dict(shared_sd=-1.0), dict(sigma=0.0), dict(n_exposures=1), dict(sigma=float("nan"))):
        with pytest.raises(ValueError):
            X.NullSpec(**bad)


def test_nominal_pair_z_is_unit_normal_when_uncorrelated_and_not_when_correlated():
    y0 = X.draw_exposure_sets(X.NullSpec(shared_sd=5.0), np.random.default_rng(2), 20000)
    z0 = X.nominal_pair_z(y0, X.NullSpec(shared_sd=5.0))
    assert z0.std() == pytest.approx(1.0, abs=0.01)                    # the shared term cancels: a difference does not see it
    spec = X.NullSpec(rho=0.6)
    z1 = X.nominal_pair_z(X.draw_exposure_sets(spec, np.random.default_rng(2), 20000), spec)
    assert z1.std() == pytest.approx(math.sqrt(1 - 0.6), abs=0.01)     # sigma_a = sigma_b = 1: variance 1 - rho


# ============================================================================================ (c) M2 functions on the fixtures

# p-value of a place range read from the table of the range distribution (18 pairs).
def _range_p(e):
    return 1.0 - TABLE(S.place_extreme_range(e))


# Run the null calibration of the place range, with the p-value read from the stored table.
def _range_calibration(spec, assumed_sigma=None, n=20000, seed=100):
    draw = lambda rng, m: S.place_extreme_range(X.standardised_residuals(X.draw_exposure_sets(spec, rng, m), spec, assumed_sigma))
    return C.run_null_calibration(draw, lambda r: 1.0 - TABLE(r), n_trials=n, seed=seed, alphas=(0.5, 0.1, 0.05, 0.01, 0.001))


def test_place_extreme_range_is_the_range_of_the_standardised_exposures():
    e = np.random.default_rng(7).standard_normal((50, 18))
    assert np.allclose(S.place_extreme_range(e), X.place_range(e))
    big = max(abs(a - b) for a in e[0] for b in e[0]) / math.sqrt(2)          # the max over ALL pairs
    assert S.place_extreme_range(e)[0] == pytest.approx(big)


def test_range_p_values_are_calibrated_on_independent_null_places():
    rep = _range_calibration(X.NullSpec())
    assert rep.calibrated, rep.checks


def test_range_p_values_do_not_see_a_shared_offset_term():
    # the shared term moves every exposure together, so the range (a difference statistic) is unchanged: still calibrated
    rep = _range_calibration(X.NullSpec(shared_sd=4.0), n=20000, seed=101)
    assert rep.calibrated, rep.checks


def test_unit_scaling_of_the_fixture_leaves_the_range_p_values_unchanged():
    base = X.NullSpec(flux=100.0, sigma=1.0)
    y = X.draw_exposure_sets(base, np.random.default_rng(55), 400)
    p0 = _range_p(X.standardised_residuals(y, base))
    for c in (1e-9, 3e4, 1e9):
        scaled = X.NullSpec(flux=100.0 * c, sigma=c)
        p1 = _range_p(X.standardised_residuals(y * c, scaled))
        assert np.allclose(p0, p1, rtol=1e-9, atol=0)


def test_negative_control_wrong_variance_is_flagged_both_directions():
    # the data have sigma = 1 but the analyst writes 1/1.15 (errors UNDER-stated, statistic inflated) or 1.15 (over-stated)
    under = _range_calibration(X.NullSpec(), assumed_sigma=1 / 1.15)
    over = _range_calibration(X.NullSpec(), assumed_sigma=1.15)
    assert not under.calibrated and "tail_at_0.01" in under.flagged
    assert not over.calibrated
    # and the sensitivity is real, not a hair trigger: a 2 % error in sigma is within what 20000 trials resolve or not, but 15 % always is
    assert len(under.flagged) >= 3


def test_negative_control_correlated_errors_break_a_range_calibrated_for_independent_errors():
    rep = _range_calibration(X.NullSpec(rho=0.5), seed=102)
    assert not rep.calibrated
    # correlated errors make the range smaller (variance of a difference 1 - rho), so the p-values are too LARGE: conservative
    assert rep.checks[-1].value < 0.001                    # tail at 0.001: observed far below nominal
    assert rep.checks[-1].detail.startswith("observed")


def test_negative_control_single_exposure_z_with_a_shared_term_is_not_calibrated():
    spec = X.NullSpec(n_exposures=12, shared_sd=1.0)
    draw = lambda rng, m: np.abs(X.standardised_residuals(X.draw_exposure_sets(spec, rng, m), spec)).max(1)
    # the extreme |z| of the exposures against an iid-Gaussian reference for the maximum: exact for shared_sd = 0, wrong otherwise
    pfun = lambda mx: 1.0 - (1.0 - 2 * stats.norm.sf(mx)) ** 12
    good = C.run_null_calibration(lambda rng, m: np.abs(X.standardised_residuals(X.draw_exposure_sets(X.NullSpec(n_exposures=12), rng, m), X.NullSpec(n_exposures=12))).max(1),
                                  pfun, n_trials=20000, seed=3)
    bad = C.run_null_calibration(draw, pfun, n_trials=20000, seed=3)
    assert good.calibrated, good.checks
    assert not bad.calibrated


@pytest.mark.parametrize("control_sigma, expect_ok", [(1.0, True), (0.8, False), (1.25, False)])
def test_rank_place_pvalue_exact_calibration_and_exchangeability_violation(control_sigma, expect_ok):
    k = 19
    test_spec, ctrl_spec = X.NullSpec(), X.NullSpec(sigma=control_sigma)

    # Draw one test place and k control places for each trial, as one row per trial.
    def draw(rng, n):
        t = S.place_extreme_range(X.standardised_residuals(X.draw_exposure_sets(test_spec, rng, n), test_spec))
        c = np.stack([S.place_extreme_range(X.standardised_residuals(X.draw_exposure_sets(ctrl_spec, rng, n), ctrl_spec, assumed_sigma=1.0)) for _ in range(k)], 1)
        return np.concatenate([t[:, None], c], 1)
    pfun = lambda m: np.array([F.place_pvalue(row[0], row[1:]) for row in m])
    rep = C.run_null_calibration(draw, pfun, n_trials=20000, seed=7, alphas=(0.05, 0.1, 0.5), discrete_k=k)
    assert rep.calibrated is expect_ok, rep.checks
    if not expect_ok:            # controls quieter than the test place: the test looks extreme too often; the reverse is conservative
        assert (rep.checks[2].value > 0.05) == (control_sigma < 1.0)


def test_empirical_pvalues_agree_with_the_analytic_two_sided_gaussian_tail():
    rng = np.random.default_rng(8)
    null = rng.standard_normal(400000)
    zs = np.array([0.0, 0.5, 1.0, 1.96, 2.5, 3.0])
    got = F.empirical_pvalues(zs, null)
    for z, g in zip(zs, got):
        p = C.normal_two_sided_p(z)
        assert abs(g - p) < 4 * math.sqrt(p * (1 - p) / len(null)) + 2.0 / len(null)


def test_empirical_pvalues_wrong_variance_null_is_detected_by_the_same_comparison():
    # null drawn with sd 1.2 while the test statistics are N(0,1): the p-values are far from the analytic tail, as they should be
    null = np.random.default_rng(8).standard_normal(400000) * 1.2
    g = F.empirical_pvalues([2.5], null)[0]
    p = C.normal_two_sided_p(2.5)
    assert g > 2.5 * p                       # the tail of an sd-1.2 null at 2.5 is 3.0 times the N(0,1) one


def test_exceedance_rate_and_interval_against_the_analytic_tail():
    z = np.random.default_rng(9).standard_normal(200000)
    out = F.exceedance(z, threshold=2.0, n_boot=2)
    p = C.normal_two_sided_p(2.0)
    lo, hi = out["clopper_pearson_95_if_measurements_were_independent"]
    assert lo <= p <= hi and out["rate"] == pytest.approx(p, abs=4 * math.sqrt(p * (1 - p) / 200000))
    assert out["n_exceed"] == int((np.abs(z) >= 2.0).sum()) and out["resolution"] == 1 / 200000


def test_clopper_pearson_interval_in_exceedance_covers_for_independent_measurements_and_undercovers_for_clusters():
    p_true = C.normal_two_sided_p(2.0)
    iid = lambda rng: rng.standard_normal(200)
    ci = lambda z: F.exceedance(z, threshold=2.0, n_boot=2)["clopper_pearson_95_if_measurements_were_independent"]
    ok = C.check_interval_coverage(iid, ci, p_true, nominal=0.95, n_trials=3000, seed=4, conservative_ok=True)
    assert ok.ok and ok.value >= 0.95 - 0.01
    # five clusters of 20 exposures with correlation 0.8: the per-measurement interval treats them as 100 independent draws
    spec = X.NullSpec(n_exposures=20, flux=0.0, rho=0.8)
    clustered = lambda rng: X.draw_exposure_sets(spec, rng, 5).ravel()
    bad = C.check_interval_coverage(clustered, ci, p_true, nominal=0.95, n_trials=3000, seed=4, conservative_ok=True)
    assert not bad.ok and bad.value < 0.9          # the library's own caveat ("too narrow when measurements share exposures") is true


def test_cluster_bootstrap_scale_interval_coverage_on_many_independent_groups():
    # 60 groups of 10 iid Gaussians: the percentile bootstrap interval for the robust scale is allowed to be slightly liberal
    def interval(z):
        out = F.empirical_null(z, groups=np.repeat(np.arange(60), 10), n_boot=150, seed=1)["robust_scale_bootstrap_95"]
        return tuple(out)
    res = C.check_interval_coverage(lambda rng: rng.standard_normal(600), interval, 1.0, nominal=0.90, n_trials=250, seed=5, conservative_ok=True)
    assert res.ok, res.detail
    assert res.value > 0.88


def test_empirical_null_recovers_a_stated_scale_and_a_shift():
    z = 1.3 * np.random.default_rng(10).standard_normal(20000) + 0.2
    out = F.empirical_null(z, n_boot=50)
    assert out["robust_scale"] == pytest.approx(1.3, rel=0.03) and out["median"] == pytest.approx(0.2, abs=0.03)
    assert out["gaussian_expectation"] == {"robust_scale": 1.0, "median": 0.0}


def test_global_null_error_rates_of_the_multiplicity_procedures_are_exact_for_independent_p_values():
    m, alpha, n = 12, 0.05, 40000
    p = np.random.default_rng(12).random((n, m))
    any_bonf = np.array([F.bonferroni(row, alpha).any() for row in p[:6000]])
    any_holm = np.array([F.holm(row, alpha).any() for row in p[:6000]])
    any_bh = np.array([F.benjamini_hochberg(row, alpha).any() for row in p[:6000]])
    # under the GLOBAL null with independent uniform p: P(any Bonferroni or Holm rejection) = 1 - (1 - alpha/m)^m; BH: = alpha exactly
    for hits, target in ((any_bonf, C.fwer_independent_uniform(m, alpha)), (any_holm, C.fwer_independent_uniform(m, alpha)), (any_bh, alpha)):
        lo, hi = C.exact_binomial_interval(int(hits.sum()), len(hits), 1e-3)
        assert lo <= target <= hi
    assert (any_bonf == any_holm).all()             # Holm's first step is Bonferroni's only possible first rejection


# ============================================================================================ (3) numerical correctness

def test_robust_scale_edge_cases():
    assert F.robust_scale([5.0, 5.0, 5.0]) == 0.0                      # identical values: zero scale (and the flag below)
    assert F.empirical_null([5.0] * 10)["degenerate_scale"] is True
    assert math.isnan(F.robust_scale([])) and math.isnan(F.robust_scale([np.nan, np.inf]))
    assert F.robust_scale([3.0]) == 0.0                                # one value: MAD 0
    assert F.robust_scale([1.0, np.nan, 3.0, np.inf, 2.0]) == C.robust_scale_reference([1.0, 2.0, 3.0])
    # +-inf is not finite and is dropped, not propagated
    assert np.isfinite(F.robust_scale([1.0, -np.inf, 2.0, np.inf, 4.0]))


def test_robust_scale_unit_scaling_and_tiny_huge_values():
    z = np.random.default_rng(13).standard_normal(501)
    base = F.robust_scale(z)
    for c in (2.0 ** -300, 1e-100, 1e-8, 1e8, 1e100, 2.0 ** 300):
        assert F.robust_scale(z * c) == pytest.approx(base * c, rel=1e-12)
    assert F.robust_scale(-z) == pytest.approx(base, rel=1e-12)


def test_empirical_pvalues_edge_cases():
    assert F.empirical_pvalues([1.0], [])[0] == 1.0                    # no controls: p = 1 (resolution 1/(1+0))
    assert F.empirical_pvalues([1.0], [2.0])[0] == 1.0                 # one control, larger: counts against the test
    assert F.empirical_pvalues([3.0], [2.0])[0] == 0.5
    assert F.empirical_pvalues([2.0], [2.0])[0] == 1.0                 # ties count against the test (>=)
    out = F.empirical_pvalues([np.nan, np.inf, -np.inf, 1.0], [0.5, np.nan, np.inf, 2.0])
    assert np.isnan(out[:3]).all() and out[3] == pytest.approx(2 / 3)  # non-finite controls dropped, non-finite test -> NaN
    assert F.empirical_pvalues([-2.0], [2.0, 1.0])[0] == C.empirical_p_bruteforce(-2.0, [2.0, 1.0])   # sign is ignored
    same = F.empirical_pvalues([4.0, 4.0], [4.0] * 7)
    assert (same == 1.0).all()                                         # identical values: nothing can be extreme


def test_place_pvalue_edge_cases():
    assert F.place_pvalue(1.0, [0.5]) == 0.5 and F.place_pvalue(1.0, [2.0]) == 1.0
    assert math.isnan(F.place_pvalue(float("nan"), [1.0, 2.0])) and math.isnan(F.place_pvalue(float("inf"), [1.0, 2.0]))
    for bad in ([], [np.nan, 1.0], [np.inf], np.ones((2, 2))):
        with pytest.raises(ValueError):
            F.place_pvalue(1.0, bad)
    with pytest.raises(ValueError):
        F.place_pvalues([1.0], [])
    assert F.place_pvalue(5.0, [1e-300, 2e-300]) == pytest.approx(1 / 3) and F.place_pvalue(1e300, [1e299, 1e300]) == pytest.approx(2 / 3)


def test_rank_p_values_are_invariant_under_a_monotone_unit_change():
    rng = np.random.default_rng(14)
    t, c = rng.standard_normal(30), np.abs(rng.standard_normal(40))
    base = F.place_pvalues(np.abs(t), c)
    for k in (2.0 ** -200, 2.0 ** 200, 1e-30, 1e30):
        assert np.array_equal(F.place_pvalues(np.abs(t) * k, c * k), base)


def test_seeded_functions_are_reproducible_and_the_seed_matters_only_for_the_bootstrap():
    z = np.random.default_rng(15).standard_normal(300)
    g = np.repeat(np.arange(30), 10)
    a, b, c = (F.exceedance(z, g, threshold=1.5, n_boot=300, seed=s) for s in (1, 1, 2))
    assert a == b
    assert a["cluster_bootstrap_95_rate"] != c["cluster_bootstrap_95_rate"]
    assert {k: v for k, v in a.items() if "bootstrap" not in k} == {k: v for k, v in c.items() if "bootstrap" not in k}
    n1, n2 = F.empirical_null(z, g, n_boot=100, seed=4), F.empirical_null(z, g, n_boot=100, seed=4)
    assert n1 == n2


def test_range_cdf_edge_cases():
    r = S.range_cdf([0.0, 1e-12, 50.0], 18)
    assert r[0] == pytest.approx(0.0, abs=1e-12) and r[2] == pytest.approx(1.0, abs=1e-15)
    assert (np.diff(S.range_cdf(np.linspace(0, 8, 200), 18)) >= -1e-15).all()           # monotone
    assert S.range_cdf(0.7, 1)[0] == 1.0                                                  # one exposure: the range is 0, so P(range <= r) = 1
    # n = 2: (X1 - X2)/sqrt 2 is a unit Gaussian, so the range is |N(0,1)| and P(range <= r) = erf(r / sqrt 2): the exact closed form
    for rr in (0.3, 1.0, 2.5):
        assert S.range_cdf(rr, 2)[0] == pytest.approx(math.erf(rr / math.sqrt(2)), abs=1e-12)
