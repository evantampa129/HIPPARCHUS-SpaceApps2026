"""Statistical correctness of hipparchus.falsealarm: edge cases, reference calculations, simulated validity, categories."""

import copy

import numpy as np
import pytest
from hipparchus import discovery as D
from hipparchus import falsealarm as F

# ---------------------------------------------------------------- independent references

def bh_reference(p, q):
    """BH in exact arithmetic (fractions of the decimal strings), through adjusted p-values:
    adj_i = min over j >= i of (m / j) * p_(j); reject adj <= q."""
    from fractions import Fraction
    fp = [Fraction(repr(float(x))) for x in p]
    fq = Fraction(repr(float(q)))
    m = len(fp)
    order = sorted(range(m), key=lambda i: fp[i])
    adj = [None] * m
    run = Fraction(10)
    for rank in range(m, 0, -1):
        run = min(run, fp[order[rank - 1]] * m / rank)
        adj[order[rank - 1]] = run
    return np.array([a <= fq for a in adj], bool)


# Benjamini-Yekutieli in exact arithmetic: the BH reference with the harmonic-sum correction.
def by_reference(p, q):
    from fractions import Fraction
    m = len(p)
    c = sum(Fraction(1, i) for i in range(1, m + 1))
    if not m:
        return np.zeros(0, bool)
    # the exact threshold q / c is a fraction; reuse the reference with q' = q / c by scaling the p-values instead
    from fractions import Fraction as Fr
    fp = [Fr(repr(float(x))) for x in p]
    fq = Fr(repr(float(q))) / c
    order = sorted(range(m), key=lambda i: fp[i])
    adj, run = [None] * m, Fr(10)
    for rank in range(m, 0, -1):
        run = min(run, fp[order[rank - 1]] * m / rank)
        adj[order[rank - 1]] = run
    return np.array([a <= fq for a in adj], bool)


BH1995 = [0.0001, 0.0004, 0.0019, 0.0095, 0.0201, 0.0278, 0.0298, 0.0344, 0.0459, 0.3240, 0.4262, 0.5719, 0.6528, 0.7590, 1.000]


# ---------------------------------------------------------------- empirical p-values

def test_empirical_p_is_rank_based_with_plus_one_and_counts_ties_against_the_statistic():
    null = [0.5, 1.0, 1.0, 2.0, 3.0]
    p = F.empirical_pvalues([0.1, 1.0, 2.5, 3.0, 10.0], null)
    # by hand: t=0.1 -> 5 null values >= it -> 6/6; t=1.0 -> {1, 1, 2, 3} -> 5/6 (ties count); t=2.5 -> {3} -> 2/6; t=3 -> {3} -> 2/6; t=10 -> none -> 1/6
    assert list(p) == pytest.approx([6 / 6, 5 / 6, 2 / 6, 2 / 6, 1 / 6])
    assert F.empirical_pvalues([-3.0], null)[0] == F.empirical_pvalues([3.0], null)[0]   # |t|


@pytest.mark.parametrize("null,expect", [([], 1.0), ([2.0], 1.0), ([2.0, 2.0, 2.0], 1.0)])
def test_empty_one_element_and_constant_null_give_no_evidence(null, expect):
    # statistic below or equal to every null value: p = 1; an empty null cannot resolve anything
    assert F.empirical_pvalues([1.0], null)[0] == expect
    if null:
        assert F.empirical_pvalues([2.0], null)[0] == 1.0                                      # tie with a constant null
        assert F.empirical_pvalues([5.0], null)[0] == pytest.approx(1.0 / (1 + len(null)))      # above all of them


def test_extreme_scores_are_floored_at_the_resolution_and_never_zero():
    null = np.random.default_rng(0).normal(size=99)
    p = F.empirical_pvalues([1e9, 1e300], null)
    assert list(p) == [0.01, 0.01] and (p > 0).all()
    assert np.isnan(F.empirical_pvalues([np.inf], null)[0])                       # infinity is not a measurement, so it is not evidence


def test_non_finite_test_statistics_are_not_evidence():
    p = F.empirical_pvalues([np.nan, 1.0, np.inf], [0.1, 0.2, 0.3])
    assert np.isnan(p[0]) and p[1] == pytest.approx(1 / 4) and np.isnan(p[2])               # NaN used to get the smallest p
    assert np.isfinite(F.empirical_pvalues([1.0], [0.1, np.nan, np.inf, 0.3])[0])            # non-finite null values are dropped
    assert F.empirical_pvalues([1.0], [0.1, np.nan, 0.3])[0] == pytest.approx(1 / 3)


def test_group_floor_means_dependent_null_measurements_do_not_buy_resolution():
    null = np.random.default_rng(1).normal(size=100)
    groups = np.repeat(np.arange(4), 25)                                   # 100 measurements in 4 independent units
    assert F.empirical_pvalues([50.0], null)[0] == pytest.approx(1 / 101)
    assert F.empirical_pvalues([50.0], null, groups)[0] == pytest.approx(1 / 5)
    with pytest.raises(ValueError):
        F.empirical_pvalues([1.0], null, groups[:-1])


def test_empirical_p_is_valid_for_exchangeable_data_by_simulation():
    rng = np.random.default_rng(7)
    n_null, trials = 19, 40000
    null = rng.standard_t(5, size=(trials, n_null))
    test = rng.standard_t(5, size=trials)
    p = np.array([F.empirical_pvalues([t], row)[0] for t, row in zip(test[:6000], null[:6000])])
    for alpha in (0.05, 0.1, 0.25, 0.5):
        assert np.mean(p <= alpha) <= alpha + 0.012                        # valid: P(p <= alpha) <= alpha, up to simulation error
    assert p.min() == pytest.approx(1 / 20)                                # the resolution of 19 null values


# ---------------------------------------------------------------- intervals, exceedance, null summary

