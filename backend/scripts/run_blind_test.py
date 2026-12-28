"""New pre-registered blind test: catalogued variables and unflagged stars from Gaia DR3, measured with the unchanged pipeline.

    cd backend
    python scripts/run_blind_test.py select          # catalogue + SIA listings only; writes submission/blind_test/targets.json and .sha256
    python scripts/run_blind_test.py run             # downloads cutouts and measures (needs the committed target list)
    python scripts/run_blind_test.py report          # rebuilds submission/evidence/blind_test.json from the cached results (offline)
    python scripts/run_blind_test.py check-private   # repeats the "never measured" check against the private held-out list, prints only counts

The rules are in docs/BLIND_TEST_PREREGISTRATION.md and were committed before the target list was drawn. This script has no settings of its own that
change the science: it calls hipparchus.pipeline.analyze with its defaults. It is NOT the protected held-out calibration set: it never reads or prints
that list; the lab's position guard is used as a black box and only a pass/not-performed flag is recorded.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import subprocess
import sys
import time
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "scripts"))

import run_benchmark as rb  # noqa: E402  (the benchmark's archive helpers: polite retries, cached SIA, Wilson interval)
from hipparchus import archive, calibration_floor, cutouts, pipeline  # noqa: E402
from hipparchus.cache_io import atomic_write  # noqa: E402

OUT = ROOT / "submission" / "blind_test"
TARGETS = OUT / "targets.json"
TARGETS_SHA = OUT / "targets.sha256"
EVIDENCE = ROOT / "submission" / "evidence" / "blind_test.json"
PREREG = ROOT / "submission" / "preregistrations" / "BLIND_TEST_PREREGISTRATION.txt"
CACHE = archive.DATA_DIR / "cache" / "blind_test"
TAP = "https://gea.esac.esa.int/tap-server/tap/sync"

# Fixed in the pre-registration. Changing any of these means the test is no longer the registered one.
AMPLITUDE_MIN = 1.0
RP_RANGE = (9.0, 13.0)
B_MIN = 10.0
RUWE_MAX = 1.4
MIN_EXPOSURES = 20
ISOLATION_ARCSEC = 18.0
ISOLATION_DELTA_G = 2.5
EXCLUDE_DEG = 0.15
MATCH_MAG = 0.5
QUOTA = 10
MAX_EVALUATED = 300
EPOCH_CAP = 30
MAX_TARGETS_DOWNLOADED = 24
MAX_BYTES = 3.0e9
MAX_DOWNLOAD_S = 6 * 3600
MIN_CLASS_N = 5
S1_MIN, S2_MAX = 0.70, 0.25
OBS_EPOCH = 2026.0

ADQL_VAR = ("SELECT TOP 600 g.source_id, g.ra, g.dec, g.pmra, g.pmdec, g.phot_g_mean_mag, g.phot_rp_mean_mag, g.b, v.amplitude "
            "FROM gaiadr3.vari_long_period_variable AS v JOIN gaiadr3.gaia_source AS g ON v.source_id = g.source_id "
            f"WHERE v.amplitude >= {AMPLITUDE_MIN} AND g.phot_rp_mean_mag BETWEEN {RP_RANGE[0]} AND {RP_RANGE[1]} AND ABS(g.b) >= {B_MIN} "
            "ORDER BY g.source_id")
ADQL_STABLE = ("SELECT TOP 3000 g.source_id, g.ra, g.dec, g.pmra, g.pmdec, g.phot_g_mean_mag, g.phot_rp_mean_mag, g.b, g.ruwe "
               "FROM gaiadr3.gaia_source AS g LEFT OUTER JOIN gaiadr3.vari_classifier_result AS c ON g.source_id = c.source_id "
               f"WHERE c.source_id IS NULL AND g.phot_variable_flag <> 'VARIABLE' AND g.ruwe < {RUWE_MAX} "
               f"AND g.phot_rp_mean_mag BETWEEN {RP_RANGE[0]} AND {RP_RANGE[1]} AND ABS(g.b) >= {B_MIN} "
               "AND g.source_id >= {lo} AND g.source_id < {hi} ORDER BY g.source_id")
# The stable query over the whole catalogue timed out on the TAP service (technical; see "Deviations" in the pre-registration): the same query is run
# in consecutive source_id windows, in ascending order, until enough rows are in hand. The rows and their order are exactly those of the single query.
WINDOW = 300_000_000_000_000
MIN_STABLE_ROWS = 400


# Current UTC time as text, for the run record.
def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# SHA-256 of a file, as hex.
def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def code_hash() -> dict:
    """SHA-256 over the pipeline code (every file under backend/hipparchus) and the git commit it is at."""
    h = hashlib.sha256()
    for p in sorted((ROOT / "backend" / "hipparchus").rglob("*.py")):
        h.update(str(p.relative_to(ROOT)).encode())
        h.update(p.read_bytes())
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return {"pipeline_sha256": h.hexdigest(), "git_head": head}


def file_hashes() -> dict:
    """SHA-256 of every file under backend/hipparchus, so that later commits that add a module can be told apart from a change to the pipeline."""
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((ROOT / "backend" / "hipparchus").rglob("*.py"))}


# True when the pipeline code has no uncommitted changes.
def tree_clean() -> bool:
    out = subprocess.run(["git", "status", "--porcelain", "--", "backend/hipparchus"], cwd=ROOT, capture_output=True, text=True).stdout
    return not out.strip()


# ---------------------------------------------------------------- catalogue

# Run a Gaia TAP query, retrying on failure.
def tap(adql: str, retries: int = 4) -> tuple[list[dict], str]:
    last = None
    for k in range(retries):
        try:
            r = httpx.post(TAP, data={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "QUERY": adql}, timeout=180)
            if r.status_code == 200 and not r.text.lstrip().startswith("<"):
                return list(csv.DictReader(io.StringIO(r.text))), hashlib.sha256(r.content).hexdigest()
            last = f"HTTP {r.status_code}: {r.text[:200]}"
        except httpx.HTTPError as e:
            last = f"{type(e).__name__}: {e}"
        time.sleep(10 * (k + 1))
    raise RuntimeError(f"Gaia TAP failed: {last}")


# Convert a value to a finite float, or return the default.
def f(x, default=None):
    try:
        v = float(x)
        return v if math.isfinite(v) else default
    except (TypeError, ValueError):
        return default


# Move a Gaia source to the observation epoch using its proper motion.
def propagate(row: dict) -> tuple[float, float]:
    ra, dec = float(row["ra"]), float(row["dec"])
    pmra, pmde = f(row.get("pmra"), 0.0), f(row.get("pmdec"), 0.0)
    dt = OBS_EPOCH - 2016.0
    return (round(ra + pmra * dt / 3.6e6 / math.cos(math.radians(dec)), 6), round(dec + pmde * dt / 3.6e6, 6))


# Angular separation of two sky positions, in degrees.
def sep_deg(ra1, dec1, ra2, dec2) -> float:
    r1, d1, r2, d2 = map(math.radians, (ra1, dec1, ra2, dec2))
    h = math.sin((d2 - d1) / 2) ** 2 + math.cos(d1) * math.cos(d2) * math.sin((r2 - r1) / 2) ** 2
    return math.degrees(2 * math.asin(min(1.0, math.sqrt(h))))


def measured_positions() -> list[tuple[float, float]]:
    """Every sky position recorded in the repository's evidence, benchmark and manifest files (a position is any 'ra'/'dec' pair or an obs_<ra>_<dec> name)."""
    pts: list[tuple[float, float]] = []

    # Collect every sky position found anywhere in a nested structure.
    def walk(o):
        if isinstance(o, dict):
            ra = o.get("ra", o.get("ra_deg"))
            dec = o.get("dec", o.get("dec_deg"))
            if isinstance(ra, (int, float)) and isinstance(dec, (int, float)):
                pts.append((float(ra), float(dec)))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            if len(o) == 2 and all(isinstance(x, (int, float)) for x in o) and 0 <= o[0] <= 360 and -90 <= o[1] <= 90:
                pass  # a bare pair is ambiguous (pixels, offsets); named keys are the rule
            for v in o:
                walk(v)

    for d in (ROOT / "submission" / "evidence", ROOT / "submission" / "benchmark", ROOT / "data" / "manifests", ROOT / "docs" / "data"):
        for p in sorted(d.glob("*.json")):
            if p.parent == OUT:
                continue
            try:
                walk(json.loads(p.read_text()))
            except (ValueError, OSError):
                continue
            if p.name.startswith("obs_"):
                a, _, b = p.stem[4:].partition("_")
                try:
                    pts.append((float(a), float(b)))
                except ValueError:
                    pass
    return pts


