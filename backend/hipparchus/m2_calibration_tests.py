"""TEST-SUPPORT ONLY: independent reference implementations and a null-calibration checker for the M2 statistics.

Pipeline stage: CHALLENGE (null-calibration checks of the M2 statistics; test support only).
Inputs : a procedure that yields p-values or intervals on null data.
Outputs: uniformity, tail-probability and coverage checks.

This module is imported by tests/test_m2_null_calibration.py and by nothing in the production code path. It does not change,
wrap or replace any M2 function (hipparchus.falsealarm, scripts.m2_feasibility_simulations); it provides

  (a) reference values for the statistics M2 uses, computed by a route that shares no code with the implementation under test
      (closed forms, explicit loops, bisection on exact binomial sums, adaptive quadrature) and cross-checked against scipy;
  (b) a checker that asks whether the p-values a procedure gives on data generated under the NULL are uniform, whether the
      tail probabilities at stated alphas match, and whether a confidence interval covers its target.

WHAT THIS IS NOT. Everything here is a check on SYNTHETIC null data with a known generator. A procedure that passes these checks
is calibrated for THAT generator at THIS sample size and with THIS power; it says nothing about the real SPHEREx sky, about
exchangeability of real controls, or about any M2 protocol being calibrated. M2 stays NOT_CALIBRATED; this is not real-sky validation.

MULTIPLE-TESTING CAVEAT. run_null_calibration performs several checks on ONE sample (a Kolmogorov-Smirnov test, a binned chi-square,
and one exact binomial interval per alpha). They are positively dependent, so we control the family error with a plain Bonferroni
split of `family_alpha` over the number of checks, which is valid under any dependence and conservative. A report with no flag means
only "no departure found that the sample size could resolve"; the smallest resolvable tail inflation is reported by
detectable_tail_ratio. Absence of a flag is never a proof of calibration, and a flag is evidence of miscalibration only up to the
family level (default 1e-3 per run, so a few false flags are expected over thousands of runs).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy import integrate, stats

MULTIPLE_TESTING_CAVEAT = (
    "Several checks are run on one sample; the family level is split by Bonferroni (valid under any dependence, conservative). "
    "No flag means no resolvable departure, not proof of calibration; synthetic null data only, not real-sky validation.")


# ====================================================================================================== references

def normal_two_sided_p(z: float) -> float:
    """P(|Z| >= |z|) for a unit Gaussian by the complementary error function (closed form, no scipy)."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def normal_upper_p(z: float) -> float:
    """P(Z >= z) = erfc(z / sqrt 2) / 2."""
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def chi2_sf_even_dof(x: float, dof: int) -> float:
    """Survival function of a chi-square with EVEN dof k = 2m: exp(-x/2) * sum_{i<m} (x/2)^i / i!  (an explicit Poisson sum).

    This is the closed form behind Fisher's method: for m independent uniform p-values, X = -2 sum log p has dof 2m.
    """
    if dof <= 0 or dof % 2:
        raise ValueError("closed form needs a positive even dof")
    if x <= 0:
        return 1.0
    m, h = dof // 2, x / 2.0
    # We sum the Poisson terms in log space so that large x does not overflow before the exponential factor is applied.
    terms = [i * math.log(h) - math.lgamma(i + 1) for i in range(m)]
    mx = max(terms)
    return min(1.0, math.exp(-h + mx) * math.fsum(math.exp(t - mx) for t in terms))


def fisher_combined_p(ps) -> float:
    """Fisher's combined p of independent uniform p-values by the closed form above (not scipy.stats.chi2)."""
    ps = [float(p) for p in ps]
    return chi2_sf_even_dof(-2.0 * math.fsum(math.log(p) for p in ps), 2 * len(ps))


