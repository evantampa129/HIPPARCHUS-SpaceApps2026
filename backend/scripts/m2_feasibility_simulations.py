"""M2 feasibility: exact arithmetic and bounded simulations for null models of blind discovery (assessment, not a protocol).

Every number written by this script carries one of three labels:
  EXACT      derived in closed form and computed in rational arithmetic (fractions.Fraction) or with an exact special
             function (scipy.stats Beta/chi2/normal tails); tests/test_m2_feasibility.py recomputes each one independently;
  SIMULATED  Monte Carlo with a fixed seed; every simulated rate is reported with its trial count and its binomial
             standard error sqrt(r (1 - r) / n), so a reader can see how far it may sit from the truth;
  ASSUMED    an input we chose (field sizes, noise parameters); it is written next to the result it drives.
No real SPHEREx data are read here. The development-field description is a separate script (m2_feasibility_devfield.py).

Sections (numbering follows the M2 feasibility notes):
  S1  controls needed for a place-level rank p-value (Bonferroni/Holm, BH, BY) versus controls available in a field;
  S2  exact error rates of rank p-values: independent control sets, one shared control set, and the conditional FWER;
  S3  Tarone's reduction: identical K gives nothing; heterogeneous K helps (exact FWER and simulated power);
  S4  BH with shared exposures when places and controls are jointly exchangeable (simulation of the theorem's case);
  S5  pooled pivotal statistic: what the hierarchical noise model can identify from the fit stars versus a field;
  S6  per-pair designs and matched controls under place-specific scale and an ignored covariate (simulated failures);
  S7  parametric tail route: target tail probabilities, null sample sizes, sensitivity of the tail to the scale;
  S8  detect-then-measure selection: exact means for a-only / b-only detection; forced photometry from a co-add;
  R*  revision 1: reproductions and corrections requested by the first independent review (see the document);
  R2* revision 2: unequal loading of out-of-family controls, certification with clustered null places, and a larger
      field-conditional FWER design (second independent review).

Run from backend/:  python -m scripts.m2_feasibility_simulations    (runtime is recorded in the JSON as runtime_s)
Output: submission/benchmark/m2_feasibility_simulations.json
"""

from __future__ import annotations

import json
import math
import time
from fractions import Fraction
from pathlib import Path

import numpy as np
from scipy import stats

# Repository root and the file this script writes.
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "submission" / "benchmark" / "m2_feasibility_simulations.json"
# Fixed seed: every simulated number is reproducible.
SEED = 20261124
# The two error levels used in the exact tables (5% and 10%), kept as exact fractions.
ALPHAS = (Fraction(1, 20), Fraction(1, 10))


# ----------------------------------------------------------------------------------------------- exact helpers

