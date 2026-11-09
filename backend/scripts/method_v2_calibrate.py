"""Develop and validate ensemble v2 on CALIBRATION FIELDS only (never a round-1 target, never the protected held-out set).

    cd backend
    python scripts/method_v2_calibrate.py select     # choose the calibration fields (Gaia density + SIA coverage); writes submission/method_v2/calibration_fields.json
    python scripts/method_v2_calibrate.py measure    # download larger cutouts and measure field stars; caches the flux tables
    python scripts/method_v2_calibrate.py validate   # false-change rate and injection-recovery (SIMULATED); writes submission/evidence/method_v2_validation.json

The fields are chosen by a fixed rule (below) and are not blind: they are the development data of the method. Nothing from the round-1 targets or from the
private held-out list is read here except as a list of positions to stay away from.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "scripts"))

import run_blind_test as bt  # noqa: E402  (Gaia TAP helper, positions to stay away from, polite SIA)
import run_benchmark as rb  # noqa: E402
from hipparchus import archive  # noqa: E402

OUT = ROOT / "submission" / "method_v2"
FIELDS = OUT / "calibration_fields.json"
CACHE = archive.DATA_DIR / "cache" / "method_v2"
SIZE_DEG = 0.10           # larger cutouts than the pipeline's 0.05 so that a field has enough stars
N_FIELDS = 4
MIN_GAIA_STARS = 55       # Gaia stars with RP 11 to 16 inside the cutout (a third of them are expected to be usable)
MIN_EXPOSURES = 24
EPOCH_CAP = 90            # every listed exposure of the detector (the calibration fields have 64 to 86); the wavelength rule then leaves a group
DETECT_SNR = 5.0          # field stars are detected at S/N >= 5 in the reference exposure (the pipeline's own ensemble uses 10; too few stars at 0.10 degrees)
AWAY_DEG = 1.0
B_RANGE = (4.0, 35.0)
MAX_BYTES = 3.0e9


# Current UTC time as text, for the run record.
def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# Galactic latitude of a sky position, in degrees.
def galactic_b(ra: float, dec: float) -> float:
    from astropy.coordinates import SkyCoord
    import astropy.units as u
    return float(SkyCoord(ra * u.deg, dec * u.deg).galactic.b.deg)


# Count the Gaia sources in a box around a position.
def gaia_count(ra: float, dec: float) -> int:
    rad = SIZE_DEG / 2
    q = ("SELECT COUNT(*) AS n FROM gaiadr3.gaia_source AS g "
         f"WHERE 1 = CONTAINS(POINT('ICRS', g.ra, g.dec), BOX('ICRS', {ra}, {dec}, {SIZE_DEG / math.cos(math.radians(dec))}, {SIZE_DEG})) "
         "AND g.phot_rp_mean_mag BETWEEN 11 AND 16 AND g.phot_variable_flag <> 'VARIABLE'")
    rows, _ = bt.tap(q)
    return int(rows[0]["n"])


# Choose the calibration fields once and write them; refuses to run if they already exist.
def cmd_select() -> None:
    if FIELDS.exists():
        sys.exit("calibration_fields.json exists: the fields are fixed once chosen")
    OUT.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    avoid = bt.measured_positions()
    r1 = json.loads((ROOT / "submission" / "blind_test" / "targets.json").read_text())["targets"]
    avoid += [(t["ra"], t["dec"]) for t in r1]
    budget = rb.Budget(40 * 60)
    chosen, tried = [], []
    grid = [(ra, dec) for dec in (10, 25, -10, 40, 55, -25) for ra in range(10, 360, 20)]
    for ra, dec in grid:
        if len(chosen) >= N_FIELDS:
            break
        b = galactic_b(ra, dec)
        if not (B_RANGE[0] <= abs(b) <= B_RANGE[1]):
            continue
        if any(bt.sep_deg(ra, dec, a, c) <= AWAY_DEG for a, c in avoid):
            tried.append({"ra": ra, "dec": dec, "why": "near a position already in the repository or a round-1 target"})
            continue
        if any(bt.sep_deg(ra, dec, c["ra"], c["dec"]) < 8.0 for c in chosen):
            continue
        try:
            cov = bt.coverage(ra, dec, budget) if False else _coverage(ra, dec, budget)
        except Exception as e:  # noqa: BLE001
            tried.append({"ra": ra, "dec": dec, "why": f"archive listing unavailable: {type(e).__name__}"})
            continue
        if cov["n_exposures"] < MIN_EXPOSURES:
            tried.append({"ra": ra, "dec": dec, "why": f"only {cov['n_exposures']} exposures on one detector"})
            continue
        n = gaia_count(ra, dec)
        if n < MIN_GAIA_STARS:
            tried.append({"ra": ra, "dec": dec, "why": f"only {n} Gaia stars RP 11-16 in the cutout"})
            continue
        chosen.append({"ra": float(ra), "dec": float(dec), "b_deg": round(b, 2), "detector": cov["detector"], "n_exposures_listed": cov["n_exposures"],
                       "gaia_stars_rp11_16": n, "cutout_deg": SIZE_DEG})
    FIELDS.write_text(json.dumps({"title": "Calibration fields for ensemble v2 (development data, NOT blind)", "chosen_utc": now(), "rule": {
        "attempt": 2, "attempt_1": "calibration_fields_attempt1_no_field_passed.json: RP 11-15, |b| 8-35, at least 45 Gaia stars; no field passed (at most 21 stars); widened to RP 11-16, |b| 4-35, at least 55 before any cutout was downloaded",
        "grid": "RA 10..350 step 20, Dec in the order 10, 25, -10, 40, 55, -25; first fields that pass, at least 8 degrees apart",
        "galactic_latitude_abs": list(B_RANGE), "min_exposures_one_detector": MIN_EXPOSURES, "min_gaia_stars_rp11_16": MIN_GAIA_STARS,
        "stay_away_deg": AWAY_DEG, "away_from": "every position in the repository evidence, benchmark and manifest files and every round-1 target",
        "private_holdout": "not read on this machine; fields are far from every repository position"},
        "cutout_deg": SIZE_DEG, "epoch_cap": EPOCH_CAP, "fields": chosen, "rejected_candidates": tried}, indent=1))
    print(json.dumps(chosen, indent=1))


# Count the archive observations that cover a position, per band.
def _coverage(ra: float, dec: float, budget) -> dict:
    q = rb.sia_query(ra, dec, budget, online=True, cache=CACHE)
    per: dict[str, int] = {}
    for o in q["observations"]:
        per[o["detector"]] = per.get(o["detector"], 0) + 1
    if not per:
        return {"detector": None, "n_exposures": 0}
    det = sorted(per, key=lambda d: (-per[d], d))[0]
    return {"detector": det, "n_exposures": per[det]}


def detect_stars(ep) -> list[tuple[float, float]]:
    """Local peaks of the reference exposure with aperture S/N >= DETECT_SNR, isolated by 4 pixels (brightest first wins), aperture inside the cutout."""
    import numpy as np
    from scipy.ndimage import maximum_filter
    from hipparchus.compare import photometry
    from hipparchus.quality import APERTURE_PX
    img = ep.image
    ny, nx = img.shape
    filled = np.where(np.isfinite(img), img, -np.inf)
    peaks = (filled == maximum_filter(filled, size=3, mode="constant", cval=-np.inf)) & np.isfinite(img)
    edge = APERTURE_PX + 1
    kept = []
    for y, x in zip(*np.nonzero(peaks)):
        if not (edge <= x <= nx - 1 - edge and edge <= y <= ny - 1 - edge):
            continue
        r = photometry(img, ep.variance, ep.bad, float(x), float(y))
        if np.isfinite(r["flux"]) and r["flux"] > DETECT_SNR * r["flux_err"]:
            kept.append((float(x), float(y), r["flux"]))
    kept.sort(key=lambda t: -t[2])
    out: list[tuple[float, float, float]] = []
    for t in kept:
        if all(math.hypot(t[0] - q[0], t[1] - q[1]) >= 4.0 for q in out):
            out.append(t)
    return [(x, y) for x, y, _ in out]


def _star_table(field: dict) -> dict:
    """Download the field's cutouts (cached), choose the largest wavelength-compatible group, detect field stars once and measure them in every epoch."""
    import numpy as np
    from functools import partial
    from hipparchus import cutouts, ensemble_v2 as ev, pipeline, robustness as rob
    from hipparchus.compare import photometry
    from hipparchus.quality import APERTURE_PX
    ra, dec = field["ra"], field["dec"]
    budget = rb.Budget(40 * 60)
    got = pipeline.load_epochs(ra, dec, field["detector"], limit=EPOCH_CAP, size=SIZE_DEG,
                               query_archive=lambda a, b: rb.sia_query(a, b, budget, online=True, cache=CACHE),
                               fetch_cutout=partial(cutouts.fetch, cache_dir=CACHE / "cutouts", offline=False))
    eps = [e for e in got["epochs"] if e.usable]
    if len(eps) < 8:
        return {"ok": False, "reason": f"only {len(eps)} usable epochs"}
    grp = ev.compatible_group([e.wavelength_um for e in eps], [e.bandwidth_um for e in eps])
    eps = [eps[i] for i in grp]
    eps.sort(key=lambda e: e.mjd)
    ref = max(eps, key=lambda e: int(np.isfinite(e.image).sum() - e.bad.sum()))
    px = detect_stars(ref)
    ny, nx = ref.image.shape
    sky = ref.wcs.all_pix2world(np.array([[x for x, _ in px], [y for _, y in px]]).T, 0)
    n_e, n_s = len(eps), len(px)
    flux = np.full((n_e, n_s), np.nan)
    err = np.full((n_e, n_s), np.nan)
    edge = APERTURE_PX + 1
    for i, e in enumerate(eps):
        xy = e.wcs.all_world2pix(sky, 0)
        for j, (x, y) in enumerate(xy):
            if edge <= x <= e.image.shape[1] - 1 - edge and edge <= y <= e.image.shape[0] - 1 - edge:
                r = photometry(e.image, e.variance, e.bad, float(x), float(y))
                flux[i, j], err[i, j] = r["flux"], r["flux_err"]
    return {"ok": True, "flux": flux, "err": err, "mjd": np.array([e.mjd for e in eps]), "lam": np.array([e.wavelength_um for e in eps]),
            "bw": np.array([e.bandwidth_um for e in eps]), "obs_ids": [e.obs_id for e in eps], "sky": sky, "n_epochs_listed": got["n_available"],
            "n_downloaded": got["n_requested"], "n_failed": len(got["failed"])}