def test_clopper_pearson_known_values_edges_and_invalid_input():
    lo, hi = F.clopper_pearson(0, 100)
    assert lo == 0.0 and hi == pytest.approx(1 - 0.025 ** (1 / 100), abs=1e-12)    # the closed form for k = 0
    lo, hi = F.clopper_pearson(100, 100)
    assert hi == 1.0 and lo == pytest.approx(0.025 ** (1 / 100), abs=1e-12)
    lo, hi = F.clopper_pearson(10, 100)
    assert lo == pytest.approx(0.0490, abs=5e-4) and hi == pytest.approx(0.1762, abs=5e-4)    # reference values
    assert all(np.isnan(v) for v in F.clopper_pearson(0, 0))
    for k, n in ((-1, 5), (6, 5), (1, -2)):
        with pytest.raises(ValueError):
            F.clopper_pearson(k, n)


def test_clopper_pearson_coverage_is_at_least_nominal_by_simulation():
    rng = np.random.default_rng(3)
    p_true, n = 0.1, 30
    ks = rng.binomial(n, p_true, 3000)
    covered = np.mean([F.clopper_pearson(int(k), n)[0] <= p_true <= F.clopper_pearson(int(k), n)[1] for k in ks])
    assert covered >= 0.95


def test_exceedance_counts_measurements_and_groups_and_never_reports_zero_as_a_rate_of_zero():
    z = np.array([0.1, 5.2, -5.5, 0.2, 0.3, 0.4, 0.5, 0.6, -0.1, 0.0])
    groups = np.array(["a", "a", "a", "b", "b", "c", "c", "d", "d", "e"])
    r = F.exceedance(z, groups)
    assert (r["n_measurements"], r["n_exceed"], r["n_groups"], r["n_groups_with_exceedance"]) == (10, 2, 5, 1)
    assert r["rate"] == 0.2 and r["group_rate"] == pytest.approx(0.2)
    assert r["clopper_pearson_95_groups_independent"][1] > 0.2 and len(r["cluster_bootstrap_95_rate"]) == 2
    none = F.exceedance(np.zeros(50), np.repeat(np.arange(10), 5))
    assert none["n_exceed"] == 0 and none["clopper_pearson_95_if_measurements_were_independent"][1] == pytest.approx(1 - 0.025 ** (1 / 50))
    assert none["clopper_pearson_95_groups_independent"][1] == pytest.approx(1 - 0.025 ** (1 / 10))   # groups are far fewer: wider limit


def test_exceedance_group_edge_cases_and_non_finite_values():
    z = np.array([6.0, np.nan, 1.0, np.inf])
    r = F.exceedance(z, ["g", "g", "h", "h"])
    assert r["n_measurements"] == 2 and r["n_exceed"] == 1                  # NaN and inf are not measurements: dropped
    one_group = F.exceedance([1.0, 2.0, 6.0], ["only"] * 3)
    assert one_group["n_groups"] == 1 and one_group["cluster_bootstrap_95_rate"] is None
    with pytest.raises(ValueError):
        F.exceedance([1.0, 2.0], ["a"])
    empty = F.exceedance([], None)
    assert empty["n_measurements"] == 0 and np.isnan(empty["rate"])
    assert F.exceedance(z, ["g", "g", "h", "h"], n_boot=500, seed=2) == F.exceedance(z, ["g", "g", "h", "h"], n_boot=500, seed=2)


def test_cluster_bootstrap_is_wider_when_measurements_within_groups_are_identical():
    rng = np.random.default_rng(4)
    indep = rng.normal(size=400)
    groups_indep = np.arange(400)
    dependent = np.repeat(rng.normal(size=40), 10)                          # each value repeated 10 times: 40 real units
    groups_dep = np.repeat(np.arange(40), 10)
    wi = np.diff(F.exceedance(indep, groups_indep, threshold=1.0)["cluster_bootstrap_95_rate"])[0]
    wd = np.diff(F.exceedance(dependent, groups_dep, threshold=1.0)["cluster_bootstrap_95_rate"])[0]
    assert wd > 1.8 * wi


def test_empirical_null_reports_scale_degenerate_cases_and_dropped_values():
    r = F.empirical_null(np.random.default_rng(5).normal(size=4000), np.repeat(np.arange(400), 10))
    assert r["robust_scale"] == pytest.approx(1.0, abs=0.05) and abs(r["median"]) < 0.06 and r["n_groups"] == 400
    lo, hi = r["robust_scale_bootstrap_95"]
    assert lo < r["robust_scale"] < hi and hi - lo < 0.2
    const = F.empirical_null([2.0] * 20, np.repeat(np.arange(5), 4))
    assert const["robust_scale"] == 0.0 and const["degenerate_scale"] is True
    dropped = F.empirical_null([1.0, np.nan, np.inf, -1.0, 0.5], None)
    assert dropped["n_measurements"] == 3 and dropped["n_nonfinite_dropped"] == 2
    assert F.empirical_null([], None)["n_measurements"] == 0
    with pytest.raises(ValueError):
        F.empirical_null([1.0, 2.0], ["a"])
    assert F.robust_scale([]) != F.robust_scale([]) or np.isnan(F.robust_scale([]))


# ---------------------------------------------------------------- multiple testing

def test_bh_by_bonferroni_on_the_published_fifteen_p_value_example():
    p = np.array(BH1995)
    assert F.benjamini_hochberg(p, 0.05).sum() == 4 and list(np.nonzero(F.benjamini_hochberg(p, 0.05))[0]) == [0, 1, 2, 3]
    assert F.bonferroni(p, 0.05).sum() == 3
    # c(15) = 3.318, so BY compares p_(i) with 0.05 i / (15 * 3.318): 0.0010, 0.0020, 0.0030 pass, 0.0040 does not (p = 0.0095)
    assert F.benjamini_yekutieli(p, 0.05).sum() == 3 and list(np.nonzero(F.benjamini_yekutieli(p, 0.05))[0]) == [0, 1, 2]
    assert not F.benjamini_hochberg([], 0.05).any() and F.benjamini_yekutieli([], 0.05).size == 0


