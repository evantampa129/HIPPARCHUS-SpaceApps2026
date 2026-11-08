"""EXPERIMENTAL empirical false-alarm tools: what a detection statistic does on data where nothing changed.

Four things are kept apart on purpose, and a number from one is never presented as another:

1. nominal significance   the production statistic (flux difference over its formal error);
2. empirical behaviour    how often, and how widely, that statistic exceeds a threshold in negative controls;
3. adjusted significance  a multiple-testing procedure applied to p-values taken from those controls;
4. reliability category   a coarse, rule-based label for one candidate. It is not a probability.

Everything here takes the dependence of the data as an input. Measurements that share an exposure, a field or
a visit are not independent subjects, so counts are reported per measurement AND per group (the group is the
statistical unit), and every interval says which one it treats as independent. A control sample is also a
sample of ONE kind of data: it speaks for a candidate only if the candidate belongs to the same stratum
(detector, wavelength regime, brightness, pair type). Whether it does is the user's claim to make and to defend;
nothing here decides it.

Method references: Benjamini & Hochberg (1995, J. R. Stat. Soc. B 57, 289) and Benjamini & Yekutieli (2001, Ann. Stat. 29, 1165,
doi:10.1214/aos/1013699998) for the false-discovery-rate procedures below.

Stage: Challenge.
Inputs: detection statistics from negative-control data with group labels.
Outputs: empirical exceedance rates, adjusted significance, reliability categories.
"""

from __future__ import annotations

import numpy as np
from scipy import stats

CATEGORIES = ("UNCALIBRATED", "INCONCLUSIVE", "REQUIRES_REVIEW", "SUPPORTED_CANDIDATE", "REJECTED")
# The only status a p-value can reach is "assumptions stated, not verified": no code here verifies exchangeability.
STATED = "ASSUMPTIONS_STATED_UNVERIFIED"
STRATUM_KEYS = ("detector", "wavelength_bin", "brightness_bin", "pair_kind")
FEW_GROUPS = 30     # below this many independent groups a bootstrap interval is known to under-cover


# ------------------------------------------------------------------------------- intervals and scale

def robust_scale(z) -> float:
    """1.4826 times the median absolute deviation (a unit Gaussian gives 1)."""
    z = np.asarray(z, float)
    z = z[np.isfinite(z)]
    return float(1.4826 * np.median(np.abs(z - np.median(z)))) if z.size else float("nan")


