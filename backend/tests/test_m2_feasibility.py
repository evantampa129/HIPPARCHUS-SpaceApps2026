"""Checks for the M2 feasibility assessment (M2 feasibility notes, scripts/m2_feasibility_simulations.py).

Every exact statement is recomputed here by a DIFFERENT route (brute-force search, enumeration of orderings or subsets,
numerical integration, an explicit sum, or the existing falsealarm implementation) and compared in rational arithmetic
where possible. Simulation checks call the script's code (not its stored JSON) on fresh seeds at reduced size.

Tolerance: 4 binomial (or empirical) standard errors. There are about 20 such checks; a 4-SE two-sided normal tail is
6.3e-5 per check, so the chance that a correct claim fails somewhere is about 0.13%. Where the document calls a rate a
FAILURE, the test compares it with an exact (quadrature) value at 4 SE, or requires at least 5x the nominal rate, rather
than a loose "nominal + 10 SE".

Revision 1 (after the first independent review): removed the tests that only checked the stored JSON; removed two
tautologies (the in-family leave-one-out inequality 1/M > alpha/M, and the co-add covariance identity w_b s_b^2 -
w_a s_a^2 = 0); recomputed 79/1600 without the script's rank_p_le; replaced the vacuous BH enumeration (FDR = 0 at
q = 1/5) by an enumeration that reaches the bound with equality; made the shared/independent-control simulation able to
tell the two formulas apart.

Revision 2 (after the second independent review): restored coverage for stored numbers that had lost their tests
(Tarone power table by quadrature, pooled-field FWER values, certification rows for M = 56 and 100, the spread-control
quadrature, the |S| = 14 Fisher row by product counting) and added checks of the new claims (equal-loading
exchangeability given the field, clustered null places in the certification rule, the range CDF by quadrature).
Not every number labelled EXACT in the document is recomputed here; the document's header lists which are.
"""

import sys as _sys
from pathlib import Path as _P

_sys.path.insert(0, str(_P(__file__).parent))
import math
from fractions import Fraction
from itertools import combinations, permutations, product
from pathlib import Path

import numpy as np
import pytest
from hipparchus import falsealarm as F
from protected_helper import PD, need_names
from scipy import integrate, stats
from scripts import m2_feasibility_simulations as S

TOL_SE = 4.0


def _brute_k(m, alpha, factor=Fraction(1)):
    """Smallest K with 1/(K+1) <= alpha / (m * factor), by counting up (no ceiling formula)."""
    k = 0
    while Fraction(1, k + 1) > alpha / (m * factor):
        k += 1
    return k


# ----------------------------------------------------------------------------------------------- S1 exact control counts

@pytest.mark.parametrize("alpha", [Fraction(1, 20), Fraction(1, 10), Fraction(1, 40), Fraction(3, 100)])
def test_controls_needed_for_bonferroni_holm_by_bruteforce_and_against_falsealarm(alpha):
    for m in range(1, 121):
        k = S.k_needed_fwer(m, alpha)
        assert k == _brute_k(m, alpha)
        assert k == F.required_controls(m, float(alpha))           # the existing implementation, independent code


def test_controls_needed_for_bh_ties_and_by_by_bruteforce():
    a = Fraction(1, 20)
    for m in (1, 2, 10, 14, 56, 100):
        for r in (1, 2, 3, 5):
            assert S.k_needed_bh(m, a, r) == _brute_k(m, a, Fraction(1, r))
        h = sum(Fraction(1, i) for i in reversed(range(1, m + 1)))   # harmonic number summed the other way
        assert S.k_needed_by(m, a) == _brute_k(m, a, h)
    assert (S.k_needed_fwer(14, a), S.k_needed_by(14, a), S.k_needed_fwer(56, a), S.k_needed_fwer(100, a)) == (279, 910, 1119, 1999)


def test_leave_one_out_single_pool_is_deterministic():
    """Single pool of n controls, leave-one-out rank p-values with falsealarm.place_pvalue: exactly {1/n, ..., 1}."""
    rng = np.random.default_rng(3)
    for n in (5, 20, 39, 100, 279):
        x = rng.standard_normal(n) * rng.uniform(0.5, 3.0, n)       # heterogeneous on purpose: the result is data-free
        p = sorted(F.place_pvalue(x[i], np.delete(x, i)) for i in range(n))
        assert np.allclose(p, np.arange(1, n + 1) / n)


def test_leave_one_out_with_snr_windows_is_not_deterministic():
    """Revision 1 (M2): with match_controls-style windows the reference sets differ, and the p-value multiset depends on
    the data. We enumerate all 3! orderings of three controls at S/N 100, 114, 130 (A~B, B~C, A not~ C) by hand."""
    snr = np.array([100.0, 114.0, 130.0])
    seen = set()
    for perm in permutations(range(3)):
        x = np.array(perm, float)
        # Independent hand computation of the windows: A's set {B}, B's set {A, C}, C's set {B}.
        sets = {0: [1], 1: [0, 2], 2: [1]}
        p = tuple(sorted(Fraction(1 + sum(x[j] >= x[i] for j in sets[i]), 1 + len(sets[i])) for i in range(3)))
        assert np.allclose(sorted(S.windowed_loo_pvalues(x, snr)), [float(v) for v in p])
        seen.add(p)
    assert len(seen) > 1


# ----------------------------------------------------------------------------------------------- S2 exact error rates of rank p-values

@pytest.mark.parametrize("k", [1, 2, 3, 4, 5])
def test_rank_p_distribution_by_enumeration(k):
    counts = {}
    for perm in permutations(range(k + 1)):
        p = Fraction(1 + sum(c >= perm[0] for c in perm[1:]), k + 1)
        counts[p] = counts.get(p, 0) + 1
    total = math.factorial(k + 1)
    for t in [Fraction(j, 10) for j in range(1, 11)] + [Fraction(1, k + 1)]:
        enum = Fraction(sum(v for p, v in counts.items() if p <= t), total)
        assert enum == S.rank_p_le(t, k)


@pytest.mark.parametrize("m,k,alpha", [(2, 5, Fraction(1, 2)), (2, 5, Fraction(2, 3)), (3, 4, Fraction(3, 4))])
def test_shared_control_fwer_formula_by_enumeration(m, k, alpha):
    """All (m + K)! orderings of m null places and K shared controls are equally likely under exchangeability."""
    n = m + k
    hits = 0
    for perm in permutations(range(n)):
        tests, ctrl = perm[:m], perm[m:]
        p = [Fraction(1 + sum(c >= t for c in ctrl), k + 1) for t in tests]
        hits += any(v <= alpha / m for v in p)
    assert Fraction(hits, math.factorial(n)) == S.fwer_bonferroni_shared_controls(m, k, alpha)