def private_check(ra: float, dec: float) -> str:
    """'ok' (not near the protected set), 'protected', or 'not_performed' (the private list is not on this machine). Never prints anything."""
    sys.path.insert(0, str(ROOT / "gradio_lab"))
    try:
        import lab_helpers
    except Exception:
        return "not_performed"
    try:
        lab_helpers.check_position_not_protected(ra, dec)
        return "ok"
    except lab_helpers.LabError as e:
        return "not_performed" if "could not be read" in str(e) else "protected"


# True when no other Gaia source lies close enough to disturb the star.
def isolated(row: dict) -> bool:
    g = f(row["phot_g_mean_mag"])
    ra, dec = float(row["ra"]), float(row["dec"])
    rad = ISOLATION_ARCSEC / 3600.0
    q = ("SELECT source_id, phot_g_mean_mag FROM gaiadr3.gaia_source "
         f"WHERE 1 = CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra}, {dec}, {rad})) AND source_id <> {row['source_id']}")
    rows, _ = tap(q)
    return not any((f(r["phot_g_mean_mag"], 99.0) <= g + ISOLATION_DELTA_G) for r in rows)


def coverage(ra: float, dec: float, budget) -> dict:
    """Exposures per detector at the position, from the IRSA SIA listing (cached raw answers)."""
    q = rb.sia_query(ra, dec, budget, online=True, cache=CACHE)
    per: dict[str, int] = {}
    for o in q["observations"]:
        per[o["detector"]] = per.get(o["detector"], 0) + 1
    if not per:
        return {"detector": None, "n_exposures": 0, "per_detector": {}}
    det = sorted(per, key=lambda d: (-per[d], d))[0]
    return {"detector": det, "n_exposures": per[det], "per_detector": per,
            "sources": [{"release": s["release"], "sha256": s["sha256"]} for s in q["sources"]]}