def clopper_pearson(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """Exact two-sided binomial interval for k events in n independent trials."""
    if n < 0 or k < 0 or k > n:
        raise ValueError(f"need 0 <= k <= n, got k={k}, n={n}")
    if n == 0:
        return float("nan"), float("nan")
    lo = 0.0 if k == 0 else float(stats.beta.ppf(alpha / 2, k, n - k + 1))
    hi = 1.0 if k == n else float(stats.beta.ppf(1 - alpha / 2, k + 1, n - k))
    return lo, hi


def _group_index(groups, n):
    """Integer group id per measurement. Without groups every measurement is its own group (all independent)."""
    if groups is None:
        return np.arange(n)
    groups = np.asarray(groups)
    if len(groups) != n:
        raise ValueError(f"groups has {len(groups)} labels for {n} measurements")
    _, inv = np.unique(groups, return_inverse=True)
    return inv


def exceedance(z, groups=None, threshold: float = 5.0, n_boot: int = 2000, seed: int = 0) -> dict:
    """How often |z| >= threshold, per measurement and per group, with intervals that say what they assume.

    groups: one label per measurement (an exposure, a field, a visit). Within a group the measurements are
    treated as dependent: the group-level rate is the share of groups with at least one exceedance, its
    interval treats GROUPS as independent, and the bootstrap resamples whole groups.
    """
    z = np.asarray(z, float)
    if groups is not None and len(groups) != len(z):
        raise ValueError(f"groups has {len(groups)} labels for {len(z)} measurements")
    keep = np.isfinite(z)
    z = z[keep]
    gi = _group_index(None if groups is None else np.asarray(groups)[keep], len(z))
    n, k = len(z), int(np.sum(np.abs(z) >= threshold))
    n_groups = int(gi.max()) + 1 if n else 0
    hit_groups = len({int(g) for g, v in zip(gi, np.abs(z) >= threshold) if v})
    out = {"threshold": threshold, "n_measurements": n, "n_exceed": k, "rate": k / n if n else float("nan"),
           "resolution": 1.0 / n if n else float("nan"),
           "clopper_pearson_95_if_measurements_were_independent": clopper_pearson(k, n),
           "n_groups": n_groups, "n_groups_with_exceedance": hit_groups,
           "group_rate": hit_groups / n_groups if n_groups else float("nan"),
           "clopper_pearson_95_groups_independent": clopper_pearson(hit_groups, n_groups)}
    if n and n_groups > 1:
        counts = np.bincount(gi, minlength=n_groups)
        hits = np.bincount(gi, weights=(np.abs(z) >= threshold).astype(float), minlength=n_groups)
        rng = np.random.default_rng(seed)
        idx = rng.integers(0, n_groups, (n_boot, n_groups))
        rates = hits[idx].sum(1) / counts[idx].sum(1)
        out["cluster_bootstrap_95_rate"] = [float(np.percentile(rates, 2.5)), float(np.percentile(rates, 97.5))]
        if k == 0:  # every resample has zero events: the interval is [0, 0] and says nothing; the group-level exact limit is what the sample supports
            out["cluster_bootstrap_95_rate"] = None
            out["cluster_bootstrap_note"] = "no exceedance: a bootstrap cannot give an upper limit; use clopper_pearson_95_groups_independent"
    else:
        out["cluster_bootstrap_95_rate"] = None
    if n_groups < FEW_GROUPS:
        out["few_groups_warning"] = f"{n_groups} groups: bootstrap intervals under-cover below about {FEW_GROUPS} (about 0.79 at 5, 0.86 at 10 in simulation)"
    out["note"] = ("With zero exceedances the upper limit is what the sample supports; it is not a rate of zero. "
                   "The per-measurement interval is too narrow when measurements share exposures.")
    return out


def empirical_null(z, groups=None, n_boot: int = 2000, seed: int = 0) -> dict:
    """Location and scale of the statistic on negative controls, with a bootstrap over groups for the scale."""
    z = np.asarray(z, float)
    if groups is not None and len(groups) != len(z):
        raise ValueError(f"groups has {len(groups)} labels for {len(z)} measurements")
    keep = np.isfinite(z)
    z = z[keep]
    gi = _group_index(None if groups is None else np.asarray(groups)[keep], len(z))
    n_groups = int(gi.max()) + 1 if len(z) else 0
    out = {"n_measurements": len(z), "n_groups": n_groups, "n_nonfinite_dropped": int((~keep).sum()), "median": float(np.median(z)) if len(z) else float("nan"),
           "robust_scale": robust_scale(z), "degenerate_scale": bool(len(z) and robust_scale(z) == 0.0), "std": float(np.std(z, ddof=1)) if len(z) > 1 else float("nan"),
           "gaussian_expectation": {"robust_scale": 1.0, "median": 0.0}}
    if len(z) and n_groups > 1:
        members = [np.nonzero(gi == g)[0] for g in range(n_groups)]
        rng = np.random.default_rng(seed)
        scales, meds = [], []
        for _ in range(n_boot):
            pick = rng.integers(0, n_groups, n_groups)
            draw = z[np.concatenate([members[p] for p in pick])]
            scales.append(robust_scale(draw))
            meds.append(float(np.median(draw)))
        out["robust_scale_bootstrap_95"] = [float(np.nanpercentile(scales, 2.5)), float(np.nanpercentile(scales, 97.5))]
        out["median_bootstrap_95"] = [float(np.percentile(meds, 2.5)), float(np.percentile(meds, 97.5))]   # the project's known problem is a bias, so the location needs an interval too
        if n_groups < FEW_GROUPS:
            out["few_groups_warning"] = f"{n_groups} groups: bootstrap intervals under-cover below about {FEW_GROUPS}"
    else:
        out["robust_scale_bootstrap_95"] = None
    return out


# ------------------------------------------------------------------------------- p-values and multiplicity

def empirical_pvalues(test_stats, null_stats, null_groups=None) -> np.ndarray:
    """p = (1 + #{null >= |t|}) / (1 + N), counted over MEASUREMENTS: the rank-based finite-sample form.

    With the +1 a p-value is never zero and can never be smaller than 1 / (1 + N). Ties count against the test
    statistic (>=). N stays the number of null measurements. When null_groups is given the p-value is only
    FLOORED at 1 / (1 + number of groups): that stops dependent measurements from buying resolution, but it is
    a heuristic for the resolution limit and NOT a correction for dependence. With groups of very different sizes
    the p-value can be badly invalid (one quiet group of 2000 with 19 groups of 5: P(p <= 0.05) = 0.29 in simulation).
    For a decision use group_extreme_pvalues, whose unit is the group.

    A non-finite test statistic gives NaN (it is not evidence of anything). Non-finite null values are dropped.
    Valid only if the controls are exchangeable with the tested measurements under H0, which no code here checks.
    """
    null_all = np.asarray(null_stats, float)
    ok = np.isfinite(null_all)
    null = np.sort(np.abs(null_all[ok]))
    t = np.abs(np.asarray(test_stats, float))
    greater_equal = len(null) - np.searchsorted(null, np.where(np.isfinite(t), t, 0.0), side="left")
    p = (1.0 + greater_equal) / (1.0 + len(null))
    if null_groups is not None:
        groups = np.asarray(null_groups)
        if len(groups) != len(null_all):
            raise ValueError(f"null_groups has {len(groups)} labels for {len(null_all)} null values")
        p = np.maximum(p, 1.0 / (1.0 + len(set(groups[ok].tolist()))))
    return np.where(np.isfinite(t), p, np.nan)


def group_extreme_pvalues(test_stats, null_stats, null_groups, side: str = "two") -> np.ndarray:
    """SUPERSEDED for decisions by place_pvalue (see the place-level section): INVALID when the test statistic is the extreme over a whole place
    and the groups are visits (independent review of protocol v1). Kept only for a within-candidate comparison of like with like.

    Group-level empirical p-value: p = (1 + #{groups whose extreme >= t}) / (1 + G).

    The statistic of a group is the extreme of its measurements: max |z| (side "two"), max z ("upper") or max(-z)
    ("lower"); the test statistic is compared in the same direction. The unit is the GROUP, so measurements that
    share an exposure or a visit count once, and the resolution is 1 / (1 + G). It is valid for a test
    group exchangeable with the null groups; it is conservative when the null groups have more measurements than
    the tested place (their extremes are larger). null_groups is mandatory: without a stated unit there is no p-value.
    One-sided p-values are what a brightening or a dimming search needs when the null is biased; the family of tests
    must then be doubled (both directions were available).
    """
    if side not in ("two", "upper", "lower"):
        raise ValueError("side must be 'two', 'upper' or 'lower'")
    if null_groups is None:
        raise ValueError("null_groups is required: the independent unit of the null must be stated")
    null = np.asarray(null_stats, float)
    groups = np.asarray(null_groups)
    if len(groups) != len(null):
        raise ValueError(f"null_groups has {len(groups)} labels for {len(null)} null values")
    sign = {"two": None, "upper": 1.0, "lower": -1.0}[side]
    key = np.abs(null) if sign is None else sign * null
    ok = np.isfinite(null)
    labels = sorted(set(groups[ok].tolist()))
    ext = np.array([np.max(key[ok & (groups == g)]) for g in labels]) if labels else np.array([])
    t = np.asarray(test_stats, float)
    tt = np.abs(t) if sign is None else sign * t
    ge = np.array([(ext >= x).sum() if np.isfinite(x) else np.nan for x in tt], float)
    return np.where(np.isfinite(tt), (1.0 + ge) / (1.0 + len(ext)), np.nan)


# Checks that a level is a number strictly between 0 and 1.
def _check_level(q, name: str = "q") -> float:
    if isinstance(q, bool) or not isinstance(q, (int, float, np.floating, np.integer)) or not 0.0 < float(q) < 1.0:
        raise ValueError(f"{name} must be a number strictly between 0 and 1, got {q!r}")
    return float(q)


# ------------------------------------------------------------------------------- place-level null (protocol v2)
# The independent review of protocol v1 showed that the group-level function below it is the WRONG object when the
# candidate's statistic is the extreme over ALL its pairs: a visit group's extreme and a place's extreme are not
# exchangeable (P(p <= 0.05) was 0.51 for 40 groups of 5, 0.14 for unequal groups and 0.013 for groups of 400, with a
# place of 84 pairs under pure noise). The unit that is exchangeable with a candidate place is another PLACE measured in
# the identical pair set. Rank p-values need exchangeability, not independence, so controls that share exposures with
# the candidate or with each other are harmless; what they cannot do is differ from the candidate in S/N, pair set
# or detector, which is enforced by match_controls. These functions replace group_extreme_pvalues for decisions.

DEFAULT_SNR_TOLERANCE = 0.15     # relative; a stratum, not the rejected factor of two. Declared in the protocol, not tuned on data.


def place_pvalue(test_extreme: float, control_extremes, *, exact_ties: bool = True) -> float:
    """p = (1 + #{controls with extreme >= test}) / (1 + K), K the number of CONTROL PLACES.

    Valid (exactly, at every K) when the test place and the K controls are exchangeable under the null: every one of the
    K+1 extremes is then equally likely to be the largest, and the rank of the test is uniform. It is never zero and
    cannot be smaller than 1 / (1 + K). Ties count against the test (>=). Non-finite controls are refused, not dropped:
    a dropped control changes K silently.
    """
    c = np.asarray(control_extremes, float)
    if c.ndim != 1 or len(c) == 0:
        raise ValueError("control_extremes must be a non-empty 1-D array of one extreme per control place")
    if not np.isfinite(c).all():
        raise ValueError("a control place has a non-finite extreme; remove the place and say so, do not drop the value here")
    if not np.isfinite(test_extreme):
        return float("nan")
    return float((1.0 + np.sum(c >= test_extreme)) / (1.0 + len(c)))


def _pair_set(ids) -> tuple:
    """The set of pair identifiers as a sorted tuple: the order in which pairs were listed must not matter, an empty set is not a place."""
    t = tuple(sorted(str(i) for i in ids))
    if not t:
        raise ValueError("pair_ids is empty: a place without a valid pair has no statistic")
    if len(set(t)) != len(t):
        raise ValueError("pair_ids lists a pair twice")
    return t


def place_pvalues(test_extremes, control_extremes) -> np.ndarray:
    """place_pvalue for many places at once: one sort of the K controls, then a binary search per place, O((K + M) log K)
    instead of O(M K). Identical results to the scalar function (a test compares them); NaN test values give NaN."""
    c = np.asarray(control_extremes, float)
    if c.ndim != 1 or len(c) == 0 or not np.isfinite(c).all():
        raise ValueError("control_extremes must be a non-empty 1-D array of finite extremes")
    t = np.asarray(test_extremes, float)
    srt = np.sort(c)
    ge = len(srt) - np.searchsorted(srt, np.where(np.isfinite(t), t, 0.0), side="left")      # controls >= t (ties count against the test)
    return np.where(np.isfinite(t), (1.0 + ge) / (1.0 + len(srt)), np.nan)


def match_controls(candidate: dict, controls: list[dict], *, snr_tolerance: float = DEFAULT_SNR_TOLERANCE, min_controls: int) -> dict:
    """Select the control places that may stand in for the candidate. Nothing is relaxed to reach min_controls.

    A control is kept only if (1) it was measured in the IDENTICAL set of pairs (same ordered obs_a/obs_b ids), so the
    number of looks and the shared exposures are the same; (2) detector and wavelength bin are equal; (3) its S/N is
    within snr_tolerance (relative) of the candidate's. min_controls is mandatory (there is no default: it follows from
    the family, ceil(M / alpha) - 1 for a Bonferroni or Holm decision) and when it is not reached the answer is
    UNCALIBRATED with the counts, never a p-value from fewer controls.
    """
    if not isinstance(min_controls, (int, np.integer)) or isinstance(min_controls, (bool, np.bool_)) or min_controls < 1:
        raise ValueError("min_controls must be a positive integer")
    if not 0.0 < snr_tolerance < 1.0:
        raise ValueError("snr_tolerance must be strictly between 0 and 1")
    for k in ("snr", "pair_ids", "detector", "wavelength_bin"):
        if k not in candidate:
            raise ValueError(f"candidate lacks {k}")
    want = _pair_set(candidate["pair_ids"])
    counts = {"offered": len(controls), "different_pair_set": 0, "different_detector_or_band": 0, "snr_outside_stratum": 0}
    kept = []
    for c in controls:
        if _pair_set(c["pair_ids"]) != want:
            counts["different_pair_set"] += 1
        elif c["detector"] != candidate["detector"] or c["wavelength_bin"] != candidate["wavelength_bin"]:
            counts["different_detector_or_band"] += 1
        elif not (np.isfinite(c["snr"]) and abs(c["snr"] / candidate["snr"] - 1.0) <= snr_tolerance * (1.0 + BOUNDARY_TOLERANCE)):   # edge is inside, as for the other boundaries
            counts["snr_outside_stratum"] += 1
        else:
            kept.append(c)
    counts["kept"] = len(kept)
    return {"controls": kept, "counts": counts, "min_controls": int(min_controls), "enough": len(kept) >= min_controls,
            "status": "MATCHED" if len(kept) >= min_controls else "UNCALIBRATED_TOO_FEW_CONTROLS",
            "smallest_p_the_controls_can_give": 1.0 / (1.0 + len(kept)), "snr_tolerance": snr_tolerance}


def required_controls(n_places: int, alpha: float, *, procedure: str = "bonferroni") -> int:
    """The smallest K for which 1 / (1 + K) <= alpha / m can hold, i.e. K >= ceil(m / alpha) - 1, in exact arithmetic.

    This is the number of exchangeable CONTROL PLACES, not visits or exposures, and it is the bare minimum to be able to
    reject the smallest p at all: it does not say anything about power, which needs the candidate to beat every control.
    m = n_places for Bonferroni and Holm (the smallest p of the family is compared with alpha / m); the BH/BY first step needs
    the same K for the smallest p to be able to pass.
    """
    from fractions import Fraction
    if n_places < 1 or not 0.0 < alpha < 1.0:
        raise ValueError("n_places must be positive and alpha strictly between 0 and 1")
    a = Fraction(alpha).limit_denominator(10 ** 9)
    k = -((-Fraction(n_places) / a) // 1)          # ceil(m / alpha)
    return int(k) - 1


# Checks that p-values are finite and within 0 and 1 before any correction is applied.
def _check_p(p) -> np.ndarray:
    p = np.asarray(p, float)
    if p.size and (not np.isfinite(p).all() or (p < 0).any() or (p > 1).any()):
        raise ValueError("p-values must be finite and within [0, 1]; refusing to apply a multiple-testing procedure to invalid input")
    return p


BOUNDARY_TOLERANCE = 1e-12   # relative; a p-value equal to its threshold in exact arithmetic is rejected (the rule is <=)


def benjamini_hochberg(p, q: float = 0.05) -> np.ndarray:
    """BH step-up: reject the k smallest p-values, k the largest i with p_(i) <= q i / m.

    Controls the false discovery rate at q for independent p-values and under positive regression dependence.
    The test is written p * m <= q * i, with no division, and with a relative tolerance of BOUNDARY_TOLERANCE,
    because a p-value exactly at its threshold must be rejected and floating point can put it on either side.
    Tied p-values get the same decision (the step-up always lands at the end of a tied block).
    """
    p = _check_p(p)
    m = len(p)
    order = np.argsort(p, kind="stable")
    ranks = np.arange(1, m + 1)
    passed = p[order] * m <= q * ranks * (1.0 + BOUNDARY_TOLERANCE)
    k = int(np.max(np.nonzero(passed)[0]) + 1) if passed.any() else 0
    rej = np.zeros(m, bool)
    rej[order[:k]] = True
    return rej


def holm(p, alpha: float = 0.05) -> np.ndarray:
    """Holm step-down: reject p_(1), p_(2), ... while p_(i) * (m - i + 1) <= alpha, and stop at the first failure.

    Controls the family-wise error rate at alpha for ANY dependence between the p-values, and rejects at least what
    Bonferroni rejects. Written with a product and a relative tolerance, like benjamini_hochberg, so a p-value
    exactly at its threshold is rejected whatever the floating-point order. Tied p-values get one decision.
    """
    p = _check_p(p)
    m = len(p)
    order = np.argsort(p, kind="stable")
    ok = p[order] * (m - np.arange(m)) <= alpha * (1.0 + BOUNDARY_TOLERANCE)
    k = int(np.argmin(ok)) if m and not ok.all() else m          # first failure ends the procedure
    rej = np.zeros(m, bool)
    rej[order[:k]] = True
    if m and k:                                                  # a tie that straddles the cut gets the decision of its smallest member
        rej |= p <= p[order[k - 1]]
    return rej


def holm_adjusted(p) -> np.ndarray:
    """Holm step-down adjusted p-values: sorted p_(i) * (m - i + 1), made monotone by a running maximum, capped at 1.
    A hypothesis is rejected at level alpha exactly when its adjusted value is <= alpha (same decision as holm())."""
    p = _check_p(p)
    m = len(p)
    order = np.argsort(p, kind="stable")
    adj = np.minimum(1.0, np.maximum.accumulate(p[order] * (m - np.arange(m))))
    out = np.empty(m)
    out[order] = adj
    return out


def benjamini_yekutieli(p, q: float = 0.05) -> np.ndarray:
    """BY: BH at q / sum(1/i). Valid under any dependence between the p-values, and more conservative."""
    p = _check_p(p)
    m = len(p)
    return benjamini_hochberg(p, q / float(np.sum(1.0 / np.arange(1, m + 1)))) if m else np.zeros(0, bool)


# Bonferroni test: which p-values pass at the given level.
def bonferroni(p, alpha: float = 0.05) -> np.ndarray:
    p = _check_p(p)
    return p * max(len(p), 1) <= alpha * (1.0 + BOUNDARY_TOLERANCE)


def multiplicity_report(test_stats, null_stats, null_groups=None, q: float = 0.05) -> dict:
    """Empirical p-values and the three procedures for ONE stated family, with resolution limits and assumptions.

    A non-finite test statistic is not tested: it is counted in n_untestable and left out of the family.
    """
    _check_level(q)
    test_stats = np.asarray(test_stats, float)
    null = np.asarray(null_stats, float)
    groups = None if null_groups is None else np.asarray(null_groups)
    ok = np.isfinite(null)
    n_null = int(ok.sum())
    n_eff = len(set(groups[ok].tolist())) if groups is not None and len(groups) == len(null) else n_null
    testable = np.isfinite(test_stats)
    p_all = empirical_pvalues(test_stats, null, groups)
    p = p_all[testable]
    m = int(testable.sum())
    p_min = 1.0 / (1.0 + n_eff)
    return {
        "family": "all finite-statistic measurements in this run tested against the control sample",
        "n_tests": m, "n_untestable": int((~testable).sum()), "q": q,
        "n_null_measurements": n_null, "n_null_independent_units": n_eff,
        "smallest_p_the_sample_can_give": p_min,
        "resolves_a_single_test_at_q": bool(p_min <= q),
        "resolves_bonferroni_at_q": bool(m > 0 and p_min <= q / m),
        "rejected": {"bonferroni": int(bonferroni(p, q).sum()), "benjamini_hochberg": int(benjamini_hochberg(p, q).sum()),
                     "benjamini_yekutieli": int(benjamini_yekutieli(p, q).sum())},
        "validity": "NOT_ESTABLISHED: exchangeability of the controls with the tested measurements has not been verified",
        "assumptions": ["the controls are exchangeable with the tested measurements under H0 (same detector, wavelength regime, brightness, pair type)",
                        "BH needs independent or positively dependent p-values; measurements sharing exposures are dependent, so BY is the defensible choice",
                        "Bonferroni needs no independence but is conservative",
                        "p-values cannot be smaller than the resolution of the control sample, counted in independent units"],
        "p_values": p_all}


# ------------------------------------------------------------------------------- null evidence contract

NULL_REQUIRED = ("statistic", "dataset", "detector", "wavelength_um", "release", "grouping_unit", "n_realizations",
                 "n_independent_units", "dependence_assumptions", "limitations", "stratum")


def _missing(v) -> bool:
    """True for None and for empty strings, lists, dicts and arrays (numpy-safe)."""
    if v is None:
        return True
    if isinstance(v, str):
        return v.strip() == ""
    try:
        return len(v) == 0
    except TypeError:
        return False


# True for a positive whole number that is not a boolean.
def _is_count(v) -> bool:
    return isinstance(v, (int, np.integer)) and not isinstance(v, (bool, np.bool_)) and v > 0


def validate_null_evidence(rec: dict, q: float = 0.05) -> dict:
    """Check a null-evidence record. Returns {"valid", "errors", "warnings", "resolves_q"}; nothing is raised.

    A null sample is a sample of one kind of data. The record must say which (statistic, dataset, detector,
    wavelength, release), the stratum it belongs to (detector, wavelength_bin, brightness_bin, pair_kind), what
    counts as an independent unit (an exposure, a visit, a field) and how many there are, and what is assumed about
    dependence. Measurements are NOT assumed independent: n_independent_units may not exceed n_realizations. Unit
    counts may be Python or numpy integers.
    """
    errors, warnings = [], []
    for k in NULL_REQUIRED:
        if k not in rec or _missing(rec[k]):
            errors.append(f"missing {k}")
    n, u = rec.get("n_realizations"), rec.get("n_independent_units")
    if not _is_count(n):
        errors.append("n_realizations must be a positive integer")
    if not _is_count(u):
        errors.append("n_independent_units must be a positive integer")
    if _is_count(n) and _is_count(u):
        if u > n:
            errors.append("n_independent_units cannot exceed n_realizations")
        elif u == n:
            warnings.append("every realization is its own independent unit: optimistic if any of them share an exposure, visit or field")
    if rec.get("grouping_unit") in ("measurement", "none"):
        warnings.append("measurements treated as independent: shared exposures make this optimistic")
    if "limitations" in rec and not _missing(rec["limitations"]) and not isinstance(rec["limitations"], (list, tuple)):
        errors.append("limitations must be a list of statements")
    st = rec.get("stratum")
    if not _missing(st):
        if not isinstance(st, dict):
            errors.append("stratum must be a mapping")
        else:
            absent = [k for k in STRATUM_KEYS if k not in st or _missing(st[k])]
            if absent:
                errors.append(f"stratum lacks {absent}")
    resolves = bool(not errors and 1.0 / (1.0 + int(u)) <= _check_level(q))
    if not errors and not resolves:
        warnings.append(f"{int(u)} independent units cannot resolve q = {q}: the smallest p-value is {1.0 / (1.0 + int(u)):.3g}")
    return {"valid": not errors, "errors": errors, "warnings": warnings, "resolves_q": resolves}


def stratum_mismatch(null_stratum: dict, candidate_stratum: dict) -> list[str]:
    """The stratum keys on which the control sample and the candidate differ (empty list: they match on all four)."""
    return [k for k in STRATUM_KEYS if null_stratum.get(k) != candidate_stratum.get(k)]


def p_value_record(p_numeric, null_evidence: dict | None, exchangeability_argument: str | None = None, q: float = 0.05,
                   candidate_stratum: dict | None = None, minimum_resolvable: float | None = None) -> dict:
    """Keep a number apart from the claim that it is a valid p-value.

    UNCALIBRATED_SCORE     no valid null evidence, or evidence that does not match the data or the candidate: the number ranks;
    NUMERICAL_ONLY         valid evidence but no stratum for the candidate, or no written exchangeability argument;
    BELOW_RESOLUTION       the number is smaller than the control sample can give: it is not a p-value;
    ASSUMPTIONS_STATED_UNVERIFIED   valid evidence, a stratum that matches on all of STRATUM_KEYS, and a written argument
                           of at least five words that the controls are exchangeable with the tested data. The argument is
                           stored; no code here verifies it, and the word VALID is deliberately not used.
    """
    if isinstance(p_numeric, (bool, np.bool_)) or p_numeric is None or not np.isfinite(p_numeric) or not 0.0 <= p_numeric <= 1.0:
        return {"numeric": None, "status": "INVALID", "reason": "not a finite number in [0, 1]"}
    if null_evidence is None:
        return {"numeric": float(p_numeric), "status": "UNCALIBRATED_SCORE", "reason": "no null evidence"}
    chk = validate_null_evidence(null_evidence, q)
    if not chk["valid"]:
        return {"numeric": float(p_numeric), "status": "UNCALIBRATED_SCORE", "reason": "null evidence is invalid: " + "; ".join(chk["errors"])}
    floor = minimum_resolvable if minimum_resolvable is not None else 1.0 / (1.0 + int(null_evidence["n_independent_units"]))
    base = {"numeric": float(p_numeric), "minimum_resolvable": floor, "below_resolution": bool(p_numeric < floor - 1e-15), "null_warnings": chk["warnings"]}
    if base["below_resolution"]:
        return {**base, "status": "BELOW_RESOLUTION", "reason": "smaller than 1 / (1 + independent units): not supported by the control sample"}
    if candidate_stratum is None:
        return {**base, "status": "NUMERICAL_ONLY", "reason": "no stratum was given for the candidate, so no comparison with the controls was made"}
    diff = stratum_mismatch(null_evidence["stratum"], candidate_stratum)
    if diff:
        return {**base, "status": "UNCALIBRATED_SCORE", "reason": f"the controls and the candidate differ in {diff}"}
    if not exchangeability_argument or len(exchangeability_argument.split()) < 5:
        return {**base, "status": "NUMERICAL_ONLY", "reason": "no written exchangeability argument of at least five words"}
    return {**base, "status": STATED, "exchangeability_argument": exchangeability_argument.strip(), "stratum_compared": True}


# ------------------------------------------------------------------------------- formal contracts

CONTRACTS = {
    "empirical_p": {
        "null_hypothesis": "the tested measurement was drawn from the same distribution as the control measurements (exchangeable with them)",
        "test_statistic": "|nominal significance| of the production compare()",
        "sampling_model": "p = (1 + #{control >= |t|}) / (1 + N), two-sided through the absolute value",
        "data_dependencies": "controls and tests may share exposures and visits; the independent unit is declared in the null evidence",
        "assumptions": ["exchangeability of controls and test under H0 (same detector, wavelength regime, brightness, pair type)",
                        "symmetric null for the signed statistic, or a two-sided alternative",
                        "N counts independent units, not measurements"],
        "guarantee": "P(p <= a) <= a for a in the support of p, for every a, if the assumptions hold",
        "fails_when": ["controls are a different population (blank sky for bright sources)", "dependent controls counted as independent",
                       "the statistic has an asymmetric null and the alternative is one-sided"]},
    "bonferroni": {
        "null_hypothesis": "every hypothesis of the family is true",
        "test_statistic": "the p-value of each hypothesis", "sampling_model": "any joint distribution of the p-values",
        "data_dependencies": "any", "assumptions": ["each p-value is valid under its own null: P(p <= a) <= a"],
        "guarantee": "FWER = P(at least one false rejection) <= alpha, at threshold alpha / m",
        "fails_when": ["any p-value is not valid", "the family is chosen after looking at the data"]},
    "holm": {
        "null_hypothesis": "every hypothesis of the family is true",
        "test_statistic": "the p-value of each hypothesis", "sampling_model": "any joint distribution of the p-values",
        "data_dependencies": "any", "assumptions": ["each p-value is valid under its own null"],
        "guarantee": "FWER <= alpha, uniformly more powerful than Bonferroni",
        "fails_when": ["any p-value is not valid", "the family is chosen after looking at the data"]},
    "benjamini_hochberg": {
        "null_hypothesis": "each hypothesis of the family; the guarantee is on the share of false rejections among rejections",
        "test_statistic": "the p-value of each hypothesis", "sampling_model": "independent p-values, or positive regression dependence (PRDS) on the true nulls",
        "data_dependencies": "must be independent or PRDS", "assumptions": ["each true-null p-value is valid", "independence or PRDS"],
        "guarantee": "FDR = E[false rejections / max(rejections, 1)] <= q * m0 / m <= q",
        "fails_when": ["p-values are not valid", "p-values are dependent in a way that is not PRDS (shared exposures, shared visits)", "the family is chosen after looking at the data"]},
    "benjamini_yekutieli": {
        "null_hypothesis": "each hypothesis of the family; the guarantee is on the share of false rejections among rejections",
        "test_statistic": "the p-value of each hypothesis", "sampling_model": "any joint distribution of the p-values",
        "data_dependencies": "any", "assumptions": ["each true-null p-value is valid"],
        "guarantee": "FDR <= q * m0 / m <= q at threshold q / sum(1/i)",
        "fails_when": ["p-values are not valid", "the family is chosen after looking at the data"]}}


def error_control_contract(procedure: str, *, family: str, n_hypotheses: int, level: float, p_value_status: str,
                           dependence_declared: str, family_fixed_in_advance: bool) -> dict:
    """The formal contract of a procedure, with what is verified here and what is not, and whether its guarantee applies.

    guarantee_applies is True only if every assumption the contract lists is checked as holding. p_value_status
    must be ASSUMPTIONS_STATED_UNVERIFIED (see p_value_record) for the p-values to count as valid, and that
    status is itself only as good as the written exchangeability argument. For BH the declared dependence must
    be "independent" or "prds"; anything else, including "shared_exposures", leaves the guarantee unsupported.
    """
    if procedure not in CONTRACTS:
        raise ValueError(f"unknown procedure {procedure!r}; known: {sorted(CONTRACTS)}")
    c = CONTRACTS[procedure]
    verified, failed = [], []
    if p_value_status == STATED:
        verified.append("p-values accepted as valid under the stated exchangeability argument (not independently verified)")
    else:
        failed.append(f"p-values are not established as valid (status {p_value_status})")
    if procedure == "benjamini_hochberg" and dependence_declared not in ("independent", "prds"):
        failed.append(f"dependence is {dependence_declared!r}, not independent or PRDS")
    if not family_fixed_in_advance:
        failed.append("the family was not fixed before the data were examined")
    else:
        verified.append("family fixed in advance")
    return {"procedure": procedure, **{k: c[k] for k in ("null_hypothesis", "test_statistic", "sampling_model", "data_dependencies",
                                                          "assumptions", "guarantee", "fails_when")},
            "family": family, "n_hypotheses": int(n_hypotheses), "level": level, "error_rate_controlled": "FWER" if procedure in ("bonferroni", "holm") else ("FDR" if procedure.startswith("benjamini") else "none"),
            "assumptions_accepted": verified, "assumptions_not_met_or_unverified": failed,
            "guarantee_applies_if_accepted_assumptions_hold": not failed,
            "assumptions_independently_verified": False,
            "note": ("A numerical decision is not a guarantee. The guarantee holds only if every listed assumption holds. Here the "
                     "assumptions are at most ACCEPTED on the author's written argument; no code verifies exchangeability, so "
                     "an applicable guarantee is conditional, never established.")}


# ------------------------------------------------------------------------------- categories

def reliability(*, null_report: dict | None, controls_passed: bool | None, n_flagged: int, n_independent_flagged: int,
                sign_consistent: bool, adjusted_p: float | None, p_status: str, q: float, catalogue_status: str,
                ambiguous_association: bool = False, artifact_indicators: bool = False) -> dict:
    """A rule-based category and the reasons for it. These are labels for triage, not probabilities.

    adjusted_p is the family-adjusted p-value (not the raw one). null_report must carry n_null_measurements,
    n_null_independent_units and n_tests (the size of the family); whether the null can resolve q for that family
    is computed HERE as 1 / (1 + units) <= q / n_tests, not taken from the caller.

    REJECTED         an artifact indicator or a failed negative control;
    UNCALIBRATED     there is no empirical null for this candidate's stratum;
    INCONCLUSIVE     a null exists but cannot decide: it does not resolve q for the family, the p-value is below its
                     resolution, the candidate has fewer than two independent flagged measurements, or the catalogue answer
                     failed (a failure is not a non-match). Negative controls that were not run are also INCONCLUSIVE;
    REQUIRES_REVIEW  the evidence is complete but flagged measurements have both signs (a real source may brighten and fade),
                     the adjusted p is above q, the p-value is not accepted (p_status), or the association is ambiguous;
    SUPPORTED_CANDIDATE   all of: p_status ASSUMPTIONS_STATED_UNVERIFIED, adjusted p <= q, the null resolves q for the family,
                     at least two independent flagged measurements, same sign, controls passed, catalogue complete, association
                     unambiguous. It is still only a candidate for human review, never a detection, and no code has verified
                     the exchangeability it rests on.
    Inputs are validated: q in (0, 1); adjusted_p None or in (0, 1]; n_independent_flagged <= n_flagged; controls_passed a
    bool or None. A candidate needs at least one flagged measurement; anything else raises ValueError.
    """
    q = _check_level(q)
    if n_flagged < 1:
        raise ValueError("not a candidate: no flagged measurement")
    if n_independent_flagged < 0 or n_independent_flagged > n_flagged:
        raise ValueError("n_independent_flagged must be between 0 and n_flagged")
    if adjusted_p is not None and not (np.isfinite(adjusted_p) and 0.0 < adjusted_p <= 1.0):
        raise ValueError("adjusted_p must be None or a number in (0, 1]: an empirical p-value is never zero")
    if controls_passed is not None and not isinstance(controls_passed, (bool, np.bool_)):
        raise TypeError("controls_passed must be True, False or None")
    controls_passed = None if controls_passed is None else bool(controls_passed)
    if artifact_indicators:
        return {"category": "REJECTED", "reasons": ["artifact indicator"]}
    if controls_passed is False:
        return {"category": "REJECTED", "reasons": ["negative control failed"]}
    if null_report is None or not null_report.get("n_null_measurements"):
        return {"category": "UNCALIBRATED", "reasons": ["no empirical null for this candidate's stratum"]}
    for k in ("n_null_independent_units", "n_tests"):
        if not _is_count(null_report.get(k)):
            raise ValueError(f"null_report lacks a positive integer {k}")
    reasons = []
    if (1.0 + int(null_report["n_null_independent_units"])) * q < int(null_report["n_tests"]) * (1.0 - BOUNDARY_TOLERANCE):   # 1/(1+u) <= q/m in multiplication form, as in the BH boundary fix
        reasons.append("the control sample cannot resolve the adjusted p-value for this family (independent units too few)")
    if p_status == "BELOW_RESOLUTION":
        reasons.append("the p-value is below the resolution of the control sample")
    if n_independent_flagged < 2:
        reasons.append("fewer than two independent flagged measurements")
    if controls_passed is not True:
        reasons.append("negative controls were not run")
    if catalogue_status != "complete":
        reasons.append(f"catalogue status is {catalogue_status!r}, not a completed query")
    if reasons:
        return {"category": "INCONCLUSIVE", "reasons": reasons}
    review = []
    if not sign_consistent:
        review.append("flagged measurements of both signs: a brightening that fades is possible, a human must look")
    if adjusted_p is None or adjusted_p > q:
        review.append("adjusted p above q")
    if p_status != STATED:
        review.append(f"p-value status is {p_status}: its assumptions are not even stated")
    if ambiguous_association:
        review.append("ambiguous source association")
    if review:
        return {"category": "REQUIRES_REVIEW", "reasons": review}
    return {"category": "SUPPORTED_CANDIDATE", "reasons": ["passes q on the control sample, family-adjusted; a candidate for human review, not a detection; exchangeability stated, not verified"]}


def assess_candidate(record: dict, *, null_evidence: dict | None, null_stats, null_groups, q: float = 0.05,
                     controls_passed: bool | None = None, catalogue_status: str = "not_run", ambiguous_association: bool = False,
                     artifact_indicators: bool = False, exchangeability_argument: str | None = None,
                     family_fixed_in_advance: bool = False, candidate_stratum: dict | None = None,
                     exclude_shared_null_groups: bool = True) -> dict:
    """A COPY of a discovery candidate record with a "reliability" block. Its measurements are not modified.

    The p-value is group-level (group_extreme_pvalues): the null group is the unit, and the candidate's statistic is the
    extreme over its own measurements, in its own direction (one-sided when the flagged measurements share a sign, two-sided
    otherwise). Because the direction was chosen after seeing the data, a one-sided test counts as 2 m hypotheses; a two-sided
    one as m. m is the record's n_tests_in_run, which must be given and must count every measured row of the run.

    null_groups is required and the unit counts come from the DATA passed, never from the evidence record; the record must
    agree with them (n_realizations, n_independent_units) or it is ignored and the p-value is only an UNCALIBRATED_SCORE.
    Null groups whose label appears on the candidate's own measurements are excluded (they share its exposures).
    """
    import copy
    q = _check_level(q)
    if null_groups is None:
        raise ValueError("null_groups is required: the independent unit of the null must be stated")
    n_rows = len(record.get("measurements", []))
    m = record.get("n_tests_in_run")
    if not _is_count(m):
        raise ValueError("the record must state n_tests_in_run, a positive integer counting every measured row of the run")
    m = int(m)
    if m < n_rows:
        raise ValueError(f"n_tests_in_run ({m}) is smaller than the candidate's own {n_rows} measurements")
    rec = copy.deepcopy(record)
    st = rec["statistic"]
    null = np.asarray(null_stats, float)
    groups = np.asarray(null_groups)
    if len(groups) != len(null):
        raise ValueError(f"null_groups has {len(groups)} labels for {len(null)} null values")
    cand_groups = {r.get("group") for r in rec["measurements"]} - {None}
    keep = ~np.isin(groups, list(cand_groups)) if exclude_shared_null_groups and cand_groups else np.ones(len(null), bool)
    ok = np.isfinite(null) & keep
    n_null, units = int(ok.sum()), len(set(groups[ok].tolist()))
    excluded_groups = sorted(set(groups[np.isfinite(null) & ~keep].tolist()))
    flagged = [r for r in rec["measurements"] if abs(r["significance"]) >= st["threshold"]]
    if not flagged:
        raise ValueError("not a candidate: no flagged measurement")
    z = np.array([r["significance"] for r in rec["measurements"]], float)
    if st["sign_consistent"]:
        side, family = ("upper", 2 * m) if flagged[0]["significance"] > 0 else ("lower", 2 * m)
        stat = float(np.nanmax(z) if side == "upper" else np.nanmax(-z))
    else:
        side, family, stat = "two", m, float(np.nanmax(np.abs(z)))
    evidence_problem = None
    if null_evidence is not None:
        if _is_count(null_evidence.get("n_realizations")) and int(null_evidence["n_realizations"]) != n_null:
            evidence_problem = f"null evidence says {int(null_evidence['n_realizations'])} realizations, the data passed have {n_null}"
        elif _is_count(null_evidence.get("n_independent_units")) and int(null_evidence["n_independent_units"]) != units:
            evidence_problem = f"null evidence says {int(null_evidence['n_independent_units'])} independent units, the data passed have {units}"
    if n_null:
        p = float(group_extreme_pvalues([stat], null[ok], groups[ok], side)[0])
        p_adj = min(1.0, p * family)
        null_report = {"n_null_measurements": n_null, "n_null_independent_units": units, "n_tests": family,
                       "smallest_p_the_sample_can_give": 1.0 / (1.0 + units), "resolves_adjusted_p_at_q": bool((1.0 + units) * q >= family * (1.0 - BOUNDARY_TOLERANCE)),
                       "null_groups_excluded_for_sharing_exposures": excluded_groups}
    else:
        p, p_adj, null_report = float("nan"), None, None
    usable_evidence = None if evidence_problem else null_evidence
    prec = p_value_record(p if n_null else None, usable_evidence, exchangeability_argument, q, candidate_stratum)
    if evidence_problem:
        prec = {**prec, "status": "UNCALIBRATED_SCORE", "reason": evidence_problem}
    verdict = reliability(null_report=null_report, controls_passed=controls_passed, n_flagged=len(flagged),
                          n_independent_flagged=min(st["n_independent_flagged"], len(flagged)), sign_consistent=st["sign_consistent"],
                          adjusted_p=p_adj, p_status=prec["status"], q=q, catalogue_status=catalogue_status,
                          ambiguous_association=ambiguous_association, artifact_indicators=artifact_indicators)
    ec = error_control_contract("bonferroni", family=f"all {m} measured rows of the run, in {'both directions' if side != 'two' else 'two-sided form'}",
                                n_hypotheses=family, level=q, p_value_status=prec["status"], dependence_declared="any",
                                family_fixed_in_advance=bool(family_fixed_in_advance))
    rec["reliability"] = {**verdict, "error_control": ec, "state_is_probability": False, "q": q, "n_tests_in_family": family,
                          "test": {"side": side, "statistic": "extreme over the place's measurements", "unit": "null group",
                                   "statistic_value": stat},
                          "empirical_p_numeric": None if not n_null else p, "empirical_p_bonferroni_adjusted": p_adj,
                          "p_value_record": prec, "null_report": null_report,
                          "note": "A category for triage. It is not a probability, and no category means a confirmed discovery."}
    return rec


# ------------------------------------------------------------------------------- family decision at place level (protocol v2)

ALPHA_PRIMARY = 0.05     # the declared level of the primary procedure; a smaller alpha is allowed, a larger one needs a new protocol version


# Checks the places, the controls and the settings of a family, and refuses anything outside the protocol.
def _validate_family(places, controls, alpha, snr_tolerance):
    if not 0.0 < alpha <= ALPHA_PRIMARY:
        raise ValueError(f"alpha must be in (0, {ALPHA_PRIMARY}]: a larger level needs a new protocol version")
    if not 0.0 < snr_tolerance <= DEFAULT_SNR_TOLERANCE:
        raise ValueError(f"snr_tolerance must be in (0, {DEFAULT_SNR_TOLERANCE}]: a wider stratum needs a new protocol version")
    ids = [p.get("id") for p in places]
    if any(i is None for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("every place needs a unique id (a place listed twice would be counted twice in the family)")
    cids = [c.get("id") for c in controls]
    if any(i is None for i in cids) or len(set(cids)) != len(cids):
        raise ValueError("every control place needs a unique id (one control listed many times would buy resolution)")
    if set(ids) & set(cids):
        raise ValueError("a control place may not also be a place of the family")
    for kind, group in (("place", places), ("control", controls)):
        for x in group:
            stat, snr = x.get("stat_abs"), x.get("snr")
            if not (isinstance(stat, (int, float, np.floating, np.integer)) and np.isfinite(stat) and stat >= 0):
                raise ValueError(f"{kind} {x.get('id')!r}: stat_abs must be a finite number >= 0 (a maximum of |z|)")
            if not (isinstance(snr, (int, float, np.floating, np.integer)) and np.isfinite(snr) and snr > 0):
                raise ValueError(f"{kind} {x.get('id')!r}: snr must be a finite number > 0")
            _pair_set(x.get("pair_ids", ()))


def assess_places(places: list[dict], controls: list[dict], *, alpha: float = 0.05, exchangeability_argument: str | None = None,
                  family_fixed_in_advance: bool = False, catalogue_status: str = "not_run", snr_tolerance: float = DEFAULT_SNR_TOLERANCE) -> dict:
    """Decide a whole family of places in one call: two-sided, place-level empirical p-values, Holm over ALL M places.

    places: one dict per detected place (M is len(places); every place counts in the family, calibrated or not), with
      id, stat_abs (max |z| over its pairs), snr, pair_ids, detector, wavelength_bin, n_flagged, n_independent_flagged,
      sign_consistent, controls_passed (bool or None), artifact_indicators (bool, optional), ambiguous_association (bool, optional).
    controls: one dict per control PLACE with stat_abs and the same matching keys (snr, pair_ids, detector, wavelength_bin).
    The test is two-sided only: the side is fixed in advance, so it is not chosen after the data and the family is not doubled.
    A place whose matched controls number fewer than required_controls(M, alpha) gets NO p-value (UNCALIBRATED, listed with
    the counts) and enters Holm as p = 1: the family size is kept, so the correction is not weakened by the places that
    could not be tested. Holm controls the family-wise error for any dependence between the p-values, provided each
    calibrated p-value is valid, which holds under exchangeability of the place with its matched controls: an assumption
    stated in exchangeability_argument, not verified here.
    """
    _check_level(alpha, "alpha")
    m = len(places)
    if m < 1:
        raise ValueError("a family needs at least one place")
    _validate_family(places, controls, alpha, snr_tolerance)
    need = required_controls(m, alpha)
    p = np.ones(m)
    info = []
    for i, pl in enumerate(places):
        mc = match_controls(pl, controls, snr_tolerance=snr_tolerance, min_controls=need)
        if mc["enough"]:
            p[i] = place_pvalue(pl["stat_abs"], [c["stat_abs"] for c in mc["controls"]])
        info.append(mc)
    reject = holm(p, alpha)
    holm_p = holm_adjusted(p)       # the category is decided on the Holm-adjusted value, so the text (Holm) and the code agree
    out = []
    for i, pl in enumerate(places):
        mc = info[i]
        calibrated = mc["enough"]
        adj_p = float(holm_p[i]) if calibrated else None
        pv = (p_value_record(float(p[i]), {"statistic": "max |z| over the place's pairs", "dataset": "control places of the same field and pair set",
                                           "detector": pl["detector"], "wavelength_um": pl["wavelength_bin"], "release": "as_measured",
                                           "grouping_unit": "control place", "n_realizations": len(mc["controls"]), "n_independent_units": len(mc["controls"]),
                                           "dependence_assumptions": "controls share exposures with the place and with each other; exchangeability is assumed, independence is not",
                                           "limitations": ["exchangeability stated, not verified"], "stratum": {"detector": pl["detector"], "wavelength_bin": pl["wavelength_bin"],
                                           "brightness_bin": f"S/N within {snr_tolerance:.0%}", "pair_kind": "comparison"}},
                           exchangeability_argument, alpha, candidate_stratum={"detector": pl["detector"], "wavelength_bin": pl["wavelength_bin"],
                                           "brightness_bin": f"S/N within {snr_tolerance:.0%}", "pair_kind": "comparison"})
              if calibrated else {"numeric": None, "status": "UNCALIBRATED_SCORE", "reason": "too few matched controls"})
        null_report = {"n_null_measurements": len(mc["controls"]), "n_null_independent_units": len(mc["controls"]), "n_tests": m} if calibrated else None
        if int(pl["n_flagged"]) < 1:
            rel = {"category": "INCONCLUSIVE", "reasons": ["no flagged pair: this place is not a candidate"]}
        else:
            rel = reliability(null_report=null_report, controls_passed=pl.get("controls_passed"), n_flagged=int(pl["n_flagged"]),
                              n_independent_flagged=min(int(pl["n_independent_flagged"]), int(pl["n_flagged"])), sign_consistent=bool(pl["sign_consistent"]),
                              adjusted_p=adj_p, p_status=pv["status"], q=alpha, catalogue_status=pl.get("catalogue_status", catalogue_status),
                              ambiguous_association=bool(pl.get("ambiguous_association")), artifact_indicators=bool(pl.get("artifact_indicators")))
        # Holm must also agree: a place cannot reach the top category if Holm did not reject its p-value.
        if rel["category"] == "SUPPORTED_CANDIDATE" and not bool(reject[i]):
            rel = {"category": "REQUIRES_REVIEW", "reasons": ["Holm over the family did not reject this place"]}
        out.append({"id": pl["id"], "p_value": None if not calibrated else float(p[i]), "holm_rejects": bool(reject[i]) if calibrated else False,
                    "matching": {k: mc[k] for k in ("counts", "min_controls", "status", "smallest_p_the_controls_can_give")},
                    "p_value_record": pv, "reliability": rel})
    contract = error_control_contract("holm", family=f"all {m} places of the field, two-sided", n_hypotheses=m, level=alpha,
                                      p_value_status=STATED if exchangeability_argument and len(exchangeability_argument.split()) >= 5 else "NUMERICAL_ONLY",
                                      dependence_declared="any", family_fixed_in_advance=bool(family_fixed_in_advance))
    if not contract["guarantee_applies_if_accepted_assumptions_hold"]:
        # A guarantee that does not apply (family not fixed in advance, or p-values not accepted) cannot support a candidate.
        for o in out:
            if o["reliability"]["category"] == "SUPPORTED_CANDIDATE":
                o["reliability"] = {"category": "REQUIRES_REVIEW", "reasons": ["the error-control guarantee does not apply: " + "; ".join(contract["assumptions_not_met_or_unverified"])]}
    return {"n_places": m, "alpha": alpha, "required_controls": need, "error_control": contract, "places": out,
            "note": "A category for triage; not a probability; no category is a detection."}
