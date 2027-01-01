"""Moving-object linking engine (M3), offline.

Most fields here are SYNTHETIC. The exception is the regression block at the
end, which reads the project's own measured positions of three KNOWN asteroids
(submission/evidence/motion_check.json, motion_followup.json, and the header
spacecraft vectors in linking_observer_vectors.json); no image, cache or
holdout file is opened. The tests check exhaustive mode against an
independent brute force, the default grow search against cases where the
Phase-1 search failed, the invariants (time order, no reuse, permutation
determinism) and the geometry helpers.
"""

import json
import math
from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits
from hipparchus import linking as LK


def _params(**kw):
    # We use exact synthetic errors here, so no systematic floor, and linear
    # movers, so no acceleration prior; small fields have few visits.
    base = dict(v_max_arcsec_h=20.0, dt_max_hours=12.0, systematic_arcsec=0.0, accel_sigma_arcsec_h2=0.0,
                min_visits=1)
    base.update(kw)
    return LK.LinkParams(**base)


def _small_field(seed, n_epochs=5, per_epoch=2, n_movers=2, box=40.0):
    """Dense little field: random points plus linear movers in a box of `box` arcsec."""
    rng = np.random.default_rng(seed)
    t_h = np.sort(rng.uniform(0, 10, n_epochs))
    t_h[1:] = np.maximum(t_h[1:], t_h[:-1] + 0.3)
    ra0, dec0 = 150.0, 20.0
    cosd = math.cos(math.radians(dec0))
    rows = []
    movers = [(rng.uniform(-box / 2, box / 2, 2), rng.uniform(-3, 3, 2)) for _ in range(n_movers)]
    for e, t in enumerate(t_h):
        for _ in range(per_epoch):
            x, y = rng.uniform(-box / 2, box / 2, 2)
            rows.append((x, y, t, e))
        for p0, v in movers:
            if rng.random() < 0.85:
                rows.append((p0[0] + v[0] * (t - 5) + rng.normal(0, 0.5),
                             p0[1] + v[1] * (t - 5) + rng.normal(0, 0.5), t, e))
    rows = [rows[k] for k in rng.permutation(len(rows))]
    return LK.make_detections(
        det_id=[f"s{k:03d}" for k in range(len(rows))],
        ra=[ra0 + r[0] / 3600 / cosd for r in rows], dec=[dec0 + r[1] / 3600 for r in rows],
        mjd_utc=[60000.0 + r[2] / 24 for r in rows], sigma_arcsec=rng.uniform(0.4, 0.8, len(rows)),
        exposure_id=[f"e{r[3]}" for r in rows])


# ---------------------------------------------------------------------------
# Tolerances and schema
# ---------------------------------------------------------------------------

def test_k_is_rayleigh_quantile():
    k = LK.k_from_miss_prob(1e-3)
    assert k == pytest.approx(3.7169, abs=1e-4)
    rng = np.random.default_rng(1)
    r = np.hypot(*rng.normal(size=(2, 400_000)))
    assert np.mean(r > LK.k_from_miss_prob(0.05)) == pytest.approx(0.05, abs=0.002)
    with pytest.raises(ValueError):
        LK.k_from_miss_prob(0.0)


def test_schema_refuses_bad_input():
    good = dict(det_id=["a", "b"], ra=[10, 10.001], dec=[0, 0], mjd_utc=[60000, 60000.1],
                sigma_arcsec=[0.5, 0.5], exposure_id=["x", "y"])
    LK.make_detections(**good)
    for change in (dict(det_id=["a", "a"]), dict(sigma_arcsec=[0.5, 0.0]), dict(dec=[0, 91]),
                   dict(mjd_utc=[60000, np.nan]), dict(exposure_id=["x", ""]), dict(ra=[10, np.inf]),
                   dict(mjd_utc=[60000, 60000.0001], exposure_id=["x", "x"])):
        with pytest.raises(ValueError):
            LK.make_detections(**{**good, **change})


def test_params_need_rate_bound_and_window():
    with pytest.raises(TypeError):
        LK.LinkParams()
    for bad in (dict(v_max_arcsec_h=0), dict(min_detections=3), dict(mode="longest"),
                dict(v_min_arcsec_h=30), dict(geometry="geocentric_at_distance"), dict(index="grid"),
                dict(dt_min_hours=1e-4), dict(accel_sigma_arcsec_h2=-1), dict(stationary_dt_hours=0)):
        with pytest.raises(ValueError):
            _params(**bad)
    d = LK.LinkParams(v_max_arcsec_h=1, dt_max_hours=1)
    # We check the stated defaults: 0.4" model-error allowance, main-belt prior,
    # 5 nodes because the acceleration is free, no stationary rule.
    assert (d.systematic_arcsec, d.accel_sigma_arcsec_h2, d.min_detections, d.stationary_dt_hours, d.mode) == \
        (0.4, 0.03, 5, None, "grow")
    assert LK.LinkParams(v_max_arcsec_h=1, dt_max_hours=1, accel_sigma_arcsec_h2=0.0).min_detections == 4
    with pytest.raises(ValueError):
        LK.LinkParams(v_max_arcsec_h=1, dt_max_hours=1, min_detections=4)