def evaluate(row: dict, cls: str, excl: list, budget, counts: dict) -> dict | None:
    """Apply the registered checks to one candidate; None if it fails (the reason is only counted)."""
    ra, dec = propagate(row)
    if any(sep_deg(ra, dec, a, b) <= EXCLUDE_DEG for a, b in excl):
        counts["near_a_position_already_in_the_repository"] += 1
        return None
    pc = private_check(ra, dec)
    if pc == "protected":
        counts["near_the_protected_set"] += 1   # only counted, never listed
        return None
    try:
        cov = coverage(ra, dec, budget)
    except (rb.Blocked, FileNotFoundError, httpx.HTTPError) as e:
        counts["archive_listing_unavailable"] += 1
        counts.setdefault("archive_errors", []).append(f"{row['source_id']}: {type(e).__name__}")
        return None
    if cov["n_exposures"] < MIN_EXPOSURES:
        counts["fewer_than_20_exposures_on_one_detector"] += 1
        return None
    if not isolated(row):
        counts["not_isolated"] += 1
        return None
    return {"class": cls, "gaia_source_id": int(row["source_id"]), "ra_gaia_2016": float(row["ra"]), "dec_gaia_2016": float(row["dec"]),
            "ra": ra, "dec": dec, "epoch": OBS_EPOCH, "pmra_mas_yr": f(row.get("pmra")), "pmdec_mas_yr": f(row.get("pmdec")),
            "phot_g_mean_mag": f(row["phot_g_mean_mag"]), "phot_rp_mean_mag": f(row["phot_rp_mean_mag"]), "b_deg": f(row["b"]),
            "gaia_amplitude_mag": f(row.get("amplitude")), "detector": cov["detector"], "n_exposures_listed": cov["n_exposures"],
            "exposures_per_detector": cov["per_detector"], "private_set_check": pc, "listing_sources": cov.get("sources", [])}