# Measure the stars in the chosen fields and save the tables.
def cmd_measure() -> None:
    import numpy as np
    spec = json.loads(FIELDS.read_text())
    (CACHE / "tables").mkdir(parents=True, exist_ok=True)
    used = 0
    for k, field in enumerate(spec["fields"]):
        path = CACHE / "tables" / f"field_{k}.npz"
        if path.exists():
            continue
        t0 = time.time()
        t = _star_table(field)
        if not t["ok"]:
            print(k, "skipped:", t["reason"])
            continue
        np.savez(path, **{k2: v for k2, v in t.items() if k2 not in ("ok", "obs_ids")}, obs_ids=np.array(t["obs_ids"]))
        used = sum(p.stat().st_size for p in (CACHE / "cutouts").glob("*.fits"))
        print(f"field {k}: {t['flux'].shape[0]} epochs x {t['flux'].shape[1]} stars, {used / 1e9:.2f} GB, {time.time() - t0:.0f} s")
        if used > MAX_BYTES:
            print("byte cap reached; stopping")
            break


def gaia_flags(field: dict, sky) -> list[dict]:
    """For each measured star: the nearest Gaia DR3 source within 3 arcsec and whether Gaia lists it as variable (phot_variable_flag or a classifier result)."""
    import numpy as np
    ra, dec = field["ra"], field["dec"]
    q = ("SELECT g.source_id, g.ra, g.dec, g.phot_g_mean_mag, g.phot_rp_mean_mag, g.phot_variable_flag, c.best_class_name "
         "FROM gaiadr3.gaia_source AS g LEFT OUTER JOIN gaiadr3.vari_classifier_result AS c ON g.source_id = c.source_id "
         f"WHERE 1 = CONTAINS(POINT('ICRS', g.ra, g.dec), CIRCLE('ICRS', {ra}, {dec}, {SIZE_DEG * 0.9}))")
    rows, _ = bt.tap(q)
    ref = [(float(r["ra"]), float(r["dec"]), r) for r in rows]
    out = []
    for a, d in sky:
        best = min(ref, key=lambda t: bt.sep_deg(a, d, t[0], t[1]), default=None)
        if best is None or bt.sep_deg(a, d, best[0], best[1]) * 3600 > 3.0:
            out.append({"gaia_source_id": None, "variable": None})
            continue
        r = best[2]
        var = r["phot_variable_flag"] == "VARIABLE" or bool(r.get("best_class_name"))
        out.append({"gaia_source_id": int(r["source_id"]), "rp": bt.f(r["phot_rp_mean_mag"]), "variable": bool(var), "class": r.get("best_class_name") or None})
    return out