def test_canonical_order_is_time_then_exposure_then_id():
    d = LK.make_detections(det_id=["c", "a", "b"], ra=[1, 1, 1], dec=[0, 0, 0], mjd_utc=[2, 1, 1],
                           sigma_arcsec=[1, 1, 1], exposure_id=["z", "y", "x"])
    assert list(d.det_id) == ["b", "a", "c"]


# ---------------------------------------------------------------------------
# Duplicates and stationary sources
# ---------------------------------------------------------------------------

def test_same_epoch_duplicates_are_combined_not_discarded():
    p = _params(systematic_arcsec=0.3)
    d = LK.make_detections(det_id=["b", "a", "c", "far"], ra=[10, 10 + 0.3 / 3600, 10, 10.1],
                           dec=[0, 0, 0.2 / 3600, 0], mjd_utc=[60000] * 4,
                           sigma_arcsec=[0.5, 0.5, 1.0, 0.5], exposure_id=["x", "x", "y", "x"])
    t, u, s, rep, stat, act, _ = LK._prepare(d, p)
    ids = list(d.det_id)
    leader = {ids[k]: ids[rep[k]] for k in range(len(ids))}
    # We expect a, b, c in one group; a and b tie in sigma, so 'a' names the node.
    assert leader == {"a": "a", "b": "a", "c": "a", "far": "far"}
    assert act.sum() == 2
    a = ids.index("a")
    w = np.array([4.0, 4.0, 1.0])                   # 1 / sigma^2 of a, b, c
    x = np.array([0.3, 0.0, 0.0]) * math.cos(0.0)   # arcsec east of ra = 10
    y = np.array([0.0, 0.0, 0.2])
    xa, ya = LK._tangent(LK.radec_to_unit(10.0, 0.0), u[a][None, :])
    assert xa[0] == pytest.approx(np.sum(w * x) / w.sum(), abs=1e-6)
    assert ya[0] == pytest.approx(np.sum(w * y) / w.sum(), abs=1e-6)
    # We add the floor after combining the formal errors, undivided.
    assert s[a] == pytest.approx(math.sqrt(1.0 / w.sum() + 0.3 ** 2))
    res = LK.link_detections(d, p)
    assert res.n_duplicates_merged == 2


def test_stationary_rule_uses_the_actual_cadence_and_refuses_slow_searches():
    sig = 0.5
    t_h = np.array([0.0, 3.0, 7.0])
    p = _params(stationary_dt_hours=2.0, v_min_arcsec_h=2.0)
    # We expect the shortest gap >= 2 h that the input contains (3 h) to set the limit.
    limit = LK.stationary_rate_limit(LK.utc_to_tt_mjd(60000 + t_h / 24), np.full(3, sig), p)
    assert limit == pytest.approx(2 * LK.k_from_miss_prob(1e-3) * math.sqrt(2) * sig / 3.0, rel=1e-6)
    fast = 4.0
    ra = [10.0] * 3 + [10.0 + fast * h / 3600 for h in t_h]
    d = LK.make_detections(det_id=[f"s{k}" for k in range(3)] + [f"m{k}" for k in range(3)],
                           ra=ra, dec=[0.01] * 3 + [0.0] * 3, mjd_utc=list(60000 + t_h / 24) * 2,
                           sigma_arcsec=[sig] * 6, exposure_id=["e0", "e1", "e2"] * 2)
    _, _, _, _, stat, _, lim = LK._prepare(d, p)
    assert sorted(d.det_id[stat]) == ["s0", "s1", "s2"] and lim == pytest.approx(limit, rel=1e-6)
    # We refuse to run the rule for a search that reaches below the limit.
    with pytest.raises(ValueError, match="stationary"):
        LK.link_detections(d, _params(stationary_dt_hours=2.0, v_min_arcsec_h=1.0))
    # Default: off, nothing flagged, no limit.
    assert LK.link_detections(d, _params()).n_stationary == 0


# ---------------------------------------------------------------------------
# Spatial index
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("ra0,dec0", [(0.0, 0.0), (359.99, 10.0), (120.0, 89.9), (45.0, -60.0)])
def test_index_methods_return_identical_pairs(ra0, dec0):
    rng = np.random.default_rng(int(ra0 + 100 * dec0) % 1000)
    n = 1500
    u0 = LK.radec_to_unit(ra0, dec0)
    v = rng.normal(size=(n, 3)) * 0.004
    u = u0 + v
    u /= np.linalg.norm(u, axis=1)[:, None]
    rad = rng.uniform(5, 60, n)
    ref = LK.candidate_pairs(u, rad, "allpairs")
    for m in ("kdtree", "healpix"):
        got = LK.candidate_pairs(u, rad, m)
        assert np.array_equal(got[0], ref[0]) and np.array_equal(got[1], ref[1]), m
    assert ref[0].size > 0


def test_edges_identical_across_index_methods():
    rng = np.random.default_rng(3)
    det, _ = LK.synthetic_field(rng, n_static=60, movers=[dict(rate_arcsec_h=5, pa_deg=30, ra=200, dec=-8)])
    p = _params(v_max_arcsec_h=30.0, dt_max_hours=40.0)
    t, u, s, rep, stat, act, _ = LK._prepare(det, p)
    out = [LK.build_edges(t, u, s, det.exposure_id, p, method=m) for m in LK.INDEX_METHODS]
    for o in out[1:]:
        assert np.array_equal(o[0], out[0][0]) and np.array_equal(o[1], out[0][1])
    assert out[0][0].size > 0