def rank_p_null_cdf(t: float, k: int) -> float:
    """P(p <= t) for the rank p-value (1 + #{controls >= test}) / (1 + K), exchangeable and a.s. distinct: floor(t (K+1)) / (K+1)."""
    return min(math.floor(t * (k + 1) * (1.0 + 1e-12)), k + 1) / (k + 1)


def rank_p_bruteforce(test: float, controls) -> float:
    """The rank p-value by an explicit loop (ties count against the test statistic)."""
    ge = 0
    for c in controls:
        if c >= test:
            ge += 1
    return (1.0 + ge) / (1.0 + len(controls))


def empirical_p_bruteforce(test: float, null) -> float:
    """(1 + #{|null| >= |test|}) / (1 + N) over the finite null values, by an explicit loop; NaN for a non-finite test."""
    if not math.isfinite(test):
        return float("nan")
    finite = [abs(x) for x in null if math.isfinite(x)]
    return (1.0 + sum(1 for x in finite if x >= abs(test))) / (1.0 + len(finite))


# Binomial probability of exactly i successes in n trials, with the p = 0 and p = 1 edges handled.
def _binom_pmf(i: int, n: int, p: float) -> float:
    if p <= 0.0:
        return 1.0 if i == 0 else 0.0
    if p >= 1.0:
        return 1.0 if i == n else 0.0
    return math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * math.log(p) + (n - i) * math.log1p(-p))


def binom_sf_ge(k: int, n: int, p: float) -> float:
    """P(X >= k) for X ~ Binomial(n, p), an explicit sum of probability masses (no incomplete beta function)."""
    return min(1.0, math.fsum(_binom_pmf(i, n, p) for i in range(k, n + 1)))


