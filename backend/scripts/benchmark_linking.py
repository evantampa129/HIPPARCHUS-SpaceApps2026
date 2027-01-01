"""Benchmark and validation run for the M3 linking engine (hipparchus.linking).

Writes submission/benchmark/linking_benchmark.json. Offline: no network, no
downloads. Every linking number in the output is on SYNTHETIC data and is
labelled so. The only real data read are:

  - submission/evidence/motion_check.json and motion_followup.json (Kleopatra,
    Tamriko, Eros: demonstration targets of earlier runs),
  - the cached Kleopatra cutout headers in data/cache/ (located through the
    cutout cache key of the evidence URLs; nothing else in the cache is opened),
  - the cached JPL Horizons spacecraft vectors in data/cache/followup/horizons_vec_*.

The injection experiment observes synthetic two-body movers from the real
spacecraft positions and cadence of the Kleopatra exposures.

Run from backend/:  .venv/bin/python scripts/benchmark_linking.py [--quick]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import sys
import time
import tracemalloc
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import numpy as np

# Repository root, with the backend on the import path.
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from astropy.utils import iers

iers.conf.auto_download = False  # We never let astropy reach the network.

from hipparchus import linking as LK
from hipparchus.cutouts import _key as cutout_key

OUT = ROOT / "submission" / "benchmark" / "linking_benchmark.json"
CACHE = ROOT / "data" / "cache"
SYN = ("SYNTHETIC: generated detections; error law and motion (linear or two-body) as stated per section; "
       "says nothing about real SPHEREx data")
# We print one line per finished section so that a long run can be followed.


# ---------------------------------------------------------------------------
# Real geometry checks (demonstration targets only)
# ---------------------------------------------------------------------------

# Load the cached Horizons spacecraft vectors as (mjd, xyz) rows.
def _horizons_vectors():
    """(mjd_utc, xyz_km) rows from every cached Horizons VECTORS answer (geocentric, ICRF)."""
    rows = []
    for f in sorted((CACHE / "followup").glob("horizons_vec_*")):
        res = json.loads(f.read_text())["result"]
        if "Reference frame : ICRF" not in res or "Center body name: Earth (399)" not in res:
            continue
        for line in res.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines():
            parts = line.split(",")
            rows.append((float(parts[0]) - 2400000.5, [float(x) for x in parts[2:5]]))
    return rows


# Find the cached vector whose time matches mjd within tol_s seconds.
def _match(rows, mjd, tol_s=0.01):
    for m, xyz in rows:
        if abs(m - mjd) * 86400 <= tol_s:
            return np.array(xyz)
    return None


# Tangent-plane offset of a position from a reference position.
def _tan_offset(ra, dec, ra0, dec0):
    x, y = LK._tangent(LK.radec_to_unit(ra0, dec0), np.atleast_2d(LK.radec_to_unit(ra, dec)))
    return np.array([x[0], y[0]])


# Check the linking geometry against Horizons for the real demonstration targets.
def geometry_real():
    from astropy.io import fits
    out = {"label": "REAL headers and evidence of demonstration targets (Kleopatra, Tamriko, Eros); no holdout data"}
    vec = _horizons_vectors()
    out["horizons_vector_rows_cached"] = len(vec)

    mc = json.loads((ROOT / "submission/evidence/motion_check.json").read_text())
    hdr_rows = []
    for e in mc["exposures"]:
        s = urlsplit(e["cutout_url"])
        q = parse_qs(s.query)
        ra, dec = map(float, q["center"][0].split(","))
        path = CACHE / f"{cutout_key(e['cutout_url'].split('?')[0], ra, dec, float(q['size'][0]))}.fits"
        if not path.exists():
            continue
        raw = path.read_bytes()
        state = LK.observer_state_from_header(fits.getheader(path, "IMAGE"))
        hz = _match(vec, state["mjd_utc_mid"])
        r = np.array(state["xyz_km"])
        geo, sc = e["horizons_geocentric"], e["horizons_spherex"]
        pred_sc = LK.geocentric_to_observer(geo["ra"], geo["dec"], e["delta_au"], r)
        back_geo = LK.observer_to_geocentric(sc["ra"], sc["dec"], r, e["delta_au"])
        meas = e.get("measured")
        if meas:
            meas_geo = LK.observer_to_geocentric(meas["ra"], meas["dec"], r, e["delta_au"])
            raw_g = float(LK.angle_arcsec(LK.radec_to_unit(meas["ra"], meas["dec"]),
                                          LK.radec_to_unit(geo["ra"], geo["dec"])))
            red_g = float(LK.angle_arcsec(LK.radec_to_unit(*meas_geo), LK.radec_to_unit(geo["ra"], geo["dec"])))
        else:
            raw_g = red_g = None
        hdr_rows.append({
            "obs_id": e["obs_id"],
            "sha256_matches_evidence": hashlib.sha256(raw).hexdigest() == e["cutout_sha256"],
            "header_minus_evidence_xyz_km": float(np.linalg.norm(r - np.array(e["spacecraft_xyz_km"]))),
            "header_minus_horizons_xyz_km": None if hz is None else float(np.linalg.norm(r - hz)),
            "sc_move_during_exposure_km": float(np.linalg.norm(np.array(state["xyz_km_end"])
                                                               - np.array(state["xyz_km_start"]))),
            "parallax_horizons_arcsec": e["parallax_spherex_minus_geo_arcsec"],
            "parallax_bound_arcsec": float(LK.parallax_bound_arcsec(np.linalg.norm(r), e["delta_au"])),
            "our_sc_pred_minus_horizons_sc_arcsec": float(LK.angle_arcsec(
                LK.radec_to_unit(*pred_sc), LK.radec_to_unit(sc["ra"], sc["dec"]))),
            "our_geo_from_sc_minus_horizons_geo_arcsec": float(LK.angle_arcsec(
                LK.radec_to_unit(*back_geo), LK.radec_to_unit(geo["ra"], geo["dec"]))),
            "measured_vs_horizons_geo_raw_arcsec": raw_g,
            "measured_reduced_to_geo_vs_horizons_geo_arcsec": red_g,
        })
    k = {"n_exposures": len(hdr_rows), "per_exposure": hdr_rows}
    if hdr_rows:
        def col(name):
            v = np.array([r[name] for r in hdr_rows if r[name] is not None], float)
            return {"median": float(np.median(v)), "max": float(v.max()), "n": int(v.size)} if v.size else None
        k["summary"] = {name: col(name) for name in hdr_rows[0] if name not in ("obs_id", "sha256_matches_evidence")}
        k["all_sha256_match"] = all(r["sha256_matches_evidence"] for r in hdr_rows)
        k["header_cards_found"] = ["XYZ_SC_SYSTEM='GEOCENTER'", "VXYZ_SC_SYSTEM='GEOCENTER'",
                                   "X_SC/Y_SC/Z_SC (+_START/_END) [km]", "VX_SC/VY_SC/VZ_SC (+_START/_END) [km/s]",
                                   "TIMESYS='UTC'", "RADESYS='ICRS'", "MJD-BEG/MJD-AVG/MJD-END", "XPOSURE [s]"]
        k["header_cards_absent"] = ["no barycentric or heliocentric observer position",
                                    "no Earth position (must come from an ephemeris)"]
    out["kleopatra_headers"] = k

    # We fit one geocentric distance per object to the Horizons-predicted
    # geocentric-minus-SPHEREx offsets of the follow-up cases. The measured
    # position cancels in resid_spherex - resid_geocentric, so this checks only
    # our geometry against Horizons, with the spacecraft vector from the cache.
    from scipy.optimize import minimize_scalar
    fu = json.loads((ROOT / "submission/evidence/motion_followup.json").read_text())
    cases = []
    for c in fu["validation_cases"]:
        pts = []
        for e in c["exposures"]:
            m = e.get("measured") or {}
            if "resid_vs_geocentric_arcsec" not in m:
                continue
            r = _match(vec, e["mjd_mid"])
            if r is None:
                continue
            target = np.array([m["resid_ra_cosdec_arcsec"], m["resid_dec_arcsec"]]) - np.array(
                m["resid_vs_geocentric_arcsec"])
            pts.append((e["horizons_spherex"]["ra"], e["horizons_spherex"]["dec"], r, target))
        if len(pts) < 3:
            cases.append({"object": c["object"], "n_used": len(pts), "note": "too few exposures with cached vectors"})
            continue

        def resid(logd):
            out_ = []
            for ra, dec, r, tgt in pts:
                g = LK.observer_to_geocentric(ra, dec, r, math.exp(logd))
                out_.append(_tan_offset(g[0], g[1], ra, dec) - tgt)
            return np.array(out_)

        best = minimize_scalar(lambda x: float(np.sum(resid(x) ** 2)), bounds=(math.log(0.02), math.log(50)),
                               method="bounded", options={"xatol": 1e-8})
        rr = np.hypot(*resid(best.x).T)
        tg = np.array([np.hypot(*p[3]) for p in pts])
        cases.append({"object": c["object"], "n_used": len(pts), "fitted_geocentric_distance_au": math.exp(best.x),
                      "offset_size_arcsec": {"median": float(np.median(tg)), "max": float(tg.max())},
                      "model_residual_arcsec": {"median": float(np.median(rr)), "max": float(rr.max())}})
    out["followup_distance_fit"] = {
        "method": "single geocentric distance D fitted to Horizons (geocentric - SPHEREx) offsets, "
                  "spacecraft position from cached Horizons vectors",
        "cases": cases}

    mjd = np.array([60843.5, 60862.6])
    xyz = np.array([[-7005.6, 567.2, 287.7]] * 2)
    bary = LK.observer_barycentric_km(mjd, xyz) / LK.AU_KM
    low = LK._earth_heliocentric_lowprec_au(LK.utc_to_tt_mjd(mjd))
    out["barycentric_check"] = {
        "method": "astropy get_body_barycentric (builtin, ERFA epv00) + header xyz vs our own low-precision "
                  "heliocentric Earth formula; difference includes the Sun's barycentric offset (< 0.01 au)",
        "difference_au": [float(x) for x in np.linalg.norm(bary - low, axis=1)]}
    out["time_scales"] = {"tt_minus_utc_s_at_60843": float((LK.utc_to_tt_mjd([60843.5])[0] - 60843.5) * 86400)}
    return out


# ---------------------------------------------------------------------------
# Real regression: the project's measured positions of KNOWN asteroids
# ---------------------------------------------------------------------------

def _evidence_detections(case):
    # We reuse the test helper so that the benchmark and the tests read the
    # evidence (and the header spacecraft vectors) in exactly the same way.
    sys.path.insert(0, str(ROOT / "backend" / "tests"))
    from test_linking import _evidence_detections as ev
    return ev(case)[0]


REAL_CASES = (("Kleopatra", 20.0, (1.5, 5.0)), ("Tamriko", 20.0, (1.5, 5.0)), ("Eros", 120.0, (0.2, 5.0)))


# Flatten the tracklets of a linking result into output rows.
def _tr_rows(r):
    return [{"n_nodes": t.n, "n_detections": t.n_detections, "n_visits": t.n_visits,
             "chi2_per_dof": t.chi2 / t.dof, "fit_p_value": t.fit_p_value, "max_norm_resid": t.max_norm_resid,
             "rate_arcsec_h": t.rate_arcsec_h, "accel_arcsec_h2": [t.accel_ra_cosdec_arcsec_h2, t.accel_dec_arcsec_h2],
             "distance_au_hypothesis": t.distance_au_hypothesis, "n_trimmed": t.n_trimmed} for t in r.tracklets]


def _full_set_check(det, p):
    """(full set of active nodes passes the final fit?, longest returned tracklet)."""
    t, u, s, rep, stat, act, _ = LK._prepare(det, p)
    k = np.nonzero(act)[0]
    v = np.zeros(t.size, int)
    v[k] = LK.visit_ids(t[k], p.visit_gap_hours)
    return LK.accept_path(list(k), t, u, s, v, p) is not None, int(k.size)


# Run the linker on the stored positions of three known asteroids under several settings.
def real_regression():
    rows = []
    for case, vmax, grid in REAL_CASES:
        det = _evidence_detections(case)
        qs = LK.inverse_distance_grid(*grid, 0.1)
        for name, kw, use_grid in (("observed_defaults", {}, False), ("observed_no_floor", dict(systematic_arcsec=0.0), False),
                                   ("observed_linear", dict(accel_sigma_arcsec_h2=0.0), False),
                                   ("parallax_grid_0.15", dict(systematic_arcsec=0.15), True),
                                   ("parallax_grid_0.40", {}, True)):
            p = LK.LinkParams(v_max_arcsec_h=vmax, dt_max_hours=48.0, **kw)
            r = LK.link_distance_grid(det, p, qs) if use_grid else LK.link_detections(det, p)
            rows.append({"object": case, "variant": name, "changed": kw, "n_detections_input": len(det),
                         "n_nodes": r.n_active, "n_duplicates_combined": r.n_duplicates_merged, "status": r.status,
                         "n_reattached": r.n_reattached, "tracklets": _tr_rows(r)})
    return {"label": "REAL: the project's own measured SPHEREx positions of three KNOWN asteroids "
                     "(submission/evidence/; spacecraft vectors: motion_check.json for Kleopatra, "
                     "linking_observer_vectors.json for Tamriko and Eros); a regression test, not a discovery",
            "params": {"observed_defaults": "all defaults (0.4\" model-error allowance, 0.03\"/h^2 prior, >= 5 "
                                            "nodes, >= 3 visits, grow + re-attachment), v_max 20 (Eros 120), dt_max 48 h",
                       "parallax_grid": "link_distance_grid over 1/D step 0.1 (1.5-5 au; Eros 0.2-5 au)"},
            "rows": rows}


# Vary settings one at a time to see which ones the real regression depends on.
def sensitivity_grid():
    """Review H2: which settings does the real regression depend on?"""
    rows = []
    for case, vmax, grid in REAL_CASES[:2]:
        det = _evidence_detections(case)
        qs = LK.inverse_distance_grid(*grid, 0.1)
        settings = [dict(systematic_arcsec=f) for f in (0.1, 0.15, 0.2, 0.3, 0.35, 0.38, 0.4, 0.5)] + \
                   [dict(dt_max_hours=d) for d in (24.0, 30.0, 36.0, 43.0)] + \
                   [dict(gate_miss_prob=g, edge_miss_prob=g) for g in (1e-2, 1e-4)] + \
                   [dict(accel_sigma_arcsec_h2=a) for a in (0.005, 0.01, 0.1)]
        for kw in settings:
            for frame in ("observed", "parallax_grid"):
                base = dict(v_max_arcsec_h=vmax, dt_max_hours=48.0)
                if frame == "parallax_grid":
                    base["systematic_arcsec"] = 0.15
                p = LK.LinkParams(**{**base, **kw})
                r = LK.link_distance_grid(det, p, qs) if frame == "parallax_grid" else LK.link_detections(det, p)
                ok, n_act = _full_set_check(det, LK.LinkParams(**{**base, **kw, "geometry": "as_observed"})) \
                    if frame == "observed" else (None, r.n_active)
                longest = max((t.n for t in r.tracklets), default=0)
                rows.append({"object": case, "frame": frame, "changed": kw, "n_nodes": n_act, "longest": longest,
                             "full": longest == n_act, "full_set_passes_fit": ok,
                             "full_set_passes_but_not_returned": bool(ok) and longest != n_act})
    return {"label": "REAL (two KNOWN asteroids): one setting changed at a time from the defaults",
            "rows": rows}


# Two-body movers on the real cadence, with the true error larger than the stated one.
def holdout_two_body(seeds):
    """Review H2 hold-out: mover-only two-body objects on the real cadence, true error 0.17\", stated 0.12\"."""
    # We note the cost: one seed (12 cells, observed + 19-hypothesis grid) took
    # more than 120 s on a loaded 4-core machine, so 40 seeds is well over an hour.
    epochs = _kleopatra_epochs()
    tmid = 0.5 * (epochs[0][1] + epochs[-1][1])
    classes = {"hungaria": (1.9, 1.9), "inner_belt": (2.2, 2.5), "mid_belt": (2.5, 2.9), "outer_belt": (2.9, 3.3),
               "hilda": (3.9, 3.9), "trojan": (5.2, 5.2)}
    qs = LK.inverse_distance_grid(0.5, 7.0, 0.1)
    rows = []
    for elong in ((90.0, 180.0), (85.0, 95.0)):
        for cname, a_rng in classes.items():
            agg = {"observed_full": 0, "grid_full": 0, "observed_full_set_passes_but_not_returned": 0}
            for sd in range(seeds):
                rng = np.random.default_rng(7000 + sd)
                tr = LK.two_body_track(rng.uniform(*a_rng), rng.uniform(*elong), rng.uniform(-10, 10), tmid)
                ra, dec = tr(tmid, np.zeros(3))
                det, truth = LK.synthetic_field(rng, epochs=epochs, ra0=float(ra[0]), dec0=float(dec[0]),
                                                movers=[{"track": tr}], n_static=0, n_spurious_per_exposure=0,
                                                p_detect=1.0, sigma_range=(0.12, 0.12), sigma_true_scale=0.17 / 0.12)
                p = LK.LinkParams(v_max_arcsec_h=60.0, dt_max_hours=48.0)
                r = LK.link_detections(det, p)
                n = len(det)
                obs_full = any(t.n_detections == n for t in r.tracklets)
                ok, _ = _full_set_check(det, p)
                agg["observed_full"] += obs_full
                agg["observed_full_set_passes_but_not_returned"] += int(ok and not obs_full)
                g = LK.link_distance_grid(det, LK.LinkParams(v_max_arcsec_h=60.0, dt_max_hours=48.0,
                                                             systematic_arcsec=0.15), qs)
                agg["grid_full"] += any(t.n_detections == n for t in g.tracklets)
            rows.append({"class": cname, "a_au": a_rng, "elongation_deg": elong, "n_runs": seeds, **agg})
    return {"label": "SYNTHETIC two-body movers (no clutter) on the REAL Kleopatra cadence and header vectors",
            "errors": "true Gaussian 0.17\" per axis, stated 0.12\" (the bright-mover residual vs Horizons)",
            "engines": {"observed": "defaults, v_max 60, dt_max 48", "grid": "link_distance_grid D 0.5-7 au, "
                        "1/D step 0.1, allowance 0.15\""},
            "rows": rows}