def test_procedures_match_independent_adjusted_p_references_on_random_inputs():
    rng = np.random.default_rng(9)
    for _ in range(400):
        m = int(rng.integers(1, 40))
        p = np.round(rng.uniform(0, 1, m) ** rng.uniform(1, 4), int(rng.integers(2, 6)))     # ties and many small values
        for q in (0.01, 0.05, 0.2):
            assert (F.benjamini_hochberg(p, q) == bh_reference(p, q)).all()
            assert (F.benjamini_yekutieli(p, q) == by_reference(p, q)).all()
            assert (F.bonferroni(p, q) == (p <= q / m)).all()
            bonf, bh, by = F.bonferroni(p, q), F.benjamini_hochberg(p, q), F.benjamini_yekutieli(p, q)
            assert not (bonf & ~bh).any() and not (by & ~bh).any()                       # Bonferroni and BY reject a subset of BH
            if bh.any():
                assert p[bh].max() <= p[~bh].min() if (~bh).any() else True              # step-up: rejected p-values are the smallest


def test_procedures_are_order_independent_and_deterministic_with_ties():
    p = np.array([0.01, 0.01, 0.04, 0.04, 0.5, 0.01])
    perm = np.random.default_rng(1).permutation(len(p))
    assert (F.benjamini_hochberg(p, 0.05)[perm] == F.benjamini_hochberg(p[perm], 0.05)).all()
    assert (F.benjamini_hochberg(p, 0.05) == F.benjamini_hochberg(p.copy(), 0.05)).all()


@pytest.mark.parametrize("bad", [[0.1, np.nan], [0.1, -0.01], [0.1, 1.01], [np.inf]])
def test_multiple_testing_refuses_invalid_p_values(bad):
    for f in (F.benjamini_hochberg, F.benjamini_yekutieli, F.bonferroni):
        with pytest.raises(ValueError, match="p-values"):
            f(bad, 0.05)


def test_bh_controls_fdr_by_simulation_under_the_null_and_with_signal():
    rng = np.random.default_rng(11)
    m, trials, q = 60, 3000, 0.1
    any_rej = []
    fdp = []
    for _ in range(trials):
        p_null = rng.uniform(size=m)
        any_rej.append(F.benjamini_hochberg(p_null, q).any())               # complete null: FDR = P(any rejection)
        n1 = 12                                                              # 12 true effects among 60
        p = np.concatenate([rng.uniform(size=m - n1), rng.beta(0.1, 8, size=n1)])
        rej = F.benjamini_hochberg(p, q)
        fdp.append(rej[: m - n1].sum() / max(rej.sum(), 1))
    assert np.mean(any_rej) <= q + 0.03
    assert np.mean(fdp) <= q * (m - 12) / m + 0.03


def test_multiplicity_report_states_family_resolution_assumptions_and_untestable_statistics():
    rng = np.random.default_rng(2)
    null = rng.normal(size=300)
    groups = np.repeat(np.arange(30), 10)
    test = np.concatenate([rng.normal(size=20), [9.0, np.nan]])
    r = F.multiplicity_report(test, null, groups, q=0.05)
    assert r["n_tests"] == 21 and r["n_untestable"] == 1 and r["n_null_measurements"] == 300 and r["n_null_independent_units"] == 30
    assert r["smallest_p_the_sample_can_give"] == pytest.approx(1 / 31)
    assert r["resolves_a_single_test_at_q"] is True and r["resolves_bonferroni_at_q"] is False      # 1/31 > 0.05/21
    assert r["validity"].startswith("NOT_ESTABLISHED") and len(r["assumptions"]) >= 4 and "family" in r
    assert np.isnan(r["p_values"][-1]) and r["rejected"]["bonferroni"] == 0
    big = F.multiplicity_report(test[:5], null, np.arange(300), q=0.05)                                # 300 independent units
    assert big["resolves_bonferroni_at_q"] is True


# ---------------------------------------------------------------- Holm and error-control operating characteristics

def holm_reference(p, alpha):
    """Holm through adjusted p-values in exact arithmetic: adj_(i) = max over j <= i of min(1, (m - j + 1) p_(j))."""
    from fractions import Fraction
    fp = [Fraction(repr(float(x))) for x in p]
    fa = Fraction(repr(float(alpha)))
    m = len(fp)
    order = sorted(range(m), key=lambda i: fp[i])
    adj, run = [None] * m, Fraction(0)
    for rank, i in enumerate(order, start=1):
        run = max(run, min(Fraction(1), (m - rank + 1) * fp[i]))
        adj[i] = run
    return np.array([a <= fa for a in adj], bool)


def test_holm_on_the_published_example_and_against_the_exact_reference():
    p = np.array(BH1995)
    assert F.holm(p, 0.05).sum() == 3 and list(np.nonzero(F.holm(p, 0.05))[0]) == [0, 1, 2]
    assert F.holm([0.01, 0.04, 0.03], 0.05).tolist() == [True, False, False]
    assert F.holm([], 0.05).size == 0 and not F.holm([0.9], 0.05).any() and F.holm([0.05], 0.05).all()
    rng = np.random.default_rng(13)
    for _ in range(500):
        m = int(rng.integers(1, 40))
        p = np.round(rng.uniform(0, 1, m) ** rng.uniform(1, 5), int(rng.integers(2, 6)))
        for a in (0.01, 0.05, 0.2):
            assert (F.holm(p, a) == holm_reference(p, a)).all(), (p, a)


def test_the_procedures_are_nested_bonferroni_in_holm_in_bh_and_ties_get_one_decision():
    rng = np.random.default_rng(5)
    for _ in range(500):
        m = int(rng.integers(1, 50))
        p = np.round(rng.uniform(0, 1, m) ** rng.uniform(1, 5), 3)
        for a in (0.05, 0.2):
            bonf, hol, bh = F.bonferroni(p, a), F.holm(p, a), F.benjamini_hochberg(p, a)
            assert not (bonf & ~hol).any() and not (hol & ~bh).any()
            for v in np.unique(p):                                          # equal p-values are decided together
                assert len(set(hol[p == v])) == 1 and len(set(bh[p == v])) == 1
    p = np.array([0.012, 0.012, 0.012, 0.9])
    assert F.holm(p, 0.05).tolist() == [True, True, True, False] or F.holm(p, 0.05).sum() == 0