# Draw the target list by the committed rule and write it; refuses to redraw.
def cmd_select() -> None:
    if OUT.exists() and TARGETS.exists():
        sys.exit("targets.json already exists: the list is fixed once drawn")
    if not PREREG.exists():
        sys.exit("the pre-registration is missing")
    OUT.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    excl = measured_positions()
    budget = rb.Budget(60 * 60)
    var_rows, var_sha = tap(ADQL_VAR)
    stable_rows, st_sha, lo = [], [], 0
    while len(stable_rows) < MIN_STABLE_ROWS and lo < 7_000_000_000_000_000_000:
        rows, sha = tap(ADQL_STABLE.format(lo=lo, hi=lo + WINDOW))
        stable_rows += rows
        st_sha.append(sha)
        lo += WINDOW
    cv = {"near_a_position_already_in_the_repository": 0, "near_the_protected_set": 0, "archive_listing_unavailable": 0,
          "fewer_than_20_exposures_on_one_detector": 0, "not_isolated": 0}
    cs = dict(cv)
    variables, evaluated_v = [], 0
    for row in var_rows:
        if len(variables) >= QUOTA or evaluated_v >= MAX_EVALUATED:
            break
        evaluated_v += 1
        t = evaluate(row, "known_variable", excl, budget, cv)
        if t:
            variables.append(t)
            print("variable", t["gaia_source_id"], t["detector"], t["n_exposures_listed"], flush=True)
    stables, used, evaluated_s = [], set(), 0
    for v in variables:
        found = None
        for row in stable_rows:
            sid = int(row["source_id"])
            if sid in used or abs(f(row["phot_rp_mean_mag"]) - v["phot_rp_mean_mag"]) > MATCH_MAG:
                continue
            if evaluated_s >= MAX_EVALUATED:
                break
            evaluated_s += 1
            used.add(sid)   # a candidate is evaluated once; a failure is not retried for another variable
            t = evaluate(row, "stable_control", excl, budget, cs)
            if t:
                t["matched_to_variable"] = v["gaia_source_id"]
                found = t
                break
        if found:
            stables.append(found)
            print("stable", found["gaia_source_id"], found["detector"], found["n_exposures_listed"], flush=True)
        else:
            stables.append({"class": "stable_control", "matched_to_variable": v["gaia_source_id"], "gaia_source_id": None,
                            "note": "no stable candidate passed every check within the evaluation limit"})
    doc = {
        "title": "Blind test target list (drawn once; see docs/BLIND_TEST_PREREGISTRATION.md)",
        "drawn_utc": now(), "code": code_hash(),
        "prereg_sha256": sha256_file(PREREG),
        "selection": {"gaia_tap": TAP, "adql_variables": ADQL_VAR, "adql_stable_template": ADQL_STABLE, "stable_windows_queried": len(st_sha),
                      "tap_answer_sha256": {"variables": var_sha, "stable": st_sha},
                      "n_candidates_returned": {"variables": len(var_rows), "stable": len(stable_rows)},
                      "n_positions_excluded_against": len(excl),
                      "evaluated": {"variables": evaluated_v, "stable": evaluated_s},
                      "rejected_by_reason": {"variables": cv, "stable": cs}},
        "private_set_check": ("performed" if all(t.get("private_set_check") == "ok" for t in variables + [s for s in stables if s.get("gaia_source_id")])
                              and (variables or stables) else "not performed on this machine (private list absent); run `run_blind_test.py check-private` where it exists"),
        "targets": variables + stables,
    }
    atomic_write(TARGETS, (json.dumps(doc, indent=1, allow_nan=False) + "\n").encode())
    TARGETS_SHA.write_text(sha256_file(TARGETS) + "  targets.json\n")
    print("wrote", TARGETS, sha256_file(TARGETS))