# Constructed case: an exact straight mover plus one off-line spurious point, linked under several option settings.
def diversion_counterexample():
    cosd = math.cos(math.radians(20.0))
    t_h = np.array([0.0, 0.04, 6.0, 12.0, 24.0, 3.0])
    x = 5.0 * t_h
    y = np.r_[np.zeros(5), 30.0]
    det = LK.make_detections(det_id=["m0", "m1", "m2", "m3", "m4", "sp"], ra=150 + x / 3600 / cosd,
                             dec=20 + y / 3600, mjd_utc=60000 + t_h / 24, sigma_arcsec=[0.3] * 6,
                             exposure_id=[f"e{k}" for k in range(6)])
    out = {}
    for name, kw in (("default", {}), ("no_skip", dict(max_skips=0)), ("no_reattach", dict(reattach=False)),
                     ("neither", dict(max_skips=0, reattach=False)), ("exhaustive", dict(mode="exhaustive"))):
        r = LK.link_detections(det, LK.LinkParams(v_max_arcsec_h=150, dt_max_hours=48, **kw))
        out[name] = [list(t.det_ids) for t in r.tracklets]
    return {"label": "deterministic counterexample (review H4): exact 5\"/h mover at 0, 0.04, 6, 12, 24 h and one "
                     "spurious point 30\" off at 3 h", "reported": out}