@pytest.mark.parametrize("bad", [[0.1, np.nan], [0.1, -0.01], [0.1, 1.01]])
def test_holm_refuses_invalid_p_values(bad):
    with pytest.raises(ValueError, match="p-values"):
        F.holm(bad, 0.05)


def test_fwer_is_controlled_by_bonferroni_and_holm_under_strong_dependence_by_simulation():
    rng = np.random.default_rng(17)
    from scipy import stats as st
    m, trials, alpha, rho = 30, 4000, 0.05, 0.8
    cov = np.full((m, m), rho) + (1 - rho) * np.eye(m)
    chol = np.linalg.cholesky(cov)
    any_b = any_h = any_bh_mixed = 0
    for t in range(trials):
        z = chol @ rng.normal(size=m)                                       # all nulls true, equicorrelated
        p = 2 * st.norm.sf(np.abs(z))
        any_b += F.bonferroni(p, alpha).any()
        any_h += F.holm(p, alpha).any()
    assert any_b / trials <= alpha + 0.012 and any_h / trials <= alpha + 0.012       # FWER <= alpha for any dependence
    # a mixture: 6 true effects of 5 sigma; false rejections among the 24 nulls
    v_h = 0
    for t in range(trials):
        z = chol @ rng.normal(size=m)
        z[:6] += 5.0
        p = 2 * st.norm.sf(np.abs(z))
        v_h += F.holm(p, alpha)[6:].any()
    assert v_h / trials <= alpha + 0.012


# ---------------------------------------------------------------- data contracts

STRATUM = {"detector": "SPHEREx-D1", "wavelength_bin": "0.75-1.12", "brightness_bin": "S/N 50-200", "pair_kind": "comparison"}
ARG = "controls are isolated stars of the same detector, band and pair kind"


def make_null(units=40, per_unit=25, seed=0, shift=0.0, scale=1.0):
    """Null statistics, their group labels and a null-evidence record that agrees with them."""
    rng = np.random.default_rng(seed)
    z = rng.normal(shift, scale, units * per_unit)
    g = np.repeat([f"visit{i}" for i in range(units)], per_unit)
    ev = _null_ev(n_realizations=units * per_unit, n_independent_units=units)
    return z, g, ev


# A valid null-evidence record; keyword arguments replace single fields.
def _null_ev(**kw):
    base = {"statistic": "nominal significance of compare()", "dataset": "matched stable stars, field X", "detector": "SPHEREx-D1",
            "wavelength_um": [0.75, 1.12], "release": "spherex_dr1", "grouping_unit": "visit", "n_realizations": 400,
            "n_independent_units": 25, "dependence_assumptions": "pairs sharing an exposure are dependent", "limitations": ["one field"],
            "stratum": dict(STRATUM)}
    return {**base, **kw}


def test_null_evidence_validation_catches_each_missing_or_inconsistent_field():
    ok = F.validate_null_evidence(_null_ev())
    assert ok["valid"] and ok["resolves_q"] and ok["errors"] == []
    for k in F.NULL_REQUIRED:
        bad = _null_ev()
        bad.pop(k)
        assert not F.validate_null_evidence(bad)["valid"], k
    assert any("exceed" in e for e in F.validate_null_evidence(_null_ev(n_independent_units=500, n_realizations=400))["errors"])
    for bad in (dict(n_realizations=0), dict(n_realizations=True), dict(n_independent_units=-1), dict(n_realizations=2.5), dict(limitations="one field"),
                dict(dependence_assumptions=""), dict(stratum="D1"), dict(stratum={"detector": "SPHEREx-D1"}), dict(stratum={**STRATUM, "pair_kind": ""})):
        assert not F.validate_null_evidence(_null_ev(**bad))["valid"], bad
    assert F.validate_null_evidence(_null_ev(n_independent_units=19))["resolves_q"] is True          # 1/20 <= 0.05
    r18 = F.validate_null_evidence(_null_ev(n_independent_units=18))
    assert r18["valid"] and not r18["resolves_q"] and any("cannot resolve" in w for w in r18["warnings"])
    assert any("independent" in w for w in F.validate_null_evidence(_null_ev(grouping_unit="measurement"))["warnings"])
    assert any("own independent unit" in w for w in F.validate_null_evidence(_null_ev(n_realizations=25, n_independent_units=25, grouping_unit="pair"))["warnings"])


def test_null_evidence_accepts_numpy_numbers_and_never_raises_on_array_fields():
    ev = _null_ev(n_realizations=np.int64(400), n_independent_units=np.int32(25), wavelength_um=np.array([0.75, 1.12]))
    assert F.validate_null_evidence(ev)["valid"]
    for field in ("statistic", "dataset", "wavelength_um", "limitations"):
        out = F.validate_null_evidence(_null_ev(**{field: np.array([])}))
        assert out["valid"] is False and f"missing {field}" in out["errors"]          # an empty array is missing, and it does not raise
    assert F.validate_null_evidence(_null_ev(n_realizations=np.bool_(True)))["valid"] is False