def ceil_frac(x: Fraction) -> int:
    """Ceiling of a rational number without floating point."""
    return -((-x.numerator) // x.denominator)


# The m-th harmonic number as an exact fraction (needed for the BY level).
def harmonic(m: int) -> Fraction:
    return sum((Fraction(1, i) for i in range(1, m + 1)), Fraction(0))


def k_needed_fwer(m: int, alpha: Fraction) -> int:
    """Smallest K with 1/(K+1) <= alpha/m: the bare minimum for Bonferroni or the first Holm step to reject anything."""
    return ceil_frac(Fraction(m) / alpha) - 1


def k_needed_bh(m: int, alpha: Fraction, r: int = 1) -> int:
    """Smallest K for which BH can reject when exactly r places reach the minimum p 1/(K+1): 1/(K+1) <= r alpha / m."""
    return ceil_frac(Fraction(m) / (alpha * r)) - 1


def k_needed_by(m: int, alpha: Fraction, r: int = 1) -> int:
    """The same for BY, whose level is alpha / H_m (H_m the m-th harmonic number)."""
    return ceil_frac(Fraction(m) * harmonic(m) / (alpha * r)) - 1


def rank_p_le(t: Fraction, k: int) -> Fraction:
    """P(p <= t) for a rank p-value (1 + #controls >= test)/(1 + K) with exchangeable, a.s. distinct statistics: floor(t (K+1)) / (K+1)."""
    return Fraction(min(int(t * (k + 1)), k + 1), k + 1)


def fwer_bonferroni_independent_controls(m: int, k: int, alpha: Fraction) -> Fraction:
    """All m places null, each with its OWN independent control set, places independent: 1 - (1 - P(p <= alpha/m))^m."""
    return 1 - (1 - rank_p_le(alpha / m, k)) ** m


def fwer_bonferroni_shared_controls(m: int, k: int, alpha: Fraction) -> Fraction:
    """All m places null and independent, ONE shared control set of K. A place is rejected iff it beats the j-th largest
    control, j = floor((K+1) alpha / m). With V the CDF value of that control, V ~ Beta(K-j+1, j) and the conditional FWER
    is 1 - V^m, so FWER = 1 - E[V^m] = 1 - prod_{i<m} (K-j+1+i)/(K+1+i)."""
    j = int(alpha / m * (k + 1))
    if j == 0:
        return Fraction(0)
    ev = Fraction(1)
    for i in range(m):
        ev *= Fraction(k - j + 1 + i, k + 1 + i)
    return 1 - ev


def conditional_fwer_tail(m: int, k: int, alpha: Fraction, x: float) -> float:
    """P_controls( conditional FWER > x ) for the shared-control case: P(V < (1-x)^(1/m)), V ~ Beta(K-j+1, j)."""
    j = int(alpha / m * (k + 1))
    if j == 0:
        return 0.0
    return float(stats.beta.cdf((1.0 - x) ** (1.0 / m), k - j + 1, j))


def tarone(pmins: list[Fraction], alpha: Fraction) -> tuple[int, list[int]]:
    """Tarone's reduction as we state and prove it in the document: the smallest k with m(k) = #{i: pmin_i <= alpha/k} <= k;
    the m(k) testable hypotheses are tested at alpha/k, the others are never rejected. FWER <= m(k) alpha / k <= alpha by the
    union bound, provided each p_i is valid conditionally on the design quantities that fix pmin_i."""
    m = len(pmins)
    for k in range(1, m + 1):
        testable = [i for i, q in enumerate(pmins) if q <= alpha / k]
        if len(testable) <= k:
            return k, testable
    raise AssertionError("unreachable: k = m always satisfies m(k) <= k")


# ----------------------------------------------------------------------------------------------- S1, S2, S3 (exact + checks)

def section_s1(field_m: dict) -> dict:
    """Controls needed versus available, for the field sizes in field_m (name -> M, with the source of each M)."""
    rows = []
    for name, spec in field_m.items():
        m = spec["M"]
        for a in ALPHAS:
            rows.append({"field": name, "M": m, "M_source": spec["source"], "alpha": str(a),
                         "K_needed_bonferroni_holm": k_needed_fwer(m, a),
                         "K_needed_BH_one_extreme_place": k_needed_bh(m, a, 1),
                         "K_needed_BH_if_3_places_tie_at_min_p": k_needed_bh(m, a, 3),
                         "K_needed_BY_one_extreme_place": k_needed_by(m, a, 1),
                         "harmonic_H_M": float(harmonic(m)),
                         "K_available_leave_one_out_in_family": m - 1,
                         "K_available_isolated_gaia_G_le_15p5": spec["gaia_isolated"],
                         "min_p_leave_one_out": str(Fraction(1, m)), "bonferroni_threshold": str(a / m),
                         "leave_one_out_can_ever_reject_fwer": Fraction(1, m) <= a / m})
    return {"label": "EXACT (Fraction arithmetic); field M values are ASSUMED/descriptive inputs, see M_source", "rows": rows}


def section_s2(rng) -> dict:
    """Exact FWER of Bonferroni on rank p-values, independent vs shared controls, checked by simulation."""
    out = {"label": "EXACT values; SIMULATED checks with binomial SE", "cases": []}
    for m, k in ((14, 279), (14, 559), (3, 59)):
        a = Fraction(1, 20)
        exact_ind, exact_sh = fwer_bonferroni_independent_controls(m, k, a), fwer_bonferroni_shared_controls(m, k, a)
        n = 20000
        hits_ind = hits_sh = 0
        thr = float(a / m)
        for start in range(0, n, 1000):
            b = min(1000, n - start)
            t = rng.standard_normal((b, m))
            c_ind = rng.standard_normal((b, m, k))
            p_ind = (1 + (c_ind >= t[:, :, None]).sum(-1)) / (k + 1)
            hits_ind += int((p_ind <= thr * (1 + 1e-12)).any(1).sum())
            c_sh = rng.standard_normal((b, k))
            p_sh = (1 + (c_sh[:, None, :] >= t[:, :, None]).sum(-1)) / (k + 1)
            hits_sh += int((p_sh <= thr * (1 + 1e-12)).any(1).sum())
        r_ind, r_sh = hits_ind / n, hits_sh / n
        out["cases"].append({"M": m, "K": k, "alpha": "1/20",
                             "exact_fwer_independent_controls": float(exact_ind), "exact_fwer_independent_controls_fraction": str(exact_ind),
                             "exact_fwer_shared_controls": float(exact_sh), "exact_fwer_shared_controls_fraction": str(exact_sh),
                             "simulated_fwer_independent": r_ind, "se_independent": math.sqrt(exact_ind * (1 - exact_ind) / n),
                             "simulated_fwer_shared": r_sh, "se_shared": math.sqrt(exact_sh * (1 - exact_sh) / n), "n_trials": n,
                             "P_controls_conditional_fwer_gt_0.10": conditional_fwer_tail(m, k, a, 0.10),
                             "P_controls_conditional_fwer_gt_0.20": conditional_fwer_tail(m, k, a, 0.20)})
    return out


def section_s3(rng) -> dict:
    """Tarone: identical K (theorem, checked by enumeration in the tests) and a heterogeneous-K example."""
    a = Fraction(1, 20)
    m = 14
    ks = [999, 999] + [19] * 12                     # ASSUMED: two places with many matched controls, twelve with few
    k_star, testable = tarone([Fraction(1, k + 1) for k in ks], a)
    bonf_testable = [i for i, k in enumerate(ks) if Fraction(1, k + 1) <= a / m]
    exact_fwer_tarone = 1 - (1 - rank_p_le(a / k_star, 999)) ** len(testable)
    exact_fwer_bonf = 1 - (1 - rank_p_le(a / m, 999)) ** len(bonf_testable)
    n = 20000
    res = {"label": "EXACT thresholds and full-null FWER; SIMULATED power (independent control sets, places independent)",
           "K_per_place": ks, "alpha": "1/20", "tarone_k": k_star, "tarone_testable": testable, "tarone_threshold": str(a / k_star),
           "bonferroni_testable": bonf_testable, "bonferroni_threshold": str(a / m),
           "exact_full_null_fwer_tarone": float(exact_fwer_tarone), "exact_full_null_fwer_bonferroni": float(exact_fwer_bonf), "power": []}
    for mu in (2.5, 3.0, 3.5):
        rej_t = rej_b = fw_t = fw_b = 0
        for start in range(0, n, 1000):
            b = min(1000, n - start)
            # We give a shifted statistic to the two big-K places only (the alternative) and keep the rest null.
            t = np.abs(rng.standard_normal((b, m)))
            t[:, :2] = np.abs(rng.normal(mu, 1.0, (b, 2)))
            p = np.ones((b, m))
            for i, k in enumerate(ks):
                c = np.abs(rng.standard_normal((b, k)))
                p[:, i] = (1 + (c >= t[:, i:i + 1]).sum(1)) / (k + 1)
            rt = np.zeros((b, m), bool)
            rt[:, testable] = p[:, testable] <= float(a / k_star) * (1 + 1e-12)
            rb = p <= float(a / m) * (1 + 1e-12)
            rej_t += int(rt[:, :2].any(1).sum())
            rej_b += int(rb[:, :2].any(1).sum())
            fw_t += int(rt[:, 2:].any(1).sum())
            fw_b += int(rb[:, 2:].any(1).sum())
        res["power"].append({"shift_mu": mu, "n_trials": n, "P_reject_a_signal_place_tarone": rej_t / n, "P_reject_a_signal_place_bonferroni": rej_b / n,
                             "P_false_rejection_among_null_places_tarone": fw_t / n, "P_false_rejection_among_null_places_bonferroni": fw_b / n})
    # Full-null simulation of Tarone's FWER, to check the exact value.
    hits = 0
    for start in range(0, n, 1000):
        b = min(1000, n - start)
        t = rng.standard_normal((b, 2))
        c = rng.standard_normal((b, 2, 999))
        p = (1 + (c >= t[:, :, None]).sum(-1)) / 1000
        hits += int((p <= float(a / k_star) * (1 + 1e-12)).any(1).sum())
    res["simulated_full_null_fwer_tarone"] = hits / n
    res["se_full_null_fwer_tarone"] = math.sqrt(float(exact_fwer_tarone) * (1 - float(exact_fwer_tarone)) / n)
    return res


# ----------------------------------------------------------------------------------------------- multiple-testing procedures (float)

def bh_reject(p: np.ndarray, q: float) -> np.ndarray:
    """Benjamini-Hochberg step-up on the last axis (vectorised over rows)."""
    m = p.shape[-1]
    order = np.argsort(p, axis=-1, kind="stable")
    ps = np.take_along_axis(p, order, -1)
    ok = ps * m <= q * np.arange(1, m + 1) * (1 + 1e-12)
    kmax = np.where(ok.any(-1), m - np.argmax(ok[..., ::-1], -1), 0)
    rej_sorted = np.arange(m) < kmax[..., None]
    rej = np.zeros_like(rej_sorted)
    np.put_along_axis(rej, order, rej_sorted, -1)
    return rej


# Holm step-down on the last axis, vectorised over rows.
def holm_reject(p: np.ndarray, a: float) -> np.ndarray:
    m = p.shape[-1]
    order = np.argsort(p, axis=-1, kind="stable")
    ps = np.take_along_axis(p, order, -1)
    ok = ps * (m - np.arange(m)) <= a * (1 + 1e-12)
    first_fail = np.where(ok.all(-1), m, np.argmin(ok, -1))
    rej_sorted = np.arange(m) < first_fail[..., None]
    rej = np.zeros_like(rej_sorted)
    np.put_along_axis(rej, order, rej_sorted, -1)
    return rej


# ----------------------------------------------------------------------------------------------- S4 BH under shared exposures

def place_extreme_range(e: np.ndarray) -> np.ndarray:
    """max over ALL pairs (a, b) of |e_b - e_a| / sqrt(2) equals (max e - min e) / sqrt(2) for equal per-exposure noise."""
    return (e.max(-1) - e.min(-1)) / math.sqrt(2.0)


def section_s4(rng) -> dict:
    """Places and controls share every exposure (common per-exposure offset g_e) but are jointly exchangeable."""
    n_exp, m, m1, k, rho, q = 18, 20, 4, 399, 0.5, 0.05      # ASSUMED design
    n = 40000                                               # revision 1: 10x trials so the SE can resolve the bound
    fdr_bh = fdr_by = fwer_holm = pow_bh = pow_holm = 0.0
    fdp_bh_sq = 0.0
    hm = float(harmonic(m))
    for start in range(0, n, 500):
        b = min(500, n - start)
        g = rng.standard_normal((b, 1, n_exp))
        # We share the exposure offset g_e across every place and control of the field: strong positive dependence.
        e_t = math.sqrt(rho) * g + math.sqrt(1 - rho) * rng.standard_normal((b, m, n_exp))
        e_t[:, :m1, 0] += 6.0                       # a transient of 6 sigma (per-exposure units) in one exposure for m1 places
        e_c = math.sqrt(rho) * g + math.sqrt(1 - rho) * rng.standard_normal((b, k, n_exp))
        t, c = place_extreme_range(e_t), np.sort(place_extreme_range(e_c), -1)
        ge = k - np.stack([np.searchsorted(c[i], t[i], side="left") for i in range(b)])
        p = (1 + ge) / (k + 1)
        for name, rej in (("bh", bh_reject(p, q)), ("by", bh_reject(p, q / hm)), ("holm", holm_reject(p, q))):
            v = rej[:, m1:].sum(1)
            r = rej.sum(1)
            fdp = np.where(r > 0, v / np.maximum(r, 1), 0.0)
            if name == "bh":
                fdr_bh += fdp.sum()
                fdp_bh_sq += (fdp ** 2).sum()
                pow_bh += rej[:, :m1].mean(1).sum()
            elif name == "by":
                fdr_by += fdp.sum()
            else:
                fwer_holm += (v > 0).sum()
                pow_holm += rej[:, :m1].mean(1).sum()
    return {"label": "SIMULATED; the BH guarantee itself is EXACT under joint exchangeability (rank-permutation argument, document S4)",
            "design": {"n_exposures": n_exp, "M": m, "m1_signals": m1, "K_shared_controls": k, "rho_common_exposure_offset": rho,
                       "signal": "+6 per-exposure sigma in one exposure", "q": q, "n_trials": n},
            "fdr_bh": fdr_bh / n, "se_fdr_bh": math.sqrt(max(fdp_bh_sq / n - (fdr_bh / n) ** 2, 0.0) / n), "fdr_by": fdr_by / n, "fwer_holm": fwer_holm / n, "bound_bh_q_m0_over_m": q * (m - m1) / m,
            "average_power_bh": pow_bh / n, "average_power_holm": pow_holm / n,
            "note": "FDR is a mean of FDP; se_fdr_bh is the empirical SE of that mean."}


# ----------------------------------------------------------------------------------------------- S5 pooled pivotal statistic

def section_s5(rng) -> dict:
    """Identifiability of err_true^2 = s^2 err^2 + f^2 F^2 (+ common exposure offset tau^2 F^2) from the fit stars vs a field."""
    s_true, f_true, tau_true = 1.3, 0.010, 0.010            # ASSUMED truth
    out = {"label": "SIMULATED; identifiability statements are EXACT (moment algebra, document S5)",
           "truth": {"s_error_scale": s_true, "f_per_source_fraction": f_true, "tau_common_per_exposure_fraction": tau_true}}
    # Case A: 7 fit stars, one source per exposure, each in its own exposures; S/N 40-300 (ASSUMED, bright isolated standards).
    snr_fit = np.array([40, 60, 80, 120, 160, 220, 300], float)
    n_exp_fit = 60
    n = 2000
    s_hat, sum_hat = [], []
    for _ in range(n):
        v = []
        for snr in snr_fit:
            sig = 1.0 / snr                           # flux 1, formal error 1/snr
            x = 1.0 + tau_true * rng.standard_normal(n_exp_fit) + rng.normal(0, np.sqrt((s_true * sig) ** 2 + f_true ** 2), n_exp_fit)
            v.append(np.var(x, ddof=1))
        # We regress the relative variance on 1/snr^2: slope s^2, intercept f^2 + tau^2 (tau and f cannot be separated here).
        A = np.vstack([1.0 / snr_fit ** 2, np.ones_like(snr_fit)]).T
        coef, *_ = np.linalg.lstsq(A, np.array(v), rcond=None)
        s_hat.append(np.sqrt(max(coef[0], 0.0)))
        sum_hat.append(coef[1])
    s_hat, sum_hat = np.array(s_hat), np.array(sum_hat)
    out["case_A_fit_stars_only"] = {"n_stars": len(snr_fit), "snr": snr_fit.tolist(), "n_exposures_per_star": n_exp_fit, "n_trials": n,
                                    "s_hat_median": float(np.median(s_hat)), "s_hat_95": [float(np.percentile(s_hat, 2.5)), float(np.percentile(s_hat, 97.5))],
                                    "f2_plus_tau2_true": f_true ** 2 + tau_true ** 2,
                                    "f2_plus_tau2_hat_95": [float(np.percentile(sum_hat, 2.5)), float(np.percentile(sum_hat, 97.5))],
                                    "tau_separately_identifiable": False}
    # Consequence at a faint place: the scale of z at S/N 10 implied by s_hat, relative to the truth.
    def zscale(s, snr):
        return np.sqrt(s ** 2 + (f_true ** 2 + tau_true ** 2) * snr ** 2)
    ratio = zscale(s_true, 10.0) / zscale(s_hat, 10.0)
    out["case_A_consequence_snr10"] = {"true_over_assumed_scale_95": [float(np.percentile(ratio, 2.5)), float(np.percentile(ratio, 97.5))],
                                       "per_pair_two_sided_tail_at_z_4p56_if_scale_ratio_is_upper_95": float(2 * stats.norm.sf(4.56 / np.percentile(ratio, 97.5)))}
    # Case B: a field with 30 sources in each of 18 shared exposures; tau from the covariance of different sources across exposures.
    n_src, n_exp = 30, 18
    snr_src = np.geomspace(5, 300, n_src)
    tau_hat = []
    for _ in range(n):
        d = tau_true * rng.standard_normal(n_exp)
        sig = 1.0 / snr_src[:, None]
        x = 1.0 + d[None, :] + rng.normal(0, 1, (n_src, n_exp)) * np.sqrt((s_true * sig) ** 2 + f_true ** 2)
        r = x - x.mean(1, keepdims=True)
        bright = snr_src >= 50
        rb = r[bright]
        cov = rb @ rb.T / (n_exp - 1)
        iu = np.triu_indices(len(rb), 1)
        # We use only covariances between DIFFERENT sources: there the per-source term drops out and E[cov] = tau^2.
        tau_hat.append(np.sqrt(max(cov[iu].mean(), 0.0)))
    tau_hat = np.array(tau_hat)
    out["case_B_field_sources"] = {"n_sources": n_src, "n_exposures": n_exp, "n_trials": n, "tau_hat_median": float(np.median(tau_hat)),
                                   "tau_hat_95": [float(np.percentile(tau_hat, 2.5)), float(np.percentile(tau_hat, 97.5))]}
    return out


# ----------------------------------------------------------------------------------------------- S6 per-pair and matched designs

def fisher_disjoint_pairs_min_p(n_places_in_pair: int, n_disjoint_pairs: int) -> float:
    """Smallest Fisher-combined p over n_d disjoint pairs when the place ranks first in every pair (p = 1/|S| each)."""
    return float(stats.chi2.sf(2 * n_disjoint_pairs * math.log(n_places_in_pair), 2 * n_disjoint_pairs))


def per_pair_fisher(z: np.ndarray) -> np.ndarray:
    """z: (trials, places, disjoint_pairs). Within-pair rank p of |z| among the places, then Fisher over disjoint pairs."""
    a = np.abs(z)
    n_places = a.shape[1]
    ge = (a[:, None, :, :] >= a[:, :, None, :]).sum(2)          # for place i: #{j : |z_j| >= |z_i|}, itself included
    p = ge / n_places
    x = -2.0 * np.log(p).sum(-1)
    return stats.chi2.sf(x, 2 * z.shape[-1])


# S6: per-pair designs and matched controls when the place scale differs and the matcher ignores a covariate.
def section_s6(rng) -> dict:
    n_exp, n_places, a = 18, 14, 0.05
    nd = n_exp // 2
    snr = np.geomspace(5, 300, n_places)                       # ASSUMED fixed place S/N (a covariate)
    scale_snr = np.sqrt(1 + (0.02 * snr) ** 2)                 # nominal-z spread with a 2% systematic the formal error omits
    n = 4000
    out = {"label": "SIMULATED; resolution numbers EXACT", "design": {"n_exposures": n_exp, "n_disjoint_pairs": nd, "n_places": n_places,
           "snr": snr.round(1).tolist(), "scale_model": "sqrt(1 + (0.02 S/N)^2)", "n_trials": n}, "scenarios": {}}
    crowd = np.ones(n_places)
    crowd[[3, 7, 11]] = 1.5                                     # ASSUMED: three crowded places, a covariate the design ignores
    for name, s in (("homoscedastic", np.ones(n_places)), ("snr_scale_not_modelled", scale_snr),
                    ("snr_studentized_crowding_ignored", crowd)):
        z = s[None, :, None] * rng.standard_normal((n, n_places, nd))
        p = per_pair_fisher(z)
        rej = holm_reject(p, a)
        out["scenarios"][name] = {"P_p_le_0.05_per_place": (p <= a).mean(0).round(4).tolist(),
                                  "max_over_places_P_p_le_0.05": float((p <= a).mean(0).max()),
                                  "holm_fwer_all_null": float(rej.any(1).mean())}
    out["resolution_fisher_min_p"] = {f"S={S}": {f"nd={k}": fisher_disjoint_pairs_min_p(S, k) for k in (3, 6, 9)} for S in (7, 14, 29, 56)}
    out["resolution_single_pair_min_p"] = {f"S={S}": 1.0 / S for S in (7, 14, 29, 56)}
    # Matched place-level controls (rank of a place among K control places) with a covariate the matcher ignores.
    k, n_pairs = 39, 84
    def extremes(b, scale, kk):
        return np.abs(rng.standard_normal((b, kk, n_pairs)) * scale).max(-1)
    mc = {}
    for label, sc_t, sc_c in (("matched_exactly", 1.0, 1.0), ("crowded_test_scale_1.5", 1.5, 1.0),
                              ("snr_window_edge_140_vs_119", math.sqrt(1 + (0.02 * 140) ** 2), math.sqrt(1 + (0.02 * 119) ** 2))):
        t = extremes(n, sc_t, 1)[:, 0]
        c = extremes(n, sc_c, k)
        p = (1 + (c >= t[:, None]).sum(1)) / (k + 1)
        r = float((p <= a).mean())
        mc[label] = {"P_p_le_0.05": r, "se": math.sqrt(r * (1 - r) / n), "exact_if_exchangeable": float(rank_p_le(Fraction(1, 20), k))}
    out["matched_controls_K39_84pairs"] = mc
    return out


# ----------------------------------------------------------------------------------------------- S7 parametric tail route

def n_null_for_zero_exceedance(p_target: float, conf: float = 0.95) -> int:
    """Smallest N of independent null draws whose exact (Clopper-Pearson) one-sided upper bound with 0 exceedances is <= p_target."""
    return math.ceil(math.log(1 - conf) / math.log1p(-p_target))


# S7: null sample sizes needed to reach the target tail probabilities.
def section_s7() -> dict:
    rows = []
    for m in (14, 56, 100):
        for n_pairs in (100,):
            p_place = 0.05 / m
            p_pair = 0.05 / (m * n_pairs)
            rows.append({"M": m, "pairs_per_place": n_pairs, "per_place_tail": p_place, "per_pair_tail_bonferroni": p_pair,
                         "gaussian_two_sided_z_per_pair": float(stats.norm.isf(p_pair / 2)),
                         "N_independent_null_places_zero_exceedance_95": n_null_for_zero_exceedance(p_place),
                         "K_rank_route_bonferroni": k_needed_fwer(m, Fraction(1, 20)),
                         "N_independent_null_pairs_zero_exceedance_95": n_null_for_zero_exceedance(p_pair)})
    sens = []
    for r in (1.05, 1.10, 1.25, 1.5):
        z = 4.56
        sens.append({"true_over_assumed_scale": r, "z_threshold": z, "nominal_two_sided_tail": float(2 * stats.norm.sf(z)),
                     "true_two_sided_tail": float(2 * stats.norm.sf(z / r)), "inflation": float(stats.norm.sf(z / r) / stats.norm.sf(z))})
    return {"label": "EXACT (closed form, scipy normal tails; Clopper-Pearson zero-event bound)", "rows": rows, "scale_sensitivity": sens}


# ----------------------------------------------------------------------------------------------- S8 detect-then-measure

def exact_selection_moments(t: float) -> dict:
    """Detection noise = measurement noise (worst case), equal variances, threshold t = c - mu in per-epoch sigma.
    z = (e_b - e_a)/sqrt(2). Exact class probabilities, means and second moments from truncated-normal formulas."""
    phi, Phi, Q = stats.norm.pdf(t), stats.norm.cdf(t), stats.norm.sf(t)
    m_hi, m_lo = phi / Q, -phi / Phi                       # E[e | e >= t], E[e | e < t]
    s_hi, s_lo = 1 + t * phi / Q, 1 - t * phi / Phi        # E[e^2 | e >= t], E[e^2 | e < t]
    a_only_mean = (m_lo - m_hi) / math.sqrt(2)
    a_only_m2 = (s_lo - 2 * m_lo * m_hi + s_hi) / 2
    both_m2 = s_hi - m_hi ** 2
    pa, pboth = Q * Phi, Q * Q
    union = 2 * pa + pboth
    return {"P_a_only": pa, "P_b_only": pa, "P_both": pboth, "E_z_a_only": a_only_mean, "E_z_b_only": -a_only_mean, "E_z_both": 0.0,
            "E_z2_a_only": a_only_m2, "E_z2_both": both_m2, "E_z2_union": (2 * pa * a_only_m2 + pboth * both_m2) / union}


# S8: exact selection moments for detect-then-measure, checked by simulation.
def section_s8(rng) -> dict:
    c = 5.0
    n = 400000
    out = {"label": "EXACT moments (truncated normal); SIMULATED checks; model: one flux per epoch, Gaussian noise", "threshold_c": c, "rows": []}
    for mu in (3.0, 4.0, 5.0, 6.0, 8.0):
        ex = exact_selection_moments(c - mu)
        ea, eb = rng.standard_normal(n), rng.standard_normal(n)
        da, db = mu + ea >= c, mu + eb >= c
        z = (eb - ea) / math.sqrt(2)
        sim = {}
        for cls, sel in (("a_only", da & ~db), ("b_only", ~da & db), ("both", da & db)):
            sim[f"sim_E_z_{cls}"] = float(z[sel].mean()) if sel.any() else None
            sim[f"sim_n_{cls}"] = int(sel.sum())
        u = da | db
        sim["sim_E_z2_union"] = float((z[u] ** 2).mean()) if u.any() else None
        sim["sim_n_union"] = int(u.sum())
        # Partial correlation between detection and measurement noise (rho = 0.7): detection uses a smoothed peak.
        rho = 0.7
        dna = mu + rho * ea + math.sqrt(1 - rho ** 2) * rng.standard_normal(n) >= c
        dnb = mu + rho * eb + math.sqrt(1 - rho ** 2) * rng.standard_normal(n) >= c
        sim["sim_rho0.7_E_z_a_only"] = float(z[dna & ~dnb].mean()) if (dna & ~dnb).any() else None
        # EXACT: with detection noise rho*e + sqrt(1-rho^2)*eta, E[e | detection event] = rho * E[d | event], so the
        # selected mean of z is rho times the rho = 1 formula (the event depends on e only through d).
        sim["exact_rho0.7_E_z_a_only"] = rho * ex["E_z_a_only"]
        out["rows"].append({"mu_true_snr_per_epoch": mu, **ex, **sim})
    # Forced photometry with the place list from an inverse-variance co-add of the SAME exposures vs an unweighted co-add.
    n_exp, n2 = 6, 200000
    sig = np.array([1.0, 2.0, 1.0, 2.0, 1.0, 2.0])               # ASSUMED unequal per-epoch noise (factor 2)
    mu_flux = 1.2
    e = rng.standard_normal((n2, n_exp)) * sig
    w_iv = 1 / sig ** 2
    det_iv = (mu_flux * w_iv.sum() + (w_iv * e).sum(1)) / math.sqrt(w_iv.sum()) >= 3.0    # co-add S/N >= 3 (ASSUMED)
    det_un = (mu_flux * n_exp + e.sum(1)) / math.sqrt((sig ** 2).sum()) >= 3.0
    z01 = (e[:, 1] - e[:, 0]) / math.sqrt(sig[0] ** 2 + sig[1] ** 2)   # pair (a = epoch 0, sigma 1; b = epoch 1, sigma 2)
    out["coadd_selection"] = {"sigmas": sig.tolist(), "true_flux": mu_flux, "coadd_threshold_snr": 3.0, "n_trials": n2,
                              "pair": "a = epoch 0 (sigma 1), b = epoch 1 (sigma 2)",
                              "exact_cov_inverse_variance_coadd_with_pair_difference": 0.0,
                              "exact_cov_unweighted_coadd_with_pair_difference": float(sig[1] ** 2 - sig[0] ** 2),
                              "sim_E_z_selected_inverse_variance": float(z01[det_iv].mean()), "sim_n_selected_iv": int(det_iv.sum()),
                              "sim_E_z_selected_unweighted": float(z01[det_un].mean()), "sim_n_selected_unweighted": int(det_un.sum()),
                              "sim_se_mean_iv": float(z01[det_iv].std() / math.sqrt(max(det_iv.sum(), 1)))}
    return out


# ----------------------------------------------------------------------------------------------- main

# ----------------------------------------------------------------------------------------------- reproductions of reviewer-reported numbers
# These sections answer reviewer questions. Each one reproduces, with our own code and seeds,
# a number the reviewer reported, or computes it exactly where that is possible.

def fisher_single_event_power(n_places: int, n_disjoint: int, m_family: int, k_signal: int, alpha: float = 0.05) -> Fraction:
    """EXACT P(Fisher p <= alpha/M) when the place ranks first (p = 1/S) in k_signal disjoint pairs and its rank is uniform
    on {1..S} in the other pairs (null there). Fisher X = 2 sum log(S/r); we count rank tuples with product <= T."""
    x_star = float(stats.chi2.isf(alpha / m_family, 2 * n_disjoint))
    rest = n_disjoint - k_signal
    log_t = rest * math.log(n_places) - (x_star / 2 - k_signal * math.log(n_places))
    if log_t < 0:
        return Fraction(0)
    big = int(math.floor(math.exp(log_t) + 1e-9))
    memo: dict = {}

    def count(n: int, bound: int) -> int:
        # We count tuples in {1..S}^n whose product is <= bound (integer division keeps the recursion exact).
        if bound < 1:
            return 0
        if n == 0:
            return 1
        key = (n, bound)
        if key not in memo:
            memo[key] = sum(count(n - 1, bound // r) for r in range(1, min(n_places, bound) + 1))
        return memo[key]

    return Fraction(count(rest, big), n_places ** rest)


def scale_error_for_inflation(z: float, inflation: float) -> float:
    """EXACT (root of a monotone function): the true/assumed scale ratio r at which the two-sided Gaussian tail at z is
    inflated by the given factor."""
    from scipy.optimize import brentq
    return float(brentq(lambda r: stats.norm.sf(z / r) / stats.norm.sf(z) - inflation, 1.0, 3.0, xtol=1e-12))


def certification_rule(p0: float, c: float, power: float = 0.8, level: float = 0.05) -> tuple[int, int]:
    """EXACT binomial design: smallest N and the number k of allowed exceedances such that a tail of c * p0 passes with
    probability <= level, and a tail of exactly p0 passes with probability >= power. N_k grows with k, so the first k
    that meets the power condition gives the smallest N."""
    for k in range(2000):
        lo, hi = 1, 10 ** 9
        while lo < hi:
            mid = (lo + hi) // 2
            if stats.binom.cdf(k, mid, c * p0) <= level:
                hi = mid
            else:
                lo = mid + 1
        if stats.binom.cdf(k, lo, p0) >= power:
            return lo, k
    raise RuntimeError("no rule found")


def section_r_tail() -> dict:
    """H2 and H3: scale accuracy needed, and a certification rule with stated pass probabilities."""
    acc = []
    for m in (14, 56, 100):
        z = float(stats.norm.isf(0.05 / (m * 100) / 2))
        acc.append({"M": m, "z_per_pair": z, **{f"scale_error_pct_for_inflation_{f}": 100 * (scale_error_for_inflation(z, f) - 1)
                                                 for f in (1.2, 1.5, 2.0, 3.0)}})
    cert = []
    for m in (14, 56, 100):
        p0 = 0.05 / m
        n0 = n_null_for_zero_exceedance(p0)
        row = {"M": m, "per_place_tail_p0": p0, "N_zero_exceedance_rule": n0,
               "P_zero_rule_passes_if_tail_exactly_nominal": (1 - p0) ** n0,
               "P_zero_rule_passes_if_tail_2x_nominal": (1 - 2 * p0) ** n0,
               "P_zero_rule_passes_if_tail_3x_nominal": (1 - 3 * p0) ** n0}
        for c in (1.5, 2.0, 3.0):
            n, k = certification_rule(p0, c)
            row[f"certify_le_{c}x"] = {"N": n, "allowed_exceedances": k, "N_over_zero_rule_N": n / n0,
                                       "P_pass_if_nominal": float(stats.binom.cdf(k, n, p0)), "P_pass_if_at_bound": float(stats.binom.cdf(k, n, c * p0))}
        cert.append(row)
    return {"label": "EXACT", "scale_accuracy_needed": acc, "certification": cert,
            "fisher_single_event_power": [{"S": S, "M": M, "disjoint_pairs": 9, "k_signal_pairs": k,
                                           "P_fisher_p_le_alpha_over_M": float(fisher_single_event_power(S, 9, M, k))}
                                          for S, M in ((14, 14), (56, 56)) for k in (1, 2, 3, 5, 9)]}


def section_r_pooled_field_offsets(rng) -> dict:
    """H4: pooled controls from other fields, test places sharing their OWN field's exposure offsets (SIMULATED)."""
    m, k, n_exp, a = 14, 279, 18, 0.05
    thr = a / m * (1 + 1e-12)
    out = {"label": "SIMULATED", "design": {"M": m, "K_pooled": k, "n_exposures": n_exp, "statistic": "range of 18 exposures"}, "rows": []}
    for rho in (0.0, 0.5):
        n = 20000
        v = np.zeros(n, int)
        for st in range(0, n, 500):
            # We give the M test places one common exposure offset (their field); each control has its own field.
            g = rng.standard_normal((500, 1, n_exp))
            t = place_extreme_range(math.sqrt(rho) * g + math.sqrt(1 - rho) * rng.standard_normal((500, m, n_exp)))
            gc = rng.standard_normal((500, k, n_exp))
            c = np.sort(place_extreme_range(math.sqrt(rho) * gc + math.sqrt(1 - rho) * rng.standard_normal((500, k, n_exp))), -1)
            ge = k - np.stack([np.searchsorted(c[i], t[i], side="left") for i in range(500)])
            v[st:st + 500] = ((1 + ge) / (k + 1) <= thr).sum(1)
        any_ = v > 0
        out["rows"].append({"rho": rho, "n_trials": n, "per_place_reject_rate": float(v.mean() / m), "nominal_per_place": 1 / 280,
                            "fwer": float(any_.mean()), "E_V_given_V_ge_1": float(v[any_].mean()) if any_.any() else None,
                            "P_V_ge_3": float(np.mean(v >= 3))})
    rho, n_f, r = 0.5, 200, 400
    cf = []
    for _ in range(n_f):
        g = rng.standard_normal((1, 1, n_exp))
        t = place_extreme_range(math.sqrt(rho) * g + math.sqrt(1 - rho) * rng.standard_normal((r, m, n_exp)))
        c = np.sort(place_extreme_range(math.sqrt(rho) * rng.standard_normal((r, k, n_exp)) + math.sqrt(1 - rho) * rng.standard_normal((r, k, n_exp))), -1)
        ge = k - np.stack([np.searchsorted(c[i], t[i], side="left") for i in range(r)])
        cf.append(float(((1 + ge) / (k + 1) <= thr).any(1).mean()))
    cf = np.array(cf)
    out["field_conditional_fwer_rho0.5"] = {"n_fields": n_f, "draws_per_field": r, "median": float(np.median(cf)), "mean": float(cf.mean()),
                                            "p95": float(np.percentile(cf, 95)), "max": float(cf.max()), "share_gt_0.10": float(np.mean(cf > 0.10))}
    return out


# One co-add scenario: select sources by their inverse-variance co-add S/N, then look at the bias of z among those selected.
def _coadd_case(rng, n, gen, thr):
    f, v = gen(n)
    w = 1 / v
    snr = (w * f).sum(1) / np.sqrt(w.sum(1))           # inverse-variance co-add S/N with the variances the pipeline uses
    sel = snr >= thr
    z = (f[:, 1] - f[:, 0]) / np.sqrt(v[:, 0] + v[:, 1])
    res = {}
    for lab, msk in (("all", np.ones(n, bool)), ("selected", sel)):
        zz = z[msk]
        res[lab] = {"n": int(msk.sum()), "E_z": float(zz.mean()), "se_E_z": float(zz.std() / math.sqrt(msk.sum())),
                    "E_z2": float(np.mean(zz ** 2)), "P_abs_z_ge_4": float(np.mean(np.abs(zz) >= 4))}
    res["selected_minus_all_E_z"] = res["selected"]["E_z"] - res["all"]["E_z"]
    return res


def section_r_coadd(rng) -> dict:
    """H6: what the inverse-variance co-add does NOT remove (SIMULATED)."""
    n = 1_000_000
    sig = np.array([1.0, 2.0, 1.0, 2.0, 1.0, 2.0])
    sky = np.array([20.0, 80.0, 20.0, 80.0, 20.0, 80.0])

    def gauss(k):
        return 1.2 + rng.standard_normal((k, 6)) * sig, np.broadcast_to(sig ** 2, (k, 6))

    def outliers(k, eps=0.01, amp=8.0):
        e = rng.standard_normal((k, 6)) * sig
        # We add one-sided positive outliers (cosmic rays, hot pixels) with probability eps per exposure.
        e = np.where(rng.random((k, 6)) < eps, e + np.abs(rng.standard_normal((k, 6))) * amp * sig, e)
        return 1.2 + e, np.broadcast_to(sig ** 2, (k, 6))

    def poisson(k, flux=6.0, observed_var=True):
        cts = rng.poisson(flux + sky, (k, 6)).astype(float)
        return cts - sky, (np.maximum(cts, 1.0) if observed_var else np.broadcast_to(flux + sky, (k, 6)))

    return {"label": "SIMULATED", "n_trials": n,
            "gauss_known_sigma": _coadd_case(rng, n, gauss, 3.0),
            "gauss_plus_1pct_outliers": _coadd_case(rng, n, outliers, 3.0),
            "poisson_F6_variance_from_observed_counts": _coadd_case(rng, n, lambda k: poisson(k, 6.0, True), 3.0),
            "poisson_F6_true_variance": _coadd_case(rng, n, lambda k: poisson(k, 6.0, False), 3.0),
            "single_exposure_6sigma_event_coadd_snr": {f"N={N}": 6 / math.sqrt(N) for N in (18, 72)}}


def windowed_loo_pvalues(x: np.ndarray, snr: np.ndarray, window: float = 0.15) -> np.ndarray:
    """Leave-one-out rank p-values where control j enters i's reference set iff |snr_j/snr_i - 1| <= window
    (match_controls-style S/N window; not transitive)."""
    win = np.abs(snr[None, :] / snr[:, None] - 1) <= window
    np.fill_diagonal(win, False)
    ge = (win & (x[None, :] >= x[:, None])).sum(1)
    return (1 + ge) / (1 + win.sum(1))


def section_r_windowed_loo(rng) -> dict:
    """M2: leave-one-out with S/N windows is not deterministic, but the 'share > 0.05' rule still had no power."""
    snr3 = np.array([100.0, 114.0, 130.0])                 # A-B and B-C within 15%, A-C not
    multisets = set()
    for perm in __import__("itertools").permutations(range(3)):
        multisets.add(tuple(sorted(windowed_loo_pvalues(np.array(perm, float), snr3).round(6))))
    out = {"label": "EXACT counterexample; SIMULATED power", "three_control_counterexample": {"snr": snr3.tolist(),
           "distinct_p_value_multisets_over_orderings": [list(mm) for mm in sorted(multisets)]}, "scenarios": {}}
    n, nrep = 1500, 100
    snr = np.exp(rng.uniform(math.log(20), math.log(300), n))
    snr_n = np.exp(rng.uniform(math.log(100), math.log(135), n))
    for name, sv, scale in (("wide_exchangeable", snr, np.ones(n)), ("wide_scale_floor_2pct", snr, np.sqrt(1 + (0.02 * snr) ** 2)),
                            ("narrow_step_at_120", snr_n, np.where(snr_n > 120, 1.5, 1.0))):
        shares, fires = [], 0
        for _ in range(nrep):
            x = np.abs(rng.standard_normal((n, 84)) * scale[:, None]).max(1)
            kk = int((windowed_loo_pvalues(x, sv) <= 0.05).sum())
            shares.append(kk / n)
            # We apply the v2 rule: fire if the exact one-sided 95% lower bound of the share exceeds 0.05.
            fires += (stats.beta.ppf(0.05, kk, n - kk + 1) if kk > 0 else 0.0) > 0.05
        out["scenarios"][name] = {"n_controls": n, "n_rep": nrep, "share_mean": float(np.mean(shares)), "share_min": float(min(shares)),
                                  "share_max": float(max(shares)), "n_distinct_shares": len(set(shares)), "rule_fired": int(fires)}
    return out


def fit_star_s_interval(rng, snr, n_exp, f=0.01, tau=0.01, s=1.3, n=2000) -> list:
    """95% interval of s-hat from the fit-star regression of relative variance on 1/snr^2 (as in S5 case A)."""
    snr = np.asarray(snr, float)
    A = np.vstack([1.0 / snr ** 2, np.ones_like(snr)]).T
    sh = []
    for _ in range(n):
        x = 1.0 + tau * rng.standard_normal((len(snr), n_exp)) + rng.standard_normal((len(snr), n_exp)) * np.sqrt((s / snr[:, None]) ** 2 + f ** 2)
        coef = np.linalg.lstsq(A, x.var(1, ddof=1), rcond=None)[0]
        sh.append(math.sqrt(max(coef[0], 0.0)))
    return [float(np.percentile(sh, 2.5)), float(np.percentile(sh, 97.5))]


# 95% interval of the shared exposure term tau from the bright sources only.
def tau_interval(rng, snr_src, n_exp=18, tau=0.01, f=0.01, s=1.3, n=2000, min_snr=50.0) -> dict:
    snr_src = np.asarray(snr_src, float)
    b = snr_src >= min_snr
    if b.sum() < 2:
        return {"n_bright": int(b.sum()), "identifiable": False}
    th = []
    for _ in range(n):
        d = tau * rng.standard_normal(n_exp)
        x = 1 + d[None, :] + rng.standard_normal((len(snr_src), n_exp)) * np.sqrt((s / snr_src[:, None]) ** 2 + f * f)
        r = (x - x.mean(1, keepdims=True))[b]
        cov = r @ r.T / (n_exp - 1)
        th.append(math.sqrt(max(cov[np.triu_indices(b.sum(), 1)].mean(), 0.0)))
    th = np.array(th)
    return {"n_bright": int(b.sum()), "tau_hat_95": [float(np.percentile(th, 2.5)), float(np.percentile(th, 97.5))], "P_tau_hat_0": float(np.mean(th == 0))}


def section_r_noise_sensitivity(rng) -> dict:
    """M3: how the S5 numbers depend on our design choices (SIMULATED)."""
    base = [40, 60, 80, 120, 160, 220, 300]
    dev_snr = [132.4, 37.6, 7.2, 40.6, 16.8, 37.1, 8.5, 5.6, 40.3]     # dev-field places with S/N > 5 (section 0)
    return {"label": "SIMULATED", "truth_s": 1.3,
            "s_hat_95": {"base_60_exposures": fit_star_s_interval(rng, base, 60),
                         "8_exposures_per_star": fit_star_s_interval(rng, base, 8),
                         "300_exposures_per_star": fit_star_s_interval(rng, base, 300),
                         "snr_100_300_only": fit_star_s_interval(rng, [100, 130, 160, 200, 240, 270, 300], 60),
                         "floor_f_tau_2pct": fit_star_s_interval(rng, base, 60, f=0.02, tau=0.02)},
            "tau_hat": {"30_sources_cut50": tau_interval(rng, np.geomspace(5, 300, 30)),
                        "30_sources_cut50_true_tau_0": tau_interval(rng, np.geomspace(5, 300, 30), tau=0.0),
                        "dev_field_snr_cut50": tau_interval(rng, dev_snr),
                        "dev_field_snr_cut30": tau_interval(rng, dev_snr, min_snr=30.0)}}


def matched_control_reject_prob(scale_t: float, scales_c, n_pairs: int, k_max_exceed: int = 1) -> float:
    """EXACT (1-D quadrature): P(rank p <= 0.05) for K = len(scales_c) = 39 controls, i.e. at most one control extreme is
    >= the test extreme. Extremes are max over n_pairs independent |N(0, scale)| (pairs treated as independent)."""
    from scipy import integrate
    sc = np.asarray(scales_c, float)

    def integrand(u):
        # We substitute u = CDF of the test extreme, so the integral runs over [0, 1] with unit density.
        t = scale_t * stats.norm.ppf((u ** (1.0 / n_pairs) + 1) / 2)
        q = 1 - (2 * stats.norm.cdf(t / sc) - 1) ** n_pairs          # each control's chance to reach t
        dist = np.zeros(len(sc) + 1)
        dist[0] = 1.0
        for qi in q:                                                    # Poisson-binomial by dynamic programming
            dist[1:] = dist[1:] * (1 - qi) + dist[:-1] * qi
            dist[0] *= (1 - qi)
        return dist[:k_max_exceed + 1].sum()

    return float(integrate.quad(integrand, 0, 1, limit=200, epsabs=1e-10)[0])


def section_r_matched_exact() -> dict:
    """M3: exact versions of the S6 matched-control numbers, edge case versus controls spread over the window."""
    sc = lambda snr, fl: math.sqrt(1 + (fl * snr) ** 2)
    rows = []
    for fl in (0.02, 0.0141, 0.005):
        for n_pairs in (84, 15):
            rows.append({"floor": fl, "n_pairs": n_pairs,
                         "all_controls_at_lower_edge_119": matched_control_reject_prob(sc(140, fl), [sc(119, fl)] * 39, n_pairs),
                         "controls_spread_119_161": matched_control_reject_prob(sc(140, fl), [sc(x, fl) for x in np.linspace(119, 161, 39)], n_pairs)})
    return {"label": "EXACT (quadrature)", "test_snr": 140, "rows": rows,
            "exchangeable_reference": matched_control_reject_prob(1.0, [1.0] * 39, 84),
            "crowded_1.5_vs_1.0": {"84_pairs": matched_control_reject_prob(1.5, [1.0] * 39, 84), "15_pairs": matched_control_reject_prob(1.5, [1.0] * 39, 15)}}


def tarone_shared_big_k_fwer() -> Fraction:
    """M6: the two K = 999 places of S3 share ONE control set: j = 25 controls may exceed, FWER = 1 - E[V^2]."""
    # Tarone tests the two places at alpha/2 = 1/40, which is the shared-control Bonferroni formula with m = 2.
    return fwer_bonferroni_shared_controls(2, 999, Fraction(1, 20))


FIELD_M = {  # ASSUMED / descriptive inputs; sources stated
    "dev_0.1deg": {"M": 14, "source": "development field WD 0947+857 (0.1 deg): reviewer-reported and reproduced by m2_feasibility_devfield.py (14 places)", "gaia_isolated": 3},
    "dev_0.1deg_ge10pairs": {"M": 10, "source": "same rerun, only the places with >= 10 valid pairs", "gaia_isolated": 3},
    "field_0.2deg_scaled": {"M": 56, "source": "ASSUMED: 4 x the 0.1 deg count (same source density, 4 x area)", "gaia_isolated": 12},
    "large_family": {"M": 100, "source": "ASSUMED upper case named in the task", "gaia_isolated": 12},
}


# ------------------------------------------------------------------------------------ out-of-family loading and clustered certification

def range_cdf(r, n: int = 18):
    """EXACT (one-dimensional quadrature): CDF of place_extreme_range for n iid unit Gaussians,
    P((max - min)/sqrt2 <= r) = n * int phi(x) [Phi(x + sqrt2 r) - Phi(x)]^(n-1) dx."""
    x = np.linspace(-9.0, 9.0, 6001)
    r = np.atleast_1d(np.asarray(r, float))
    w = stats.norm.pdf(x)
    inner = np.clip(stats.norm.cdf(x[None, :] + math.sqrt(2.0) * r[:, None]) - stats.norm.cdf(x)[None, :], 0.0, 1.0) ** (n - 1)
    return np.clip(n * np.trapezoid(w[None, :] * inner, x, axis=1), 0.0, 1.0)


def range_isf(p: float, n: int = 18) -> float:
    """EXACT: the place_extreme_range threshold with upper tail probability p."""
    from scipy.optimize import brentq
    return float(brentq(lambda r: 1.0 - range_cdf(r, n)[0] - p, 0.1, 12.0, xtol=1e-12))


class RangeCdfTable:
    """Fast evaluation of range_cdf by interpolating log(1 - F) on a fine grid (accurate in the upper tail)."""

    def __init__(self, n: int = 18):
        self.r = np.linspace(0.0, 10.0, 4001)
        self.log_sf = np.log(np.maximum(1.0 - range_cdf(self.r, n), 1e-300))

    def __call__(self, x):
        return 1.0 - np.exp(np.interp(x, self.r, self.log_sf))


def section_r2_loading(rng) -> dict:
    """H1 (second review): out-of-family controls in the SAME exposures as the test places. With equal loading on the
    shared exposure term, tests and controls are exchangeable given the field, so the conditional FWER equals the
    unconditional 14/293 for EVERY field (EXACT by exchangeability; checked here). With unequal loading L (test places
    load L times more on the shared term) it is not. SIMULATED per field via empirical CDFs of 30 000 test and 30 000
    control statistics given the field's offsets: FWER(g) = 1 - sum_i F_t(c_(i))^M [ (i/n)^K - ((i-1)/n)^K ]."""
    m, k, n_exp, rho, n_f, ns = 14, 279, 18, 0.5, 150, 30000
    rows = []
    for load in (1.0, 1.05, 1.1, 1.2, 1.3):
        cf = np.empty(n_f)
        for i in range(n_f):
            g = rng.standard_normal(n_exp)
            t = place_extreme_range(load * math.sqrt(rho) * g + math.sqrt(1 - rho) * rng.standard_normal((ns, n_exp)))
            c = np.sort(place_extreme_range(math.sqrt(rho) * g + math.sqrt(1 - rho) * rng.standard_normal((ns, n_exp))))
            ft = np.searchsorted(np.sort(t), c, side="right") / ns
            jump = (np.arange(1, ns + 1) / ns) ** k - (np.arange(0, ns) / ns) ** k
            cf[i] = 1.0 - float(np.sum(ft ** m * jump))
        rows.append({"test_over_control_loading": load, "n_fields": n_f, "samples_per_field": ns, "mean": float(cf.mean()),
                     "sd_across_fields": float(cf.std()), "median": float(np.median(cf)), "p95": float(np.percentile(cf, 95))})
    return {"label": "SIMULATED (equal-loading value EXACT: 14/293)", "rho": rho, "M": m, "K": k, "exact_equal_loading": 14 / 293, "rows": rows}


def section_r2_certification_clustered(rng) -> dict:
    """H2 (second review): the certification rules of section_r_tail assume independent null places. Here the null
    places come in fields of 14 that share exposure offsets (rho), as in section_r_pooled_field_offsets. Thresholds are
    EXACT quantiles of the marginal statistic (range_isf); field exceedance counts are SIMULATED; P(pass) for a library of
    n_fields fields is estimated by resampling field counts (200 000 libraries)."""
    m, n_exp = 14, 18
    p0 = 0.05 / m
    thr = {c: range_isf(c * p0) for c in (1, 2, 3)}
    out = {"label": "SIMULATED (thresholds EXACT)", "places_per_field": m, "p0": p0, "thresholds": thr, "rows": []}
    for rho in (0.0, 0.5, 0.8):
        nf = 200000
        cnt = {c: np.zeros(nf, int) for c in (1, 2, 3)}
        for st in range(0, nf, 10000):
            s = place_extreme_range(math.sqrt(rho) * rng.standard_normal((10000, 1, n_exp)) + math.sqrt(1 - rho) * rng.standard_normal((10000, m, n_exp)))
            for c in (1, 2, 3):
                # We raise the null tail to c * p0 by lowering the threshold, which is the same as a tail c times too heavy.
                cnt[c][st:st + 10000] = (s > thr[c]).sum(1)
        row = {"rho": rho, "n_fields_simulated": nf, "per_place_rate_nominal": float(cnt[1].mean() / m),
               "variance_over_mean_of_field_count_nominal": float(cnt[1].var() / cnt[1].mean())}
        for n_places, kk, c in ((2719, 12, 2), (852, 4, 3)):
            n_fields = round(n_places / m)
            pick = lambda v: v[rng.integers(0, nf, (200000, n_fields))].sum(1)
            row[f"N{n_places}_k{kk}"] = {"n_fields": n_fields, "P_pass_nominal": float(np.mean(pick(cnt[1]) <= kk)),
                                         f"P_pass_tail_{c}x": float(np.mean(pick(cnt[c]) <= kk)),
                                         "binomial_P_pass_nominal": float(stats.binom.cdf(kk, n_fields * m, p0)),
                                         f"binomial_P_pass_tail_{c}x": float(stats.binom.cdf(kk, n_fields * m, c * p0))}
        out["rows"].append(row)
    return out


def section_r2_field_conditional(rng) -> dict:
    """M2 (second review): field-conditional FWER with pooled INDEPENDENT controls, larger design. With j = 1 a field's
    test set is rejected when its largest statistic exceeds the largest of K = 279 controls, whose CDF is F^K with F the
    EXACT range CDF, so FWER(g) = E[F(Tmax)^K | g] (Rao-Blackwellised over the controls). We also replay the revision-1
    estimator (one random control set per draw, 200 fields x 400 draws) on disjoint groups of fields to show its spread."""
    m, k, n_exp, rho, n_f, r = 14, 279, 18, 0.5, 2000, 1000
    F = RangeCdfTable(n_exp)
    rb = np.empty(n_f); old = np.empty(n_f)
    for i in range(n_f):
        g = rng.standard_normal((1, 1, n_exp))
        tmax = place_extreme_range(math.sqrt(rho) * g + math.sqrt(1 - rho) * rng.standard_normal((r, m, n_exp))).max(1)
        q = F(tmax) ** k
        rb[i] = q.mean()
        # We replay the old estimator: a fresh control set per draw rejects with probability q, so a Bernoulli(q) draw
        # has the same law as the revision-1 indicator.
        old[i] = float(np.mean(rng.random(400) < q[:400]))
    reps = []
    for j in range(n_f // 200):
        c = old[200 * j: 200 * (j + 1)]
        reps.append({"median": float(np.median(c)), "p95": float(np.percentile(c, 95)), "share_gt_0.10": float(np.mean(c > 0.10))})
    return {"label": "SIMULATED (control CDF EXACT)", "rho": rho, "n_fields": n_f, "draws_per_field": r,
            "mean": float(rb.mean()), "median": float(np.median(rb)), "p95": float(np.percentile(rb, 95)), "p99": float(np.percentile(rb, 99)),
            "share_gt_0.10": float(np.mean(rb > 0.10)), "share_gt_0.05": float(np.mean(rb > 0.05)),
            "revision1_design_200x400_replications": {"n": len(reps),
                                                      "median_range": [min(x["median"] for x in reps), max(x["median"] for x in reps)],
                                                      "p95_range": [min(x["p95"] for x in reps), max(x["p95"] for x in reps)],
                                                      "share_gt_0.10_range": [min(x["share_gt_0.10"] for x in reps), max(x["share_gt_0.10"] for x in reps)]}}


def section_r3_certification_exact(rng, nf: int = 400000) -> dict:
    """M1 (third review): the revision-2 estimate resampled field counts whose simulated per-place rate was 1.6 % above
    the exact p0 at rho = 0.5, which lowered P(pass). Here P(pass) is the EXACT n_fields-fold convolution of the simulated
    per-field count distribution (no resampling), with the threshold either EXACT (range_isf) or re-set so the simulated
    per-place rate equals the target rate exactly ("rate-matched"). Only the per-field law is simulated."""
    m, n_exp, p0 = 14, 18, 0.05 / 14
    out = {"label": "SIMULATED per-field law; convolution EXACT", "places_per_field": m, "n_fields_simulated": nf, "rows": []}
    for rho in (0.0, 0.5, 0.8):
        s = np.concatenate([place_extreme_range(math.sqrt(rho) * rng.standard_normal((20000, 1, n_exp))
                                                + math.sqrt(1 - rho) * rng.standard_normal((20000, m, n_exp))) for _ in range(nf // 20000)])
        cnt1 = (s > range_isf(p0)).sum(1)
        row = {"rho": rho, "per_place_rate_over_p0_exact_threshold": float(cnt1.mean() / m / p0),
               "variance_over_mean_of_field_count_nominal": float(cnt1.var() / cnt1.mean())}
        for n_places, kk, c in ((2719, 12, 2), (852, 4, 3)):
            n_fields = round(n_places / m)
            cell = {"n_fields": n_fields, "binomial_P_pass_nominal": float(stats.binom.cdf(kk, n_fields * m, p0)),
                    f"binomial_P_pass_tail_{c}x": float(stats.binom.cdf(kk, n_fields * m, c * p0))}
            for tag, rate in (("nominal", p0), (f"tail_{c}x", c * p0)):
                for how, thr in (("exact_threshold", range_isf(rate)), ("rate_matched", float(np.quantile(s.ravel(), 1 - rate)))):
                    pmf = np.bincount((s > thr).sum(1), minlength=m + 1) / len(s)
                    tot = np.array([1.0])
                    # We convolve the per-field count law n_fields times, keeping only totals <= k (all we need).
                    for _ in range(n_fields):
                        tot = np.convolve(tot, pmf)[: kk + 1]
                    cell[f"P_pass_{tag}_{how}"] = float(tot.sum())
            row[f"N{n_places}_k{kk}"] = cell
        out["rows"].append(row)
    return out


def section_r3_loading_by_snr(rng, nf: int = 24, ns: int = 20000) -> dict:
    """M4 (third review): in physical units the shared exposure term has amplitude tau * S/N (in sigma), so the loading
    hazard depends on S/N. Per-source unit noise plus a fractional exposure offset tau; statistic = range over 18 exposures.
    Field-conditional FWER(g) = E[F_c(Tmax)^K | g], F_c the empirical control CDF given g (controls iid given g), averaged
    over nf fields. Cases: test S/N = 1.3 x control S/N; controls bracketing the test (+-15 % in S/N) or one-sided fainter."""
    m, k, n_exp = 14, 279, 18

    def fwer(amp_t, amp_c_draw):
        v = np.empty(nf)
        for i in range(nf):
            g = rng.standard_normal(n_exp)
            c = np.sort(place_extreme_range(amp_c_draw(ns)[:, None] * g + rng.standard_normal((ns, n_exp))))
            t = place_extreme_range(amp_t * g + rng.standard_normal((ns // m * m, n_exp))).reshape(-1, m).max(1)
            v[i] = float(np.mean((np.searchsorted(c, t, side="left") / ns) ** k))
        return {"mean": float(v.mean()), "se": float(v.std() / math.sqrt(nf)), "p95": float(np.percentile(v, 95))}
    out = {"label": "SIMULATED", "exact_equal_loading": 14 / 293, "n_fields": nf, "samples_per_field": ns, "one_sided_1.3x": [], "bracketing": []}
    for tau in (0.01, 0.015):
        for snr_c in (5, 10, 20, 40, 70, 100):
            out["one_sided_1.3x"].append({"tau": tau, "control_snr": snr_c, "test_snr": 1.3 * snr_c,
                                          **fwer(tau * 1.3 * snr_c, lambda n, a=tau * snr_c: np.full(n, a))})
    for a in (1.0, 2.0):
        out["bracketing"].append({"tau_times_test_snr": a, "controls": "U[0.85,1.15] x test S/N", **fwer(a, lambda n, a=a: a * rng.uniform(0.85, 1.15, n))})
        out["bracketing"].append({"tau_times_test_snr": a, "controls": "U[0.85,1.00] x test S/N (fainter)", **fwer(a, lambda n, a=a: a * rng.uniform(0.85, 1.0, n))})
    return out


# Run every section in order and write the result file in one piece.
def main() -> None:
    t0 = time.perf_counter()
    rng = np.random.default_rng(SEED)
    res = {"label": "M2 feasibility: exact arithmetic and bounded simulations (assessment, not a protocol); no SPHEREx data read",
           "seed": SEED, "numpy": np.__version__, "scipy": __import__("scipy").__version__}
    res["S1_controls_needed_vs_available"] = section_s1(FIELD_M)
    res["S2_rank_pvalue_error_rates"] = section_s2(rng)
    res["S3_tarone"] = section_s3(rng)
    res["S4_bh_shared_exposures"] = section_s4(rng)
    res["S5_pooled_noise_model_identifiability"] = section_s5(rng)
    res["S6_per_pair_and_matched_designs"] = section_s6(rng)
    res["S7_parametric_tail_route"] = section_s7()
    res["S8_detect_then_measure"] = section_s8(rng)
    res["R_tail_certification_and_fisher_power"] = section_r_tail()
    res["R_pooled_controls_field_offsets"] = section_r_pooled_field_offsets(rng)
    res["R_coadd_robustness"] = section_r_coadd(rng)
    res["R_windowed_leave_one_out"] = section_r_windowed_loo(rng)
    res["R_noise_model_sensitivity"] = section_r_noise_sensitivity(rng)
    res["R_matched_controls_exact"] = section_r_matched_exact()
    res["R_tarone_shared_big_k_fwer"] = {"label": "EXACT", "value": str(tarone_shared_big_k_fwer()), "float": float(tarone_shared_big_k_fwer())}
    # We give these sections their own generator, so every earlier number is reproduced unchanged.
    rng2 = np.random.default_rng(SEED + 2)
    res["R2_out_of_family_loading"] = section_r2_loading(rng2)
    res["R2_certification_clustered_fields"] = section_r2_certification_clustered(rng2)
    res["R2_field_conditional_fwer_large"] = section_r2_field_conditional(rng2)
    # The next sections again use their own generator; the clustered certification above is kept for the
    # record but superseded by R3_certification_exact_convolution.
    rng3 = np.random.default_rng(SEED + 3)
    res["R3_certification_exact_convolution"] = section_r3_certification_exact(rng3)
    res["R3_loading_by_snr"] = section_r3_loading_by_snr(rng3)
    res["runtime_s"] = time.perf_counter() - t0
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(res, indent=1, allow_nan=False, default=str) + "\n")
    tmp.replace(OUT)
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