# ---------------------------------------------------------------------------
# DAG, DP and brute force
# ---------------------------------------------------------------------------

def test_edges_respect_the_stated_rule():
    det = _small_field(5, n_epochs=6, per_epoch=3)
    p = _params()
    t, u, s, rep, stat, act, _ = LK._prepare(det, p)
    src, dst = LK.build_edges(t, u, s, det.exposure_id, p)
    assert np.all(src < dst)
    assert np.all((t[dst] - t[src]) * 24 >= p.dt_min_hours)
    assert np.all(det.exposure_id[src] != det.exposure_id[dst])


def test_triple_matrix_matches_independent_scalar():
    det = _small_field(9, n_epochs=6, per_epoch=4)
    p = _params(accel_sigma_arcsec_h2=0.05)
    t, u, s, rep, stat, act, _ = LK._prepare(det, p)
    src, dst = LK.build_edges(t, u, s, det.exposure_id, p)
    ra, dec = LK.unit_to_radec(u)
    checked = 0
    for i in range(len(det)):
        A, B = src[dst == i], dst[src == i]
        if A.size and B.size:
            M = LK.triple_ok_matrix(A, i, B, t, u, s, p)
            for a in range(A.size):
                for b in range(B.size):
                    assert M[a, b] == LK.triple_ok_scalar(A[a], i, B[b], t, ra, dec, s, p)
                    checked += 1
    assert checked > 50


@pytest.mark.parametrize("seed", range(12))
def test_exhaustive_dp_matches_brute_force(seed):
    det = _small_field(seed, n_epochs=5 - seed % 2, per_epoch=1 + seed % 2)
    for acc in (0.0, 0.05):
        p = _params(mode="exhaustive", report="all", accel_sigma_arcsec_h2=acc)
        res = LK.link_detections(det, p)
        bf = LK.brute_force_tracklets(det, p, max_active=16)
        assert res.n_paths_counted == bf["n_paths"]
        assert set(res.accepted_paths) == bf["accepted"]


@pytest.mark.parametrize("seed", range(8))
def test_exhaustive_matches_brute_force_on_the_default_path(seed):
    # Review item M4: the same check with the DEFAULT error model and rules
    # (0.4" allowance, 0.03"/h^2 prior, 5 nodes, 3 visits), not only the
    # linear, floor-free, one-visit settings above.
    det = _small_field(100 + seed, n_epochs=6, per_epoch=1, n_movers=1)
    p = LK.LinkParams(v_max_arcsec_h=20.0, dt_max_hours=12.0, mode="exhaustive", report="all")
    assert (p.min_detections, p.min_visits, p.systematic_arcsec) == (5, 3, 0.4)
    res = LK.link_detections(det, p)
    bf = LK.brute_force_tracklets(det, p, max_active=16)
    assert res.n_paths_counted == bf["n_paths"]
    assert set(res.accepted_paths) == bf["accepted"]


@pytest.mark.parametrize("seed", range(6))
def test_grow_reports_only_paths_that_pass_every_rule(seed):
    det = _small_field(seed, n_epochs=6, per_epoch=2)
    # We check the search itself without the re-attachment pass (re-attached
    # nodes need not be edge-connected to their neighbours; they must only pass
    # the final fit, which we check on the default run below).
    p = _params(report="all", resolve_conflicts=False, reattach=False)
    res = LK.link_detections(det, p)
    t, u, s, rep, stat, act, _ = LK._prepare(det, p)
    visit = LK.visit_ids(t, p.visit_gap_hours)
    pos = {d: k for k, d in enumerate(det.det_id)}
    ex = LK.link_detections(det, _params(mode="exhaustive", report="all", resolve_conflicts=False,
                                         triple_miss_prob=1e-12))
    for ids in res.accepted_paths:
        k = [pos[d] for d in ids]
        assert np.all(np.diff(t[k]) > 0)
        assert np.all(LK.edge_mask(np.array(k[:-1]), np.array(k[1:]), t, u, s, det.exposure_id, p))
        assert LK.accept_path(k, t, u, s, visit, p) is not None
    # We also check that grow finds nothing the (very permissive) exhaustive
    # enumeration with the same final test does not also accept.
    assert set(res.accepted_paths) <= set(ex.accepted_paths)
    full = LK.link_detections(det, _params(report="all", resolve_conflicts=False))
    for ids in full.accepted_paths:
        k = [pos[d] for d in ids]
        assert np.all(np.diff(t[k]) > 0) and LK.accept_path(k, t, u, s, visit, p) is not None


def test_budget_refusal_enumerates_nothing():
    det = _small_field(2, n_epochs=6, per_epoch=4)
    res = LK.link_detections(det, _params(mode="exhaustive", max_paths=1))
    assert res.status == "BUDGET_EXCEEDED"
    assert res.tracklets == [] and res.n_paths_fitted == 0
    assert res.n_paths_counted > 1
    res = LK.link_detections(det, _params(max_expansions=3))
    assert res.status == "BUDGET_EXCEEDED" and res.tracklets == []


