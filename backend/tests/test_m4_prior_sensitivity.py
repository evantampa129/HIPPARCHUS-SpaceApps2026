"""AUTHOR-TESTED, SYNTHETIC ONLY. Tests of hipparchus.m4_prior_sensitivity against answers known analytically or by brute-force quadrature.

Scenario: ONE pair (exposures x, y), formal errors 1 and 1, difference d. With one pair the pair-mismatch term is the floor
(0.05 sigma_ref = 0.05), so C0 = 2 + 0.05^2. Every marginal likelihood below is written out independently of the module:
  H2/HT with scale s: a deviation at either exposure adds variance s^2 to d, so log BF = log N(d; 0, C0 + s^2) - log N(d; 0, C0);
  H1/H3: extra variance (c t)^2 on BOTH exposures (identity epochs), t ~ half-normal(1), integrated by scipy.integrate.quad in t.
Not a validation on real data; no status change.
"""
import math

import numpy as np
import pytest
from hipparchus import bayes_baseline as bb
from hipparchus import m4_prior_sensitivity as ps
from scipy import integrate, optimize

C0 = 2.0 + 0.05 ** 2


# Log density of a zero-mean normal value d with variance c.
def lg(d, c):
    return -0.5 * math.log(2 * math.pi * c) - 0.5 * d * d / c


# Reference log Bayes factor of an event of scale s for the value d.
def ref_event(d, s):
    return lg(d, C0 + s * s) - lg(d, C0)


# Reference log Bayes factor for an extra-variance term, by numerical integration.
def ref_extra_variance(d, c_eff):
    f = lambda t: 2 / math.sqrt(2 * math.pi) * math.exp(-t * t / 2) * math.exp(lg(d, C0 + 2 * (c_eff * t) ** 2) - lg(d, C0))
    return math.log(integrate.quad(f, 0, 40, epsabs=0, epsrel=1e-12, limit=400)[0])


# A place with a single pair whose difference is d.
def one_pair(d, F=0.0):
    return bb.PreparedPlace(["x"], ["y"], [d], [1.0], [1.0], F)


def test_event_scale_sweep_matches_the_closed_form_and_only_h2_moves():
    d = 3.5
    grid = tuple(np.geomspace(0.3, 1e3, 12))
    rep = ps.sweep(one_pair(d), {"event_scale": grid}, refine=False)["parameters"]["event_scale"]
    for row in rep["rows"]:
        assert row["log_bf"]["H2"] == pytest.approx(ref_event(d, row["value"]), abs=1e-7)
    vals = [ref_event(d, s) for s in grid]
    assert rep["log_bf_range"]["H2"]["min"] == pytest.approx(min(vals), abs=1e-7)
    assert rep["log_bf_range"]["H2"]["max"] == pytest.approx(max(vals), abs=1e-7)
    assert rep["depends_on_parameter"] == {"H1": False, "H2": True, "H3": False, "HT": False}


def test_flip_locations_match_brentq_roots_of_the_analytic_score_difference():
    d = 3.5
    l3 = ref_extra_variance(d, 3.0)          # H3 default: offset_scale 3 x sigma_ref (= 1)
    g = lambda s: ref_event(d, s) - max(0.0, l3)       # H1 has flux_scale 0, so its log BF is exactly 0 and ties go to H0
    roots = [optimize.brentq(g, a, b, xtol=1e-13) for a, b in ((0.3, 3.0), (3.0, 1e3))]
    rep = ps.sweep(one_pair(d), {"event_scale": tuple(np.geomspace(0.3, 1e3, 12))})["parameters"]["event_scale"]
    assert [f["from"] for f in rep["flips"]] == ["EXTRA_VARIANCE_H1_H3", "H2"]
    assert [f["to"] for f in rep["flips"]] == ["H2", "EXTRA_VARIANCE_H1_H3"]
    for f, r in zip(rep["flips"], roots):
        assert f["refined_value"] == pytest.approx(r, rel=1e-4)
        assert f["between"][0] < r < f["between"][1] and f["monotone_in_between"] is True
    assert ps.label_is_prior_dependent(ps.sweep(one_pair(d), {"event_scale": (0.3, 3.0, 1e3)}, refine=False))


def test_floor_sweep_matches_brute_force_quadrature_of_h1():
    d, F = 4.0, 40.0
    grid = (0.005, 0.02, 0.05, 0.2)
    rep = ps.sweep(one_pair(d, F), {"floor_scale": grid}, refine=False)["parameters"]["floor_scale"]
    for row in rep["rows"]:
        assert row["log_bf"]["H1"] == pytest.approx(ref_extra_variance(d, F * row["value"]), abs=5e-4)
    assert rep["depends_on_parameter"]["H1"] and not rep["depends_on_parameter"]["H2"]


def test_offset_and_tail_sweeps_drive_only_their_own_score():
    p = one_pair(3.0, 10.0)
    rep = ps.sweep(p, refine=False)["parameters"]
    assert {k: [h for h, v in r["depends_on_parameter"].items() if v] for k, r in rep.items()} == \
        {"floor_scale": ["H1"], "offset_scale": ["H3"], "event_scale": ["H2"], "tail_scale": ["HT"]}
    for row in rep["tail_scale"]["rows"]:
        assert row["log_bf"]["HT"] == pytest.approx(ref_event(3.0, row["value"]), abs=1e-7)


def test_sweep_is_deterministic_and_does_not_mutate_inputs():
    p, grids = one_pair(3.5), {"event_scale": (0.5, 2.0, 8.0, 64.0)}
    assert ps.sweep(p, grids) == ps.sweep(p, grids)
    assert grids == {"event_scale": (0.5, 2.0, 8.0, 64.0)}


def test_grid_validation_and_unknown_parameter():
    p = one_pair(1.0)
    for bad in ((1.0,), (2.0, 1.0), (1.0, 1.0), (0.0, 1.0), (1.0, float("nan")), (-1.0, 1.0)):
        with pytest.raises(ValueError):
            ps.sweep(p, {"event_scale": bad})
    with pytest.raises(KeyError):
        ps.sweep(p, {"bogus": (1.0, 2.0)})


def test_a_place_with_no_flip_reports_none_and_a_flat_label():
    rep = ps.sweep(one_pair(0.0), {"event_scale": (1.0, 10.0, 100.0)})
    assert rep["parameters"]["event_scale"]["flips"] == [] and not ps.label_is_prior_dependent(rep)
    assert rep["parameters"]["event_scale"]["top_labels_seen"] == ["H0"]


def test_unresolved_integration_is_surfaced_in_the_sweep():
    rng = np.random.default_rng(3)
    a = [f"A{i}" for i in range(6)]; b = [f"B{i}" for i in range(6)]
    p = bb.PreparedPlace(a, b, rng.normal(0, 3000.0, 6), np.ones(6), np.ones(6), 10.0)
    rep = ps.sweep(p, {"floor_scale": (0.01, 0.05)}, refine=False)["parameters"]["floor_scale"]
    assert rep["unresolved_values"] != []
