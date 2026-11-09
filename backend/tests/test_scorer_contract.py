import itertools
import json

import pytest
from contract_helpers import check_fixture, first_fixture, fixture_params
from cp_reference import clopper_pearson
from m3_contracts import scorer
from m3_contracts.constants import JOB_STATUSES

# A full scorer output taken from the fixtures, used as the base for built variants.
OUT = first_fixture("scorer.output", "output_full")


@pytest.mark.parametrize("path,wrapper", fixture_params("scorer.", "valid"))
def test_valid_fixture_accepted(path, wrapper):
    check_fixture(wrapper)


@pytest.mark.parametrize("path,wrapper", fixture_params("scorer.", "invalid"))
def test_invalid_fixture_rejected_for_the_stated_rule(path, wrapper):
    check_fixture(wrapper)


def test_independent_unit_multiplicity_and_denominators_are_declared():
    assert OUT["independent_unit"] == "independently_generated_field_block"
    assert set(OUT["correlated_subunits"]) == {"exposure", "tracklet", "fit_call", "q", "job"}
    assert OUT["multiplicity"]["correction"].strip() and OUT["multiplicity"]["inferential_gate"] is False
    assert OUT["multiplicity"]["scope"] == "distance_grid_nested_1_3_full"
    for e in OUT["field_endpoints"]:
        assert e["denominators_declared"]["complete_fraction"] and e["denominators_declared"]["censoring_bounds"]
        assert e["interval"] is not None or e["interval_reason"]


def test_fixture_intervals_equal_an_independent_clopper_pearson_reference():
    checked = 0
    for e in OUT["field_endpoints"]:
        iv = e["interval"]
        if iv:
            lo, hi = clopper_pearson(e["false_fields"], e["complete_fraction"]["denominator"])
            assert abs(iv["lower"] - lo) < 1e-9 and abs(iv["upper"] - hi) < 1e-9
            checked += 1
    assert checked == 3


def test_pilot_size_anchor_zero_of_eight_is_about_point_37():
    lo, hi = clopper_pearson(0, 8)
    assert lo == 0.0 and 0.36 < hi < 0.38  # PROTOCOL.md section 5: "about 0.37"


def test_paired_outcome_hand_oracle():
    p = OUT["paired_contrasts"][0]
    # hand: (F,T) 0->1 ; (T,F) 1->0 ; (F,F) same ; (unknown,T) censored
    assert (p["n01"], p["n10"], p["n00"], p["n11"], p["complete_pairs"]) == (1, 1, 1, 0, 3)
    # lower: +1 -1 +0 +(1-1) = 0 ; upper: +1 -1 +0 +(1-0) = 1
    assert p["difference_count_bounds"] == [0, 1]
    assert scorer.paired_outcomes(p["fields"])["difference_count_bounds"] == [0, 1]


# Build one field endpoint record from status counts and k false fields; the interval is the exact one when any cell completed.
def _endpoint(sc, k, tracklets=None):
    n, big = sc["OK"], sum(sc.values())
    iv = None
    if n:
        lo, hi = clopper_pearson(k, n)
        iv = {"method": "clopper_pearson_exact", "sides": 2, "level": 0.95, "lower": lo, "upper": hi,
              "scope": "within_homogeneous_stratum"}
    return {"arm": "grid_1", "family": "main", "stratum": "s", "unit": "independently_generated_field_block",
            "status_counts": sc,
            "cells": {"scheduled": big, "attempted": big - sc["SKIPPED"], "complete": n,
                      "budget_exceeded": sc["BUDGET_EXCEEDED"], "timeout": sc["TIMEOUT"],
                      "error": sum(sc[s] for s in ("INPUT_REJECTED", "MEMORY_CAP", "OUTPUT_CAP", "ENGINE_ERROR")),
                      "skipped": sc["SKIPPED"]},
            "false_fields": k, "false_tracklets": k if tracklets is None else tracklets,
            "complete_fraction": {"numerator": k, "denominator": n},
            "censoring_bounds": {"numerator_lower": k, "numerator_upper": k + big - n, "denominator": big},
            "value_status": "DEFINED" if n else "UNDEFINED_ZERO_DENOMINATOR",
            "denominators_declared": {"complete_fraction": "c", "censoring_bounds": "s"},
            "interval": iv, "interval_reason": None if n else "zero denominator", "descriptive_only": False}


# A copy of the base output that carries only the given endpoint.
def _with(ep):
    return {**OUT, "field_endpoints": [ep], "paired_contrasts": [], "recall_estimands": [], "false_discovery": []}


def test_property_counts_add_up_over_all_small_status_vectors():
    accepted = rejected = 0
    for ok, to, sk, be in itertools.product(range(4), range(3), range(3), range(2)):
        sc = {s: 0 for s in JOB_STATUSES}
        sc.update(OK=ok, TIMEOUT=to, SKIPPED=sk, BUDGET_EXCEEDED=be)
        for k in range(ok + 1):
            ep = _endpoint(sc, k)
            assert scorer.validate_output(_with(ep)) == [], (sc, k)
            accepted += 1
            for path, bad in ((("cells", "scheduled"), sum(sc.values()) + 1),
                              (("cells", "complete"), ok + 1),
                              (("censoring_bounds", "numerator_upper"), k + sum(sc.values()) - ok + 1),
                              (("complete_fraction", "denominator"), ok + 1)):
                broken = json.loads(json.dumps(ep))
                broken[path[0]][path[1]] = bad
                assert scorer.validate_output(_with(broken)), (path, sc, k)
                rejected += 1
            if ok and k > 0:  # failure is never silently zero: more false fields than complete fields is invalid
                broken = json.loads(json.dumps(ep)); broken["false_fields"] = ok + 1
                assert scorer.validate_output(_with(broken))
    assert accepted > 50 and rejected > 200


def test_property_paired_counts_match_enumerated_field_outcomes():
    vals = (False, True, None)
    for combo in itertools.product(itertools.product(vals, vals), repeat=3):
        fields = [{"block_id": f"b{i}", "left_false_field": x, "right_false_field": y} for i, (x, y) in enumerate(combo)]
        got = scorer.paired_outcomes(fields)
        known = [(x, y) for x, y in combo if x is not None and y is not None]
        assert got["n01"] == sum(1 for x, y in known if not x and y)
        assert got["n10"] == sum(1 for x, y in known if x and not y)
        assert got["n00"] + got["n11"] + got["n01"] + got["n10"] == got["complete_pairs"] == len(known)
        lo, hi = got["difference_count_bounds"]
        assert lo <= got["n01"] - got["n10"] <= hi  # the known part lies inside the censoring bounds
        assert hi - lo == sum(1 for x, y in combo if x is None or y is None) + sum(
            1 for x, y in combo if x is None and y is None)


def test_failures_are_unknown_not_zero_in_the_input_ledger():
    inp = first_fixture("scorer.input", "input_basic")
    assert scorer.validate_input(inp) == []
    assert [r["false_tracklets"] for r in inp["ledger"] if r["status"] != "OK"] == [None]
