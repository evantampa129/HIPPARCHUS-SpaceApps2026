"""Round 2, design stage: catalogue COUNTS only (no list is read, nothing is drawn, nothing is downloaded from SPHEREx).

    cd backend && python scripts/round2_catalogue_counts.py

Sends COUNT(*) queries to the Gaia DR4 TAP service for the variable pools of Amendment 1 of docs/BLIND_TEST_ROUND2_PREREGISTRATION.md and writes
submission/evidence/round2_catalogue_counts.json. A query that the service cannot answer is recorded as such (never filled in).
"""
from __future__ import annotations

import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import run_blind_test as bt  # noqa: E402

OUT = ROOT / "submission" / "evidence" / "round2_catalogue_counts.json"
CELLS = [(a, d) for d in ((-60, -20), (-20, 20), (20, 60)) for a in ((0, 90), (90, 180), (180, 270), (270, 360))]


def count(adql: str, timeout: float = 90.0) -> dict:
    """One COUNT(*) query, one attempt, a hard time limit (the service is slow or down after the DR4 release; never wait for hours)."""
    import csv
    import hashlib
    import io

    import httpx
    try:
        r = httpx.post(bt.TAP, data={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "QUERY": adql}, timeout=timeout)
        if r.status_code == 200 and not r.text.lstrip().startswith("<"):
            rows = list(csv.DictReader(io.StringIO(r.text)))
            return {"adql": adql, "n": int(float(rows[0]["n"])), "sha256": hashlib.sha256(r.content).hexdigest()}
        return {"adql": adql, "n": None, "error": f"HTTP {r.status_code}: {r.text[:120]}"}
    except Exception as e:  # noqa: BLE001
        return {"adql": adql, "n": None, "error": f"{type(e).__name__}: {str(e)[:120]}"}


def lpv_pool(amin: float, rp: tuple[float, float], extra: str = "") -> str:
    """LPV pool. `model_g_amplitude` of the DR4 LPV table is an ARRAY (one value per frequency) and ADQL cannot index it, so the G amplitude is the
    epoch peak-to-peak of the G flux, 2.5 log10(phot_g_flux_max / phot_g_flux_min), from gaiadr4.all_source_photometry (Amendment 1)."""
    return ("SELECT COUNT(*) AS n FROM gaiadr4.vari_long_period_variable AS v JOIN gaiadr4.all_source_photometry AS p ON p.source_id = v.source_id "
            "JOIN gaiadr4.gaia_source AS g ON g.source_id = v.source_id "
            f"WHERE p.phot_g_flux_min > 0 AND 2.5 * LOG10(p.phot_g_flux_max / p.phot_g_flux_min) >= {amin} "
            f"AND g.phot_rp_mean_mag BETWEEN {rp[0]} AND {rp[1]} AND ABS(g.b) >= 10 AND g.dec BETWEEN -60 AND 60 {extra}")


# Build the count query for a pool of variable stars with the given amplitude and magnitude cuts.
def pool(table: str, ampcol: str, amin: float, rp: tuple[float, float], extra: str = "") -> str:
    return (f"SELECT COUNT(*) AS n FROM gaiadr4.{table} AS v JOIN gaiadr4.gaia_source AS g ON g.source_id = v.source_id "
            f"WHERE v.{ampcol} >= {amin} AND g.phot_rp_mean_mag BETWEEN {rp[0]} AND {rp[1]} AND ABS(g.b) >= 10 "
            f"AND g.dec BETWEEN -60 AND 60 {extra}")


BASE_PIXEL = 2 ** 35 * 4 ** 12          # source_id // BASE_PIXEL = HEALPix base pixel 0..11 (Gaia source_id encodes level-12 HEALPix in its top bits)


def windowed(table: str, ampcol: str, amin: float, rp: tuple[float, float]) -> dict:
    """The sky-wide join times out, so the same COUNT is run per HEALPix base pixel (12 windows over source_id) and summed. Any window that fails makes the total None."""
    parts, total = [], 0
    for k in range(12):
        win = f"AND v.source_id >= {k * BASE_PIXEL} AND v.source_id < {(k + 1) * BASE_PIXEL}"
        q = lpv_pool(amin, rp, win) if table == "vari_long_period_variable" else pool(table, ampcol, amin, rp, win)
        r = count(q, timeout=150.0)
        parts.append({"window": k, "n": r["n"], **({"error": r["error"]} if r["n"] is None else {})})
        if r["n"] is None:
            total = None
        elif total is not None:
            total += r["n"]
    return {"n": total, "windows": parts}