def test_p_value_record_keeps_a_number_apart_from_the_claim_that_it_is_valid():
    assert F.p_value_record(0.2, None)["status"] == "UNCALIBRATED_SCORE"
    assert F.p_value_record(0.2, _null_ev(n_realizations=0))["status"] == "UNCALIBRATED_SCORE"
    assert F.p_value_record(0.2, _null_ev(), ARG)["status"] == "NUMERICAL_ONLY"                      # no stratum for the candidate
    below = F.p_value_record(0.001, _null_ev(), ARG, candidate_stratum=dict(STRATUM))
    assert below["status"] == "BELOW_RESOLUTION" and below["below_resolution"] is True and below["minimum_resolvable"] == pytest.approx(1 / 26)
    for argument in ("", "   ", None, ".", "same stratum", "a b c d"):                              # empty, vacuous or shorter than five words
        assert F.p_value_record(0.2, _null_ev(), argument, candidate_stratum=dict(STRATUM))["status"] == "NUMERICAL_ONLY", argument
    stated = F.p_value_record(0.2, _null_ev(), ARG, candidate_stratum=dict(STRATUM))
    assert stated["status"] == F.STATED == "ASSUMPTIONS_STATED_UNVERIFIED" and stated["exchangeability_argument"] == ARG and stated["stratum_compared"] is True
    assert "VALID" not in stated["status"]
    for key in F.STRATUM_KEYS:                                                                       # a mismatch on any one key is not a match
        other = {**STRATUM, key: "different"}
        r = F.p_value_record(0.2, _null_ev(), ARG, candidate_stratum=other)
        assert r["status"] == "UNCALIBRATED_SCORE" and key in r["reason"], key
    for bad in (None, np.nan, -0.1, 1.5, True, np.bool_(True)):
        assert F.p_value_record(bad, _null_ev())["status"] == "INVALID", bad


# ---------------------------------------------------------------- group-level p-values

def test_group_extreme_pvalues_are_group_level_one_sided_and_never_zero():
    null = [0.1, 5.0, 0.2, 0.3, -9.0, 0.4]                 # groups a: (0.1, 5.0), b: (0.2, 0.3), c: (-9.0, 0.4)
    groups = ["a", "a", "b", "b", "c", "c"]
    two = F.group_extreme_pvalues([4.0, 6.0, -10.0, 0.0], null, groups, "two")                 # extremes of |z|: 5.0, 0.3, 9.0
    assert two.tolist() == pytest.approx([(1 + 2) / 4, (1 + 1) / 4, (1 + 0) / 4, 1.0])
    up = F.group_extreme_pvalues([4.0, 6.0], null, groups, "upper")                              # extremes of z: 5.0, 0.3, 0.4
    assert up.tolist() == pytest.approx([(1 + 1) / 4, (1 + 0) / 4])
    low = F.group_extreme_pvalues([4.0, 0.0], null, groups, "lower")                             # extremes of -z: -0.1, -0.2, 9.0
    assert low.tolist() == pytest.approx([(1 + 3) / 4, (1 + 1) / 4])
    assert np.isnan(F.group_extreme_pvalues([np.nan, np.inf], null, groups, "two")).all()
    assert (F.group_extreme_pvalues([1e9], null, groups) > 0).all()
    for bad in (dict(null_groups=None), dict(null_groups=groups[:-1]), dict(null_groups=groups, side="both")):
        kw = dict(test_stats=[1.0], null_stats=null, **{"side": "two", **bad})
        with pytest.raises(ValueError):
            F.group_extreme_pvalues(**kw)


def test_group_level_p_is_valid_where_the_measurement_level_floor_is_not_by_simulation():
    """The reviewer's counterexample: one quiet group of 2000 and 19 groups of 5. The group-level p stays valid."""
    rng = np.random.default_rng(23)
    sizes = [2000] + [5] * 19
    labels = np.concatenate([[i] * n for i, n in enumerate(sizes)])
    scales = np.concatenate([np.full(n, 0.2 if i == 0 else 1.0) for i, n in enumerate(sizes)])   # the big group is quiet
    ours, naive, trials = [], [], 1500
    for _ in range(trials):
        null = rng.normal(0, scales)
        test = rng.normal(0, 1.0, 5)                                    # a new place of 5 measurements from a typical group
        stat = np.abs(test).max()
        ours.append(F.group_extreme_pvalues([stat], null, labels, "two")[0])
        naive.append(F.empirical_pvalues([stat], null, labels)[0])
    ours, naive = np.array(ours), np.array(naive)
    assert np.mean(ours <= 0.05) <= 0.05 + 0.02                        # valid (it is not exact: exchangeability fails for the quiet group, and it is conservative)
    assert np.mean(naive <= 0.05) > 0.2                                # the measurement-level floor is invalid here (0.29 in the review)


def test_one_sided_p_values_use_each_direction_against_its_own_tail_on_a_biased_null():
    rng = np.random.default_rng(29)
    null = rng.normal(-1.0, 1.0, 20 * 30)                               # a null centred at -1, like the project's stable-star bias
    groups = np.repeat(np.arange(20), 30)
    up = F.group_extreme_pvalues([3.0], null, groups, "upper")[0]
    low = F.group_extreme_pvalues([-3.0], null, groups, "lower")[0]
    two_up, two_low = (F.group_extreme_pvalues([x], null, groups, "two")[0] for x in (3.0, -3.0))
    assert two_up == two_low                                            # the two-sided form cannot tell the directions apart
    assert up < low                                                     # +3 is 4 sigma above the centre, -3 only 2 sigma below it


def test_exceedance_and_null_summaries_warn_about_zero_events_and_few_groups():
    r = F.exceedance(np.random.default_rng(1).normal(size=100), np.repeat(np.arange(10), 10), threshold=8.0, n_boot=500)
    assert r["n_exceed"] == 0 and r["cluster_bootstrap_95_rate"] is None and "cannot give an upper limit" in r["cluster_bootstrap_note"]
    assert "few_groups_warning" in r and r["clopper_pearson_95_groups_independent"][1] > 0.2
    many = F.exceedance(np.random.default_rng(2).normal(size=300), np.repeat(np.arange(30), 10), threshold=1.0, n_boot=300)
    assert "few_groups_warning" not in many and many["cluster_bootstrap_95_rate"] is not None
    n = F.empirical_null(np.random.default_rng(3).normal(-0.5, 1, 600), np.repeat(np.arange(20), 30), n_boot=400)
    lo, hi = n["median_bootstrap_95"]
    assert lo < n["median"] < hi < 0 and "few_groups_warning" in n                       # the bias is visible with its interval