# ---------------------------------------------------------------- measurement

# Total size in bytes of the cutouts downloaded so far.
def used_bytes() -> int:
    return sum(p.stat().st_size for p in (CACHE / "cutouts").glob("*.fits")) if (CACHE / "cutouts").exists() else 0


# Measure one target, or return the saved result when it exists.
def measure(t: dict, budget, deadline: float) -> dict:
    out = CACHE / "results" / f"gaia_{t['gaia_source_id']}.json"
    if out.exists():
        return json.loads(out.read_text())
    res = {"gaia_source_id": t["gaia_source_id"], "class": t["class"], "detector": t["detector"], "started_utc": now()}
    t0 = time.monotonic()
    try:
        r = pipeline.analyze(t["ra"], t["dec"], t["detector"], limit=EPOCH_CAP,
                             query_archive=lambda ra, dec: rb.sia_query(ra, dec, budget, True, cache=CACHE),
                             fetch_cutout=partial(cutouts.fetch, cache_dir=CACHE / "cutouts", offline=False))
    except rb.Blocked as e:
        return {**res, "status": "blocked", "url": e.url, "attempts": e.attempts[-6:]}
    pairs = []
    fl = json.loads((ROOT / "submission" / "evidence" / "floor_pair_table.json").read_text())
    floors = {"central": fl["floor_central"], "conservative": fl["floor_conservative"]}
    for c in r["comparisons"]:
        fa = (c.get("flux_a") or {}).get("flux")
        pairs.append({"a": c["a"], "b": c["b"], "dt_days": c.get("dt_days"), "ratio": c.get("flux_ratio"), "sig": c.get("significance"),
                      "changed": bool(c.get("changed")),
                      "sig_central": calibration_floor.significance_with_floor(c.get("flux_ratio"), c.get("delta_flux_err"), fa, floors["central"]),
                      "sig_conservative": calibration_floor.significance_with_floor(c.get("flux_ratio"), c.get("delta_flux_err"), fa, floors["conservative"])})
    res |= {"status": "measured", "seconds": round(time.monotonic() - t0, 1), "n_epochs": r["n_epochs"], "n_usable": r["n_usable"],
            "epoch_cap": r.get("epoch_cap"), "failed_downloads": len(r["failed_downloads"]), "refused_pairs": r["refused_pairs"],
            "n_valid_pairs": len(pairs), "pairs": pairs, "finished_utc": now()}
    if r["n_epochs"] == 0 and r["failed_downloads"]:
        return {**res, "status": "blocked", "url": "IRSA IBE cutouts", "attempts": [{"error": x["error"]} for x in r["failed_downloads"][:3]]}
    if r["failed_downloads"]:
        res["status"] = "incomplete"
        return res
    out.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(out, json.dumps(res, indent=1, allow_nan=False).encode())
    return res


