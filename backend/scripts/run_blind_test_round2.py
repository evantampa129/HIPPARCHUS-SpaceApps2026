"""Blind test, round 2 (Gaia DR4). READ docs/BLIND_TEST_ROUND2_PREREGISTRATION.md FIRST. Nothing here runs by itself.

    cd backend
    python scripts/run_blind_test_round2.py selftest       # offline, synthetic data only: checks the logic; touches no network and no data
    python scripts/run_blind_test_round2.py select         # DRAW (once): Gaia DR4 + IRSA listings; writes submission/blind_test_round2/targets.json
    #   commit targets.json and targets.sha256 now (the run refuses an uncommitted or changed list)
    python scripts/run_blind_test_round2.py run            # DOWNLOAD (once): at most 48 targets, 30 exposures each, 6 GB, 8 h
    python scripts/run_blind_test_round2.py verdicts       # verdicts without class labels; commit them before `report`
    python scripts/run_blind_test_round2.py report         # writes submission/evidence/blind_test_round2.json
    python scripts/run_blind_test_round2.py check-private  # where the private holdout list exists: confirms no target is near it

Everything is reused from run_blind_test.py (round 1, unchanged): the Gaia TAP helper, the position guard, the byte/time budgets, the private check.
What differs is registered in the pre-registration and Amendment 1: Gaia DR4, 12 sky cells round-robin, cutouts of 0.10 degrees, the primary verdict
(central floor), the secondary verdicts (statistical, conservative floor, central floor with Benjamini-Hochberg over each star's pairs, v2.1).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
import time
from functools import partial
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "scripts"))

import run_blind_test as bt  # noqa: E402  (round 1, unchanged)
import run_benchmark as rb  # noqa: E402
from hipparchus.cache_io import atomic_write  # noqa: E402

OUT = ROOT / "submission" / "blind_test_round2"
TARGETS, TARGETS_SHA = OUT / "targets.json", OUT / "targets.sha256"
EVIDENCE = ROOT / "submission" / "evidence" / "blind_test_round2.json"
PREREG = ROOT / "submission" / "preregistrations" / "BLIND_TEST_ROUND2_PREREGISTRATION.txt"
PREREG_FINAL = ROOT / "submission" / "preregistrations" / "PREREGISTRATION_BLIND_TEST_FINAL.txt"
VERDICTS, VERDICTS_SHA = OUT / "verdicts.json", OUT / "verdicts.sha256"
CACHE = ROOT / "data" / "cache" / "blind_test_round2"

RP_RANGE = (12.0, 15.0)            # Amendment 1 may widen this to 11-15 BEFORE the draw (then change it here, in the same commit)
LPV_AMP_MIN, YSO_AMP_MIN = 2.5, 1.0   # Amendment 1: Gaia DR4 G amplitude
SCATTER_MAX = 0.01
N_PER_CLASS = 24
CUTOUT_DEG = 0.10
EPOCH_CAP = 30
MAX_BYTES = 6.0e9
MAX_SECONDS = 8 * 3600
MAX_TARGETS = 48
Q_BH = 0.05
Q_BH_5SIGMA = math.erfc(5.0 / math.sqrt(2))
CELLS = [(a, d) for d in ((-60, -20), (-20, 20), (20, 60)) for a in ((0, 90), (90, 180), (180, 270), (270, 360))]


# Index of the sky cell that holds the position, or None outside the cells.
def cell_of(ra: float, dec: float) -> int | None:
    for k, ((a0, a1), (d0, d1)) in enumerate(CELLS):
        if a0 <= ra % 360 < a1 and d0 <= dec < d1:
            return k
    return None


def round_robin(by_cell: dict[int, list], n: int) -> list:
    """Candidates cell by cell in fixed order (cells 0..11, ascending source_id inside a cell), skipping empty cells, until n are taken."""
    out, pos = [], {k: 0 for k in by_cell}
    while len(out) < n and any(pos[k] < len(by_cell[k]) for k in by_cell):
        for k in sorted(by_cell):
            if pos[k] < len(by_cell[k]) and len(out) < n:
                out.append((k, by_cell[k][pos[k]]))
                pos[k] += 1
    return out


# ---------------------------------------------------------------- pair statistics (primary and secondary verdicts)

# Two-sided p-value of a significance given in sigma.
def p_two_sided(s: float) -> float:
    return math.erfc(abs(s) / math.sqrt(2))


# Benjamini-Hochberg test: is at least one p-value rejected at false discovery rate q.
def bh_reject_any(ps: list[float], q: float) -> bool:
    m = len(ps)
    return any(p <= q * (i + 1) / m for i, p in enumerate(sorted(ps)))


def verdicts_from_pairs(pairs: list[dict]) -> dict:
    """pairs: dicts with 'sig' (statistical), 'sig_central', 'sig_conservative' (None when the floor rule refuses the pair)."""
    out = {"n_valid_pairs": len(pairs)}
    if not pairs:
        return {**out, "primary_central_floor": "refused"}

    # Detected or quiet by the 5-sigma rule over the pairs' values for one key, or None when there are none.
    def any5(key):
        v = [p[key] for p in pairs if p.get(key) is not None]
        return None if not v else ("detected" if any(abs(x) >= 5.0 for x in v) else "quiet")

    out["primary_central_floor"] = any5("sig_central") or "refused"
    out["statistical"] = any5("sig")
    out["conservative_floor"] = any5("sig_conservative")
    sc = [p["sig_central"] for p in pairs if p.get("sig_central") is not None]
    ps = [p_two_sided(x) for x in sc]
    out["central_floor_bh_q0.05"] = None if not sc else ("detected" if bh_reject_any(ps, Q_BH) else "quiet")
    out["central_floor_bh_5sigma_level"] = None if not sc else ("detected" if bh_reject_any(ps, Q_BH_5SIGMA) else "quiet")
    out["max_abs_sig_central"] = max((abs(x) for x in sc), default=None)
    return out


def score(per: list[dict]) -> dict:
    """S1/S2 of the pre-registration, on the primary verdict. Minimum class size 5."""
    res = {}
    for c in ("known_variable", "stable_control"):
        rows = [x for x in per if x["class"] == c]
        d = sum(x["primary"] == "detected" for x in rows)
        q = sum(x["primary"] == "quiet" for x in rows)
        res[c] = {"detected": d, "quiet": q, "refused": sum(x["primary"] == "refused" for x in rows),
                  "blocked": sum(x["primary"] == "blocked" for x in rows), "n_valid": d + q, "wilson95": rb.wilson(d, d + q) if d + q else None}
    nv, ns = res["known_variable"]["n_valid"], res["stable_control"]["n_valid"]
    s1 = "inconclusive" if nv < bt.MIN_CLASS_N else ("met" if res["known_variable"]["detected"] / nv >= bt.S1_MIN else "not met")
    s2 = "inconclusive" if ns < bt.MIN_CLASS_N else ("met" if res["stable_control"]["detected"] / ns <= bt.S2_MAX else "not met")
    res["S1"], res["S2"] = s1, s2
    res["overall"] = "passed" if (s1 == "met" and s2 == "met") else ("failed" if "not met" in (s1, s2) else "inconclusive")
    return res


# ---------------------------------------------------------------- selection (DR4)

def adql_variables(table: str, ampcol: str, amin: float) -> str:
    """Variable candidates. YSO: `amplitude_g` of gaiadr4.vari_yso. LPV: `model_g_amplitude` of the LPV table is an ARRAY that ADQL cannot index, so the G amplitude
    is the epoch peak-to-peak of the G flux, 2.5 log10(phot_g_flux_max / phot_g_flux_min) from gaiadr4.all_source_photometry (Amendment 1)."""
    if table == "vari_long_period_variable":
        return ("SELECT TOP 4000 g.source_id, g.ra, g.dec, g.pmra, g.pmdec, g.phot_g_mean_mag, g.phot_rp_mean_mag, g.b, "
                "2.5 * LOG10(p.phot_g_flux_max / p.phot_g_flux_min) AS amplitude "
                "FROM gaiadr4.vari_long_period_variable AS v JOIN gaiadr4.all_source_photometry AS p ON p.source_id = v.source_id "
                "JOIN gaiadr4.gaia_source AS g ON g.source_id = v.source_id "
                f"WHERE p.phot_g_flux_min > 0 AND 2.5 * LOG10(p.phot_g_flux_max / p.phot_g_flux_min) >= {amin} "
                f"AND g.phot_rp_mean_mag BETWEEN {RP_RANGE[0]} AND {RP_RANGE[1]} AND ABS(g.b) >= 10 AND g.dec BETWEEN -60 AND 60 ORDER BY g.source_id")
    return (f"SELECT TOP 4000 g.source_id, g.ra, g.dec, g.pmra, g.pmdec, g.phot_g_mean_mag, g.phot_rp_mean_mag, g.b, v.{ampcol} AS amplitude "
            f"FROM gaiadr4.{table} AS v JOIN gaiadr4.gaia_source AS g ON v.source_id = g.source_id "
            f"WHERE v.{ampcol} >= {amin} AND g.phot_rp_mean_mag BETWEEN {RP_RANGE[0]} AND {RP_RANGE[1]} AND ABS(g.b) >= 10 "
            f"AND g.dec BETWEEN -60 AND 60 ORDER BY g.source_id")


# Gaia DR4 query for stable stars in a magnitude slice.
def adql_stable(lo: int, hi: int) -> str:
    return ("SELECT TOP 4000 g.source_id, g.ra, g.dec, g.pmra, g.pmdec, g.phot_g_mean_mag, g.phot_rp_mean_mag, g.b, g.ruwe "
            "FROM gaiadr4.gaia_source AS g LEFT OUTER JOIN gaiadr4.vari_classifier_result AS c ON g.source_id = c.source_id "
            f"WHERE c.source_id IS NULL AND g.phot_variable_flag <> 'VARIABLE' AND g.ruwe < 1.4 AND g.phot_rp_mean_mag BETWEEN {RP_RANGE[0]} AND {RP_RANGE[1]} "
            f"AND ABS(g.b) >= 10 AND g.dec BETWEEN -60 AND 60 AND g.source_id >= {lo} AND g.source_id < {hi} ORDER BY g.source_id")


def scatter_ok(source_ids: list[int]) -> dict[int, float]:
    """Fractional robust scatter 1.4826 * phot_g_flux_mad / phot_g_mean_flux from gaiadr4.all_source_photometry (small IN-queries, never a join)."""
    out: dict[int, float] = {}
    for i in range(0, len(source_ids), 200):
        ids = ",".join(str(s) for s in source_ids[i:i + 200])
        rows, _ = bt.tap(f"SELECT source_id, phot_g_flux_mad, phot_g_mean_flux FROM gaiadr4.all_source_photometry WHERE source_id IN ({ids})")
        for r in rows:
            mad, mean = bt.f(r["phot_g_flux_mad"]), bt.f(r["phot_g_mean_flux"])
            if mad is not None and mean:
                out[int(r["source_id"])] = 1.4826 * mad / mean
    return out


def isolated_dr4(row: dict) -> bool:
    """Isolation on Gaia DR4 (the pre-registration): no other DR4 source with G <= the target's + 2.5 within 18 arcseconds."""
    g, ra, dec = bt.f(row["phot_g_mean_mag"]), float(row["ra"]), float(row["dec"])
    rows, _ = bt.tap("SELECT source_id, phot_g_mean_mag FROM gaiadr4.gaia_source "
                     f"WHERE 1 = CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra}, {dec}, {bt.ISOLATION_ARCSEC / 3600.0})) AND source_id <> {row['source_id']}")
    return not any(bt.f(r["phot_g_mean_mag"], 99.0) <= g + bt.ISOLATION_DELTA_G for r in rows)