# Sky positions of a linear mover at the given rate (arcsec per hour) at each time in hours.
def _line(t_h, rate=(2.0, 0.0), ra0=150.0, dec0=20.0):
    cosd = math.cos(math.radians(dec0))
    t_h = np.asarray(t_h, float)
    return ra0 + rate[0] * t_h / 3600 / cosd, dec0 + rate[1] * t_h / 3600


def test_grow_is_not_shadowed_by_an_earlier_spurious_point():
    # Review counterexample (extended to 4 true points, the new minimum): a
    # mover exactly on a 2"/h line at t = 6, 12, 18, 24 h and one spurious
    # point 5" off the line at t = 0. Phase-1 'longest' reported only the
    # contaminated branch.
    ra, dec = _line([6, 12, 18, 24])
    ra0, dec0 = _line([0])
    d = LK.make_detections(det_id=["s", "a1", "a2", "a3", "a4"], ra=[ra0[0]] + list(ra),
                           dec=[dec0[0] + 5 / 3600] + list(dec), mjd_utc=60000 + np.array([0, 6, 12, 18, 24]) / 24,
                           sigma_arcsec=[0.5] * 5, exposure_id=["e0", "e1", "e2", "e3", "e4"])
    res = LK.link_detections(d, _params(dt_max_hours=30))
    assert [t.det_ids for t in res.tracklets] == [("a1", "a2", "a3", "a4")]


def test_grow_is_not_diverted_by_a_spurious_point_inside_a_gap():
    # Counterexample: an exact linear mover at 5"/h with nodes at
    # 0, 0.04, 6, 12 and 24 h plus ONE spurious point 30" off the track at 3 h.
    # The intra-visit seed (0 -> 0.04 h) has a gate of ~200" at 3 h, so the
    # earliest-epoch rule took the spurious point and lost the track (4 nodes).
    t_h = np.array([0.0, 0.04, 6.0, 12.0, 24.0])
    ra, dec = _line(t_h, rate=(5.0, 0.0))
    rs, ds = _line([3.0], rate=(5.0, 0.0))
    d = LK.make_detections(det_id=["m0", "m1", "m2", "m3", "m4", "sp"], ra=list(ra) + [rs[0]],
                           dec=list(dec) + [ds[0] + 30 / 3600], mjd_utc=60000 + np.r_[t_h, 3.0] / 24,
                           sigma_arcsec=[0.3] * 6, exposure_id=[f"e{k}" for k in range(6)])
    p = dict(v_max_arcsec_h=150, dt_max_hours=48)
    for kw in (dict(), dict(max_skips=0), dict(reattach=False)):
        res = LK.link_detections(d, LK.LinkParams(**p, **kw))
        assert [t.det_ids for t in res.tracklets] == [("m0", "m1", "m2", "m3", "m4")], kw
    # Each remedy alone recovers the track; without both, grow loses it.
    res = LK.link_detections(d, LK.LinkParams(**p, max_skips=0, reattach=False))
    assert [t.n for t in res.tracklets] != [5]


def test_grow_skips_an_outlier_and_never_trims():
    t_h = np.array([0, 0.07, 6, 6.07, 12, 12.07, 18, 18.07])
    ra, dec = _line(t_h, rate=(5.0, 1.0))
    dec = dec.copy()
    dec[4] += 6.0 / 3600            # one 12-sigma outlier
    d = LK.make_detections(det_id=[f"m{k}" for k in range(8)], ra=ra, dec=dec, mjd_utc=60000 + t_h / 24,
                           sigma_arcsec=[0.5] * 8, exposure_id=[f"e{k}" for k in range(8)])
    res = LK.link_detections(d, _params(dt_max_hours=13))
    assert len(res.tracklets) == 1
    tr = res.tracklets[0]
    assert "m4" not in tr.det_ids and tr.n == 7 and tr.n_trimmed == 0 and tr.n_visits == 4


# ---------------------------------------------------------------------------
# Fit
# ---------------------------------------------------------------------------

def test_linear_fit_exact_and_chi2_calibrated():
    t = 60000 + np.array([0, 1, 3, 6, 10]) / 24
    ra = 30 + (2.0 * (t - t[0]) * 24) / 3600 / math.cos(math.radians(5))
    dec = 5 + (-1.0 * (t - t[0]) * 24) / 3600
    u = LK.radec_to_unit(ra, dec)
    f = LK.fit_motion(t, u, np.full(5, 0.3))
    assert f["chi2"] < 1e-6 and f["dof"] == 6
    assert f["cx"][1] == pytest.approx(2.0, abs=1e-3) and f["cy"][1] == pytest.approx(-1.0, abs=1e-3)
    rng = np.random.default_rng(0)
    chis = []
    for _ in range(400):
        noisy = LK.radec_to_unit(ra + rng.normal(0, 0.3, 5) / 3600 / math.cos(math.radians(5)),
                                 dec + rng.normal(0, 0.3, 5) / 3600)
        chis.append(LK.fit_motion(t, noisy, np.full(5, 0.3))["chi2"])
    assert np.mean(chis) == pytest.approx(6.0, rel=0.1)


