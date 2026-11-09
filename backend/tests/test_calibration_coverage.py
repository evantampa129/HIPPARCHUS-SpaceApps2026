"""Split and independence logic of the coverage survey, on synthetic stars (no network)."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("survey", ROOT / "backend" / "scripts" / "survey_calibration_coverage.py")
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)


# Make one star record with its exposure ids.
def star(ra, dec, exps):
    return {"ra": ra, "dec": dec, "exposures": exps}


def test_separation_reference_values():
    assert abs(sv.sep_deg((0, 0), (1, 0)) - 1.0) < 1e-9
    assert abs(sv.sep_deg((10, 89.5), (190, 89.5)) - 1.0) < 1e-6  # across the pole
    assert sv.sep_deg((5, 5), (5, 5)) == 0.0


def test_visits_group_by_half_day():
    assert sv.visits([]) == 0
    assert sv.visits([1.0, 1.1, 1.2, 3.0, 3.1, 9.0]) == 3


def test_shared_exposure_conflicts_even_when_far_apart():
    s = {"a": star(0, 0, ["e1", "e2"]), "b": star(50, 0, ["e2", "e3"]), "c": star(100, 0, ["e9"])}
    c = sv.conflicts(s)
    assert list(c) == [("a", "b")] and c[("a", "b")]["shared_exposures"] == ["e2"]


def test_close_stars_conflict_without_shared_exposures():
    s = {"a": star(10, 0, ["e1"]), "b": star(10.5, 0, ["e2"]), "c": star(12, 0, ["e3"])}
    assert list(sv.conflicts(s)) == [("a", "b")]


def test_groups_are_transitive():
    s = {"a": star(0, 0, ["x"]), "b": star(40, 0, ["x", "y"]), "c": star(80, 0, ["y"]), "d": star(120, 0, ["z"])}
    assert sv.groups(s, sv.conflicts(s)) == [["a", "b", "c"], ["d"]]


# Make n stars spaced 5 degrees apart, each with its own twelve exposures.
def _field(prefix, n, ra0):
    # n stars one degree apart-ish would conflict; we space them 5 deg and give each its own exposures
    return {f"{prefix}{i}": star(ra0 + 5 * i, 0, [f"{prefix}{i}_e{j}" for j in range(12)]) for i in range(n)}


def test_split_found_and_independent():
    s = _field("f", 6, 0) | _field("h", 5, 200)
    split = sv.propose_split(s)
    assert split and len(split["holdout"]) >= 5 and len(split["fit"]) >= 5
    chk = sv.cross_check(s, split["fit"], split["holdout"])
    assert chk["independent"] and chk["shared_exposures"] == []


def test_one_shared_field_gives_no_split():
    # ten stars that all share an exposure form one group: no independent fit/holdout exists
    s = {f"g{i}": star(10 * i, 0, ["common"] + [f"g{i}_{j}" for j in range(10)]) for i in range(10)}
    assert sv.propose_split(s) is None


def test_groups_stay_whole_and_too_few_holdout_fails():
    big = {f"g{i}": star(10 * i, 0, ["common"] + [f"g{i}_{j}" for j in range(10)]) for i in range(8)}
    assert sv.propose_split(big | _field("h", 4, 300)) is None  # only 4 independent stars left
    split = sv.propose_split(big | _field("h", 5, 300))
    # the two sides are interchangeable; what matters is that the big group is not cut
    assert {tuple(split["fit"]), tuple(split["holdout"])} == {tuple(sorted(big)), tuple(sorted(_field("h", 5, 300)))}


def test_cross_check_flags_a_bad_split():
    s = {"a": star(0, 0, ["e1"]), "b": star(0.4, 0, ["e2"]), "c": star(80, 0, ["e1"])}
    assert not sv.cross_check(s, ["a"], ["b"])["independent"]  # 0.4 deg apart
    assert sv.cross_check(s, ["a"], ["c"])["shared_exposures"] == ["e1"]


# ---- the subset-sum split against exhaustive search and an independent reference -------------

import random
import time

import numpy as np
import pytest


# Make groups of exposure ids with the given sizes.
def _groups(sizes):
    return [[f"g{i}_{k}" for k in range(n)] for i, n in enumerate(sizes)]


def _brute_best_min(sizes, min_fit, min_hold):
    """Best min(fit, holdout) over every subset of whole groups, or None."""
    total, best = sum(sizes), None
    for mask in range(1, 2 ** len(sizes) - 1):
        h = sum(n for i, n in enumerate(sizes) if mask >> i & 1)
        if h < min_hold or total - h < min_fit:
            continue
        k = min(h, total - h)
        best = k if best is None or k > best else best
    return best


def _reference_best_min(sizes, min_fit, min_hold):
    """Independent reference: a boolean subset-sum table over star counts."""
    total = sum(sizes)
    ok = np.zeros(total + 1, bool)
    ok[0] = True
    for n in sizes:
        ok[n:] = ok[n:] | ok[:total + 1 - n].copy()
    cand = [min(h, total - h) for h in range(total + 1) if ok[h] and h >= min_hold and total - h >= min_fit]
    return max(cand) if cand else None


# Check that a fit/holdout split keeps whole groups together and meets both minimum sizes.
def _check_partition(r, gs, min_fit, min_hold):
    fit, hold = set(r["fit"]), set(r["holdout"])
    assert not fit & hold and fit | hold == {s for g in gs for s in g}
    assert len(fit) >= min_fit and len(hold) >= min_hold
    for g in gs:  # whole groups: no group is cut between the two sides
        assert set(g) <= fit or set(g) <= hold


def test_subset_sum_matches_exhaustive_search_on_random_small_cases():
    rnd = random.Random(7)
    for _ in range(1500):
        n = rnd.randint(2, 11)
        sizes = [rnd.choice([1, 1, 1, 2, 3, 5, 8]) for _ in range(n)]
        mf, mh = rnd.randint(1, 6), rnd.randint(1, 6)
        gs = _groups(sizes)
        r = sv._split_by_subset_sum(gs, mf, mh)
        best = _brute_best_min(sizes, mf, mh)
        assert (r is None) == (best is None), (sizes, mf, mh)
        if r:
            _check_partition(r, gs, mf, mh)
            assert min(len(r["fit"]), len(r["holdout"])) == best, (sizes, mf, mh)


def test_subset_sum_matches_independent_reference_on_many_groups():
    rnd = random.Random(11)
    for _ in range(200):
        sizes = [rnd.randint(1, 9) for _ in range(rnd.randint(20, 120))]
        gs = _groups(sizes)
        r = sv._split_by_subset_sum(gs, 5, 5)
        best = _reference_best_min(sizes, 5, 5)
        assert (r is None) == (best is None)
        if r:
            _check_partition(r, gs, 5, 5)
            assert min(len(r["fit"]), len(r["holdout"])) == best


@pytest.mark.parametrize("sizes,expected", [
    ([1] * 39, 19),              # the size of the first full survey: 2**39 subsets by brute force
    ([3] * 13, 18),              # odd number of equal blocks cannot be split evenly
    ([20, 1, 1, 1, 1, 1, 1], 6),  # one big group fixes the large side
    ([7, 7, 7, 1, 1], 9),        # 7 + 1 + 1 against 7 + 7; checked by brute force and the reference below
])
def test_subset_sum_adversarial_cases(sizes, expected):
    gs = _groups(sizes)
    r = sv._split_by_subset_sum(gs, 5, 5)
    _check_partition(r, gs, 5, 5)
    assert min(len(r["fit"]), len(r["holdout"])) == expected == _reference_best_min(sizes, 5, 5)


def test_subset_sum_infeasible_cases_return_none():
    assert sv._split_by_subset_sum(_groups([30]), 5, 5) is None            # a single group cannot be cut
    assert sv._split_by_subset_sum(_groups([9, 1]), 5, 5) is None          # one side would have 1 star
    assert sv._split_by_subset_sum(_groups([4, 4]), 5, 5) is None          # neither side reaches 5


def test_subset_sum_is_deterministic_and_fast_for_many_groups():
    gs = _groups([1] * 39)
    t0 = time.perf_counter()
    a = sv._split_by_subset_sum(gs, 5, 5)
    elapsed = time.perf_counter() - t0
    assert a == sv._split_by_subset_sum([list(g) for g in gs], 5, 5)
    assert elapsed < 5.0  # about a millisecond in practice; a loose guard, the exhaustive loop would not finish at all
    big = _groups([random.Random(3).randint(1, 4) for _ in range(500)])
    t0 = time.perf_counter()
    assert sv._split_by_subset_sum(big, 5, 5) is not None
    assert time.perf_counter() - t0 < 20.0


def test_propose_split_uses_subset_sum_beyond_the_brute_force_limit():
    # 20 mutually independent stars: more than BRUTE_FORCE_MAX_GROUPS groups, so the subset-sum path runs
    s = {f"s{i}": star(10 * i, 5, [f"e{i}_{j}" for j in range(10)]) for i in range(20)}
    r = sv.propose_split(s)
    assert r and len(r["fit"]) == 10 and len(r["holdout"]) == 10
    chk = sv.cross_check(s, r["fit"], r["holdout"])
    assert chk["independent"] and chk["shared_exposures"] == []


def test_equal_balance_goes_to_the_smaller_holdout_for_any_group_count():
    # sizes 3, 3, 5: a holdout of 5 against a fit of 6 and the reverse balance equally; rule 4 picks the smaller holdout
    r = sv.propose_split({f"a{i}": star(10 * i, 0, [f"e{i}_{j}" for j in range(10)]) for i in range(3)}, min_fit=1, min_holdout=1)
    assert len(r["holdout"]) <= len(r["fit"])
    r2 = sv._split_by_subset_sum(_groups([3, 3, 5]), 1, 1)
    assert (len(r2["holdout"]), len(r2["fit"])) == (5, 6)
    # the same answer with the groups in another order (the assignment of groups may differ, the counts may not)
    r3 = sv._split_by_subset_sum(_groups([5, 3, 3]), 1, 1)
    assert (len(r3["holdout"]), len(r3["fit"])) == (5, 6)


def _run_survey(monkeypatch, tmp_path, answers, coverage_ids, dev=frozenset()):
    """Run main() with stubbed resolver, archive and development exposures; returns the written JSON."""
    import json as _json
    monkeypatch.setattr(sv, "CANDIDATES", list(answers))
    monkeypatch.setattr(sv, "resolve_cached", lambda name: dict(answers[name]))
    monkeypatch.setattr(sv, "used_objects", lambda: (set(), []))
    monkeypatch.setattr(sv, "development_exposures", lambda: (set(dev), {"n_exposures": len(dev), "available": bool(dev)}))
    monkeypatch.setattr(sv, "coverage", lambda ra, dec: {"archive_status": "live", "errors": [], "per_detector": {},
                                                          "d1_exposure_ids": list(coverage_ids[(ra, dec)])})
    out = tmp_path / "out.json"
    monkeypatch.setattr(sv.sys, "argv", ["survey", "--out", str(out)])
    sv.main()
    return _json.loads(out.read_text())


# Make an "ok" name-lookup answer.
def _ok(ra, dec, name):
    return {"status": "ok", "simbad_name": name, "ra": ra, "dec": dec}


def test_two_names_for_one_star_count_once(monkeypatch, tmp_path):
    ids = {(10.0, 5.0): [f"a{i}" for i in range(12)], (10.00001, 5.0): [f"a{i}" for i in range(12)], (80.0, 5.0): [f"c{i}" for i in range(12)]}
    ans = {"LDS 749B": _ok(10.0, 5.0, "LAWD 87"), "LAWD 87": _ok(10.00001, 5.0, "LAWD 87"), "Other": _ok(80.0, 5.0, "Other")}
    r = _run_survey(monkeypatch, tmp_path, ans, ids)
    st = {k: v["status"] for k, v in r["candidates"].items()}
    assert st == {"lds_749b": "usable", "lawd_87": "duplicate_of_another_candidate", "other": "usable"}
    assert r["candidates"]["lawd_87"]["duplicate_of"] == "lds_749b" and r["n_distinct_usable_stars"] == 2


def test_same_simbad_name_is_a_duplicate_even_if_positions_differ_slightly(monkeypatch, tmp_path):
    ids = {(10.0, 5.0): [f"a{i}" for i in range(12)], (10.5, 5.0): [f"b{i}" for i in range(12)]}
    ans = {"First": _ok(10.0, 5.0, "HD 1"), "Second": _ok(10.5, 5.0, "hd 1")}
    r = _run_survey(monkeypatch, tmp_path, ans, ids)
    assert r["candidates"]["second"]["status"] == "duplicate_of_another_candidate"
    assert r["candidates"]["second"]["duplicate_evidence"]["same_simbad_name"] == "hd 1"


def test_close_positions_with_different_names_are_ambiguous_not_merged(monkeypatch, tmp_path):
    # 2 arcsec apart, different SIMBAD names: a binary or a neighbour. Neither is merged, both are set aside.
    ids = {(10.0, 5.0): [f"a{i}" for i in range(12)], (10.0 + 2 / 3600, 5.0): [f"b{i}" for i in range(12)], (80.0, 5.0): [f"c{i}" for i in range(12)]}
    ans = {"A": _ok(10.0, 5.0, "HD 5"), "B": _ok(10.0 + 2 / 3600, 5.0, "HD 5B"), "C": _ok(80.0, 5.0, "HD 9")}
    r = _run_survey(monkeypatch, tmp_path, ans, ids)
    st = {k: v["status"] for k, v in r["candidates"].items()}
    assert st == {"a": "identity_ambiguous", "b": "identity_ambiguous", "c": "usable"}
    assert r["candidates"]["a"]["ambiguous_with"] == "b" and r["candidates"]["a"]["ambiguity_evidence"]["separation_arcsec"] < 3
    assert r["n_distinct_usable_stars"] == 1


def test_exposures_used_in_development_are_removed_and_can_make_a_star_unusable(monkeypatch, tmp_path):
    ids = {(10.0, 5.0): [f"a{i}" for i in range(12)] + ["dev1", "dev2"], (80.0, 5.0): [f"c{i}" for i in range(12)] + [f"dev{j}" for j in range(3, 8)]}
    ans = {"One": _ok(10.0, 5.0, "One"), "Two": _ok(80.0, 5.0, "Two")}
    dev = {"dev1", "dev2"} | {f"dev{j}" for j in range(3, 8)}
    r = _run_survey(monkeypatch, tmp_path, ans, ids, dev)
    assert r["candidates"]["one"]["coverage"]["development_exposures_removed"] == 2
    assert len(r["candidates"]["one"]["coverage"]["d1_exposure_ids"]) == 12 and r["candidates"]["one"]["status"] == "usable"
    assert r["candidates"]["two"]["coverage"]["development_exposures_removed"] == 5
    assert r["development_exposures_removed_from_candidates"]["n_exposures"] == 7


def test_a_service_failure_makes_the_run_incomplete_not_a_success(monkeypatch, tmp_path):
    ids = {(10.0 * k, 5.0): [f"e{k}_{i}" for i in range(12)] for k in range(1, 13)}
    ans = {f"S{k}": _ok(10.0 * k, 5.0, f"S{k}") for k in range(1, 13)}
    ans["S7"] = {"status": "sesame_unreachable", "errors": ["timeout"]}
    r = _run_survey(monkeypatch, tmp_path, ans, ids)
    assert r["outcome"] == "INCOMPLETE_SURVEY" and r["service_failures"] == ["s7"]
    assert r["provisional_outcome"] == "exposure_disjoint_split_exists" and "lost to service failures" in r["incomplete_note"]
    ans["S7"] = _ok(70.0, 5.0, "S7")
    ok = _run_survey(monkeypatch, tmp_path, ans, ids)
    assert ok["outcome"] == "exposure_disjoint_split_exists" and ok["service_failures"] == []
    assert "not_checked" in ok["independence_scope"] and ok["independence_scope"]["checked"]