# ---------------------------------------------------------------------------
# Synthetic experiments
# ---------------------------------------------------------------------------

# Synthetic field of static sources, spurious detections and movers, scaled to a given half-width.
def _scaled_field(rng, hw, movers_per_deg2=20.0, rates=(3, 10, 30), sigma=(0.2, 0.8)):
    area = (2 * hw) ** 2
    nm = max(1, int(round(movers_per_deg2 * area)))
    movers = [dict(rate_arcsec_h=float(rng.choice(rates)), pa_deg=float(rng.uniform(0, 360)),
                   ra=200 + rng.uniform(-hw, hw) * 0.8 / math.cos(math.radians(8)),
                   dec=-8 + rng.uniform(-hw, hw) * 0.8) for _ in range(nm)]
    return LK.synthetic_field(rng, half_width_deg=hw, n_static=int(600 * area),
                              n_spurious_per_exposure=40 * area, movers=movers, sigma_range=sigma)


def _index_workload(det, p, method):
    """The three index uses of the engine: duplicates and stationary test (all
    detections, small radius) and edges (active detections, rate radius)."""
    t = LK.utc_to_tt_mjd(det.mjd_utc)
    u = LK.radec_to_unit(det.ra, det.dec)
    s = np.sqrt(det.sigma_arcsec ** 2 + p.systematic_arcsec ** 2)
    q = LK.LinkParams(**{**p.__dict__, "index": method})
    t0 = time.perf_counter()
    rep = LK.merge_duplicates(det, t, u, s, q)
    stat = LK.flag_stationary(t, u, s, rep == np.arange(len(det)), q)
    t1 = time.perf_counter()
    act = np.nonzero((rep == np.arange(len(det))) & ~stat)[0]
    e = LK.build_edges(t[act], u[act], s[act], det.exposure_id[act], q)
    t2 = time.perf_counter()
    return {"dup_stationary_s": t1 - t0, "edges_s": t2 - t1}, (rep, stat, e[0], e[1])