def test_quadratic_fit_is_optional_and_recovers_curvature():
    t = 60000 + np.arange(6) * 3 / 24
    h = (t - t[0]) * 24
    dec = (1.0 * h + 0.05 * h ** 2) / 3600
    u = LK.radec_to_unit(np.full(6, 80.0), dec)
    lin = LK.fit_motion(t, u, np.full(6, 0.2), 0.0)
    loose = LK.fit_motion(t, u, np.full(6, 0.2), 10.0)
    assert lin["chi2"] > 100 and loose["chi2"] < 1e-3
    # We fit the acceleration term a t^2 / 2, so the true 0.05 t^2 gives a = 0.1.
    assert loose["cy"][2] == pytest.approx(0.1, abs=1e-3)


def test_acceleration_prior_chi2_is_calibrated():
    rng = np.random.default_rng(5)
    h = np.array([0, 0.07, 11.4, 14.7, 14.8, 27.7, 57.0, 58.7, 75.0, 75.1])
    t = 60000 + h / 24
    sa, sg, chis = 0.03, 0.4, []
    for _ in range(600):
        a = rng.normal(0, sa, 2)
        x = 4.0 * h + 0.5 * a[0] * h ** 2 + rng.normal(0, sg, h.size)
        y = -2.0 * h + 0.5 * a[1] * h ** 2 + rng.normal(0, sg, h.size)
        u = LK.radec_to_unit(30 + x / 3600, 5 + y / 3600 / 1.0)
        # We keep x along RA small-angle at dec 5 deg; the cos(dec) factor only rescales x.
        f = LK.fit_motion(t, u, np.full(h.size, sg), sa)
        chis.append(f["chi2"])
    assert f["dof"] == 2 * h.size - 4
    assert np.mean(chis) == pytest.approx(2 * h.size - 4, rel=0.12)


# ---------------------------------------------------------------------------
# Invariants of the full run
# ---------------------------------------------------------------------------

# A synthetic field with static stars, spurious points and three movers at 2, 8 and 25 arcsec per hour.
def _field_with_movers(seed=0, **kw):
    rng = np.random.default_rng(seed)
    movers = [dict(rate_arcsec_h=r, pa_deg=float(rng.uniform(0, 360)), ra=200 + rng.uniform(-.1, .1),
                   dec=-8 + rng.uniform(-.1, .1)) for r in (2, 8, 25)]
    return LK.synthetic_field(rng, n_static=80, n_spurious_per_exposure=4, movers=movers, **kw)


def test_tracklets_are_time_ordered_and_use_distinct_exposures():
    det, truth = _field_with_movers()
    res = LK.link_detections(det, _params(v_max_arcsec_h=40, dt_max_hours=40, stationary_dt_hours=6, v_min_arcsec_h=1.5))
    pos = {d: k for k, d in enumerate(det.det_id)}
    assert res.tracklets
    for tr in res.tracklets:
        k = [pos[d] for d in tr.det_ids]
        assert np.all(np.diff(det.mjd_utc[k]) > 0)
        assert len(set(det.exposure_id[k])) == len(k)


def test_conflict_resolution_never_reuses_a_detection():
    det, truth = _field_with_movers(1)
    res = LK.link_detections(det, _params(v_max_arcsec_h=40, dt_max_hours=40, stationary_dt_hours=6, v_min_arcsec_h=1.5,
                                          resolve_conflicts=True))
    used = [d for tr in res.tracklets for d in tr.det_ids]
    assert len(used) == len(set(used))


def test_result_is_invariant_under_input_permutation():
    det, truth = _field_with_movers(2)
    p = _params(v_max_arcsec_h=40, dt_max_hours=40, stationary_dt_hours=6, v_min_arcsec_h=1.5, resolve_conflicts=True)
    a = LK.link_detections(det, p)
    perm = np.random.default_rng(7).permutation(len(det))
    d2 = LK.make_detections(det_id=det.det_id[perm], ra=det.ra[perm], dec=det.dec[perm],
                            mjd_utc=det.mjd_utc[perm], sigma_arcsec=det.sigma_arcsec[perm],
                            exposure_id=det.exposure_id[perm])
    b = LK.link_detections(d2, p)
    assert [t.det_ids for t in a.tracklets] == [t.det_ids for t in b.tracklets]
    assert a.accepted_paths == b.accepted_paths


def test_synthetic_recovery_smoke():
    det, truth = _field_with_movers(3)
    res = LK.link_detections(det, _params(v_max_arcsec_h=40, dt_max_hours=40, stationary_dt_hours=6,
                                          v_min_arcsec_h=1.5))
    sc = LK.score_against_truth(res, truth)
    assert sc["n_findable"] == 3 and sc["n_complete"] == 3 and sc["fragments"] == [1, 1, 1]
    assert sc["n_false"] == 0


def test_two_body_track_curves_and_the_prior_absorbs_it():
    tr = LK.two_body_track(2.7, 90.0, 2.0, 60843.5)
    h = np.array([0, 0.07, 11.4, 14.7, 27.7, 57.0, 58.7, 75.0, 75.1])
    mjd = 60842.0 + h / 24
    ra, dec = tr(mjd, np.zeros((h.size, 3)))
    u = LK.radec_to_unit(ra, dec)
    t = LK.utc_to_tt_mjd(mjd)
    s = np.full(h.size, 0.4)
    lin = LK.fit_motion(t, u, s, 0.0)
    prior = LK.fit_motion(t, u, s, LK.MAIN_BELT_ACCEL_SIGMA_ARCSEC_H2)
    # We expect several arcsec of curvature over 75 h: a straight line fails,
    # the default prior absorbs it (noise-free track, chi2 well below dof).
    assert lin["chi2"] / lin["dof"] > 20
    assert prior["chi2"] / prior["dof"] < 0.5