# Measure every target in the committed list, within the byte and time limits.
def cmd_run() -> None:
    assert TARGETS.exists() and TARGETS_SHA.exists(), "no committed target list"
    if sha256_file(TARGETS) + "  targets.json" != TARGETS_SHA.read_text().strip():
        sys.exit("targets.json does not match its committed SHA-256: refusing to run")
    doc = json.loads(TARGETS.read_text())
    if code_hash()["pipeline_sha256"] != doc["code"]["pipeline_sha256"] or not tree_clean():
        sys.exit("the pipeline code is not the code the list was drawn with (or the tree is dirty): refusing to run")
    CACHE.mkdir(parents=True, exist_ok=True)
    started = now()
    budget = rb.Budget(MAX_DOWNLOAD_S)
    deadline = time.monotonic() + MAX_DOWNLOAD_S
    stop = None
    n = 0
    for t in doc["targets"]:
        if not t.get("gaia_source_id"):
            continue
        if n >= MAX_TARGETS_DOWNLOADED:
            stop = "target limit (24) reached"
            break
        if used_bytes() >= MAX_BYTES:
            stop = "download size limit (3.0 GB) reached"
            break
        if time.monotonic() > deadline:
            stop = "time limit (6 h) reached"
            break
        r = measure(t, budget, deadline)
        n += 1
        print(t["class"], t["gaia_source_id"], r["status"], r.get("n_valid_pairs"), f"{used_bytes() / 1e9:.2f} GB", flush=True)
    (CACHE / "run_state.json").write_text(json.dumps({"stopped": stop, "started_utc": started, "finished_utc": now(), "bytes": used_bytes(),
                                                      "code_at_run": code_hash(), "file_hashes_at_run": file_hashes()}))


# ---------------------------------------------------------------- report

# Class a target's result as detected, quiet, refused or blocked.
def outcome(r: dict) -> str:
    if r["status"] != "measured":
        return "blocked" if r["status"] in ("blocked", "incomplete") else r["status"]
    if r["n_valid_pairs"] == 0:
        return "refused"
    return "detected" if any(p["changed"] for p in r["pairs"]) else "quiet"


# Say whether a pair reached the threshold under one floor setting, or None when nothing was measured.
def floor_outcome(r: dict, key: str) -> str | None:
    if r["status"] != "measured" or r["n_valid_pairs"] == 0:
        return None
    return "detected" if any(p[key] is not None and abs(p[key]) >= 5.0 for p in r["pairs"]) else "quiet"


# Fraction k out of n with its Wilson interval.
def rate(k, n):
    return rb.wilson(k, n)