# Compare the spatial index methods on the same synthetic fields.
def index_comparison(sizes):
    rows = []
    p = LK.LinkParams(v_max_arcsec_h=50, dt_max_hours=30, stationary_dt_hours=6, v_min_arcsec_h=2.0)
    for hw in sizes:
        rng = np.random.default_rng(11)
        det, _ = _scaled_field(rng, hw)
        res, ref = {}, None
        for m in ("kdtree", "healpix", "allpairs"):
            if m == "allpairs" and len(det) > 10000:
                res[m] = {"skipped": "O(N^2) reference limited to N <= 10000"}
                continue
            tm, out = _index_workload(det, p, m)
            # We measure memory in a second, separate run: tracemalloc slows
            # Python-object allocation and would distort the timing.
            tracemalloc.start()
            _index_workload(det, p, m)
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            if ref is None:
                ref = out
            same = all(np.array_equal(x, y) for x, y in zip(out, ref))
            res[m] = {**tm, "peak_traced_mb": peak / 2 ** 20, "n_edges": int(out[2].size),
                      "n_stationary": int(out[1].sum()), "identical_to_kdtree": bool(same)}
        rows.append({"n_detections": len(det), "half_width_deg": hw, "methods": res})
    return {"label": SYN, "params": {"v_max_arcsec_h": 50, "dt_max_hours": 30, "stationary_dt_hours": 6},
            "workload": "duplicate merge + stationary test on all detections, then edge search on the remaining "
                        "active detections (exactly what link_detections does)",
            "note": "identical_to_kdtree compares duplicate representatives, stationary flags and edge arrays; "
                    "tracemalloc counts numpy/Python allocations, not the C++ tree of cKDTree",
            "rows": rows}