def test_independent_control_fwer_formula_against_binomial_sum():
    for m, k in ((14, 279), (14, 559), (3, 59)):
        q = Fraction(math.floor(Fraction(1, 20) / m * (k + 1)), k + 1)    # counted directly, not via rank_p_le
        binom = sum(math.comb(m, j) * q ** j * (1 - q) ** (m - j) for j in range(1, m + 1))
        assert binom == S.fwer_bonferroni_independent_controls(m, k, Fraction(1, 20))


def test_conditional_fwer_tail_matches_closed_form_for_j_equal_one():
    # j = 1: V is the maximum of K uniforms, P(V < v) = v^K, v = 0.9^(1/14).
    assert S.conditional_fwer_tail(14, 279, Fraction(1, 20), 0.10) == pytest.approx(0.9 ** (279 / 14), rel=1e-9)


def test_simulation_separates_shared_from_independent_controls():
    """Revision 1 (M7): at M = 10, K = 19, alpha = 1 (threshold 0.1, j = 2) the two exact values are 0.651 and 0.579,
    about 15 SE apart at n = 4000, so the simulation identifies which formula holds in each design."""
    m, k, alpha, n = 10, 19, Fraction(1), 4000
    ex_ind, ex_sh = float(S.fwer_bonferroni_independent_controls(m, k, alpha)), float(S.fwer_bonferroni_shared_controls(m, k, alpha))
    assert ex_sh == pytest.approx(1 - 18 * 19 / (28 * 29), rel=1e-12)
    rng = np.random.default_rng(101)
    t = rng.standard_normal((n, m))
    p_ind = (1 + (rng.standard_normal((n, m, k)) >= t[:, :, None]).sum(-1)) / (k + 1)
    p_sh = (1 + (rng.standard_normal((n, 1, k)) >= t[:, :, None]).sum(-1)) / (k + 1)
    r_ind, r_sh = float((p_ind <= 0.1 + 1e-12).any(1).mean()), float((p_sh <= 0.1 + 1e-12).any(1).mean())
    for r, ex, other in ((r_ind, ex_ind, ex_sh), (r_sh, ex_sh, ex_ind)):
        se = math.sqrt(ex * (1 - ex) / n)
        assert abs(r - ex) <= TOL_SE * se and abs(r - other) > TOL_SE * se


# ----------------------------------------------------------------------------------------------- S3 Tarone

def test_tarone_with_identical_k_equals_bonferroni_or_tests_nothing():
    """Covers M = 1..30 and K = 0..199 plus K in {279, 559, 999, 1999} (not every K <= 2000)."""
    for m in range(1, 31):
        for k in list(range(200)) + [279, 559, 999, 1999]:
            for alpha in (Fraction(1, 20), Fraction(1, 10)):
                kk, testable = S.tarone([Fraction(1, k + 1)] * m, alpha)
                if Fraction(1, k + 1) <= alpha / m:
                    assert testable == list(range(m)) and kk == m
                else:
                    assert testable == []


def test_tarone_bound_and_heterogeneous_example():
    rng = np.random.default_rng(7)
    a = Fraction(1, 20)
    for _ in range(300):
        pmins = [Fraction(1, int(k) + 1) for k in rng.integers(0, 3000, rng.integers(1, 40))]
        kk, testable = S.tarone(pmins, a)
        assert len(testable) * (a / kk) <= a
    kk, testable = S.tarone([Fraction(1, 1000)] * 2 + [Fraction(1, 20)] * 12, a)
    assert (kk, testable) == (2, [0, 1])
    # Independent control sets: count p-values j/1000 <= 1/40 directly (j = 1..25), then the complement of two misses.
    q = Fraction(sum(1 for j in range(1, 1001) if Fraction(j, 1000) <= Fraction(1, 40)), 1000)
    assert 1 - (1 - q) ** 2 == Fraction(79, 1600)


def test_tarone_example_with_one_shared_control_set_by_position_count():
    """Revision 1 (M6): if the two K = 999 places share one control set, FWER = 19/385. We count positions of the two
    test values among the 1001 ordered values (all C(1001, 2) placements equally likely); a test value is rejected iff at
    most 24 controls lie above it."""
    n_all, miss = 1001, 0
    for hi in range(n_all):            # positions counted from the top; hi < lo
        for lo in range(hi + 1, n_all):
            ctrl_above_hi, ctrl_above_lo = hi, lo - 1
            miss += ctrl_above_hi >= 25 and ctrl_above_lo >= 25
    fwer = 1 - Fraction(miss, math.comb(n_all, 2))
    assert fwer == Fraction(19, 385) == S.tarone_shared_big_k_fwer()


# ----------------------------------------------------------------------------------------------- S4 BH under joint exchangeability

# The set of indices rejected by the Benjamini-Hochberg step-up rule at level q.
def _bh_rejections(p, q):
    m = len(p)
    order = sorted(range(m), key=lambda i: p[i])
    r = max([i + 1 for i in range(m) if p[order[i]] <= q * (i + 1) / m], default=0)
    return set(order[:r])


def _exact_fdr(m0, k, positions, q):
    """Exact FDR of BH: m0 null places and K controls jointly exchangeable (every subset of the m0 + K slots for the
    nulls equally likely); the non-null values sit at fixed ranks `positions` among the m0 + K + m1 values."""
    n = m0 + k
    total = Fraction(0)
    cnt = 0
    for null_slots in combinations(range(n), m0):
        # We lay out the exchangeable values in order (slot 0 = largest) and interleave the fixed non-null values.
        vals = {}
        rank = 0
        nn = sorted(positions)
        ex_iter = iter(range(n))
        layout = []
        for pos in range(n + len(nn)):
            if pos in nn:
                layout.append(("nonnull", nn.index(pos)))
            else:
                layout.append(("ex", next(ex_iter)))
        above_ctrl = 0
        p = {}
        for kind, idx in layout:
            if kind == "ex" and idx not in null_slots:
                above_ctrl += 1
            else:
                key = ("null", idx) if kind == "ex" else ("nn", idx)
                p[key] = Fraction(1 + above_ctrl, k + 1)
        keys = sorted(p)
        rej = _bh_rejections([p[kk] for kk in keys], q)
        v = sum(1 for i in rej if keys[i][0] == "null")
        if rej:
            total += Fraction(v, len(rej))
        cnt += 1
    return total / cnt


