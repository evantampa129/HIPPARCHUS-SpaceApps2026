"""The independent reviewer's failing examples for protocol v1, reproduced, and the place-level replacement.

Each test says what is mathematically true first (an exact statement, proved or enumerated) and uses simulation only
to show the failure of the old design or to check the new one. A simulation that passes is not a proof: the proof of
validity of place_pvalue is exchangeability (see its docstring); the tests below enumerate it for small K.
"""
import math
from fractions import Fraction
from itertools import permutations

import numpy as np
import pytest
from hipparchus import falsealarm as F

N_PAIRS = 84          # pairs of the reviewer's example place (hc-8df9b490a668)


# The statistic of one place: the largest absolute value among its pair statistics.
def _place_extreme(rng, n=N_PAIRS, scale=1.0):
    return float(np.abs(rng.normal(0, scale, n)).max())


# Share of p-values at or below x, that is the observed false-alarm rate at level x.
def _p_le(p, x=0.05):
    return float(np.mean(np.asarray(p) <= x))


# --- the visit-group null is not exchangeable with a whole place --------------------------------------------------

@pytest.mark.parametrize("sizes,expect", [([5] * 40, "anti_conservative"), ([84] * 40, "about_right"), ([400] * 40, "too_conservative")])
def test_v1_group_level_p_is_invalid_for_a_place_statistic_and_place_level_p_is_valid(sizes, expect):
    rng = np.random.default_rng(101)
    trials, old, new = 1200, [], []
    for _ in range(trials):
        null = np.concatenate([rng.normal(0, 1, n) for n in sizes])
        groups = np.repeat(np.arange(len(sizes)), sizes)
        t = _place_extreme(rng)
        old.append(F.group_extreme_pvalues([t], null, groups, "two")[0])
        controls = [_place_extreme(rng) for _ in range(39)]                # 39 control PLACES with the same 84 pairs
        new.append(F.place_pvalue(t, controls))
    rate_old, rate_new = _p_le(old), _p_le(new)
    if expect == "anti_conservative":
        assert rate_old > 0.3                      # the reviewer's 0.51: far above the nominal 0.05
    elif expect == "too_conservative":
        assert rate_old < 0.03                     # the reviewer's 0.013: valid but nearly powerless
    assert rate_new <= 0.05 + 3 * math.sqrt(0.05 * 0.95 / trials)       # place-level: at most the level (exactly 2/40 = 0.05 in expectation)


def test_place_pvalue_is_exactly_uniform_on_ranks_for_small_k_by_enumeration():
    """Exchangeability proof by enumeration: all (K+1)! orderings of K+1 distinct extremes are equally likely; the p-value is a function of the rank only."""
    for k in (1, 2, 3, 4):
        counts = {}
        for perm in permutations(range(k + 1)):
            test, controls = perm[0], list(perm[1:])
            p = F.place_pvalue(float(test), [float(c) for c in controls])
            counts[Fraction(p).limit_denominator(100)] = counts.get(Fraction(p).limit_denominator(100), 0) + 1
        assert set(counts) == {Fraction(j, k + 1) for j in range(1, k + 2)}
        assert len(set(counts.values())) == 1                                 # every value of p has probability exactly 1 / (K + 1)


def test_ties_count_against_the_test_statistic_and_non_finite_controls_are_refused():
    assert F.place_pvalue(3.0, [3.0, 1.0]) == pytest.approx(2 / 3)           # a tie is >=, so it counts
    assert np.isnan(F.place_pvalue(float("nan"), [1.0, 2.0]))
    for bad in ([], [np.nan, 1.0], [np.inf], [[1.0, 2.0]]):
        with pytest.raises(ValueError):
            F.place_pvalue(1.0, bad)


# --- S/N matching ------------------------------------------------------------------------------------------------

def _scale_of_snr(snr, floor=0.02):
    """Nominal-z spread when each exposure carries a 2% systematic that the formal error omits: sqrt(1 + (floor * S/N)^2)."""
    return math.sqrt(1.0 + (floor * snr) ** 2)