# Measure how runtime and memory grow with field size.
def scaling(sizes):
    rows = []
    p = LK.LinkParams(v_max_arcsec_h=50, dt_max_hours=30, stationary_dt_hours=6, v_min_arcsec_h=2.0)
    for hw in sizes:
        rng = np.random.default_rng(12)
        det, truth = _scaled_field(rng, hw)
        t0 = time.perf_counter()
        r = LK.link_detections(det, p)
        tot = time.perf_counter() - t0
        sc = LK.score_against_truth(r, truth)
        rows.append({"n_detections": len(det), "half_width_deg": hw, "total_s": tot, **r.summary(),
                     "score": {k: v for k, v in sc.items() if k not in ("fragments", "best_fraction")},
                     "n_fragmented": int(sum(f > 1 for f in sc["fragments"]))})
    return {"label": SYN + " (linear movers, 6 visits x 2 exposures over 72 h)",
            "params": {"v_max_arcsec_h": 50, "dt_max_hours": 30, "stationary_dt_hours": 6, "v_min_arcsec_h": 2.0,
                       "mode": "grow", "other": "defaults"},
            "density_per_deg2": {"static": 600, "spurious_per_exposure": 40, "movers": 20},
            "rows": rows}


# Real exposure times and spacecraft positions used as the observing cadence of the injections.
def _kleopatra_epochs():
    """Real cadence and real header spacecraft vectors: one row per Kleopatra exposure in the evidence."""
    mc = json.loads((ROOT / "submission/evidence/motion_check.json").read_text())["exposures"]
    ep = {}
    for e in mc:
        ep.setdefault(e["obs_id"], (e["obs_id"], e["mjd_mid"], e["spacecraft_xyz_km"]))
    return sorted(ep.values(), key=lambda r: r[1])