# ---------------------------------------------------------------- categories

GOOD = dict(null_report={"n_null_measurements": 5000, "n_null_independent_units": 5000, "n_tests": 10}, controls_passed=True, n_flagged=3,
            n_independent_flagged=2, sign_consistent=True, adjusted_p=0.001, p_status=F.STATED, q=0.05, catalogue_status="complete")


def test_every_category_is_reachable_and_in_the_allowed_set():
    cases = {"SUPPORTED_CANDIDATE": {}, "REJECTED": {"controls_passed": False}, "UNCALIBRATED": {"null_report": None},
             "INCONCLUSIVE": {"n_independent_flagged": 1}, "REQUIRES_REVIEW": {"adjusted_p": 0.2}}
    for want, change in cases.items():
        got = F.reliability(**{**GOOD, **change})
        assert got["category"] == want and got["category"] in F.CATEGORIES and got["reasons"], (want, got)


# The null-size counts the reliability check needs: measurements, independent units and number of tests.
def _nr(units, tests):
    return {"n_null_measurements": 10 * units, "n_null_independent_units": units, "n_tests": tests}


@pytest.mark.parametrize("change,category", [
    ({"artifact_indicators": True}, "REJECTED"), ({"controls_passed": False}, "REJECTED"),
    ({"sign_consistent": False}, "REQUIRES_REVIEW"),                                            # a source that brightens and fades has both signs
    ({"null_report": None}, "UNCALIBRATED"), ({"null_report": {"n_null_measurements": 0}}, "UNCALIBRATED"),
    ({"null_report": _nr(50, 10)}, "INCONCLUSIVE"),                                              # 1/51 > 0.05/10: the family is not resolved
    ({"null_report": _nr(198, 10)}, "INCONCLUSIVE"), ({"null_report": _nr(199, 10)}, "SUPPORTED_CANDIDATE"),   # 1/(1+199) = 0.005 = q / 10, the exact boundary
    ({"p_status": "BELOW_RESOLUTION"}, "INCONCLUSIVE"),
    ({"n_independent_flagged": 1}, "INCONCLUSIVE"), ({"n_independent_flagged": 0}, "INCONCLUSIVE"), ({"controls_passed": None}, "INCONCLUSIVE"),
    ({"catalogue_status": "failed"}, "INCONCLUSIVE"), ({"catalogue_status": "not_run"}, "INCONCLUSIVE"),
    ({"adjusted_p": 0.0500001}, "REQUIRES_REVIEW"), ({"adjusted_p": None}, "REQUIRES_REVIEW"), ({"adjusted_p": 0.05}, "SUPPORTED_CANDIDATE"),
    ({"p_status": "NUMERICAL_ONLY"}, "REQUIRES_REVIEW"), ({"p_status": "UNCALIBRATED_SCORE"}, "REQUIRES_REVIEW"), ({"ambiguous_association": True}, "REQUIRES_REVIEW"),
])
def test_candidate_classification_boundaries(change, category):
    assert F.reliability(**{**GOOD, **change})["category"] == category


def test_reliability_validates_its_inputs_so_that_no_unchecked_value_reaches_the_top_category():
    for bad in (dict(adjusted_p=-1.0), dict(adjusted_p=0.0), dict(adjusted_p=1.5), dict(adjusted_p=float("nan")), dict(q=1.0), dict(q=5), dict(q=0.0), dict(q=True),
                dict(n_flagged=1, n_independent_flagged=10 ** 6), dict(n_flagged=0), dict(n_independent_flagged=-1)):
        with pytest.raises(ValueError):
            F.reliability(**{**GOOD, **bad})
    for bad_controls in (0, 1, "yes", [True]):
        with pytest.raises(TypeError):
            F.reliability(**{**GOOD, "controls_passed": bad_controls})
    assert F.reliability(**{**GOOD, "controls_passed": np.bool_(True)})["category"] == "SUPPORTED_CANDIDATE"
    for broken in ({"n_null_measurements": 1}, {"n_null_measurements": 1, "n_null_independent_units": 10 ** 6},
                   {"n_null_measurements": 1, "n_null_independent_units": 0, "n_tests": 1}, {"n_null_measurements": 1, "n_null_independent_units": True, "n_tests": 1}):
        with pytest.raises(ValueError):
            F.reliability(**{**GOOD, "null_report": broken})
    # a hand-made 'resolves' flag is ignored: the resolution is computed from the unit count and the family size
    assert F.reliability(**{**GOOD, "null_report": {**_nr(5, 10), "resolves_bonferroni_at_q": True}})["category"] == "INCONCLUSIVE"


def test_rejection_outranks_calibration_and_a_small_number_alone_never_supports_a_candidate():
    assert F.reliability(**{**GOOD, "null_report": None, "controls_passed": False})["category"] == "REJECTED"
    tiny = F.reliability(**{**GOOD, "adjusted_p": 1e-12, "p_status": "NUMERICAL_ONLY"})
    assert tiny["category"] == "REQUIRES_REVIEW" and any("not even stated" in r for r in tiny["reasons"])


# ---------------------------------------------------------------- integration with discovery records

# A candidate record with one or two flagged measurements of the given significance and sign.
def _record(n_tests=1000, max_sig=9.0, indep=2, sign=1, group_prefix="cand"):
    rows = [{"significance": sign * max_sig, "obs_a": "a", "obs_b": "b", "ra": 10.0, "dec": 5.0, "flux_a": 1.0, "group": f"{group_prefix}0"},
            {"significance": sign * (max_sig - 1), "obs_a": "c", "obs_b": "d", "ra": 10.0, "dec": 5.0, "flux_a": 2.0, "group": f"{group_prefix}1"}][:indep]
    return D.candidate_record(rows, "field0", n_tests=n_tests)