@pytest.mark.parametrize("control_snr,candidate_snr,anti", [(140, 140, False), (100, 140, True), (70, 140, True)])
def test_v1_factor_of_two_sn_matching_is_anti_conservative_and_the_tight_stratum_removes_it(control_snr, candidate_snr, anti):
    rng = np.random.default_rng(202)
    trials, hits = 1500, []
    for _ in range(trials):
        controls = [_place_extreme(rng, scale=_scale_of_snr(control_snr)) for _ in range(39)]
        hits.append(F.place_pvalue(_place_extreme(rng, scale=_scale_of_snr(candidate_snr)), controls))
    rate = _p_le(hits)
    if anti:
        assert rate > 0.4           # the candidate has the larger noise scale than its controls: the review's 0.72 and 0.985 (here about 0.5 and 0.97)
    else:
        assert rate == pytest.approx(0.05, abs=0.02)


@pytest.mark.parametrize("control_snr,candidate_snr", [(100, 140), (70, 140)])
def test_match_controls_refuses_the_controls_whose_snr_stratum_is_the_failure_above(control_snr, candidate_snr):
    cand = {"snr": float(candidate_snr), "pair_ids": ("p1",), "detector": "D1", "wavelength_bin": "b"}
    ctrl = [{"snr": float(control_snr), "pair_ids": ("p1",), "detector": "D1", "wavelength_bin": "b", "stat_abs": 1.0} for _ in range(39)]
    m = F.match_controls(cand, ctrl, min_controls=19)
    assert m["status"] == "UNCALIBRATED_TOO_FEW_CONTROLS" and m["counts"]["snr_outside_stratum"] == 39 and m["controls"] == []


# A control place with the fields the control matcher compares.
def _ctrl(snr=100.0, pair_ids=("a", "b"), det="D1", band="1.0", stat=1.0):
    return {"snr": snr, "pair_ids": pair_ids, "detector": det, "wavelength_bin": band, "stat_abs": stat}


def test_match_controls_enforces_pair_set_detector_band_and_a_relative_snr_stratum_without_relaxing():
    cand = {"snr": 100.0, "pair_ids": ("a", "b"), "detector": "D1", "wavelength_bin": "1.0"}
    controls = [_ctrl(100), _ctrl(114.9), _ctrl(115.0), _ctrl(115.1), _ctrl(85.0), _ctrl(84.9), _ctrl(100, pair_ids=("a", "c")), _ctrl(100, det="D4"), _ctrl(100, band="2.0"),
                _ctrl(float("nan"))]
    m = F.match_controls(cand, controls, min_controls=3)
    assert m["counts"] == {"offered": 10, "different_pair_set": 1, "different_detector_or_band": 2, "snr_outside_stratum": 3, "kept": 4}   # 115.0 and 85.0 are on the edge: kept; nan is refused
    assert m["enough"] and m["status"] == "MATCHED" and m["smallest_p_the_controls_can_give"] == pytest.approx(1 / 5)
    few = F.match_controls(cand, controls, min_controls=5)
    assert few["status"] == "UNCALIBRATED_TOO_FEW_CONTROLS" and len(few["controls"]) == 4          # no relaxing to reach the minimum
    for bad in (0, -1, True, 2.5):
        with pytest.raises(ValueError):
            F.match_controls(cand, controls, min_controls=bad)
    for tol in (0.0, 1.0, -0.1):
        with pytest.raises(ValueError):
            F.match_controls(cand, controls, snr_tolerance=tol, min_controls=3)
    with pytest.raises(ValueError, match="lacks pair_ids"):
        F.match_controls({"snr": 1.0, "detector": "D1", "wavelength_bin": "1.0"}, controls, min_controls=3)


# --- shared exposures --------------------------------------------------------------------------------------------

def test_shared_exposures_are_harmless_to_place_level_p_because_exchangeability_not_independence_is_needed():
    """Candidate and controls share every exposure (identical pair set), so a common exposure factor hits all of them alike."""
    rng = np.random.default_rng(303)
    trials, hits = 1500, []
    for _ in range(trials):
        exposure_effect = rng.normal(0, 1.5, N_PAIRS)                       # shared by candidate and all controls: the same 84 pairs
        # One simulated place whose pair statistics share a common exposure effect.
        def place():
            return float(np.abs(exposure_effect * 0.9 + rng.normal(0, 0.436, N_PAIRS)).max())    # within-place correlation about 0.9 across places
        hits.append(F.place_pvalue(place(), [place() for _ in range(39)]))
    assert _p_le(hits) <= 0.05 + 3 * math.sqrt(0.05 * 0.95 / trials)