CLASSES = {
    # We draw the geometry at the mid time: semi-major axis (circular orbit),
    # solar elongation and ecliptic latitude of the object as seen from Earth.
    "main_belt": dict(a=(2.2, 3.3), elong=(90, 180), beta=(-10, 10)),
    "trojan": dict(a=(5.1, 5.3), elong=(90, 180), beta=(-15, 15)),
    "neo_1.1-1.5au": dict(a=(1.1, 1.5), elong=(90, 150), beta=(-20, 20)),
}
# Noise and contamination variants applied to each injection class.
VARIANTS = {
    "gauss_uniform": {},
    "student_t3": dict(noise="t3"),
    "mix_5pct_5sigma": dict(noise="mix"),
    "clump_fixed": dict(spurious="clump_fixed"),
    "clump_moving": dict(spurious="clump_moving"),
    "true_1.5x_stated": dict(sigma_true_scale=1.5),
}


# Inject synthetic movers of each class and variant and record how many are recovered.
def injection_recovery(seeds, classes, variants):
    epochs = _kleopatra_epochs()
    tmid = 0.5 * (epochs[0][1] + epochs[-1][1])
    p = LK.LinkParams(v_max_arcsec_h=150, dt_max_hours=48, v_min_arcsec_h=1.0, stationary_dt_hours=6)
    grid = []
    for cname in classes:
        cfg = CLASSES.get(cname)
        for vname in variants:
            agg = {"n_findable": 0, "n_complete": 0, "n_all_in_one": 0, "n_any_pure": 0, "n_fragmented": 0,
                   "n_lost": 0, "n_false": 0, "n_contaminated": 0, "n_junk": 0}
            best, rt, rates = [], [], []
            for sd in range(seeds):
                rng = np.random.default_rng(5000 + sd)
                if cfg is None:
                    movers, ra0, dec0 = [], 200.0, -8.0
                else:
                    tr = LK.two_body_track(rng.uniform(*cfg["a"]), rng.uniform(*cfg["elong"]),
                                           rng.uniform(*cfg["beta"]), tmid)
                    ra, dec = tr(tmid, np.zeros(3))
                    movers, ra0, dec0 = [{"track": tr}], float(ra[0]), float(dec[0])
                det, truth = LK.synthetic_field(rng, epochs=epochs, ra0=ra0, dec0=dec0, movers=movers,
                                                sigma_range=(0.2, 0.8), **VARIANTS[vname])
                t0 = time.perf_counter()
                r = LK.link_detections(det, p)
                rt.append(time.perf_counter() - t0)
                sc = LK.score_against_truth(r, truth, min_detections=p.min_detections)
                for k in ("n_findable", "n_complete", "n_all_in_one", "n_any_pure", "n_false",
                          "n_contaminated", "n_junk"):
                    agg[k] += sc[k]
                agg["n_fragmented"] += sum(f > 1 for f in sc["fragments"])
                agg["n_lost"] += sum(f == 0 for f in sc["fragments"])
                best += sc["best_fraction"]
                if r.status != "OK":
                    agg.setdefault("budget_exceeded", 0)
                    agg["budget_exceeded"] = agg["budget_exceeded"] + 1
                if movers:
                    m = [t.rate_arcsec_h for t in r.tracklets]
                    rates += m[:1]
            nf = agg["n_findable"]
            grid.append({"class": cname, "variant": vname, "n_runs": seeds, **agg,
                         "full_track_completeness": agg["n_complete"] / nf if nf else None,
                         "all_in_one_fraction": agg["n_all_in_one"] / nf if nf else None,
                         "any_pure_fragment_fraction": agg["n_any_pure"] / nf if nf else None,
                         "fragmentation_rate": agg["n_fragmented"] / nf if nf else None,
                         "best_fraction_median": float(np.median(best)) if best else None,
                         "best_fraction_min": float(np.min(best)) if best else None,
                         "false_tracklets_per_run": agg["n_false"] / seeds,
                         "median_runtime_s": float(np.median(rt))})
    return {"label": "SYNTHETIC movers on two-body (circular heliocentric) orbits with light time, observed "
                     "from the REAL SPHEREx positions of the 19 Kleopatra exposures (header vectors, real "
                     "cadence 0-75 h); synthetic stars and spurious detections",
            "field": "0.5 x 0.5 deg around the mover, 150 stars, Poisson(10) spurious per exposure, "
                     "one mover per run, detection probability 0.9, stated sigma U(0.2, 0.8) arcsec",
            "params": {"v_max_arcsec_h": 150, "dt_max_hours": 48, "v_min_arcsec_h": 1.0,
                       "stationary_dt_hours": 6, "other": "defaults (grow + skip + re-attachment, 0.4\" "
                       "allowance, 0.03\"/h^2 prior, >= 5 nodes in >= 3 visits, conflicts resolved)"},
            "noise_note": "the synthetic noise has no systematic part and stated sigma U(0.2, 0.8)\" is much "
                          "larger than the real 0.12\"; injection elongations span 90-180 deg although the "
                          "header vectors belong to one pointing near 90 deg (review M2). The non-linear "
                          "SPHEREx-orbit parallax (~0.5\" for main-belt distances) is in the positions and the "
                          "0.4\" allowance absorbs it. The control cells share RNG clutter fields with the mover "
                          "cells, so they are ONE sample, not three",
            "definitions": {
                "full_track_completeness": "one reported tracklet = exactly all detections of the mover",
                "all_in_one_fraction": "one reported tracklet contains all its detections (extras allowed)",
                "any_pure_fragment_fraction": "some reported tracklet of >= min_detections is pure (weak)",
                "fragmentation_rate": "movers split over > 1 reported tracklet of >= 4 of its detections",
                "control": "runs without a mover: every reported tracklet is false"},
            "grid": grid}


