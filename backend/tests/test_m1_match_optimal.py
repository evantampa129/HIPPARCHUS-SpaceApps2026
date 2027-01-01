# Tests that the optimal matcher finds the largest and cheapest matching, checked against brute force.
from itertools import combinations, permutations
from math import hypot

import numpy as np
import pytest
from hipparchus import m1_evaluation as m1


# A truth or detection row at (x, y) on an image.
def row(i, x, y=0, image="x"):
    return {"id": i, "image": image, "x": x, "y": y}


def test_greedy_loses_a_feasible_link_and_candidate_recovers_it():
    truth = [row("a", 0), row("b", 1)]
    dets = [row("d1", .4), row("d2", -.6), row("elsewhere", 1, image="y")]
    assert m1.match(truth, dets, .6) == {"a": "d1"}
    assert m1.match_optimal(truth, dets, .6) == {"a": "d2", "b": "d1"}


# Brute force: the largest number of links within the radius and the smallest total distance for that number.
def exhaustive(truth, dets, radius):
    for k in range(min(len(truth), len(dets)), -1, -1):
        costs = []
        for ts in combinations(truth, k):
            for ds in permutations(dets, k):
                distances = [hypot(t["x"] - d["x"], t["y"] - d["y"]) for t, d in zip(ts, ds)]
                if all(dist <= radius for dist in distances):
                    costs.append(sum(distances))
        if costs:
            return k, min(costs)


def test_optimal_matching_agrees_with_small_exhaustive_oracle():
    rng = np.random.default_rng(92)
    for _ in range(64):
        truth = [row(f"t{i}", *rng.uniform(-1, 1, 2)) for i in range(4)]
        dets = [row(f"d{i}", *rng.uniform(-1, 1, 2)) for i in range(4)]
        actual = m1.match_optimal(truth, dets, 0.7)
        expected_cardinality, expected_cost = exhaustive(truth, dets, 0.7)
        costs = [hypot(t["x"] - d["x"], t["y"] - d["y"])
                 for t in truth for d in dets if actual.get(t["id"]) == d["id"]]
        assert len(actual) == expected_cardinality and sum(costs) == pytest.approx(expected_cost)
        assert m1.match_optimal(truth[::-1], dets[::-1], 0.7) == actual


def test_published_greedy_default_stays_available_and_candidate_is_labelled():
    images = [{"image_id": "x", "unit": "u", "area": 1}]
    truth = [{"image_id": "x", "truth_id": i, "x": x, "y": 0, "snr": 5} for i, x in (("a", 0), ("b", 1))]
    dets = [{"image_id": "x", "det_id": i, "x": x, "y": 0} for i, x in (("d1", .4), ("d2", -.6))]
    opts = {"unit_key": "unit", "radius": .6, "snr_edges": [1, 10]}
    old = m1.evaluate(images, truth, dets, **opts)
    new = m1.evaluate(images, truth, dets, matching="optimal", **opts)
    assert old["completeness_pooled"]["fraction"] == 0.5
    assert new["completeness_pooled"]["fraction"] == 1
    assert old["false_positives"]["n"] == 1 and new["false_positives"]["n"] == 0
    assert "maximum-cardinality" in new["matching"]["rule"]