# Assess a candidate against a synthetic null; extra keywords replace the defaults.
def _assess(rec, units=40, per_unit=25, seed=0, **kw):
    z, g, ev = make_null(units, per_unit, seed)
    base = dict(null_evidence=ev, null_stats=z, null_groups=g)
    base.update(kw)
    return F.assess_candidate(rec, **base)


def test_assess_candidate_adds_a_reliability_block_and_leaves_the_measurements_untouched():
    rec = _record()
    before = copy.deepcopy(rec)
    out = _assess(rec)
    assert rec == before                                                    # the input record is not modified
    assert out["measurements"] == before["measurements"] and out["statistic"] == before["statistic"] and out["candidate_id"] == before["candidate_id"]
    assert out["state"] == "NEW"                                            # review state is a separate, human step
    rel = out["reliability"]
    assert rel["state_is_probability"] is False and rel["category"] in F.CATEGORIES and "not a probability" in rel["note"]
    assert rel["n_tests_in_family"] == 2000 and rel["test"]["side"] == "upper" and rel["test"]["unit"] == "null group"      # one-sided: the family is doubled
    assert rel["p_value_record"]["status"] == "NUMERICAL_ONLY" and rel["empirical_p_numeric"] == pytest.approx(1 / 41)
    assert _assess(rec) == out                                              # deterministic


def test_the_direction_sets_the_side_and_the_family():
    up = _assess(_record(sign=+1, n_tests=100))["reliability"]
    down = _assess(_record(sign=-1, n_tests=100))["reliability"]
    assert (up["test"]["side"], down["test"]["side"]) == ("upper", "lower") and up["n_tests_in_family"] == down["n_tests_in_family"] == 200
    both = _record(n_tests=100)
    both["measurements"][1]["significance"] = -8.0
    both["statistic"]["sign_consistent"] = False
    two = _assess(both)["reliability"]
    assert two["test"]["side"] == "two" and two["n_tests_in_family"] == 100 and two["category"] == "INCONCLUSIVE"


# the bypasses found by the independent review, each as a regression case ------------------------------------------

def test_bypass_groups_omitted_is_refused():
    z, _, ev = make_null()
    with pytest.raises(ValueError, match="null_groups is required"):
        F.assess_candidate(_record(), null_evidence=ev, null_stats=z, null_groups=None)
    with pytest.raises(TypeError):
        F.assess_candidate(_record(), null_evidence=ev, null_stats=z)         # the argument has no default any more
    with pytest.raises(ValueError):
        F.assess_candidate(_record(), null_evidence=ev, null_stats=z, null_groups=np.arange(len(z) - 1))


def test_bypass_evidence_that_describes_another_sample_is_not_used():
    z, g, _ = make_null(units=25, per_unit=400)                              # 10,000 values that are really 25 independent units
    claimed_many = _null_ev(n_realizations=10000, n_independent_units=10000)  # the evidence claims every value is a unit
    out = F.assess_candidate(_record(n_tests=100), null_evidence=claimed_many, null_stats=z, null_groups=g, controls_passed=True,
                             catalogue_status="complete", exchangeability_argument=ARG, family_fixed_in_advance=True, candidate_stratum=dict(STRATUM))
    rel = out["reliability"]
    assert rel["p_value_record"]["status"] == "UNCALIBRATED_SCORE" and "independent units" in rel["p_value_record"]["reason"]
    assert rel["category"] != "SUPPORTED_CANDIDATE" and rel["null_report"]["n_null_independent_units"] == 25      # the units come from the data
    seven = F.assess_candidate(_record(n_tests=100), null_evidence=_null_ev(n_realizations=7, n_independent_units=7), null_stats=z, null_groups=g, controls_passed=True,
                               catalogue_status="complete", exchangeability_argument=ARG, family_fixed_in_advance=True, candidate_stratum=dict(STRATUM))
    assert seven["reliability"]["category"] != "SUPPORTED_CANDIDATE" and "realizations" in seven["reliability"]["p_value_record"]["reason"]


def test_bypass_a_missing_or_too_small_family_size_is_refused():
    rec = _record()
    del rec["n_tests_in_run"]
    with pytest.raises(ValueError, match="n_tests_in_run"):
        _assess(rec)
    for bad in (0, -3, True, 1.5, None):
        rec["n_tests_in_run"] = bad
        with pytest.raises(ValueError, match="n_tests_in_run"):
            _assess(rec)
    rec["n_tests_in_run"] = 1                                                # smaller than the candidate's own two measurements
    with pytest.raises(ValueError, match="smaller than"):
        _assess(rec)


def test_bypass_a_low_record_threshold_is_refused_in_the_record():
    rows = [{"significance": 2.1, "obs_a": "a", "obs_b": "b", "ra": 10.0, "dec": 5.0}, {"significance": 2.2, "obs_a": "c", "obs_b": "d", "ra": 10.0, "dec": 5.0}]
    with pytest.raises(ValueError, match="below the detection threshold"):
        D.candidate_record(rows, "f", threshold=2.0, n_tests=10)


def test_null_groups_that_share_the_candidates_exposures_are_excluded():
    z, g, _ = make_null(units=30, per_unit=20, seed=4)
    rec = _record(group_prefix="visit")                                       # the candidate's rows carry the labels visit0 and visit1
    full = F.assess_candidate(rec, null_evidence=None, null_stats=z, null_groups=g, exclude_shared_null_groups=False)["reliability"]["null_report"]
    cut = F.assess_candidate(rec, null_evidence=None, null_stats=z, null_groups=g)["reliability"]["null_report"]
    assert full["n_null_independent_units"] == 30 and cut["n_null_independent_units"] == 28
    assert cut["null_groups_excluded_for_sharing_exposures"] == ["visit0", "visit1"]