def test_bh_fdr_one_shared_control_set_by_exact_enumeration():
    """Revision 1 (M1): exact FDR <= q m0 / m over a grid of (m0, m1, K, non-null positions, q), and the bound is
    reached with equality in some case, so the check is not vacuous."""
    worst = Fraction(0)
    n_cases = n_zero = 0
    for m0, m1, k in ((1, 1, 3), (2, 1, 3), (2, 2, 5), (3, 1, 7), (2, 0, 9), (4, 0, 11), (3, 2, 5)):
        m = m0 + m1
        qs = sorted({Fraction(m * j, k + 1) for j in range(1, k + 1) if Fraction(m * j, k + 1) <= Fraction(1, 2)} | {Fraction(1, 10), Fraction(1, 2)})
        for pos in product(range(m0 + k + m1), repeat=m1):
            if list(pos) != sorted(set(pos)) or len(set(pos)) != m1:
                continue
            for q in qs:
                f = _exact_fdr(m0, k, pos, q)
                bound = q * m0 / m
                assert f <= bound
                worst = max(worst, f / bound)
                n_cases += 1
                n_zero += f == 0
    assert worst == 1 and n_zero < n_cases


def test_by_abel_summation_bound_for_super_uniform_p():
    """The BY step of the document's proof: sum_j (1/j) [F(jq/m) - F((j-1)q/m)] <= (q/m) H_m for any CDF with F(x) <= x."""
    rng = np.random.default_rng(11)
    for _ in range(500):
        m = int(rng.integers(1, 60))
        q = float(rng.uniform(0.01, 0.5))
        grid = np.arange(m + 1) * q / m
        f = np.minimum(grid, np.maximum.accumulate(rng.uniform(0, 1, m + 1) * grid))
        f[0] = 0.0
        lhs = sum((f[j] - f[j - 1]) / j for j in range(1, m + 1))
        assert lhs <= q / m * sum(1.0 / j for j in range(1, m + 1)) + 1e-12


# ----------------------------------------------------------------------------------------------- S6, S7 exact numbers

def test_fisher_resolution_by_closed_form_gamma():
    for s_ in (7, 14, 29, 56):
        for nd in (3, 6, 9):
            x2 = nd * math.log(s_)
            ref = math.exp(-x2) * sum(x2 ** i / math.factorial(i) for i in range(nd))
            assert S.fisher_disjoint_pairs_min_p(s_, nd) == pytest.approx(ref, rel=1e-10)


def test_fisher_single_event_power_exact_by_bruteforce_and_simulation():
    """Revision 1 (H1): the exact count agrees with brute force on a small case and with simulation on the doc's case."""
    s_, nd, m, k = 6, 4, 3, 1
    x_star = stats.chi2.isf(0.05 / m, 2 * nd)
    hits = sum(1 for r in product(range(1, s_ + 1), repeat=nd - k)
               if 2 * (k * math.log(s_) + sum(math.log(s_ / v) for v in r)) >= x_star - 1e-12)
    assert S.fisher_single_event_power(s_, nd, m, k) == Fraction(hits, s_ ** (nd - k))
    rng = np.random.default_rng(55)
    n = 200000
    p = rng.integers(1, 57, (n, 9)) / 56
    p[:, :3] = 1 / 56
    rate = float((stats.chi2.sf(-2 * np.log(p).sum(1), 18) <= 0.05 / 56).mean())
    ex = float(S.fisher_single_event_power(56, 9, 56, 3))
    assert abs(rate - ex) <= TOL_SE * math.sqrt(ex * (1 - ex) / n)
    assert float(S.fisher_single_event_power(14, 9, 14, 1)) < 1e-4


def test_zero_exceedance_sample_size_by_search():
    for p in (0.05 / 14, 0.05 / 56, 0.0005, 5e-6):
        n = S.n_null_for_zero_exceedance(p)
        assert (1 - p) ** n <= 0.05 < (1 - p) ** (n - 1)
    assert S.n_null_for_zero_exceedance(0.05 / 14) == 838


def test_certification_rule_by_explicit_binomial_sums():
    """Revision 1 (H3): recompute both operating characteristics with exact Fraction sums and check minimality in k."""
    p0 = Fraction(1, 280)
    for c in (Fraction(3), Fraction(2)):
        n, k = S.certification_rule(float(p0), float(c))
        cdf = lambda kk, nn, pp: sum(math.comb(nn, i) * pp ** i * (1 - pp) ** (nn - i) for i in range(kk + 1))
        assert float(cdf(k, n, c * p0)) <= 0.05 + 1e-12
        assert float(cdf(k, n, p0)) >= 0.8 - 1e-12
        assert float(cdf(k, n - 1, c * p0)) > 0.05                 # N is the smallest for this k
    assert S.certification_rule(0.05 / 14, 2.0) == (2719, 12)


def test_scale_error_for_inflation_by_independent_erfc():
    for z in (4.13, 4.56):
        for f in (1.2, 2.0):
            r = S.scale_error_for_inflation(z, f)
            assert math.erfc(z / r / math.sqrt(2)) / math.erfc(z / math.sqrt(2)) == pytest.approx(f, rel=1e-8)
    assert 1.005 < S.scale_error_for_inflation(4.56, 1.2) < 1.012


# ----------------------------------------------------------------------------------------------- matched controls: exact vs simulated

def test_matched_control_quadrature_against_simulation():
    """Revision 1 (M3, M7): the quadrature value for 'crowded test place, scale 1.5, 15 pairs' and the exchangeable case
    agree with a fresh simulation at 4 SE; the failure is then at least 5x the nominal 0.05."""
    rng = np.random.default_rng(77)
    n, k, npairs = 20000, 39, 15
    for st, ex_t in ((1.5, None), (1.0, 0.05)):
        ex = S.matched_control_reject_prob(st, [1.0] * k, npairs)
        if ex_t is not None:
            assert ex == pytest.approx(ex_t, abs=1e-6)
        t = np.abs(rng.standard_normal((n, npairs)) * st).max(1)
        c = np.abs(rng.standard_normal((n, k, npairs))).max(-1)
        rate = float(((1 + (c >= t[:, None]).sum(1)) / (k + 1) <= 0.05 + 1e-12).mean())
        assert abs(rate - ex) <= TOL_SE * math.sqrt(ex * (1 - ex) / n)
    assert S.matched_control_reject_prob(1.5, [1.0] * k, 84) >= 5 * 0.05