def clopper_pearson_bisect(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """Exact two-sided interval by BISECTION on the binomial sums: lower p with P(X >= k) = alpha/2, upper p with P(X <= k) = alpha/2."""
    if not 0 <= k <= n or n < 1:
        raise ValueError("need 0 <= k <= n, n >= 1")

    # Bisection root finder for a function that is negative below the root and positive above it.
    def solve(f, lo=0.0, hi=1.0):
        # f < 0 below the root and > 0 above it: we move the lower end up while f is negative.
        for _ in range(100):
            mid = 0.5 * (lo + hi)
            lo, hi = (mid, hi) if f(mid) < 0 else (lo, mid)
        return 0.5 * (lo + hi)
    lower = 0.0 if k == 0 else solve(lambda p: binom_sf_ge(k, n, p) - alpha / 2)       # sf increases with p
    upper = 1.0 if k == n else solve(lambda p: alpha / 2 - (1.0 - binom_sf_ge(k + 1, n, p)))  # cdf decreases with p
    return lower, upper


def range_cdf_quad(r: float, n: int = 18) -> float:
    """CDF of (max - min)/sqrt 2 of n iid unit Gaussians by ADAPTIVE quadrature (scipy.integrate.quad), against the fixed-grid
    trapezoid used in scripts.m2_feasibility_simulations.range_cdf:  n * int phi(x) [Phi(x + sqrt2 r) - Phi(x)]^(n-1) dx."""
    a = math.sqrt(2.0) * r

    # Integrand of the range distribution: Gaussian density times the (n-1)th power of the CDF difference.
    def f(x):
        return math.exp(-0.5 * x * x) / math.sqrt(2 * math.pi) * (0.5 * math.erfc(-(x + a) / math.sqrt(2)) - 0.5 * math.erfc(-x / math.sqrt(2))) ** (n - 1)
    val = integrate.quad(f, -14.0, 14.0, epsabs=1e-15, epsrel=1e-13, limit=500, points=[-a / 2.0])[0]
    return min(1.0, max(0.0, n * val))


def robust_scale_reference(z) -> float:
    """1.4826 * MAD by sorting by hand (finite values only); NaN for an empty sample."""
    xs = sorted(float(v) for v in z if math.isfinite(v))
    if not xs:
        return float("nan")

    # Median of a sorted list.
    def med(s):
        m = len(s)
        return s[m // 2] if m % 2 else 0.5 * (s[m // 2 - 1] + s[m // 2])
    c = med(xs)
    return 1.4826 * med(sorted(abs(v - c) for v in xs))


def fwer_independent_uniform(m: int, alpha: float) -> float:
    """P(at least one of m independent uniform p-values <= alpha/m) = 1 - (1 - alpha/m)^m: the exact Bonferroni FWER under the global null."""
    return 1.0 - (1.0 - alpha / m) ** m


# ====================================================================================================== checker

# Result of one calibration check: its name, pass flag, statistic, level and a short detail.
@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    value: float          # the test statistic or the observed rate
    level: float          # the per-check significance level used
    detail: str


# All checks of one calibration run, with the family-wise and per-check significance levels.
@dataclass(frozen=True)
class CalibrationReport:
    n: int
    seed: int | None
    family_alpha: float
    per_check_alpha: float
    checks: tuple
    caveat: str = MULTIPLE_TESTING_CAVEAT

    @property
    def flagged(self) -> tuple:
        return tuple(c.name for c in self.checks if not c.ok)

    @property
    def calibrated(self) -> bool:
        """True when NO check flagged. See the module caveat: this is absence of evidence of miscalibration."""
        return not self.flagged


def exact_binomial_interval(k: int, n: int, alpha: float) -> tuple[float, float]:
    """Clopper-Pearson interval at confidence 1 - alpha (beta quantiles). Cross-checked in the tests against clopper_pearson_bisect."""
    lo = 0.0 if k == 0 else float(stats.beta.ppf(alpha / 2, k, n - k + 1))
    hi = 1.0 if k == n else float(stats.beta.ppf(1 - alpha / 2, k + 1, n - k))
    return lo, hi


def randomize_rank_pvalues(p, k: int, rng) -> np.ndarray:
    """Turn the discrete rank p-values g+1 over K+1 (g uniform on 0..K under the null) into exactly uniform ones: p - U/(K+1).

    The randomisation lets the continuous checks (KS, binned chi-square) apply to a discrete null; the tail checks use
    rank_p_null_cdf instead, without randomisation.
    """
    p = np.asarray(p, float)
    return p - rng.random(p.shape) / (k + 1)


def detectable_tail_ratio(n: int, alpha: float, per_check_alpha: float = 1e-3 / 8) -> float:
    """Smallest ratio (true tail probability)/alpha that a tail check with n null trials rejects half the time (normal approximation).

    A statement of power, not of the result: with n trials a tail inflated by less than this ratio goes undetected.
    """
    # We use the normal quantile of the per-check level; at 50 % power the shift needed equals that critical value times the null sd.
    z = float(stats.norm.isf(per_check_alpha / 2))
    sd0 = math.sqrt(alpha * (1 - alpha) / n)
    return 1.0 + z * sd0 / alpha


def check_uniformity(p, *, alpha: float, n_bins: int = 20, rng=None, discrete_k: int | None = None) -> list[Check]:
    """KS (against U(0,1)) and a binned chi-square with n_bins equal cells, both at level `alpha`. NaNs are an error, not dropped."""
    p = np.asarray(p, float)
    if not np.isfinite(p).all() or ((p < 0) | (p > 1)).any():
        raise ValueError("p-values must be finite and within [0, 1] for the uniformity check")
    if discrete_k is not None:
        p = randomize_rank_pvalues(p, discrete_k, rng if rng is not None else np.random.default_rng(0))
        p = np.clip(p, 0.0, 1.0)
    ks = stats.kstest(p, "uniform")
    counts = np.histogram(p, bins=n_bins, range=(0.0, 1.0))[0]
    exp = len(p) / n_bins
    x2 = float(((counts - exp) ** 2 / exp).sum())
    pv = float(stats.chi2.sf(x2, n_bins - 1))
    return [Check("ks_uniform", bool(ks.pvalue >= alpha), float(ks.pvalue), alpha, f"KS statistic {ks.statistic:.4g}"),
            Check("chi2_binned_uniform", bool(pv >= alpha), pv, alpha, f"chi2 {x2:.4g} on {n_bins - 1} dof, expected {exp:.1f} per bin")]


def check_tail(p, alphas, *, alpha: float, null_cdf=None) -> list[Check]:
    """For each stated alpha: is the nominal tail probability null_cdf(a) (default a itself) inside the exact binomial interval
    of the observed rate #{p <= a}/n at confidence 1 - `alpha`? Discrete nulls pass their own null_cdf (rank_p_null_cdf)."""
    p = np.asarray(p, float)
    n = len(p)
    out = []
    for a in alphas:
        target = float(null_cdf(a)) if null_cdf is not None else float(a)
        k = int(np.sum(p <= a * (1.0 + 1e-12)))
        lo, hi = exact_binomial_interval(k, n, alpha)
        out.append(Check(f"tail_at_{a:g}", bool(lo <= target <= hi), k / n, alpha,
                         f"observed {k}/{n} = {k / n:.5g}, exact interval [{lo:.5g}, {hi:.5g}], nominal {target:.5g}"))
    return out


def run_null_calibration(draw_null_statistics, pvalue_function, *, n_trials: int = 20000, seed: int = 0,
                         alphas=(0.5, 0.1, 0.05, 0.01), family_alpha: float = 1e-3, discrete_k: int | None = None) -> CalibrationReport:
    """Generate n_trials null statistics, convert them to p-values with the procedure under test, and run the checks.

    draw_null_statistics(rng, n) -> array of n statistics drawn under the null;  pvalue_function(array) -> array of p-values.
    Both are vectorised. The seed fixes everything (a fresh default_rng(seed) is used, so two calls agree exactly).
    discrete_k: for rank p-values with K controls, the exact discrete null is used (see randomize_rank_pvalues, rank_p_null_cdf).
    """
    rng = np.random.default_rng(seed)
    stat = np.asarray(draw_null_statistics(rng, n_trials), float)
    p = np.asarray(pvalue_function(stat), float)
    n_checks = 2 + len(alphas)
    per = family_alpha / n_checks
    cdf = (lambda a: rank_p_null_cdf(a, discrete_k)) if discrete_k is not None else None
    checks = check_uniformity(p, alpha=per, rng=rng, discrete_k=discrete_k) + check_tail(p, alphas, alpha=per, null_cdf=cdf)
    return CalibrationReport(len(p), seed, family_alpha, per, tuple(checks))


def check_interval_coverage(draw_sample, interval_function, truth: float, *, nominal: float = 0.95, n_trials: int = 2000,
                            seed: int = 0, level: float = 1e-3, conservative_ok: bool = False) -> Check:
    """Does interval_function(sample) -> (lo, hi) cover `truth` with probability `nominal`?

    The observed coverage k/n gets an exact binomial interval at confidence 1 - level. exact mode: flagged when the nominal
    coverage lies outside it. conservative_ok mode (exact intervals such as Clopper-Pearson are allowed to over-cover):
    flagged only when the upper end of that interval is below nominal (under-coverage).
    """
    rng = np.random.default_rng(seed)
    hits = 0
    for _ in range(n_trials):
        lo, hi = interval_function(draw_sample(rng))
        hits += int(lo <= truth <= hi)
    lo_c, hi_c = exact_binomial_interval(hits, n_trials, level)
    ok = hi_c >= nominal if conservative_ok else lo_c <= nominal <= hi_c
    return Check("interval_coverage", bool(ok), hits / n_trials, level,
                 f"coverage {hits}/{n_trials}, exact interval [{lo_c:.4f}, {hi_c:.4f}], nominal {nominal}, "
                 f"{'over-coverage allowed' if conservative_ok else 'must match'}")