def test_the_measurement_level_group_floor_is_not_a_dependence_correction():
    """The reviewer's number: within-group correlation 0.9, 16 visit groups; the floor 1/(1+16) = 0.0588 does not make p <= 0.06 rare enough."""
    rng = np.random.default_rng(304)
    trials, hits = 4000, []
    for _ in range(trials):
        g = 16
        shared = rng.normal(0, 1, g)                                          # one shared effect per visit group
        null = np.concatenate([shared[i] * math.sqrt(0.9) + rng.normal(0, math.sqrt(0.1), 25) for i in range(g)])
        test = rng.normal(0, 1)                                              # one new measurement from its own group
        hits.append(F.empirical_pvalues([test], null, np.repeat(np.arange(g), 25))[0])
    assert _p_le(hits, 0.06) > 0.065                                   # above the nominal level: the floor repairs the resolution, not the validity


# --- the number of controls ---------------------------------------------------------------------------------------

def test_required_controls_is_the_exact_ceiling_and_counts_places_not_visits():
    assert F.required_controls(50, 0.05) == 999 and F.required_controls(1, 0.05) == 19 and F.required_controls(14, 0.05) == 279
    for m in range(1, 300):
        for a in (Fraction(1, 20), Fraction(1, 100), Fraction(1, 10)):
            k = F.required_controls(m, float(a))
            assert Fraction(1, 1 + k) <= a / m                                # sufficient
            assert k == 0 or Fraction(1, k) > a / m                           # and k - 1 is not (k is minimal)
    for bad in ((0, 0.05), (5, 0.0), (5, 1.0)):
        with pytest.raises(ValueError):
            F.required_controls(*bad)


# --- protocol v2 family decision -----------------------------------------------------------------------------------------

ARG = "controls are isolated stars of the same field measured in the identical pair set"


# A candidate place record with the fields the family decision reads; keyword arguments replace single fields.
def _place(i, stat, snr=100.0, **kw):
    base = {"id": f"p{i}", "stat_abs": stat, "snr": snr, "pair_ids": ("a-b", "a-c"), "detector": "D1", "wavelength_bin": "1.0", "n_flagged": 3,
            "n_independent_flagged": 2, "sign_consistent": True, "controls_passed": True}
    return {**base, **kw}


# k control places with the same pair set, detector and band as the candidate place.
def _controls(k, rng, snr=100.0):
    return [{"id": f"c{i}", "stat_abs": _place_extreme(rng, n=20), "snr": snr, "pair_ids": ("a-b", "a-c"), "detector": "D1", "wavelength_bin": "1.0"} for i in range(k)]


def test_family_decision_supports_a_strong_place_only_with_enough_matched_controls_and_every_other_condition():
    rng = np.random.default_rng(11)
    places = [_place(0, 12.0), _place(1, 2.0), _place(2, 2.5)]
    need = F.required_controls(3, 0.05)
    assert need == 59
    kw = dict(exchangeability_argument=ARG, family_fixed_in_advance=True, catalogue_status="complete")
    ok = F.assess_places(places, _controls(need, rng), **kw)
    assert ok["required_controls"] == 59 and ok["places"][0]["p_value"] == pytest.approx(1 / 60)
    assert ok["places"][0]["holm_rejects"] is True and ok["places"][0]["reliability"]["category"] == "SUPPORTED_CANDIDATE"
    assert ok["places"][1]["reliability"]["category"] != "SUPPORTED_CANDIDATE" and ok["error_control"]["procedure"] == "holm"
    assert ok["error_control"]["guarantee_applies_if_accepted_assumptions_hold"] is True and ok["error_control"]["assumptions_independently_verified"] is False
    few = F.assess_places(places, _controls(need - 1, np.random.default_rng(11)), **kw)               # one control short: no p-value at all
    assert few["places"][0]["p_value"] is None and few["places"][0]["reliability"]["category"] == "UNCALIBRATED"
    assert few["places"][0]["matching"]["status"] == "UNCALIBRATED_TOO_FEW_CONTROLS" and not any(p["holm_rejects"] for p in few["places"])
    off = F.assess_places(places, _controls(need, np.random.default_rng(11), snr=70.0), **kw)           # controls at another S/N: refused, not relaxed
    assert off["places"][0]["matching"]["counts"]["snr_outside_stratum"] == need and off["places"][0]["reliability"]["category"] == "UNCALIBRATED"
    for change, not_supported in (({"controls_passed": None}, True), ({"n_independent_flagged": 1}, True), ({"sign_consistent": False}, True),
                                  ({"artifact_indicators": True}, True), ({"ambiguous_association": True}, True)):
        got = F.assess_places([_place(0, 12.0, **change), _place(1, 2.0), _place(2, 2.5)], _controls(need, np.random.default_rng(11)), **kw)
        assert (got["places"][0]["reliability"]["category"] != "SUPPORTED_CANDIDATE") is not_supported, change
    no_arg = F.assess_places(places, _controls(need, np.random.default_rng(11)), family_fixed_in_advance=True, catalogue_status="complete")
    assert no_arg["places"][0]["reliability"]["category"] != "SUPPORTED_CANDIDATE"
    with pytest.raises(ValueError):
        F.assess_places([], [], alpha=0.05)