SOURCE_ID_END = 12 * 2 ** 59                  # every Gaia source_id is below this (12 HEALPix base pixels)
MIN_SLICE = 2 ** 43                           # a slice this narrow that still fails stops the draw
TOP, ORDER = 4000, " ORDER BY g.source_id"
_sync_tap = bt.tap


def sliced(adql: str, lo: int, hi: int) -> str:
    """The same ADQL restricted to lo <= source_id < hi (on both sides of the join, so the archive can use both indexes)."""
    aliases = ("g", "v") if " AS v " in adql else ("g",)
    bounds = "".join(f" AND {a}.source_id >= {lo} AND {a}.source_id < {hi}" for a in aliases)
    return adql.replace(ORDER, bounds + ORDER)


def tap(adql: str, retries: int = 4) -> tuple[list[dict], str]:
    """The archive stops an anonymous query after 60 seconds. A "TOP 4000 ... ORDER BY source_id" query that cannot finish is asked in ascending source_id
    slices, halved until they finish, up to 4000 rows: the rows, their order, and so the candidate list are those of the single query."""
    if f"TOP {TOP} " not in adql or not adql.endswith(ORDER):
        return _sync_tap(adql, retries=retries)
    try:
        return _sync_tap(adql, retries=1)
    except RuntimeError:
        pass
    rows: list[dict] = []
    shas: list[str] = []
    todo = [(SOURCE_ID_END // 2, SOURCE_ID_END), (0, SOURCE_ID_END // 2)]
    while todo and len(rows) < TOP:
        lo, hi = todo.pop()
        try:
            part, sha = _sync_tap(sliced(adql, lo, hi), retries=1 if hi - lo > MIN_SLICE else retries)
        except RuntimeError:
            if hi - lo <= MIN_SLICE:
                raise
            mid = (lo + hi) // 2
            todo += [(mid, hi), (lo, mid)]
            continue
        rows += part
        shas.append(sha)
        print(f"slice {lo}..{hi}: {len(part)} rows, {len(rows)} in all", flush=True)
    return rows[:TOP], hashlib.sha256("".join(shas).encode()).hexdigest()


# Draw the second-round target list by the committed rule and write it; refuses to redraw.
def cmd_select() -> None:
    bt.tap = tap
    bt.isolated = isolated_dr4          # evaluate() in round 1 calls isolated(): use the DR4 version here
    if TARGETS.exists():
        sys.exit("targets.json already exists: the list is fixed once drawn")
    if not PREREG.exists():
        sys.exit("the pre-registration is missing")
    OUT.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    from control_windows import candidates, prior_positions, require_coverage
    excl = bt.measured_positions() + list(prior_positions(ROOT))
    budget = rb.Budget(60 * 60)
    lpv, sha_l = bt.tap(adql_variables("vari_long_period_variable", "epoch_flux_range", LPV_AMP_MIN))
    yso, sha_y = bt.tap(adql_variables("vari_yso", "amplitude_g", YSO_AMP_MIN))
    cands = [(r, "LPV") for r in lpv] + [(r, "YSO") for r in yso]
    by_cell: dict[int, list] = {}
    for r, k in sorted(cands, key=lambda x: int(x[0]["source_id"])):
        c = cell_of(float(r["ra"]), float(r["dec"]))
        if c is not None:
            by_cell.setdefault(c, []).append((r, k))
    counts = {"near_a_position_already_in_the_repository": 0, "near_the_protected_set": 0, "archive_listing_unavailable": 0,
              "fewer_than_20_exposures_on_one_detector": 0, "not_isolated": 0}
    variables, evaluated = [], 0
    for c, (r, k) in round_robin({c: v for c, v in by_cell.items()}, bt.MAX_EVALUATED):
        if len(variables) >= N_PER_CLASS:
            break
        evaluated += 1
        t = bt.evaluate(r, "known_variable", excl, budget, counts)
        if t:
            t.update({"cell": c, "dr4_class": k, "dr4_catalogue": "gaiadr4"})
            variables.append(t)
            print("variable", t["gaia_source_id"], c, k, t["detector"], t["n_exposures_listed"], flush=True)
    st_sha, stable_ids = [], set()
    stables, used, cs = [], set(), dict(counts)
    for v in variables:
        found = None
        mag = v["phot_rp_mean_mag"]
        window = (mag - bt.MATCH_MAG, mag + bt.MATCH_MAG)
        for r in candidates(adql_stable, bt.tap, CELLS[v["cell"]], window, st_sha):
            sid = int(r["source_id"])
            if sid in used or cell_of(float(r["ra"]), float(r["dec"])) != v["cell"] or abs(bt.f(r["phot_rp_mean_mag"]) - v["phot_rp_mean_mag"]) > bt.MATCH_MAG:
                continue
            if scatter_ok([sid]).get(sid, 9.9) > SCATTER_MAX:
                continue
            stable_ids.add(sid)
            used.add(sid)
            t = bt.evaluate(r, "stable_control", excl, budget, cs)
            if t:
                t.update({"matched_to_variable": v["gaia_source_id"], "cell": v["cell"], "dr4_catalogue": "gaiadr4"})
                found = t
                break
        stables.append(found or {"class": "stable_control", "matched_to_variable": v["gaia_source_id"], "gaia_source_id": None,
                                 "note": "no stable candidate passed every check"})
    cells_used = sorted({s["cell"] for s in stables if s.get("gaia_source_id")})
    require_coverage(cells_used, OUT / "selection_failure.json")
    doc = {"title": "Blind test round 2 target list (drawn once; see docs/BLIND_TEST_ROUND2_PREREGISTRATION.md)", "drawn_utc": bt.now(), "code": bt.code_hash(),
           "prereg_sha256": bt.sha256_file(PREREG),
           "selection": {"rp_range": RP_RANGE, "lpv_amplitude_min": LPV_AMP_MIN, "yso_amplitude_min": YSO_AMP_MIN, "scatter_max": SCATTER_MAX,
                         "tap_answer_sha256": {"lpv": sha_l, "yso": sha_y, "stable": st_sha}, "n_candidates": {"lpv": len(lpv), "yso": len(yso), "stable": len(stable_ids)},
                         "evaluated_variables": evaluated, "rejected_by_reason": {"variables": counts, "stable": cs},
                         "control_cells": cells_used, "control_cells_condition_met": len(cells_used) >= 5},
           "private_set_check": ("performed" if variables and all(t.get("private_set_check") == "ok" for t in variables) else
                                 "not performed on this machine (private list absent); run `run_blind_test_round2.py check-private` where it exists"),
           "targets": variables + stables}
    atomic_write(TARGETS, (json.dumps(doc, indent=1, allow_nan=False) + "\n").encode())
    TARGETS_SHA.write_text(bt.sha256_file(TARGETS) + "  targets.json\n")
    print("wrote", TARGETS, bt.sha256_file(TARGETS))


# ---------------------------------------------------------------- measurement

def v21_for_target(t: dict, flux, err, mjd, target_col: int) -> dict:
    """Experimental v2.1 verdict of one target from a field-star table that includes the target as column `target_col` (SysRem off, see METHOD_V2.md)."""
    import dr4_relabel as d4
    from hipparchus import ensemble_v2 as ev
    d4.sysrem_off()
    pairs = ev.pairs_from_times(mjd, list(range(len(mjd))))
    lf, sg = ev.log_table(flux, err)
    r = ev.analyse(flux, err, mjd, pairs, target=target_col)
    return {"verdict": r["verdict"].get("verdict"), "reason": r["verdict"].get("reason")}


# SHA-256 of the scripts and pre-registrations that the run log pins before the first measurement (run-once file, item 6).
def pinned_hashes() -> dict:
    files = [Path(__file__).resolve(), ROOT / "backend" / "scripts" / "run_blind_test.py", ROOT / "backend" / "scripts" / "run_benchmark.py", PREREG, PREREG_FINAL]
    return {p.name: bt.sha256_file(p) for p in files}


# Store one target's result. Every outcome is stored, so that no target is ever measured a second time.
def save_result(out: Path, res: dict) -> dict:
    out.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(out, json.dumps(res, indent=1, allow_nan=False).encode())
    return res


# Measure one target, or return the saved result when it exists. The class label is never read here.
def measure(t: dict, budget) -> dict:
    from hipparchus import calibration_floor as cf, cutouts, pipeline
    out = CACHE / "results" / f"gaia_{t['gaia_source_id']}.json"
    if out.exists():
        return json.loads(out.read_text())
    res = {"gaia_source_id": t["gaia_source_id"], "detector": t["detector"], "started_utc": bt.now()}
    # A target that was started and never finished (the run was cut) is blocked, not measured again.
    started = out.with_suffix(".started")
    if started.exists():
        return save_result(out, {**res, "status": "blocked", "url": "", "attempts": [{"error": "the run stopped while this target was being measured; not retried"}]})
    started.parent.mkdir(parents=True, exist_ok=True)
    started.write_text(res["started_utc"])
    try:
        r = pipeline.analyze(t["ra"], t["dec"], t["detector"], limit=EPOCH_CAP, size=CUTOUT_DEG,
                             query_archive=lambda ra, dec: rb.sia_query(ra, dec, budget, True, cache=CACHE),
                             fetch_cutout=partial(cutouts.fetch, cache_dir=CACHE / "cutouts", offline=False))
    except rb.Blocked as e:
        return save_result(out, {**res, "status": "blocked", "url": e.url, "attempts": e.attempts[-6:]})
    fl = cf.load()
    pairs = []
    for c in r["comparisons"]:
        fa = (c.get("flux_a") or {}).get("flux")
        pairs.append({"a": c["a"], "b": c["b"], "dt_days": c.get("dt_days"), "ratio": c.get("flux_ratio"), "sig": c.get("significance"),
                      "sig_central": cf.significance_with_floor(c.get("flux_ratio"), c.get("delta_flux_err"), fa, fl["floor"]),
                      "sig_conservative": cf.significance_with_floor(c.get("flux_ratio"), c.get("delta_flux_err"), fa, fl["upper_95"])})
    res |= {"status": "measured", "n_epochs": r["n_epochs"], "n_usable": r["n_usable"], "failed_downloads": len(r["failed_downloads"]),
            "refused_pairs": r["refused_pairs"], "pairs": pairs, "finished_utc": bt.now()}
    if r["n_epochs"] == 0 and r["failed_downloads"]:
        return save_result(out, {**res, "status": "blocked", "url": "IRSA IBE cutouts", "attempts": [{"error": x["error"]} for x in r["failed_downloads"][:3]]})
    if r["failed_downloads"]:
        return save_result(out, {**res, "status": "incomplete"})
    res["v21"] = v21_from_cutouts(t)
    return save_result(out, res)


def v21_from_cutouts(t: dict) -> dict:
    """Field-star table from the (already cached) 0.10-degree cutouts, the target added as a column, then the frozen v2.1 verdict. Best effort: a failure is recorded."""
    try:
        import numpy as np
        import method_v2_calibrate as mc
        mc.CACHE, mc.SIZE_DEG, mc.EPOCH_CAP = CACHE, CUTOUT_DEG, EPOCH_CAP
        tab = mc._star_table({"ra": t["ra"], "dec": t["dec"], "detector": t["detector"]})
        if not tab["ok"]:
            return {"verdict": None, "reason": tab["reason"]}
        sky = tab["sky"]
        d = np.hypot((sky[:, 0] - t["ra"]) * math.cos(math.radians(t["dec"])), sky[:, 1] - t["dec"]) * 3600.0
        col = int(np.argmin(d)) if len(d) else -1
        if col < 0 or d[col] > 12.0:
            return {"verdict": None, "reason": "the target itself was not among the detected field stars (nearest %.1f arcsec)" % (d[col] if len(d) else -1)}
        return v21_for_target(t, tab["flux"], tab["err"], tab["mjd"], col)
    except Exception as e:  # noqa: BLE001
        return {"verdict": None, "reason": f"{type(e).__name__}: {str(e)[:120]}"}


# Total size in bytes of the cutouts downloaded so far.
def cutout_bytes() -> int:
    d = CACHE / "cutouts"
    return sum(p.stat().st_size for p in d.glob("*.fits")) if d.exists() else 0


# Measure every target in the committed list, within the byte and time limits.
def cmd_run() -> None:
    assert TARGETS.exists() and TARGETS_SHA.exists(), "no committed target list"
    if bt.sha256_file(TARGETS) + "  targets.json" != TARGETS_SHA.read_text().strip():
        sys.exit("targets.json does not match its committed SHA-256: refusing to run")
    doc = json.loads(TARGETS.read_text())
    if bt.code_hash()["pipeline_sha256"] != doc["code"]["pipeline_sha256"] or not bt.tree_clean():
        sys.exit("the pipeline code is not the code the list was drawn with (or the tree is dirty): refusing to run")
    if (CACHE / "run_state.json").exists():
        sys.exit("this run has already finished: the download stage runs once")
    CACHE.mkdir(parents=True, exist_ok=True)
    log = CACHE / "run_log.json"
    if not log.exists():
        atomic_write(log, json.dumps({"written_before_first_measurement_utc": bt.now(), "sha256": pinned_hashes(), "code": bt.code_hash()}, indent=1).encode())
    elif json.loads(log.read_text())["sha256"] != pinned_hashes():
        sys.exit("a script or a pre-registration changed since the run started: refusing to continue")
    started, budget, t0, stop, n = bt.now(), rb.Budget(MAX_SECONDS), time.monotonic(), None, 0
    for t in doc["targets"]:
        if not t.get("gaia_source_id"):
            continue
        if n >= MAX_TARGETS:
            stop = "target limit (48) reached"
            break
        if cutout_bytes() >= MAX_BYTES:
            stop = "download size limit (6 GB) reached"
            break
        if time.monotonic() - t0 > MAX_SECONDS:
            stop = "time limit (8 h) reached"
            break
        r = measure({k: v for k, v in t.items() if k != "class"}, budget)
        n += 1
        print(t["gaia_source_id"], r["status"], len(r.get("pairs", [])), f"{cutout_bytes() / 1e9:.2f} GB", flush=True)
    (CACHE / "run_state.json").write_text(json.dumps({"stopped": stop, "started_utc": started, "finished_utc": bt.now(), "bytes": cutout_bytes(),
                                                      "code_at_run": bt.code_hash(), "file_hashes_at_run": bt.file_hashes()}))


# Outcome of one stored result on the primary and secondary verdicts, with no class label.
def verdict_row(r: dict) -> dict:
    if r["status"] == "measured":
        v = verdicts_from_pairs(r["pairs"])
        return {"primary": v["primary_central_floor"], **v}
    return {"primary": "blocked" if r["status"] in ("blocked", "incomplete") else r["status"]}


# Write the per-target verdicts, without class labels. This file is committed before the comparison with the labels.
def cmd_verdicts() -> None:
    if VERDICTS.exists():
        sys.exit("verdicts.json already exists: verdicts are written once")
    doc = json.loads(TARGETS.read_text())
    rows = []
    for t in doc["targets"]:
        if not t.get("gaia_source_id"):
            continue
        p = CACHE / "results" / f"gaia_{t['gaia_source_id']}.json"
        r = json.loads(p.read_text()) if p.exists() else {"status": "not_run"}
        rows.append({"gaia_source_id": t["gaia_source_id"], **verdict_row(r), "v21": r.get("v21"), "refused_pairs": r.get("refused_pairs")})
    log = json.loads((CACHE / "run_log.json").read_text())
    atomic_write(VERDICTS, (json.dumps({"title": "Blind test round 2: per-target verdicts, written without the class labels", "run_log": log, "targets": rows},
                                       indent=1, allow_nan=False) + "\n").encode())
    VERDICTS_SHA.write_text(bt.sha256_file(VERDICTS) + "  verdicts.json\n")
    print("wrote", VERDICTS, bt.sha256_file(VERDICTS))


# True when the file is committed and unchanged since.
def committed(p: Path) -> bool:
    def git(*a):
        return subprocess.run(["git", *a, "--", str(p.relative_to(ROOT))], cwd=ROOT, capture_output=True, text=True)
    return git("ls-files", "--error-unmatch").returncode == 0 and not git("status", "--porcelain").stdout.strip()


# Write the second-round report: join the committed verdicts with the class labels of the committed list.
def cmd_report() -> None:
    doc = json.loads(TARGETS.read_text())
    state = json.loads((CACHE / "run_state.json").read_text()) if (CACHE / "run_state.json").exists() else {}
    if not VERDICTS.exists() or bt.sha256_file(VERDICTS) + "  verdicts.json" != VERDICTS_SHA.read_text().strip() or not committed(VERDICTS):
        sys.exit("run `verdicts` and commit verdicts.json and verdicts.sha256 before the comparison")
    seen = {v["gaia_source_id"]: v for v in json.loads(VERDICTS.read_text())["targets"]}
    per = []
    for t in doc["targets"]:
        if not t.get("gaia_source_id"):
            continue
        per.append({"gaia_source_id": t["gaia_source_id"], "class": t["class"], "cell": t.get("cell"), "dr4_class": t.get("dr4_class"),
                    "phot_rp_mean_mag": t["phot_rp_mean_mag"], "gaia_amplitude_mag": t.get("gaia_amplitude_mag"), "detector": t["detector"],
                    "n_exposures_listed": t["n_exposures_listed"], **{k: v for k, v in seen[t["gaia_source_id"]].items() if k != "gaia_source_id"}})
    rep = {"title": "Blind test round 2: Gaia DR4 variables and controls, unchanged pipeline, central-floor primary verdict", "label": "REAL SPHEREx data; NOT the protected held-out set",
           "preregistration": {"file": "docs/BLIND_TEST_ROUND2_PREREGISTRATION.md", "sha256": bt.sha256_file(PREREG)},
           "run_once_protocol": {"file": "docs/PREREGISTRATION_BLIND_TEST_FINAL.md", "sha256": bt.sha256_file(PREREG_FINAL)},
           "verdicts_file": {"file": "submission/blind_test_round2/verdicts.json", "sha256": bt.sha256_file(VERDICTS)},
           "target_list": {"file": "submission/blind_test_round2/targets.json", "sha256": bt.sha256_file(TARGETS), "drawn_utc": doc["drawn_utc"], "selection": doc["selection"],
                           "private_set_check": doc["private_set_check"]},
           "run": state, "score": score(per), "targets": per,
           "secondary_note": "statistical, conservative floor, central floor with Benjamini-Hochberg (q = 0.05 and the 5-sigma-level variant) and v2.1 are reported per target; no pass or fail"}
    atomic_write(EVIDENCE, (json.dumps(rep, indent=1, allow_nan=False) + "\n").encode())
    print("wrote", EVIDENCE, "overall:", rep["score"]["overall"])


# Check the listed positions against the private-position guard.
def cmd_check_private() -> None:
    doc = json.loads(TARGETS.read_text())
    res = [bt.private_check(t["ra"], t["dec"]) for t in doc["targets"] if t.get("gaia_source_id")]
    print({k: res.count(k) for k in ("ok", "protected", "not_performed")})


# ---------------------------------------------------------------- offline self-test (synthetic data only)

# Self-check of the cell assignment and the selection rule on made-up input.
def selftest() -> None:
    import random
    # cells and round robin
    assert cell_of(10, -50) == 0 and cell_of(300, 50) == 11 and cell_of(10, 70) is None
    rr = round_robin({0: ["a0", "a1"], 5: ["b0"], 11: ["c0", "c1", "c2"]}, 5)
    assert [x for _, x in rr] == ["a0", "b0", "c0", "a1", "c1"], rr
    # pair verdicts: a clean pair, a changed pair, a refused star
    quiet = [{"sig": 0.3, "sig_central": 0.1, "sig_conservative": 0.05}] * 3
    loud = quiet + [{"sig": 40.0, "sig_central": 12.0, "sig_conservative": 5.5}]
    assert verdicts_from_pairs(quiet)["primary_central_floor"] == "quiet"
    assert verdicts_from_pairs(loud)["primary_central_floor"] == "detected"
    assert verdicts_from_pairs([])["primary_central_floor"] == "refused"
    # statistical-only flag does not make the primary verdict
    assert verdicts_from_pairs([{"sig": 9.0, "sig_central": 3.0, "sig_conservative": 1.0}])["statistical"] == "detected"
    assert verdicts_from_pairs([{"sig": 9.0, "sig_central": 3.0, "sig_conservative": 1.0}])["primary_central_floor"] == "quiet"
    # Benjamini-Hochberg: many mild pairs can pass q = 0.05 but not the 5-sigma-level variant
    mild = [{"sig": 3.0, "sig_central": 2.5, "sig_conservative": 1.0}] * 6
    v = verdicts_from_pairs(mild)
    assert v["central_floor_bh_q0.05"] == "detected" and v["central_floor_bh_5sigma_level"] == "quiet" and v["primary_central_floor"] == "quiet", v
    # scoring: S1 >= 70%, S2 <= 25%, minimum 5
    def mk(c, d, q, r=0):
        return [{"class": c, "primary": "detected"}] * d + [{"class": c, "primary": "quiet"}] * q + [{"class": c, "primary": "refused"}] * r
    s = score(mk("known_variable", 6, 2, 3) + mk("stable_control", 1, 6))
    assert s["S1"] == "met" and s["S2"] == "met" and s["overall"] == "passed", s
    s = score(mk("known_variable", 2, 4) + mk("stable_control", 1, 3))
    assert s["S1"] == "not met" and s["S2"] == "inconclusive" and s["overall"] == "failed", s
    s = score(mk("known_variable", 3, 1) + mk("stable_control", 0, 9))
    assert s["S1"] == "inconclusive" and s["overall"] == "inconclusive", s
    # the same pair rule on a synthetic flux table, through the frozen floor function (no network)
    import numpy as np
    from hipparchus import calibration_floor as cf
    rng = random.Random(7)
    fl = cf.load()
    pairs = []
    for _ in range(10):
        fa = 1000.0
        fb = fa * (1 + rng.gauss(0, 0.002))
        de = 5.0
        pairs.append({"sig": (fb - fa) / de, "sig_central": cf.significance_with_floor(fb / fa, de, fa, fl["floor"]),
                      "sig_conservative": cf.significance_with_floor(fb / fa, de, fa, fl["upper_95"])})
    assert verdicts_from_pairs(pairs)["primary_central_floor"] == "quiet"
    assert Q_BH_5SIGMA < 1e-6
    print("selftest ok")


# Command-line entry: selftest, select, run, report or check-private.
def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=["selftest", "select", "run", "verdicts", "report", "check-private"])
    a = ap.parse_args(argv)
    {"selftest": selftest, "select": cmd_select, "run": cmd_run, "verdicts": cmd_verdicts, "report": cmd_report, "check-private": cmd_check_private}[a.command]()


if __name__ == "__main__":
    main()