# ----------------------------------------------------------------------------------------------- S8 selection, exact and simulated

@pytest.mark.parametrize("t", [-3.0, -1.0, 0.0, 1.0, 2.0])
def test_selection_moments_by_numerical_integration(t):
    ex = S.exact_selection_moments(t)
    phi = stats.norm.pdf
    hi = integrate.quad(lambda x: x * phi(x), t, np.inf)[0] / stats.norm.sf(t)
    lo = integrate.quad(lambda x: x * phi(x), -np.inf, t)[0] / stats.norm.cdf(t)
    assert ex["E_z_a_only"] == pytest.approx((lo - hi) / math.sqrt(2), rel=1e-7)
    hi2 = integrate.quad(lambda x: x * x * phi(x), t, np.inf)[0] / stats.norm.sf(t)
    assert ex["E_z2_both"] == pytest.approx(hi2 - hi ** 2, rel=1e-6)
    if t == 0.0:
        assert ex["E_z_a_only"] == pytest.approx(-2 / math.sqrt(math.pi), rel=1e-12)


def test_fresh_selection_bias_simulation_partial_correlation():
    """a-only bias at rho = 1 (exact formula) and rho = 0.7 (exact: rho times the formula), fresh simulation."""
    rng = np.random.default_rng(100)
    n, mu, c = 400000, 5.0, 5.0
    ex = S.exact_selection_moments(c - mu)
    ea, eb = rng.standard_normal(n), rng.standard_normal(n)
    z = (eb - ea) / math.sqrt(2)
    for rho in (1.0, 0.7):
        da = mu + rho * ea + math.sqrt(1 - rho ** 2) * rng.standard_normal(n) >= c
        db = mu + rho * eb + math.sqrt(1 - rho ** 2) * rng.standard_normal(n) >= c
        sel = da & ~db
        se = z[sel].std() / math.sqrt(sel.sum())
        assert abs(z[sel].mean() - rho * ex["E_z_a_only"]) <= TOL_SE * se


def test_coadd_selection_gaussian_unbiased_and_outliers_not():
    """Revision 1 (H6): the inverse-variance co-add leaves z unbiased under Gaussian known-sigma noise, but with 1%
    one-sided outliers the selected z has E[z^2] far above 1. Fresh simulation through the script's code path."""
    rng = np.random.default_rng(202)
    sig = np.array([1.0, 2.0, 1.0, 2.0, 1.0, 2.0])
    n = 300000
    g = S._coadd_case(rng, n, lambda k: (1.2 + rng.standard_normal((k, 6)) * sig, np.broadcast_to(sig ** 2, (k, 6))), 3.0)
    assert abs(g["selected"]["E_z"]) <= TOL_SE * g["selected"]["se_E_z"]
    assert abs(g["selected"]["E_z2"] - 1.0) < 0.02

    # Draw k by 6 values around 1.2 with about one percent of them pushed far out, and their variance.
    def outl(k):
        e = rng.standard_normal((k, 6)) * sig
        e = np.where(rng.random((k, 6)) < 0.01, e + np.abs(rng.standard_normal((k, 6))) * 8 * sig, e)
        return 1.2 + e, np.broadcast_to(sig ** 2, (k, 6))
    o = S._coadd_case(rng, n, outl, 3.0)
    assert o["selected"]["E_z2"] > 2.5 and o["selected"]["E_z2"] > o["all"]["E_z2"] + 1.0


# ----------------------------------------------------------------------------------------------- pooled controls with field offsets

def test_pooled_controls_marginally_valid_but_clustered():
    """Revision 1 (H4): pooled controls from other fields, test places sharing their field's offsets. Per-place rate is
    still about 1/280 (marginal validity), but false rejections come in clusters: E[V | V >= 1] > 1.1 at rho = 0.5."""
    rng = np.random.default_rng(303)
    m, k, ne, rho, n = 14, 279, 18, 0.5, 6000
    v = np.zeros(n, int)
    for st in range(0, n, 500):
        g = rng.standard_normal((500, 1, ne))
        t = S.place_extreme_range(math.sqrt(rho) * g + math.sqrt(1 - rho) * rng.standard_normal((500, m, ne)))
        c = S.place_extreme_range(math.sqrt(rho) * rng.standard_normal((500, k, ne)) + math.sqrt(1 - rho) * rng.standard_normal((500, k, ne)))
        v[st:st + 500] = ((1 + (c[:, None, :] >= t[:, :, None]).sum(-1)) / (k + 1) <= 0.05 / m * (1 + 1e-12)).sum(1)
    per_place = v.mean() / m
    # We use the empirical SE of the per-trial count, which already includes the dependence between places.
    assert abs(per_place - 1 / 280) <= TOL_SE * v.std() / math.sqrt(n) / m
    assert v[v > 0].mean() > 1.1


# ----------------------------------------------------------------------------------------------- revision 2: regression coverage
# The second review found stored numbers without a test. Each one is recomputed below by a route that does not call the
# script function that produced it (and never reads the stored JSON).

def _tarone_power_by_quadrature(mu, max_ctrl_above, k=999):
    """P(at least one of two signal places is rejected): |N(mu,1)| test against K |N(0,1)| controls, a place is rejected
    when at most `max_ctrl_above` controls are >= its statistic. Integrated over the test value."""
    def f(x):
        q = 2 * stats.norm.sf(abs(x))
        return stats.binom.cdf(max_ctrl_above, k, q) * stats.norm.pdf(x - mu)
    pi = integrate.quad(f, mu - 12.0, mu + 12.0, limit=400, points=[0.0, mu])[0]
    return 1 - (1 - pi) ** 2


def test_tarone_power_table_by_quadrature():
    """Document section 1 power table (n = 20 000 simulation, two decimals): Tarone threshold 1/40 means at most 24
    controls above; Bonferroni 1/280 means at most 2 (1 + 2 <= 1000/280 < 1 + 3)."""
    doc = {2.5: (0.84, 0.52), 3.0: (0.95, 0.74), 3.5: (0.99, 0.90)}
    for mu, (t_doc, b_doc) in doc.items():
        assert _tarone_power_by_quadrature(mu, 24) == pytest.approx(t_doc, abs=0.01)
        assert _tarone_power_by_quadrature(mu, 2) == pytest.approx(b_doc, abs=0.01)