def test_family_decision_keeps_the_family_size_when_places_cannot_be_tested():
    """One calibrated place among 10: Holm still divides by 10, because the 9 untestable places are hypotheses of the family."""
    rng = np.random.default_rng(12)
    need = F.required_controls(10, 0.05)                                  # 199
    places = [_place(0, 9.0)] + [_place(i, 2.0, snr=500.0) for i in range(1, 10)]    # nine places have no matched controls
    out = F.assess_places(places, _controls(need, rng, 100.0), exchangeability_argument=ARG, family_fixed_in_advance=True, catalogue_status="complete")
    assert out["places"][0]["p_value"] == pytest.approx(1 / (need + 1)) and out["places"][0]["holm_rejects"] is True   # 1/200 * 10 = 0.05, the exact boundary
    smaller = F.assess_places(places[:1], _controls(need, np.random.default_rng(12), 100.0), exchangeability_argument=ARG)
    assert smaller["required_controls"] == 19 < out["required_controls"] == 199


def test_family_wise_error_of_the_place_level_holm_decision_stays_within_alpha_under_the_global_null():
    """Exact statement: with valid p-values Holm's FWER <= alpha for any dependence. Simulation below only checks the implementation."""
    rng = np.random.default_rng(13)
    m, trials, any_rejection = 5, 700, 0
    need = F.required_controls(m, 0.05)
    for _ in range(trials):
        controls = _controls(need, rng)
        places = [_place(i, _place_extreme(rng, n=20)) for i in range(m)]
        res = F.assess_places(places, controls, exchangeability_argument=ARG, family_fixed_in_advance=True)
        any_rejection += any(p["holm_rejects"] for p in res["places"])
    assert any_rejection / trials <= 0.05 + 3 * math.sqrt(0.05 * 0.95 / trials)


# --- the reviewer's bypasses of assess_places (second review of protocol v2), each a regression case ---------------------------

# A family of places (the first one strong) together with exactly the number of controls the rule requires, unless k is given.
def _family(rng, n_places=3, k=None, **place_kw):
    need = F.required_controls(n_places, 0.05)
    k = need if k is None else k
    places = [_place(0, 12.0, **place_kw)] + [_place(i, 2.0) for i in range(1, n_places)]
    return places, _controls(k, rng)


KW = dict(exchangeability_argument=ARG, family_fixed_in_advance=True, catalogue_status="complete")


def test_one_control_listed_many_times_cannot_buy_resolution():
    places, controls = _family(np.random.default_rng(21), k=1)
    with pytest.raises(ValueError, match="unique id"):
        F.assess_places(places, controls * 59, **KW)                      # the reviewer's case 2: one control 59 times gave p = 1/60 and SUPPORTED
    no_id = [{k: v for k, v in c.items() if k != "id"} for c in controls]
    with pytest.raises(ValueError, match="unique id"):
        F.assess_places(places, no_id, **KW)


def test_family_places_cannot_be_their_own_controls_and_a_place_cannot_be_listed_twice():
    places, controls = _family(np.random.default_rng(22))
    reuse = [{**p, "id": p["id"]} for p in places] + controls
    with pytest.raises(ValueError, match="may not also be a place"):
        F.assess_places(places, reuse, **KW)
    with pytest.raises(ValueError, match="unique id"):
        F.assess_places(places + [places[0]], controls, **KW)


def test_invalid_numbers_are_refused_not_silently_accepted():
    rng = np.random.default_rng(23)
    for mod in ({"stat_abs": -1.0}, {"stat_abs": float("nan")}, {"stat_abs": float("inf")}, {"snr": 0.0}, {"snr": -3.0}, {"snr": float("nan")}, {"pair_ids": ()}, {"pair_ids": ("a", "a")}):
        places, controls = _family(rng)
        with pytest.raises(ValueError):
            F.assess_places([{**places[0], **mod}] + places[1:], controls, **KW)
        with pytest.raises(ValueError):
            F.assess_places(places, [{**controls[0], **mod}] + controls[1:], **KW)