# Recover movers placed at known distances to test the parallax model.
def parallax_experiment(distances):
    rows = []
    for D in distances:
        rng = np.random.default_rng(21)
        movers = [dict(rate_arcsec_h=30.0, pa_deg=60.0, ra=200.0, dec=-8.0, distance_au=D)]
        det, truth = LK.synthetic_field(rng, n_static=0, n_spurious_per_exposure=0, movers=movers, p_detect=1.0,
                                        sigma_range=(0.3, 0.3), observer=LK.leo_observer_xyz_km)
        row = {"distance_au": D, "n_detections": len(det),
               "parallax_bound_arcsec": float(LK.parallax_bound_arcsec(7000.0, D))}
        for name, kw in (("as_observed", {}),
                         ("geocentric_true_D", dict(geometry="geocentric_at_distance", distance_au=D)),
                         ("geocentric_2x_D", dict(geometry="geocentric_at_distance", distance_au=2 * D))):
            p = LK.LinkParams(v_max_arcsec_h=100, dt_max_hours=80, systematic_arcsec=0.0,
                              accel_sigma_arcsec_h2=0.0, mode="exhaustive", **kw)
            t, u, s, *_ = LK._prepare(det, p)
            f = LK.fit_motion(t, u, s, 0.0)
            r = LK.link_detections(det, p)
            row[name] = {"chi2_per_dof_all_points": f["chi2"] / f["dof"], "max_norm_resid": float(f["norm_resid"].max()),
                         "longest_tracklet": max((x.n for x in r.tracklets), default=0)}
        rows.append(row)
    return {"label": SYN + "; observer on a synthetic circular 7000 km, 95 min orbit (stand-in for SPHEREx)",
            "mover": "30 arcsec/h geocentric LINEAR motion, sigma 0.3 arcsec, 12 exposures over 72 h; linear "
                     "model, no floor, exhaustive mode, so only the observer geometry is tested",
            "rows": rows}