def _stat_flags(flux, err, pairs, col, floors) -> dict:
    """The two existing verdicts for one column of the table, from the same pair rule as the pipeline: |S| >= 5 (statistical), and |S_f| >= 5 with the floor."""
    import numpy as np
    from hipparchus import calibration_floor as cf
    from hipparchus.compare import DETECTION_SIGMA
    out = {"statistical": False, "central_floor": False, "conservative_floor": False, "n_pairs": 0}
    for i, j in pairs:
        fa, fb, ea, eb = flux[i, col], flux[j, col], err[i, col], err[j, col]
        if not all(np.isfinite([fa, fb, ea, eb])) or fa <= 0:
            continue
        out["n_pairs"] += 1
        de = float(np.hypot(ea, eb))
        if abs((fb - fa) / de) >= DETECTION_SIGMA:
            out["statistical"] = True
        ratio = fb / fa
        for key, f in (("central_floor", floors["floor"]), ("conservative_floor", floors["upper_95"])):
            sf = cf.significance_with_floor(ratio, de, fa, f)
            if sf is not None and abs(sf) >= DETECTION_SIGMA:
                out[key] = True
    return out


# Check the saved measurements against the chosen fields and write the validation result.
def cmd_validate() -> None:
    import hashlib
    import numpy as np
    from hipparchus import calibration_floor as cf, ensemble_v2 as ev
    floors = cf.load()
    spec = json.loads(FIELDS.read_text())
    factors = (1.02, 1.05, 1.10, 1.20, 1.50, 2.00)
    variables: list = []
    same_subset = {"n": 0, "statistical": 0, "central_floor": 0, "conservative_floor": 0, "v2": 0}
    fields, pooled = [], {"n_stars": 0, "refused": 0, "v2_changed": 0, "v2_quiet": 0, "statistical": 0, "central_floor": 0, "conservative_floor": 0, "has_pair": 0}
    inj = {f"{x:.2f}": {"v2": [0, 0], "statistical": [0, 0], "central_floor": [0, 0], "conservative_floor": [0, 0]} for x in factors}
    for k, field in enumerate(spec["fields"]):
        path = CACHE / "tables" / f"field_{k}.npz"
        if not path.exists():
            path = OUT / "tables" / f"field_{k}.npz"      # the committed copy of the measured flux tables
        if not path.exists():
            fields.append({"field": k, "status": "not measured"})
            continue
        t = np.load(path)
        flux, err, mjd = t["flux"], t["err"], t["mjd"]
        lf, sg = ev.log_table(flux, err)
        pairs = ev.pairs_from_times(mjd, list(range(len(mjd))))
        ffr = ev.false_change_rate(lf, sg, mjd, pairs)
        rows = ffr["rows"]
        n_s = flux.shape[1]
        row = {"field": k, "ra": field["ra"], "dec": field["dec"], "detector": field["detector"], "n_epochs": int(flux.shape[0]), "n_stars_measured": int(n_s),
               "wavelength_um": [float(t["lam"].min()), float(t["lam"].max())], "n_pairs": len(pairs)}
        gf = gaia_flags(field, t["sky"])
        stable = [g["gaia_source_id"] is not None and not g["variable"] for g in gf]     # Gaia-matched and not listed as variable
        row["gaia_matched"] = int(sum(g["gaia_source_id"] is not None for g in gf))
        row["gaia_stable_stars"] = int(sum(stable))
        row["stable_columns"] = [i for i, v in enumerate(stable) if v]
        row["gaia_variables_among_them"] = [{"column": i, "gaia_source_id": g["gaia_source_id"], "class": g.get("class"), "v2": rows[i]["verdict"]}
                                            for i, g in enumerate(gf) if g.get("variable")]
        ver = [r["verdict"] for i, r in enumerate(rows) if stable[i]]
        sysrem = [bool(r.get("sysrem_applicable")) for i, r in enumerate(ffr["results"]) if r.get("ok") and stable[i]]
        row.update({"v2_changed": ver.count("changed"), "v2_quiet": ver.count("quiet"), "v2_refused": ver.count("refused"),
                    "refusal_reasons": sorted({r["reason"] for i, r in enumerate(rows) if r["reason"] and stable[i]}),
                    "sysrem_applied_stars": int(sum(sysrem)),
                    "n_comparison_stars_median": float(np.median([r["n_stars"] for r in ffr["results"] if r.get("ok")] or [0]))})
        stats = [_stat_flags(flux, err, pairs, s, floors) for s in range(n_s)]
        has = [st["n_pairs"] > 0 and stable[i] for i, st in enumerate(stats)]
        row.update({"stars_with_a_valid_pair": int(sum(has)),
                    "statistical_flagged": int(sum(st["statistical"] for i, st in enumerate(stats) if stable[i])),
                    "central_floor_flagged": int(sum(st["central_floor"] for i, st in enumerate(stats) if stable[i])),
                    "conservative_floor_flagged": int(sum(st["conservative_floor"] for i, st in enumerate(stats) if stable[i]))})
        row["catalogued_variables_statistical_flagged"] = int(sum(st["statistical"] for i, st in enumerate(stats) if gf[i]["variable"]))
        fields.append(row)
        pooled["n_stars"] += int(sum(stable))
        pooled["refused"] += row["v2_refused"]
        pooled["v2_changed"] += row["v2_changed"]
        pooled["v2_quiet"] += row["v2_quiet"]
        pooled["has_pair"] += row["stars_with_a_valid_pair"]
        for key in ("statistical", "central_floor", "conservative_floor"):
            pooled[key] += row[key + "_flagged"]
        variables.extend({"field": k, **v} for v in row["gaia_variables_among_them"])
        # injection-recovery on photometry (SIMULATED): every field star that v2 did not refuse gets a step change in the later half of its epochs
        late = np.arange(len(mjd)) >= len(mjd) // 2
        for s in range(n_s):
            if rows[s]["verdict"] == "refused" or not stable[s]:
                continue
            o = np.ones(n_s, bool)
            o[s] = False
            others = [m for j, m in enumerate(ffr["results"]) if j != s]
            base = _stat_flags(flux, err, pairs, s, floors)
            same_subset["n"] += 1
            same_subset["v2"] += int(rows[s]["verdict"] == "changed")
            for m in ("statistical", "central_floor", "conservative_floor"):
                same_subset[m] += int(base[m])
            for x in factors:
                f2, l2 = flux.copy(), lf.copy()
                f2[late, s] *= x
                l2[late, s] += math.log(x)
                r = ev.evaluate_column(l2, sg, mjd, pairs, s, o)
                v = ev.verdict(r, others)
                key = f"{x:.2f}"
                inj[key]["v2"][1] += 1
                inj[key]["v2"][0] += int(v["verdict"] == "changed")
                st = _stat_flags(f2, err, pairs, s, floors)
                for m in ("statistical", "central_floor", "conservative_floor"):
                    inj[key][m][1] += 1
                    inj[key][m][0] += int(st[m])
    n_ok = pooled["v2_changed"] + pooled["v2_quiet"]
    out = {
        "title": "Ensemble v2 on the calibration fields: false-change rate on field stars and injection-recovery",
        "label": "REAL SPHEREx data (calibration fields, not blind). The injection part is SIMULATED: a step change multiplied onto the measured flux of a real field star in the later half of its epochs.",
        "method": ev.METHOD_VERSION,
        "frozen_code": {"ensemble_v2_sha256": hashlib.sha256((ROOT / "backend" / "hipparchus" / "ensemble_v2.py").read_bytes()).hexdigest(),
                        "calibrate_script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                        "constants": {"DETECTION_SIGMA": 5.0, "MIN_STARS": ev.MIN_STARS, "MIN_MATCHED": ev.MIN_MATCHED, "RANK_ALPHA": ev.RANK_ALPHA, "Q_FDR": ev.Q_FDR,
                                      "CLIP": ev.CLIP, "SYSREM_MIN_STARS": ev.SYSREM_MIN_STARS, "SYSREM_MIN_EPOCHS": ev.SYSREM_MIN_EPOCHS}},
        "calibration_fields": "submission/method_v2/calibration_fields.json",
        "floors_used": {"central": floors["floor"], "conservative": floors["upper_95"]},
        "fields": fields,
        "catalogued_variables_in_the_fields": variables,
        "false_change": {"stars": pooled["n_stars"], "stars_with_a_valid_pair": pooled["has_pair"], "v2_refused": pooled["refused"], "v2_evaluated": n_ok,
                         "v2_changed": pooled["v2_changed"], "v2_rate": rb.wilson(pooled["v2_changed"], n_ok),
                         "statistical_flagged": pooled["statistical"], "statistical_rate": rb.wilson(pooled["statistical"], pooled["has_pair"]),
                         "central_floor_flagged": pooled["central_floor"], "central_floor_rate": rb.wilson(pooled["central_floor"], pooled["has_pair"]),
                         "conservative_floor_flagged": pooled["conservative_floor"], "conservative_floor_rate": rb.wilson(pooled["conservative_floor"], pooled["has_pair"])},
        "false_change_on_the_stars_v2_evaluated": {"n": same_subset["n"], **{m: rb.wilson(same_subset[m], same_subset["n"]) for m in ("v2", "statistical", "central_floor", "conservative_floor")}},
        "injection_recovery_simulated": {x: {m: rb.wilson(*v) for m, v in d.items()} for x, d in inj.items()},
        "injection_note": "Field stars that v2 evaluated (not refused). The recovered fraction is the share called 'changed' by each verdict for a step of the given size.",
        "generated_utc": now()}
    (ROOT / "submission" / "evidence" / "method_v2_validation.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({"false_change": out["false_change"], "injection": {x: {m: (v["k"], v["n"]) for m, v in d.items()} for x, d in out["injection_recovery_simulated"].items()}}, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["select", "measure", "validate"])
    a = ap.parse_args()
    {"select": cmd_select, "measure": cmd_measure, "validate": cmd_validate}[a.cmd]()