# ---------------------------------------------------------------------------
# Observer geometry
# ---------------------------------------------------------------------------

def test_parallax_round_trip_and_bound():
    rng = np.random.default_rng(4)
    r = rng.normal(size=(200, 3))
    r *= 7000.0 / np.linalg.norm(r, axis=1)[:, None]
    ra_g, dec_g = rng.uniform(0, 360, 200), rng.uniform(-80, 80, 200)
    for D in (0.05, 2.0, 40.0):
        ra_o, dec_o = LK.geocentric_to_observer(ra_g, dec_g, np.full(200, D), r)
        shift = LK.angle_arcsec(LK.radec_to_unit(ra_o, dec_o), LK.radec_to_unit(ra_g, dec_g))
        assert np.all(shift <= LK.parallax_bound_arcsec(7000.0, D) * (1 + 1e-9))
        back = LK.observer_to_geocentric(ra_o, dec_o, r, D)
        err = LK.angle_arcsec(LK.radec_to_unit(*back), LK.radec_to_unit(ra_g, dec_g))
        assert err.max() < 1e-6
    assert LK.parallax_bound_arcsec(7000.0, 2.0) == pytest.approx(4.83, abs=0.01)


@pytest.mark.filterwarnings("ignore::astropy.io.fits.verify.VerifyWarning")
def test_header_state_parsing_and_frame_checks():
    h = fits.Header()
    h.update({"XYZ_SC_SYSTEM": "GEOCENTER", "TIMESYS": "UTC", "RADESYS": "ICRS", "MJD-AVG": 60843.5,
              "X_SC": -7005.6, "Y_SC": 567.2, "Z_SC": 287.7, "VX_SC": 0.1, "VY_SC": 1.0, "VZ_SC": 7.4,
              "X_SC_START": 1.0, "Y_SC_START": 2.0, "Z_SC_START": 3.0, "X_SC_END": 4.0, "Y_SC_END": 5.0,
              "Z_SC_END": 6.0, "XPOSURE": 113.58})
    s = LK.observer_state_from_header(h)
    assert s["xyz_km"] == [-7005.6, 567.2, 287.7] and s["mjd_utc_mid"] == 60843.5
    h["XYZ_SC_SYSTEM"] = "BARYCENTER"
    with pytest.raises(ValueError):
        LK.observer_state_from_header(h)
    h["XYZ_SC_SYSTEM"] = "GEOCENTER"
    del h["X_SC"]
    with pytest.raises(KeyError):
        LK.observer_state_from_header(h)


def test_barycentric_observer_against_own_low_precision_formula():
    mjd = np.array([60843.5, 60900.0, 61000.25])
    obs = np.array([[-7005.6, 567.2, 287.7]] * 3)
    bary = LK.observer_barycentric_km(mjd, obs) / LK.AU_KM
    earth_helio = LK._earth_heliocentric_lowprec_au(LK.utc_to_tt_mjd(mjd))
    # We allow the Sun's barycentric offset (< 0.01 au) plus the formula's error.
    assert np.all(np.linalg.norm(bary - earth_helio, axis=1) < 0.012)


def test_parallax_reduction_restores_linear_motion_for_a_near_object():
    rng = np.random.default_rng(8)
    mover = [dict(rate_arcsec_h=60.0, pa_deg=70.0, ra=200.0, dec=-8.0, distance_au=0.1)]
    det, truth = LK.synthetic_field(rng, n_static=0, n_spurious_per_exposure=0, movers=mover, p_detect=1.0,
                                    sigma_range=(0.3, 0.3), observer=LK.leo_observer_xyz_km)
    # We use exhaustive mode so that the comparison is about the geometry only:
    # with this seed the grow gate drops one true point at 4.0 sigma (a gate miss
    # that grow accepts by design; see m3_linking_design.md section 4).
    base = dict(v_max_arcsec_h=100, dt_max_hours=80, systematic_arcsec=0.0, accel_sigma_arcsec_h2=0.0,
                mode="exhaustive")
    raw = LK.link_detections(det, LK.LinkParams(**base))
    fixed = LK.link_detections(det, LK.LinkParams(**base, geometry="geocentric_at_distance", distance_au=0.1))
    n_raw = max((t.n for t in raw.tracklets), default=0)
    n_fixed = max((t.n for t in fixed.tracklets), default=0)
    assert n_fixed == len(det) and n_raw < len(det)


# ---------------------------------------------------------------------------
# REAL regression: the project's measured positions of KNOWN asteroids
# ---------------------------------------------------------------------------

EVIDENCE = Path(__file__).resolve().parents[2] / "submission" / "evidence"
# We use the recommended settings: every default (0.4" allowance, 0.03"/h^2
# prior, >= 5 nodes in >= 3 visits, grow + skip + re-attachment, no stationary rule) plus a rate bound and
# a gap bound that bridges the longest gap of these cadences (42.3 h).
RECOMMENDED = dict(dt_max_hours=48.0)