# Compare the dynamic-programming path search with a brute-force search on small fields.
def dp_brute_summary(n_cases):
    sys.path.insert(0, str(ROOT / "backend" / "tests"))
    from test_linking import _params, _small_field
    agree = total = 0
    paths = []
    for seed in range(n_cases):
        det = _small_field(seed, n_epochs=5 - seed % 2, per_epoch=1 + seed % 2)
        cases = [(det, _params(mode="exhaustive", report="all", accel_sigma_arcsec_h2=acc)) for acc in (0.0, 0.05)]
        # We add the default path (0.4" allowance, prior, 5 nodes, 3 visits).
        cases.append((_small_field(100 + seed, n_epochs=6, per_epoch=1, n_movers=1),
                      LK.LinkParams(v_max_arcsec_h=20.0, dt_max_hours=12.0, mode="exhaustive", report="all")))
        for det, p in cases:
            r = LK.link_detections(det, p)
            bf = LK.brute_force_tracklets(det, p, max_active=16)
            total += 1
            agree += int(r.n_paths_counted == bf["n_paths"] and set(r.accepted_paths) == bf["accepted"])
            paths.append(int(bf["n_paths"]))
    return {"label": SYN, "mode": "exhaustive only (grow has no brute-force equivalent; see the tests)",
            "cases": total, "exact_agreement": agree,
            "constrained_paths_per_case": {"min": min(paths), "max": max(paths)}}


# Run every section (a shorter one with --quick) and write the benchmark file.
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--seeds", type=int, default=20, help="runs per injection cell (full run)")
    ap.add_argument("--out", type=Path, default=None, help="output path (default: the benchmark JSON; "
                    "--quick without --out prints a summary only)")
    a = ap.parse_args()
    t0 = time.perf_counter()
    LK.utc_to_tt_mjd([60000.0])  # We load astropy's leap-second table once, outside the timings.
    if a.quick:
        idx_sizes, sc_sizes, seeds = (0.125,), (0.125,), 1
        classes, variants, dists, ncase = ("main_belt",), ("gauss_uniform",), (0.1, 2.0), 4
        hold_seeds = 2
    else:
        # We run a.seeds injections per cell (default 20, one mover each); the
        # output records the number, so a shorter run is visible as such.
        idx_sizes, sc_sizes, seeds = (0.125, 0.25, 0.5, 1.0), (0.125, 0.25, 0.5), a.seeds
        classes, variants, dists, ncase = (*CLASSES, "control_no_mover"), tuple(VARIANTS), \
            (0.1, 0.5, 2.0, 40.0), 24
        hold_seeds = 40
    out = {"experiment": "M3 linking engine benchmark",
           "status": "EXPERIMENTAL",
           "claim": "none about real objects: no real moving-object result exists (development field has 2 "
                    "INCONCLUSIVE candidates); linking numbers are SYNTHETIC except real_regression, which "
                    "re-links measured positions of three KNOWN asteroids",
           "module": "backend/hipparchus/linking.py"}
    out["geometry_real"] = geometry_real()
    out["real_regression"] = real_regression()
    out["dp_vs_brute_force"] = dp_brute_summary(ncase)
    out["index_comparison"] = index_comparison(idx_sizes)
    out["scaling"] = scaling(sc_sizes)
    out["injection_recovery"] = injection_recovery(seeds, classes, variants)
    out["parallax_experiment"] = parallax_experiment(dists)
    out["sensitivity_grid"] = sensitivity_grid()
    out["holdout_two_body"] = holdout_two_body(hold_seeds)
    out["diversion_counterexample"] = diversion_counterexample()
    out["run"] = {"quick": a.quick, "runtime_s": time.perf_counter() - t0, "python": platform.python_version(),
                  "numpy": np.__version__, "network": "none"}
    dest = a.out or (None if a.quick else OUT)
    if dest is None:
        print(json.dumps(out, indent=1, default=float)[:6000])
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=1, default=float) + "\n")
    print(f"wrote {dest}")


if __name__ == "__main__":
    main()