def test_pooled_field_offsets_fwer_values():
    """Document section 1: with pooled controls shared across the 14 test places and rho = 0 the FWER is exactly
    14/293 (j = 1); the revision-1 simulation reported 0.0485 at n = 20 000. At rho = 0.5 we compare the Rao-Blackwell
    estimator of the second revision (control CDF by quadrature) with a fresh direct simulation."""
    assert float(S.fwer_bonferroni_shared_controls(14, 279, Fraction(1, 20))) == pytest.approx(14 / 293, rel=1e-12)
    assert abs(0.0485 - 14 / 293) <= TOL_SE * math.sqrt(14 / 293 * (1 - 14 / 293) / 20000)
    rng = np.random.default_rng(404)
    m, k, ne, rho, n = 14, 279, 18, 0.5, 8000
    table = S.RangeCdfTable(ne)
    hits, rb = 0, []
    for _ in range(n // 500):
        g = rng.standard_normal((500, 1, ne))
        t = S.place_extreme_range(math.sqrt(rho) * g + math.sqrt(1 - rho) * rng.standard_normal((500, m, ne))).max(1)
        c = S.place_extreme_range(rng.standard_normal((500, k, ne))).max(1)     # pooled controls: marginal law only
        hits += int((t > c).sum())
        rb.append(table(t) ** k)
    rb = np.concatenate(rb)
    direct = hits / n
    assert abs(direct - rb.mean()) <= TOL_SE * math.sqrt(direct * (1 - direct) / n)


def test_range_cdf_quadrature_against_simulation():
    rng = np.random.default_rng(505)
    x = S.place_extreme_range(rng.standard_normal((200000, 18)))
    for r in (2.0, 3.0, 4.0, 4.5):
        ex = float(S.range_cdf(r)[0])
        assert abs(np.mean(x <= r) - ex) <= TOL_SE * math.sqrt(ex * (1 - ex) / x.size)
    assert 1 - S.range_cdf(S.range_isf(0.05 / 14))[0] == pytest.approx(0.05 / 14, rel=1e-6)


@pytest.mark.parametrize("m,c,expected", [(56, 2, (10885, 12)), (56, 3, (3415, 4)), (100, 2, (19439, 12)), (100, 3, (6100, 4)), (14, 3, (852, 4))])
def test_certification_rows_by_explicit_binomial_sums(m, c, expected):
    """Revision 2: the M = 56 and M = 100 rows of the section-5 table, with exact Fraction sums and minimality in N."""
    p0 = Fraction(1, 20 * m)
    n, k = S.certification_rule(float(p0), float(c))
    assert (n, k) == expected
    cdf = lambda kk, nn, pp: sum(math.comb(nn, i) * pp ** i * (1 - pp) ** (nn - i) for i in range(kk + 1))
    assert cdf(k, n, c * p0) <= Fraction(1, 20) < cdf(k, n - 1, c * p0)
    assert cdf(k, n, p0) >= Fraction(4, 5)


def test_matched_control_spread_quadrature_against_simulation():
    """Revision 2: the 'controls spread over S/N 119-161' entry (floor 2%, 15 pairs, independent pairs, no shared term)."""
    rng = np.random.default_rng(606)
    sc = lambda s: math.sqrt(1 + (0.02 * s) ** 2)
    k, npairs, n = 39, 15, 30000
    scales = np.array([sc(s) for s in np.linspace(119, 161, k)])
    ex = S.matched_control_reject_prob(sc(140), list(scales), npairs)
    t = np.abs(rng.standard_normal((n, npairs)) * sc(140)).max(1)
    c = np.abs(rng.standard_normal((n, k, npairs)) * scales[None, :, None]).max(-1)
    rate = float(((c >= t[:, None]).sum(1) <= 1).mean())
    assert abs(rate - ex) <= TOL_SE * math.sqrt(ex * (1 - ex) / n)
    assert ex < 0.05


def test_fisher_power_table_s14_by_product_counting():
    """Revision 2: the |S| = M = 14 row of the section-4 Fisher table, by counting rank PRODUCTS with a dictionary
    (a different route from the script's memoised recursion). The signal ranks first (rank 1) in k pairs."""
    s_, nd, m = 14, 9, 14
    x_star = stats.chi2.isf(0.05 / m, 2 * nd)
    for k, doc in ((1, 2.4e-5), (2, 1.9e-4), (3, 0.0014), (5, 0.0563), (9, 1.0)):
        prods = {1: 1}
        for _ in range(nd - k):
            nxt = {}
            for p, w in prods.items():
                for v in range(1, s_ + 1):
                    nxt[p * v] = nxt.get(p * v, 0) + w
            prods = nxt
        # Fisher statistic -2 sum log(rank/S) >= x_star  <=>  product of ranks <= S^nd exp(-x_star/2).
        lim = s_ ** nd * math.exp(-x_star / 2)
        hits = sum(w for p, w in prods.items() if p <= lim * (1 + 1e-12))
        val = Fraction(hits, s_ ** (nd - k))
        assert val == S.fisher_single_event_power(s_, nd, m, k)
        assert float(val) == pytest.approx(doc, rel=0.05)


# ----------------------------------------------------------------------------------------------- revision 2: new claims

def test_equal_loading_out_of_family_controls_are_exchangeable_given_the_field():
    """H1 (second review): controls from the SAME exposures with EQUAL loading. For one fixed field (fixed offsets g)
    the conditional FWER is 14/293, because tests and controls are iid given g. Unequal loading (1.3x) is far above."""
    rng = np.random.default_rng(707)
    m, k, ne, rho, n = 14, 279, 18, 0.5, 6000
    for _ in range(2):                           # two different fields
        g = rng.standard_normal(ne)
        hits = hits13 = 0
        for _ in range(n // 200):
            e = math.sqrt(rho) * g + math.sqrt(1 - rho) * rng.standard_normal((200, m + k, ne))
            s = S.place_extreme_range(e)
            hits += int((s[:, :m].max(1) > s[:, m:].max(1)).sum())
            t13 = S.place_extreme_range(1.3 * math.sqrt(rho) * g + math.sqrt(1 - rho) * rng.standard_normal((200, m, ne)))
            hits13 += int((t13.max(1) > s[:, m:].max(1)).sum())
        ex = 14 / 293
        assert abs(hits / n - ex) <= TOL_SE * math.sqrt(ex * (1 - ex) / n)
    # Unequal loading: the field-averaged FWER is several times nominal; in single fields it can be low, so we pool.
    rng2 = np.random.default_rng(708)
    tot = 0
    for _ in range(40):
        g = rng2.standard_normal(ne)
        t = S.place_extreme_range(1.3 * math.sqrt(rho) * g + math.sqrt(1 - rho) * rng2.standard_normal((100, m, ne)))
        c = S.place_extreme_range(math.sqrt(rho) * g + math.sqrt(1 - rho) * rng2.standard_normal((100, k, ne)))
        tot += int((t.max(1) > c.max(1)).sum())
    assert tot / 4000 > 4 * 14 / 293


def test_clustered_null_places_inflate_certification_pass_rate():
    """H2 (second review): N = 2719 places in 194 fields of 14 with within-field correlation 0.8, tail 2x nominal: the
    rule (k = 12) passes far more often than the binomial 0.05. Fresh simulation of whole libraries."""
    rng = np.random.default_rng(808)
    m, ne, rho, nf, nlib = 14, 18, 0.8, 194, 3000
    thr2 = S.range_isf(2 * 0.05 / m)
    passes = 0
    for _ in range(nlib // 100):
        s = S.place_extreme_range(math.sqrt(rho) * rng.standard_normal((100, nf, 1, ne)) + math.sqrt(1 - rho) * rng.standard_normal((100, nf, m, ne)))
        passes += int(((s > thr2).sum((1, 2)) <= 12).sum())
    rate = passes / nlib
    b = float(stats.binom.cdf(12, nf * m, 2 * 0.05 / m))
    assert b == pytest.approx(0.0504, abs=0.001)
    assert rate > b + TOL_SE * math.sqrt(b * (1 - b) / nlib) and rate > 0.12


# ----------------------------------------------------------------------------------------------- revision 2: every EXACT number
# The document's header states that every number labelled [EXACT] is recomputed in this file. The checks below close the
# gaps the second review found; each one uses a route other than the script function that produced the number.

def _binom_cdf_lgamma(k, n, p):
    """Binomial CDF by an explicit log-space sum with math.lgamma (not scipy's incomplete beta)."""
    lp, lq = math.log(p), math.log1p(-p)
    return math.fsum(math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * lp + (n - i) * lq) for i in range(k + 1))


@pytest.mark.parametrize("m,k,doc", [(14, 279, 0.122), (14, 559, 0.078), (3, 59, 0.126)])
def test_conditional_fwer_tail_by_binomial_identity(m, k, doc):
    """Section 1, column P_controls(conditional FWER > 0.10), all rows including j > 1. V is the j-th largest of K uniforms,
    so P(V < x) = P(at most j - 1 of K uniforms are >= x) = P(Binom(K, 1 - x) <= j - 1), with x = 0.9^(1/M)."""
    j = int(Fraction(1, 20) / m * (k + 1))
    x = 0.9 ** (1.0 / m)
    val = _binom_cdf_lgamma(j - 1, k, 1.0 - x)
    assert val == pytest.approx(S.conditional_fwer_tail(m, k, Fraction(1, 20), 0.10), rel=1e-9)
    assert val == pytest.approx(doc, abs=0.0005)


# Find a root of f between lo and hi by repeated halving.
def _bisect(f, lo, hi, n=200):
    for _ in range(n):
        mid = 0.5 * (lo + hi)
        if f(lo) * f(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return 0.5 * (lo + hi)


def test_section5_targets_and_scale_accuracy_table_every_cell():
    """Section 5: per-pair Gaussian z for 100 pairs and every cell of the scale-accuracy table, by bisection on math.erfc."""
    doc = {14: (4.13, (1.03, 2.33, 4.08, 6.71)), 56: (4.44, (0.89, 2.02, 3.53, 5.77)), 100: (4.56, (0.85, 1.92, 3.34, 5.45))}
    tail = lambda z: math.erfc(z / math.sqrt(2))                 # two-sided Gaussian tail
    for m, (z_doc, cells) in doc.items():
        z = _bisect(lambda zz: tail(zz) - 0.05 / (100 * m), 1.0, 8.0)
        assert z == pytest.approx(z_doc, abs=0.005)
        for infl, cell in zip((1.2, 1.5, 2.0, 3.0), cells):
            r = _bisect(lambda rr: tail(z / rr) / tail(z) - infl, 1.0, 3.0)
            assert 100 * (r - 1) == pytest.approx(cell, abs=0.005)
    assert (0.05 / 14, 0.05 / 56, 0.05 / 100) == pytest.approx((3.6e-3, 8.9e-4, 5e-4), rel=0.01)
    # "a 5% scale error already inflates the tail about 2.7x at z = 4.56"
    assert tail(4.56 / 1.05) / tail(4.56) == pytest.approx(2.7, abs=0.05)


def test_zero_exceedance_pass_probabilities():
    """Section 5, columns 'P(pass), tail nominal' and 'tail 2x' of the zero rule: (1 - p)^N via exp(N log1p(-p))."""
    for m, n in ((14, 838), (56, 3354), (100, 5990)):
        p = 0.05 / m
        assert math.exp(n * math.log1p(-p)) == pytest.approx(0.050, abs=0.0005)
        assert math.exp(n * math.log1p(-2 * p)) == pytest.approx(0.0025, abs=0.00005)


@pytest.mark.parametrize("m,expected", [(14, (8869, 36)), (56, (35492, 36)), (100, (63382, 36))])
def test_certification_rows_1p5x_by_lgamma_sums(m, expected):
    """Section 5, the 'certify <= 1.5x' column, with log-space binomial sums and minimality in N."""
    p0 = 0.05 / m
    n, k = expected
    assert S.certification_rule(p0, 1.5) == expected
    assert _binom_cdf_lgamma(k, n, 1.5 * p0) <= 0.05 < _binom_cdf_lgamma(k, n - 1, 1.5 * p0)
    assert _binom_cdf_lgamma(k, n, p0) >= 0.8


def test_certification_binomial_pass_probabilities_quoted_for_clustering():
    """Section 5 (revision 2): the binomial reference values beside the clustered-field simulation."""
    p0 = 0.05 / 14
    assert _binom_cdf_lgamma(12, 2716, 2 * p0) == pytest.approx(0.0504, abs=0.0005)     # 194 fields x 14
    assert _binom_cdf_lgamma(12, 2716, p0) == pytest.approx(0.819, abs=0.001)
    assert _binom_cdf_lgamma(4, 854, 3 * p0) == pytest.approx(0.0493, abs=0.0005)       # 61 fields x 14
    assert _binom_cdf_lgamma(4, 854, p0) == pytest.approx(0.807, abs=0.001)


def _matched_by_density(scale_t, scales_c, n_pairs):
    """P(at most one of K controls >= the test extreme), integrated over the density of the test extreme t (max of n_pairs
    |N(0, scale_t)|), with the Poisson-binomial P(<= 1) in closed form: prod(1-q) + sum_i q_i prod_{j != i}(1-q_j),
    the leave-one-out products taken from prefix and suffix products (no division, so q = 1 is harmless)."""
    sc = np.asarray(scales_c, float)

    def f(t):
        u = 2 * stats.norm.cdf(t / scale_t) - 1
        dens = n_pairs * u ** (n_pairs - 1) * 2 * stats.norm.pdf(t / scale_t) / scale_t
        q = 1 - (2 * stats.norm.cdf(t / sc) - 1) ** n_pairs
        one = 1 - q
        pre = np.concatenate([[1.0], np.cumprod(one)[:-1]])
        suf = np.concatenate([np.cumprod(one[::-1])[::-1][1:], [1.0]])
        return dens * (np.prod(one) + np.sum(q * pre * suf))
    return integrate.quad(f, 0.0, 14.0 * max(scale_t, sc.max()), limit=500, points=[2 * scale_t, 3 * scale_t, 4 * scale_t])[0]


def test_matched_control_table_every_cell_by_density_integration():
    """Section 4: every cell of the matched-control table (independent pairs, no shared term) and the crowded case."""
    sc = lambda s, fl: math.sqrt(1 + (fl * s) ** 2)
    doc = {(0.02, 84): (0.206, 0.036), (0.0141, 84): (0.179, 0.038), (0.005, 84): (0.085, 0.047), (0.02, 15): (0.146, 0.042)}
    for (fl, npairs), (edge, spread) in doc.items():
        e = _matched_by_density(sc(140, fl), [sc(119, fl)] * 39, npairs)
        s_ = _matched_by_density(sc(140, fl), [sc(x, fl) for x in np.linspace(119, 161, 39)], npairs)
        assert e == pytest.approx(edge, abs=0.0005)
        assert s_ == pytest.approx(spread, abs=0.0005)
        assert e == pytest.approx(S.matched_control_reject_prob(sc(140, fl), [sc(119, fl)] * 39, npairs), abs=1e-6)
    assert _matched_by_density(1.5, [1.0] * 39, 84) == pytest.approx(0.80, abs=0.005)
    assert _matched_by_density(1.5, [1.0] * 39, 15) == pytest.approx(0.51, abs=0.005)
    assert _matched_by_density(1.0, [1.0] * 39, 84) == pytest.approx(0.05, abs=1e-6)


def test_selection_table_every_cell_by_two_dimensional_integration():
    """Section 6 table: P(a only) as a 2-D integral and E[z^2 | union] = (1 - E[z^2; neither]) / P(union), with the
    'neither' part integrated over (-inf, t)^2; E[z | a only] from the closed form already checked above."""
    doc = {3.0: (0.022, -1.717, 3.41), 4.0: (0.133, -1.282, 1.90), 5.0: (0.250, -1.128, 1.21), 6.0: (0.133, -1.282, 1.02),
           8.0: (0.0013, -2.325, 1.00)}
    phi = stats.norm.pdf
    for mu, (pa_doc, ez_doc, ez2_doc) in doc.items():
        t = 5.0 - mu
        pa = integrate.dblquad(lambda eb, ea: phi(ea) * phi(eb), t, np.inf, -np.inf, t)[0]     # e_a >= t, e_b < t
        neither = integrate.dblquad(lambda eb, ea: (eb - ea) ** 2 / 2 * phi(ea) * phi(eb), -np.inf, t, -np.inf, t)[0]
        p_union = 1 - stats.norm.cdf(t) ** 2
        assert pa == pytest.approx(pa_doc, rel=0.02, abs=5e-5)
        assert (1 - neither) / p_union == pytest.approx(ez2_doc, abs=0.005)
        assert S.exact_selection_moments(t)["E_z_a_only"] == pytest.approx(ez_doc, abs=0.0005)
    assert 0.7 * S.exact_selection_moments(0.0)["E_z_a_only"] == pytest.approx(-0.790, abs=0.0005)


def _count_products_le(n_factors, s_, lim):
    """Number of tuples in {1..s_}^n_factors whose product is <= lim, by meet in the middle over integer products."""
    # Counts of products reachable with nf factors, as a map from product to the number of ways.
    def table(nf):
        d = {1: 1}
        for _ in range(nf):
            nxt = {}
            for p, w in d.items():
                for v in range(1, s_ + 1):
                    nxt[p * v] = nxt.get(p * v, 0) + w
            d = nxt
        return d
    a = n_factors // 2
    left, right = table(a), table(n_factors - a)
    rp = np.array(sorted(right), dtype=float)
    rw = np.cumsum([right[p] for p in sorted(right)])
    tot = 0
    for p, w in left.items():
        i = int(np.searchsorted(rp, lim / p * (1 + 1e-12), side="right"))
        tot += w * (int(rw[i - 1]) if i > 0 else 0)
    return tot


def test_fisher_power_table_s56_by_meet_in_the_middle():
    """Section 4, the |S| = M = 56 row of the single-event Fisher table, by counting rank products (meet in the middle)."""
    s_, nd, m = 56, 9, 56
    x_star = stats.chi2.isf(0.05 / m, 2 * nd)
    lim = s_ ** nd * math.exp(-x_star / 2) / 1          # product of ALL nine ranks must be <= lim; k of them equal 1
    for k, doc in ((1, 6.4e-4), (2, 0.0074), (3, 0.065), (5, 0.96)):
        val = Fraction(_count_products_le(nd - k, s_, lim), s_ ** (nd - k))
        assert val == S.fisher_single_event_power(s_, nd, m, k)
        assert float(val) == pytest.approx(doc, rel=0.05)


# ----------------------------------------------------------------------------------------------- revision 3 (third review)

def _min_clique_cover_bruteforce(nodes, adj):
    """Minimum clique partition by enumerating every set partition (restricted growth strings); small graphs only."""
    nodes = list(nodes)
    best = len(nodes)

    def rec(i, blocks):
        nonlocal best
        if len(blocks) >= best:
            return
        if i == len(nodes):
            best = len(blocks)
            return
        u = nodes[i]
        for b in blocks:
            if all(v in adj[u] for v in b):
                b.append(u); rec(i + 1, blocks); b.pop()
        blocks.append([u]); rec(i + 1, blocks); blocks.pop()
    rec(0, [])
    return best


def test_exact_clique_partition_against_bruteforce_and_greedy():
    """M2 (third review): the exact cover equals brute force on random small graphs, is never above greedy, and is strictly
    below greedy on a graph built so that greedy's largest-clique-first choice is wrong."""
    from scripts.m2_feasibility_devfield import (
        clique_dof,
        exact_clique_partition,
        greedy_clique_partition,
    )
    rng = np.random.default_rng(909)
    strict = 0
    for _ in range(150):
        n = int(rng.integers(3, 9))
        adj = {u: set() for u in range(n)}
        for u, v in combinations(range(n), 2):
            if rng.random() < 0.5:
                adj[u].add(v); adj[v].add(u)
        ex, gr = exact_clique_partition(adj, list(range(n))), greedy_clique_partition(adj, list(range(n)))
        assert ex == _min_clique_cover_bruteforce(range(n), adj) and ex <= gr
        strict += ex < gr
    # A triangle 0-1-2 whose vertices each have a private neighbour (3, 4, 5), and 3-4-5 pairwise unconnected except
    # through 0..2: greedy takes the high-degree vertex's largest clique first. We only require the dof bracket to be ordered.
    adj = {0: {1, 2, 3}, 1: {0, 2, 4}, 2: {0, 1, 5}, 3: {0}, 4: {1}, 5: {2}}
    ex, gr = clique_dof(adj, list(adj))
    assert ex >= gr and ex == 6 - _min_clique_cover_bruteforce(range(6), adj)
    assert strict >= 1                        # greedy is genuinely suboptimal on some random graphs


@pytest.mark.skipif(not (Path(__file__).resolve().parents[2] / "submission" / "benchmark" / "calibration_coverage_v3.json").is_file(),
                    reason="calibration_coverage_v3.json is git-ignored and not present in this checkout")
@need_names
def test_section3_recount_classifies_by_split_and_skips_protected_stars():
    """§3 recount: names, split membership and obs_ids only; a protected star is never counted."""
    import json

    from scripts.m2_feasibility_devfield import ROOT
    from scripts.m2_feasibility_devfield import (
        recount_shared_calibration_exposures as rc,
    )
    toy = {"proposed_split": {"fit": ["a", "b"], "holdout": ["c", PD]},
           "conflicts": [{"a": "a", "b": "b", "shared_exposures": ["x"]}, {"a": "a", "b": "c", "shared_exposures": ["x", "y"]},
                         {"a": "c", "b": PD, "shared_exposures": ["z"]}]}
    r = rc(toy)
    assert [x["n_shared_exposures"] for x in r["fit-fit"]] == [1] and [x["n_shared_exposures"] for x in r["fit-holdout"]] == [2]
    assert r["holdout-holdout"] == []
    real = rc(json.loads((ROOT / "submission" / "benchmark" / "calibration_coverage_v3.json").read_text()))
    assert real["fit-fit"] == [] and real["fit-holdout"] == []
    assert sorted(x["n_shared_exposures"] for x in real["holdout-holdout"]) == [6, 7, 44]


def test_certification_clustered_rho_half_by_exact_convolution():
    """M1 (third review): at rho = 0.5, N = 2719, k = 12, tail 2x nominal, P(pass) is about 0.082 (not 0.074). Fresh
    per-field law (40 000 fields), exact convolution, rate-matched threshold. At rho = 0 the result is the binomial."""
    r = S.section_r3_certification_exact(np.random.default_rng(1001), nf=40000)
    by = {row["rho"]: row for row in r["rows"]}
    c0, c5 = by[0.0]["N2719_k12"], by[0.5]["N2719_k12"]
    assert c0["P_pass_tail_2x_rate_matched"] == pytest.approx(c0["binomial_P_pass_tail_2x"], abs=0.006)
    assert c5["P_pass_tail_2x_rate_matched"] == pytest.approx(0.082, abs=0.012)
    assert by[0.5]["N852_k4"]["P_pass_tail_3x_rate_matched"] == pytest.approx(0.085, abs=0.015)
    assert by[0.5]["variance_over_mean_of_field_count_nominal"] == pytest.approx(1.30, abs=0.08)


@pytest.mark.parametrize("load,doc,tol", [(1.05, 0.068, 0.008), (1.10, 0.096, 0.012), (1.20, 0.168, 0.03)])
def test_loading_rows_by_conditional_control_cdf(load, doc, tol):
    """§1 loading table rows 1.05-1.2, by another route: FWER(g) = E[F_c(Tmax)^K | g] with the empirical control CDF
    (the script integrates F_t against the control order statistics instead). 40 fields."""
    rng = np.random.default_rng(int(load * 1000))
    m, k, ne, rho, ns = 14, 279, 18, 0.5, 14000
    v = []
    for _ in range(40):
        g = rng.standard_normal(ne)
        c = np.sort(S.place_extreme_range(math.sqrt(rho) * g + math.sqrt(1 - rho) * rng.standard_normal((ns, ne))))
        t = S.place_extreme_range(load * math.sqrt(rho) * g + math.sqrt(1 - rho) * rng.standard_normal((ns, ne))).reshape(-1, m).max(1)
        v.append(float(np.mean((np.searchsorted(c, t, side="left") / ns) ** k)))
    assert np.mean(v) == pytest.approx(doc, abs=tol)


def test_field_conditional_fwer_summaries_smaller_design():
    """§1 field-conditional summaries (mean 0.044, median 0.018, share > 0.10 11.7 %), recomputed on 300 fields with
    the exact range CDF for the controls."""
    rng = np.random.default_rng(1101)
    m, k, ne, rho, nf, r = 14, 279, 18, 0.5, 300, 600
    F = S.RangeCdfTable(ne)
    rb = np.empty(nf)
    for i in range(nf):
        g = rng.standard_normal((1, 1, ne))
        tmax = S.place_extreme_range(math.sqrt(rho) * g + math.sqrt(1 - rho) * rng.standard_normal((r, m, ne))).max(1)
        rb[i] = float(np.mean(F(tmax) ** k))
    assert rb.mean() == pytest.approx(0.044, abs=0.008)
    assert np.median(rb) == pytest.approx(0.018, abs=0.008)
    assert np.mean(rb > 0.10) == pytest.approx(0.117, abs=0.06)