def test_insufficient_controls_cannot_produce_a_supported_candidate():
    few, gfew, evfew = make_null(units=4, per_unit=10)                        # 4 independent units for a family of 2000
    out = F.assess_candidate(_record(n_tests=1000), null_evidence=evfew, null_stats=few, null_groups=gfew, controls_passed=True, catalogue_status="complete",
                             exchangeability_argument=ARG, candidate_stratum=dict(STRATUM))
    assert out["reliability"]["category"] == "INCONCLUSIVE" and out["reliability"]["null_report"]["resolves_adjusted_p_at_q"] is False
    none = F.assess_candidate(_record(), null_evidence=None, null_stats=[], null_groups=[], controls_passed=True, catalogue_status="complete")
    assert none["reliability"]["category"] == "UNCALIBRATED" and none["reliability"]["empirical_p_numeric"] is None


def test_a_fully_supported_record_needs_every_condition_and_still_is_only_a_candidate():
    rec = _record(n_tests=10, max_sig=12.0)
    z, g, ev = make_null(units=600, per_unit=3, seed=3)                       # 600 units: 1/601 <= 0.05 / (2 * 10)
    kw = dict(null_evidence=ev, null_stats=z, null_groups=g, controls_passed=True, catalogue_status="complete", exchangeability_argument=ARG,
              family_fixed_in_advance=True, candidate_stratum=dict(STRATUM))
    out = F.assess_candidate(rec, **kw)
    assert out["reliability"]["category"] == "SUPPORTED_CANDIDATE" and out["state"] == "NEW"
    assert out["reliability"]["p_value_record"]["status"] == F.STATED and out["reliability"]["error_control"]["assumptions_independently_verified"] is False
    for change in ({"controls_passed": None}, {"catalogue_status": "failed"}, {"exchangeability_argument": None}, {"candidate_stratum": None},
                   {"candidate_stratum": {**STRATUM, "brightness_bin": "S/N 5-10"}}, {"ambiguous_association": True}, {"artifact_indicators": True}):
        assert F.assess_candidate(rec, **{**kw, **change})["reliability"]["category"] != "SUPPORTED_CANDIDATE", change
    assert F.assess_candidate(_record(n_tests=10, max_sig=12.0, indep=1), **kw)["reliability"]["category"] == "INCONCLUSIVE"   # one flagged pair only


def test_a_candidate_with_no_flagged_measurement_is_not_a_candidate():
    rec = _record(max_sig=3.0)                                                 # nothing reaches the threshold
    with pytest.raises(ValueError, match="not a candidate"):
        _assess(rec)


# ---------------------------------------------------------------- contracts

def test_every_procedure_has_a_complete_contract_and_its_guarantee_type_is_named_correctly():
    for name in ("empirical_p", "bonferroni", "holm", "benjamini_hochberg", "benjamini_yekutieli"):
        c = F.CONTRACTS[name]
        for key in ("null_hypothesis", "test_statistic", "sampling_model", "data_dependencies", "assumptions", "guarantee", "fails_when"):
            assert c[key], (name, key)
    kw = dict(family="f", n_hypotheses=10, level=0.05, p_value_status=F.STATED, dependence_declared="independent", family_fixed_in_advance=True)
    assert F.error_control_contract("bonferroni", **kw)["error_rate_controlled"] == "FWER"
    assert F.error_control_contract("holm", **kw)["error_rate_controlled"] == "FWER"
    assert F.error_control_contract("benjamini_hochberg", **kw)["error_rate_controlled"] == "FDR"
    assert F.error_control_contract("benjamini_yekutieli", **kw)["error_rate_controlled"] == "FDR"
    with pytest.raises(ValueError, match="unknown procedure"):
        F.error_control_contract("tukey", **kw)


def test_a_guarantee_requires_accepted_p_values_a_fixed_family_and_for_bh_independence_or_prds_and_is_never_verified_by_code():
    ok = dict(family="f", n_hypotheses=10, level=0.05, p_value_status=F.STATED, dependence_declared="independent", family_fixed_in_advance=True)
    good = F.error_control_contract("benjamini_hochberg", **ok)
    assert good["guarantee_applies_if_accepted_assumptions_hold"] is True and good["assumptions_independently_verified"] is False and "conditional" in good["note"]
    for change, why in (({"p_value_status": "NUMERICAL_ONLY"}, "not established as valid"), ({"p_value_status": "BELOW_RESOLUTION"}, "not established as valid"),
                        ({"dependence_declared": "shared_exposures"}, "not independent or PRDS"), ({"family_fixed_in_advance": False}, "not fixed before")):
        c = F.error_control_contract("benjamini_hochberg", **{**ok, **change})
        assert c["guarantee_applies_if_accepted_assumptions_hold"] is False and any(why in w for w in c["assumptions_not_met_or_unverified"]), change
    assert F.error_control_contract("benjamini_yekutieli", **{**ok, "dependence_declared": "shared_exposures"})["guarantee_applies_if_accepted_assumptions_hold"] is True
    bonf = F.error_control_contract("bonferroni", **{**ok, "dependence_declared": "shared_exposures"})
    assert bonf["guarantee_applies_if_accepted_assumptions_hold"] is True and bonf["family"] == "f" and bonf["n_hypotheses"] == 10


def test_candidate_records_carry_the_error_control_contract_and_it_does_not_apply_without_accepted_p_values_and_a_fixed_family():
    rec = _record(n_tests=1000)
    plain = _assess(rec)["reliability"]["error_control"]
    assert plain["procedure"] == "bonferroni" and plain["error_rate_controlled"] == "FWER" and plain["n_hypotheses"] == 2000
    assert plain["guarantee_applies_if_accepted_assumptions_hold"] is False and plain["assumptions_independently_verified"] is False
    kw = dict(exchangeability_argument=ARG, candidate_stratum=dict(STRATUM))
    argued = _assess(rec, **kw, family_fixed_in_advance=True)["reliability"]["error_control"]
    assert argued["guarantee_applies_if_accepted_assumptions_hold"] is True and "conditional" in argued["note"]
    assert _assess(rec, **kw)["reliability"]["error_control"]["guarantee_applies_if_accepted_assumptions_hold"] is False