def test_the_level_and_the_stratum_cannot_be_widened_by_the_caller():
    places, controls = _family(np.random.default_rng(24), k=5)
    with pytest.raises(ValueError, match="alpha"):
        F.assess_places(places, controls, alpha=0.5, **KW)                # the reviewer's case 8
    wide = [{**c, "snr": 1.5} for c in controls]
    with pytest.raises(ValueError, match="snr_tolerance"):
        F.assess_places([{**places[0], "snr": 100.0}], wide, snr_tolerance=0.99, **KW)    # the reviewer's case 9


def test_pair_set_order_does_not_matter_and_a_guarantee_that_does_not_apply_blocks_support():
    rng = np.random.default_rng(25)
    places, controls = _family(rng)
    flipped = [{**c, "pair_ids": ("a-c", "a-b")} for c in controls]
    out = F.assess_places(places, flipped, **KW)
    assert out["places"][0]["matching"]["status"] == "MATCHED" and out["places"][0]["reliability"]["category"] == "SUPPORTED_CANDIDATE"
    open_family = F.assess_places(places, controls, exchangeability_argument=ARG, family_fixed_in_advance=False, catalogue_status="complete")
    assert open_family["error_control"]["guarantee_applies_if_accepted_assumptions_hold"] is False
    assert all(p["reliability"]["category"] != "SUPPORTED_CANDIDATE" for p in open_family["places"])     # the reviewer's case 6


def test_the_category_is_decided_on_the_holm_adjusted_value_not_on_bonferroni():
    """Reviewer H6: M = 3, K = 119: the best place has p = 1/120 and Holm adjusts it by 3 (0.025); the others stay above alpha."""
    from hipparchus.falsealarm import holm, holm_adjusted
    p = np.array([0.025, 0.04, 0.5])
    assert holm_adjusted(p).tolist() == pytest.approx([0.075, 0.08, 0.5])
    for _ in range(300):                                                       # the adjusted value agrees with the decision rule of holm()
        q = np.random.default_rng(_).uniform(0, 0.2, 8)
        assert (holm_adjusted(q) <= 0.05).tolist() == holm(q, 0.05).tolist()
    rng = np.random.default_rng(26)
    places = [_place(0, 12.0), _place(1, 12.0), _place(2, 1.0)]               # two strong places, 119 controls: K+1 = 120
    out = F.assess_places(places, _controls(119, rng), **KW)
    ps = [o["p_value"] for o in out["places"]]
    assert ps[0] == ps[1] == pytest.approx(1 / 120)
    assert [o["holm_rejects"] for o in out["places"]][:2] == [True, True]      # Holm: 2/120 and then 1/120 against 0.05/2 and 0.05/1
    assert all(o["reliability"]["category"] == "SUPPORTED_CANDIDATE" for o in out["places"][:2])


def test_a_place_with_no_flagged_pair_is_not_a_candidate_and_the_catalogue_status_is_per_place():
    rng = np.random.default_rng(27)
    places, controls = _family(rng)
    out = F.assess_places([{**places[0], "n_flagged": 0, "n_independent_flagged": 0}] + places[1:], controls, **KW)
    assert out["places"][0]["reliability"]["category"] == "INCONCLUSIVE" and "not a candidate" in out["places"][0]["reliability"]["reasons"][0]
    mixed = F.assess_places([{**places[0], "catalogue_status": "failed"}] + places[1:], controls, **KW)
    assert mixed["places"][0]["reliability"]["category"] == "INCONCLUSIVE"


def test_vectorised_place_pvalues_equal_the_scalar_function_including_ties_and_nan():
    rng = np.random.default_rng(31)
    controls = np.round(rng.normal(0, 1, 200), 1)                           # rounding creates ties
    tests = np.concatenate([np.round(rng.normal(0, 2, 300), 1), [np.nan]])
    vec = F.place_pvalues(tests, controls)
    ref = np.array([F.place_pvalue(v, controls) for v in tests])
    assert np.array_equal(vec[:-1], ref[:-1]) and np.isnan(vec[-1]) and np.isnan(ref[-1])
    with pytest.raises(ValueError):
        F.place_pvalues([1.0], [])