# Detections for a named case from the stored motion evidence; skip the test when that file is absent.
def _evidence_detections(case):
    if case == "Kleopatra":
        f = EVIDENCE / "motion_check.json"
        if not f.exists():
            pytest.skip("evidence file absent")
        exps = json.loads(f.read_text())["exposures"]
    else:
        f = EVIDENCE / "motion_followup.json"
        if not f.exists():
            pytest.skip("evidence file absent")
        cases = json.loads(f.read_text())["validation_cases"]
        exps = next(c for c in cases if case in c["object"])["exposures"]
    ex = [e for e in exps if e.get("measured") and "ra" in e["measured"]]
    # We take the spacecraft vectors from the evidence (Kleopatra) or from the
    # header extract matched by cutout SHA-256 (Tamriko, Eros).
    vec = {}
    vf = EVIDENCE / "linking_observer_vectors.json"
    if case != "Kleopatra" and vf.exists():
        objs = json.loads(vf.read_text())["objects"]
        rows = next(v for k, v in objs.items() if case in k)
        vec = {r["cutout_sha256"]: r["spacecraft_xyz_km"] for r in rows}
    obs = [e.get("spacecraft_xyz_km") or vec.get(e["cutout_sha256"]) for e in ex]
    det = LK.make_detections(det_id=[f"{case}-{k:02d}" for k in range(len(ex))],
                             ra=[e["measured"]["ra"] for e in ex], dec=[e["measured"]["dec"] for e in ex],
                             mjd_utc=[e["mjd_mid"] for e in ex],
                             sigma_arcsec=[e["measured"]["err_arcsec"] for e in ex],
                             exposure_id=[e["obs_id"] + "/" + e["detector"] for e in ex],
                             detector=[e["detector"] for e in ex],
                             obs_xyz_km=None if any(o is None for o in obs) else obs)
    return det, ex


@pytest.mark.parametrize("case,n_det,n_nodes", [("Kleopatra", 31, 18), ("Tamriko", 23, 17)])
def test_real_known_asteroid_links_into_one_tracklet(case, n_det, n_nodes):
    det, _ = _evidence_detections(case)
    assert len(det) == n_det
    res = LK.link_detections(det, LK.LinkParams(v_max_arcsec_h=20.0, **RECOMMENDED))
    assert res.n_active == n_nodes
    assert len(res.tracklets) == 1
    tr = res.tracklets[0]
    assert tr.n == n_nodes and tr.n_detections == n_det
    assert tr.fit_p_value >= 1e-3 and tr.n_trimmed == 0


def test_real_kleopatra_needs_the_floor_and_the_curvature_prior():
    # In the observed frame the 0.4" allowance is what absorbs the spacecraft
    # parallax (~0.5" rms non-quadratic): without it, or without the prior, the
    # track does not link as one set. This is a statement about the observed
    # frame, not evidence that 0.4" is the astrometric error.
    det, _ = _evidence_detections("Kleopatra")
    for change in (dict(systematic_arcsec=0.0), dict(systematic_arcsec=0.15),
                   dict(accel_sigma_arcsec_h2=0.0)):
        res = LK.link_detections(det, LK.LinkParams(v_max_arcsec_h=20.0, **{**RECOMMENDED, **change}))
        assert max((t.n for t in res.tracklets), default=0) < 18, change


# We search geocentric distances 1.5-5 au (1/D step 0.1) for the two main-belt
# targets, and 0.2-5 au for Eros.
MAIN_BELT_GRID = dict(d_min_au=1.5, d_max_au=5.0)


@pytest.mark.parametrize("case,v_max,n_nodes,grid", [
    ("Kleopatra", 20.0, 18, MAIN_BELT_GRID), ("Tamriko", 20.0, 17, MAIN_BELT_GRID),
    ("Eros", 120.0, 10, dict(d_min_au=0.2, d_max_au=5.0))])
def test_real_targets_link_with_the_parallax_removed_and_a_small_allowance(case, v_max, n_nodes, grid):
    # With the spacecraft parallax removed for a hypothesised
    # distance (header vectors), all three known asteroids link as one full
    # tracklet with a 0.15" allowance (the mover-vs-Horizons residual rms is
    # 0.17-0.18" for Kleopatra and Eros).
    det, _ = _evidence_detections(case)
    assert np.all(np.isfinite(det.obs_xyz_km))
    p = LK.LinkParams(v_max_arcsec_h=v_max, systematic_arcsec=0.15, **RECOMMENDED)
    res = LK.link_distance_grid(det, p, LK.inverse_distance_grid(step_inv_au=0.1, **grid))
    assert res.status == "OK"
    assert [t.n for t in res.tracklets] == [n_nodes]
    tr = res.tracklets[0]
    assert tr.fit_p_value >= 1e-3 and tr.n_detections == len(det)


def test_real_kleopatra_free_inverse_distance_matches_horizons():
    # One extra linear parameter q = 1/D fitted with the evidence's own
    # spacecraft vectors recovers the Horizons distance and leaves ~0.15" rms.
    det, ex = _evidence_detections("Kleopatra")
    f = LK.fit_motion_with_parallax(det.mjd_utc, det.ra, det.dec, np.sqrt(det.sigma_arcsec ** 2 + 0.15 ** 2),
                                    det.obs_xyz_km)
    q_true = 1.0 / np.median([e["delta_au"] for e in ex])
    assert abs(f["inv_distance_au"] - q_true) < 3 * f["inv_distance_err"]
    assert f["resid_rms_arcsec_per_axis"] < 0.2 and f["chi2"] / f["dof"] < 1.5