# Count one sky cell in slices of the source-id range, so each query stays small enough to finish.
def windowed_cell(cell: str) -> dict:
    total, parts = 0, []
    for k in range(12):
        r = count(lpv_pool(2.5, (12.0, 15.0), cell + f" AND v.source_id >= {k * BASE_PIXEL} AND v.source_id < {(k + 1) * BASE_PIXEL}"), timeout=150.0)
        parts.append(r["n"])
        total = None if (total is None or r["n"] is None) else total + r["n"]
    return {"n": total, "windows": parts}


QUOTA = 24


def summarise(res: dict) -> dict:
    """Lower bounds from the windows that answered (a failed window can only add), and the quota verdict. Adds no query."""
    out = {}
    for key, pool_ in res["pools"].items():
        row = {}
        for q, v in pool_.items():
            ws = v.get("windows")
            if ws:
                ok = [w["n"] for w in ws if w.get("n") is not None]
                row[q] = {"lower_bound": sum(ok), "windows_answered": len(ok), "windows_total": len(ws), "exact": len(ok) == len(ws)}
            else:
                row[q] = {"lower_bound": v.get("n"), "exact": v.get("n") is not None}
        out[key] = row
    r = out.get("rp_12_15", {})
    lpv = (r.get("lpv_g_amplitude_ge_2.5") or {}).get("lower_bound") or 0
    yso = (r.get("yso_amplitude_g_ge_1.0") or {}).get("lower_bound") or 0
    res["summary"] = out
    res["quota"] = {"needed_variables": QUOTA, "lpv_lower_bound": lpv, "yso_lower_bound": yso,
                    "filled_at_rp_12_15": lpv + yso >= QUOTA, "widen_rp_to_11_15": lpv + yso < QUOTA,
                    "note": "Counts only. A failed window can only raise a count, so a lower bound that already fills the quota settles it. Whether cells, isolation and coverage leave 24 is decided at selection, not here."}
    if lpv + yso >= QUOTA and res.get("status", "").startswith("the LPV pool could not"):
        res["status"] = "partial: some LPV windows failed (server errors); the lower bounds already fill the quota at RP 12 to 15"
    return res


# Run the count queries for every pool and cell and write the counts.
def main() -> None:
    res = {"title": "Round 2, catalogue counts for the variable pools (counts only; no list read; no draw)", "service": bt.TAP,
           "generated_utc": datetime.now(UTC).isoformat(timespec="seconds"), "pools": {}, "cells": {}}
    probe = count("SELECT COUNT(*) AS n FROM gaiadr4.vari_yso", timeout=60.0)
    res["service_probe"] = probe
    if probe["n"] is None:
        res["status"] = "the Gaia DR4 TAP service did not answer a trivial count query; no pool count was attempted. First owner step: re-run this script when the archive is up."
        OUT.write_text(json.dumps(res, indent=1))
        print(res["status"], probe["error"])
        return
    for rp in ((12.0, 15.0), (11.0, 15.0)):
        key = f"rp_{rp[0]:g}_{rp[1]:g}"
        res["pools"][key] = {
            "lpv_g_amplitude_ge_2.5": windowed("vari_long_period_variable", "model_g_amplitude", 2.5, rp),
            "lpv_g_amplitude_ge_1.0": windowed("vari_long_period_variable", "model_g_amplitude", 1.0, rp),
            "yso_amplitude_g_ge_1.0": count(pool("vari_yso", "amplitude_g", 1.0, rp)),
        }
        time.sleep(3)
    if res["pools"]["rp_12_15"]["lpv_g_amplitude_ge_2.5"]["n"] is None:  # noqa
        res["status"] = "the LPV pool could not be counted (windowed join failed); see windows"
        OUT.write_text(json.dumps(summarise(res), indent=1))
        print(json.dumps({k: {q: v.get("n") for q, v in p.items()} for k, p in res["pools"].items()}, indent=1))
        return
    # per cell for the narrower window (the quota logic needs the spread over cells)
    for k, ((a0, a1), (d0, d1)) in enumerate(CELLS):
        cell = (f" AND g.ra >= {a0} AND g.ra < {a1} AND g.dec >= {d0} AND g.dec < {d1}")
        res["cells"][str(k)] = {"ra": [a0, a1], "dec": [d0, d1],
                                "lpv_ge_2.5": windowed_cell(cell),
                                "yso_ge_1.0": count(pool("vari_yso", "amplitude_g", 1.0, (12.0, 15.0), cell))}
        time.sleep(2)
    OUT.write_text(json.dumps(summarise(res), indent=1))
    print(json.dumps({k: {q: v.get("n", v.get("error")) for q, v in p.items()} for k, p in res["pools"].items()}, indent=1))


if __name__ == "__main__":
    if "--summarise" in sys.argv:
        OUT.write_text(json.dumps(summarise(json.loads(OUT.read_text())), indent=1))
    else:
        main()