# Write the blind-test report from the target list and the saved results.
def cmd_report() -> None:
    doc = json.loads(TARGETS.read_text())
    state = json.loads((CACHE / "run_state.json").read_text()) if (CACHE / "run_state.json").exists() else {}
    per = []
    for t in doc["targets"]:
        if not t.get("gaia_source_id"):
            per.append({"class": t["class"], "matched_to_variable": t.get("matched_to_variable"), "outcome": "no_target", "note": t["note"]})
            continue
        p = CACHE / "results" / f"gaia_{t['gaia_source_id']}.json"
        r = json.loads(p.read_text()) if p.exists() else {"status": "not_run"}
        o = outcome(r) if r["status"] != "not_run" else "not_run"
        mx = max((abs(x["sig"]) for x in r.get("pairs", []) if x["sig"] is not None), default=None)
        per.append({"gaia_source_id": t["gaia_source_id"], "class": t["class"], "matched_to_variable": t.get("matched_to_variable"),
                    "ra": t["ra"], "dec": t["dec"], "phot_rp_mean_mag": t["phot_rp_mean_mag"], "gaia_amplitude_mag": t["gaia_amplitude_mag"],
                    "detector": t["detector"], "n_exposures_listed": t["n_exposures_listed"], "outcome": o,
                    "n_epochs_used": r.get("n_epochs"), "n_usable": r.get("n_usable"), "n_valid_pairs": r.get("n_valid_pairs"),
                    "n_flagged_pairs": sum(x["changed"] for x in r.get("pairs", [])), "max_abs_significance": mx,
                    "outcome_central_floor": floor_outcome(r, "sig_central") if r["status"] == "measured" else None,
                    "outcome_conservative_floor": floor_outcome(r, "sig_conservative") if r["status"] == "measured" else None,
                    "refused_pairs": r.get("refused_pairs"), "failed_downloads": r.get("failed_downloads"),
                    "blocked": {"url": r.get("url"), "attempts": r.get("attempts")} if o == "blocked" else None})

    # Rows and outcome counts of one class of targets.
    def cls(c, key="outcome"):
        rows = [x for x in per if x["class"] == c and x["outcome"] != "no_target"]
        cnt = {k: sum(1 for x in rows if x[key] == k) for k in ("detected", "quiet", "refused", "blocked", "not_run")}
        return rows, cnt

    vr, vc = cls("known_variable")
    sr, sc = cls("stable_control")
    nv, ns = vc["detected"] + vc["quiet"], sc["detected"] + sc["quiet"]
    s1_rate, s2_rate = rate(vc["detected"], nv), rate(sc["detected"], ns)

    # Say whether a success criterion is met, not met, or has too few targets to decide.
    def verdict(n, ok):
        return "inconclusive" if n < MIN_CLASS_N else ("met" if ok else "not met")

    s1 = verdict(nv, nv and vc["detected"] / nv >= S1_MIN)
    s2 = verdict(ns, ns and sc["detected"] / ns <= S2_MAX)
    overall = "passed" if (s1 == "met" and s2 == "met") else ("failed" if "not met" in (s1, s2) else "inconclusive")
    sec = {}
    for key in ("outcome_central_floor", "outcome_conservative_floor"):
        sec[key] = {}
        for c, rows in (("known_variable", vr), ("stable_control", sr)):
            d = sum(1 for x in rows if x[key] == "detected")
            q = sum(1 for x in rows if x[key] == "quiet")
            sec[key][c] = rate(d, d + q) | {"detected": d, "quiet": q}
    rep = {
        "title": "New pre-registered blind test: Gaia DR3 variables and unflagged stars, unchanged pipeline",
        "label": "REAL SPHEREx data; no simulations; NOT the protected held-out set",
        "preregistration": {"file": "docs/BLIND_TEST_PREREGISTRATION.md", "sha256": sha256_file(PREREG)},
        "target_list": {"file": "submission/blind_test/targets.json", "sha256": sha256_file(TARGETS), "drawn_utc": doc["drawn_utc"],
                        "selection": doc["selection"], "private_set_check": doc["private_set_check"]},
        "code": doc["code"],
        "run": {"stopped_early": state.get("stopped"), "started_utc": state.get("started_utc"), "finished_utc": state.get("finished_utc"),
                "code_at_run": state.get("code_at_run"), "pipeline_file_hashes_at_run": state.get("file_hashes_at_run"), "cutout_bytes": state.get("bytes"),
                "limits": {"epoch_cap": EPOCH_CAP, "max_targets": MAX_TARGETS_DOWNLOADED, "max_bytes": MAX_BYTES, "max_seconds": MAX_DOWNLOAD_S}},
        "criteria": {"S1": f"variables detected >= {S1_MIN:.0%} of those with a valid pair", "S2": f"stable stars detected <= {S2_MAX:.0%} of those with a valid pair",
                     "min_class_n": MIN_CLASS_N},
        "counts": {"known_variable": vc, "stable_control": sc},
        "score": {"S1_variables_detected": s1_rate | {"verdict": s1}, "S2_stable_flagged": s2_rate | {"verdict": s2}, "overall": overall},
        "secondary_with_floors": sec,
        "targets": per,
    }
    atomic_write(EVIDENCE, (json.dumps(rep, indent=1, allow_nan=False) + "\n").encode())
    print("wrote", EVIDENCE, "overall:", overall, "S1", s1, f"{vc['detected']}/{nv}", "S2", s2, f"{sc['detected']}/{ns}", "refused", vc["refused"], sc["refused"])


# Check the listed positions against the private-position guard.
def cmd_check_private() -> None:
    doc = json.loads(TARGETS.read_text())
    res = [private_check(t["ra"], t["dec"]) for t in doc["targets"] if t.get("gaia_source_id")]
    print({k: res.count(k) for k in ("ok", "protected", "not_performed")})


# Command-line entry: select, run, report or check-private.
def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=["select", "run", "report", "check-private"])
    a = ap.parse_args(argv)
    {"select": cmd_select, "run": cmd_run, "report": cmd_report, "check-private": cmd_check_private}[a.command]()


if __name__ == "__main__":
    main()