@pytest.mark.parametrize("floor", [0.3, 0.35, 0.4])
def test_real_grow_returns_the_full_set_whenever_it_passes_the_fit(floor):
    # At 0.35" the full Kleopatra set passed the final fit (p 0.094)
    # but forward-only grow returned 17 nodes. We count such cases: there must
    # be none.
    det, _ = _evidence_detections("Kleopatra")
    p = LK.LinkParams(v_max_arcsec_h=20.0, systematic_arcsec=floor, **RECOMMENDED)
    t, u, s, rep, stat, act, _ = LK._prepare(det, p)
    k = np.nonzero(act)[0]
    full_ok = LK.accept_path(list(k), t, u, s, _visits_for(t, k, p), p) is not None
    res = LK.link_detections(det, p)
    if full_ok:
        assert [tr.n for tr in res.tracklets] == [k.size]


# Visit numbers for the kept detections only, found from the time gaps between them.
def _visits_for(t, k, p):
    v = np.zeros(t.size, int)
    v[k] = LK.visit_ids(t[k], p.visit_gap_hours)
    return v


# The exposures of the Kleopatra run, one entry per observation id, from the stored motion evidence.
def _kleopatra_cadence():
    f = EVIDENCE / "motion_check.json"
    if not f.exists():
        pytest.skip("evidence file absent")
    ep = {}
    for e in json.loads(f.read_text())["exposures"]:
        ep.setdefault(e["obs_id"], (e["obs_id"], e["mjd_mid"], e["spacecraft_xyz_km"]))
    return sorted(ep.values(), key=lambda r: r[1])


def test_control_fields_give_no_false_tracklets_with_five_nodes():
    # On SYNTHETIC control fields (no mover; benchmark clutter,
    # real Kleopatra cadence) the old 4-node minimum accepted ~0.22 pure-clutter
    # 4-chains per field. With 5 nodes (and the re-attachment pass, which can
    # turn a 4-node seed into a 5-node set) we expect ~1e-4 per field.
    epochs = _kleopatra_cadence()
    n_false = 0
    for sd in range(20):
        rng = np.random.default_rng(9000 + sd)
        det, truth = LK.synthetic_field(rng, epochs=epochs, movers=[], sigma_range=(0.2, 0.8))
        res = LK.link_detections(det, LK.LinkParams(v_max_arcsec_h=150, dt_max_hours=48, v_min_arcsec_h=1.0,
                                                    stationary_dt_hours=6))
        n_false += len(res.tracklets)
    assert n_false == 0


def test_distance_grid_sums_counters_and_reports_per_hypothesis_status():
    # We check that grid totals equal the sum over single-hypothesis runs and each hypothesis keeps its status.
    import dataclasses

    import numpy as np
    det, _truth = _field_with_movers(1)
    p = _params()
    qs = np.array([0.5, 1.0])
    res = LK.link_distance_grid(det, p, qs)
    singles = [LK.link_detections(det, dataclasses.replace(
        p, geometry="geocentric_at_distance", distance_au=float(1.0 / q), report="all", resolve_conflicts=False)) for q in qs]
    assert res.n_edges == sum(r.n_edges for r in singles)
    assert res.n_paths_fitted == sum(r.n_paths_fitted for r in singles)
    assert [d for d, _ in res.hypothesis_status] == [2.0, 1.0]
    assert all(st == "OK" for _, st in res.hypothesis_status)


def _four_point_mover(gap_h):
    # We place one mover (2 arcsec/h) at four exposures separated by gap_h hours.
    t = np.arange(4) * gap_h
    ra, dec = _line(t)
    return LK.make_detections(det_id=list("abcd"), ra=ra, dec=dec, mjd_utc=60000.0 + t / 24,
                              sigma_arcsec=[0.5] * 4, exposure_id=[f"e{k}" for k in range(4)])


def test_dt_max_hours_is_an_inclusive_upper_bound_on_the_link_gap():
    p = _params(v_max_arcsec_h=10, dt_max_hours=24, stationary_dt_hours=None, v_min_arcsec_h=0.5, min_detections=4)
    assert len(LK.link_detections(_four_point_mover(20.0), p).tracklets) == 1
    assert len(LK.link_detections(_four_point_mover(30.0), p).tracklets) == 0


def test_distance_grid_gives_no_false_tracklets_on_mover_free_fields():
    # We use mover-free fields and six distance hypotheses; any tracklet there is a false link.
    n_false = 0
    for sd in range(5):
        rng = np.random.default_rng(9100 + sd)
        det, _truth = LK.synthetic_field(rng, movers=[], sigma_range=(0.2, 0.8))
        p = LK.LinkParams(v_max_arcsec_h=150, dt_max_hours=48, v_min_arcsec_h=2.0, stationary_dt_hours=6)
        res = LK.link_distance_grid(det, p, np.array([0.05, 0.1, 0.25, 0.5, 1.0, 2.0]))
        n_false += len(res.tracklets)
    assert n_false == 0
