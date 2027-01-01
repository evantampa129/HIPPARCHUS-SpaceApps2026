"""Draw the 30 stars of the random-search test, exactly as written in protocol.json. Catalogue and resolver queries only: no cutout is downloaded.

Run from backend/:  .venv/bin/python ../submission/experiments/random_search/sample.py http://127.0.0.1:18765
Writes sample.json next to this file. Prints nothing about the protected holdout except counts.
"""
from __future__ import annotations

import json
import math
import random
import sys
import time
from collections import Counter
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
sys.path.insert(0, str(ROOT / "gradio_lab"))
sys.path.insert(0, str(ROOT / "backend"))

import lab_helpers  # noqa: E402
import run_blind_test as rbt  # noqa: E402
from astropy.coordinates import SkyCoord  # noqa: E402
import astropy.units as u  # noqa: E402
from hipparchus import protection  # noqa: E402

PROTOCOL = json.loads((HERE / "protocol.json").read_text())
SEED = PROTOCOL["seed"]
BASE = sys.argv[1].rstrip("/")
TAP = "https://gea.esac.esa.int/tap-server/tap/sync"
EXCL_DEG = 0.15
PRESET_POS = [(76.956, 30.401), (133.7600, -7.2424), (269.4463, 4.7667)]   # api.py TARGETS (RW Aur, WISE 0855, Barnard)
PRESET_NAMES = ("rw aur", "wise 0855", "wise0855", "barnard")
TAP_LOG = Counter()
DROPS: dict[str, Counter] = {g: Counter() for g in ("bright", "medium", "faint")}
DR4_STATE: dict[str, str] = {}


def cell_of(ra: float, dec: float) -> int:
    i = min(3, int(ra // 90))
    j = 0 if dec < -20 else (1 if dec < 20 else 2)
    return j * 4 + i


def cell_box(k: int) -> tuple[float, float, float, float]:
    j, i = divmod(k, 4)
    dec = [(-90, -20), (-20, 20), (20, 90)][j]
    return 90.0 * i, 90.0 * (i + 1), float(dec[0]), float(dec[1])


def tap(q: str, tries: int = 2, label: str = "tap"):
    last = None
    for k in range(tries):
        try:
            r = httpx.post(TAP, data={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "QUERY": q}, timeout=180)
            if r.status_code == 200:
                TAP_LOG[label + "_ok"] += 1
                lines = r.text.strip().splitlines()
                head = lines[0].split(",")
                return [dict(zip(head, ln.split(","))) for ln in lines[1:]]
            last = f"HTTP {r.status_code} {r.text[:120]!r}"
        except httpx.HTTPError as e:
            last = f"{type(e).__name__}: {e}"
        time.sleep(5 * (k + 1))
    TAP_LOG[label + "_failed"] += 1
    TAP_LOG["last_error_" + label] = last
    return None


def resolve(name: str):
    t = time.time()
    try:
        r = httpx.get(f"{BASE}/api/explore/resolve", params={"name": name}, timeout=60)
    except httpx.HTTPError as e:
        return None, f"{type(e).__name__}: {e}", time.time() - t
    if r.status_code != 200:
        return None, f"HTTP {r.status_code}: {r.text[:200]}", time.time() - t
    return r.json(), None, time.time() - t


_MEASURED = rbt.measured_positions()
_R1 = [(float(t["ra"]), float(t["dec"])) for t in json.loads((ROOT / "submission" / "blind_test" / "targets.json").read_text())["targets"]]
FORBID_POS = _MEASURED + _R1 + PRESET_POS


def position_forbidden(ra: float, dec: float) -> str | None:
    for (r2, d2) in PRESET_POS:
        if rbt.sep_deg(ra, dec, r2, d2) <= EXCL_DEG:
            return "near_preset"
    for (r2, d2) in _R1:
        if rbt.sep_deg(ra, dec, r2, d2) <= EXCL_DEG:
            return "near_round1_target"
    for (r2, d2) in _MEASURED:
        if rbt.sep_deg(ra, dec, r2, d2) <= EXCL_DEG:
            return "near_repo_measured_position"
    try:
        lab_helpers.check_position_not_protected(ra, dec)
    except lab_helpers.LabError:
        return "near_protected_holdout"
    return None


def name_forbidden(*texts: str) -> str | None:
    for t in texts:
        if t and (protection.is_protected(t) or protection.contains_protected(t)):
            return "protected_name"
        if t and any(p in t.lower() for p in PRESET_NAMES):
            return "preset_name"
    return None


def variability_bad(ids: list[str]) -> dict[str, str]:
    """source_ids that have a variability row in any of the DR3/DR4 tables the round-2 pool uses. Returns {id: table}."""
    bad: dict[str, str] = {}
    lst = ",".join(ids)
    for tbl in ("gaiadr3.vari_classifier_result", "gaiadr3.vari_long_period_variable", "gaiadr4.vari_classifier_result",
                "gaiadr4.vari_long_period_variable", "gaiadr4.vari_yso"):
        rows = tap(f"SELECT source_id FROM {tbl} WHERE source_id IN ({lst})", label=tbl)
        if rows is None:
            DR4_STATE[tbl] = "unreachable after 2 attempts (at least once)"
            continue
        DR4_STATE.setdefault(tbl, "reachable")
        for r in rows:
            bad.setdefault(r["source_id"], tbl)
    return bad


def coords_info(ra: float, dec: float) -> dict:
    c = SkyCoord(ra * u.deg, dec * u.deg, frame="icrs")
    return {"gal_b_deg": round(float(c.galactic.b.deg), 3), "gal_l_deg": round(float(c.galactic.l.deg), 3),
            "ecl_lat_deg": round(float(c.barycentrictrueecliptic.lat.deg), 3)}


def draw_catalogue_group(group: str) -> tuple[list[dict], list[str]]:
    order = random.Random(f"{SEED}|{group}|cells").sample(range(12), 12)
    picks: list[dict] = []
    skipped_cells: list[int] = []
    for k in order:
        if len(picks) >= 10:
            break
        ra0, ra1, d0, d1 = cell_box(k)
        box = f"g.ra >= {ra0} AND g.ra < {ra1} AND g.dec >= {d0} AND g.dec < {d1}"
        if group == "medium":
            q = ("SELECT TOP 300 g.source_id, g.ra, g.dec, g.pmra, g.pmdec, g.phot_g_mean_mag, g.phot_rp_mean_mag, g.phot_variable_flag, h.original_ext_source_id AS hip "
                 "FROM gaiadr3.gaia_source AS g JOIN gaiadr3.hipparcos2_best_neighbour AS h USING (source_id) "
                 f"WHERE g.phot_g_mean_mag BETWEEN 8 AND 12 AND g.phot_rp_mean_mag < 12 AND g.phot_variable_flag <> 'VARIABLE' AND {box} ORDER BY g.random_index")
        else:
            off = random.Random(f"{SEED}|faint|offset{k}").randrange(0, 1_800_000_000)
            q = ("SELECT TOP 300 g.source_id, g.ra, g.dec, g.pmra, g.pmdec, g.phot_g_mean_mag, g.phot_rp_mean_mag, g.phot_variable_flag "
                 "FROM gaiadr3.gaia_source AS g "
                 f"WHERE g.phot_g_mean_mag BETWEEN 12 AND 16 AND g.phot_variable_flag <> 'VARIABLE' AND g.random_index BETWEEN {off} AND {off + 8_000_000} AND {box} "
                 "ORDER BY g.random_index")
        rows = tap(q, label=f"{group}_cell{k}")
        if not rows:
            DROPS[group]["cell_query_empty_or_failed"] += 1
            skipped_cells.append(k)
            continue
        random.Random(f"{SEED}|{group}|cell{k}").shuffle(rows)
        got = None
        for s in range(0, len(rows), 10):
            chunk = rows[s:s + 10]
            bad = variability_bad([r["source_id"] for r in chunk])
            for r in chunk:
                ra, dec = float(r["ra"]), float(r["dec"])
                typed = f"HIP {r['hip']}" if group == "medium" else f"Gaia DR3 {r['source_id']}"
                if r["source_id"] in bad:
                    DROPS[group]["dropped_variability_label:" + bad[r["source_id"]]] += 1
                    continue
                why = name_forbidden(typed) or position_forbidden(ra, dec)
                if why:
                    DROPS[group]["dropped_" + why] += 1
                    continue
                res, err, secs = resolve(typed)
                if res is None:
                    DROPS[group]["dropped_not_resolved"] += 1
                    DROPS[group].setdefault("not_resolved_examples", [])
                    DROPS[group]["not_resolved_examples"] = (DROPS[group].get("not_resolved_examples") or [])
                    continue
                why = name_forbidden(res.get("oname", "")) or position_forbidden(res["ra"], res["dec"])
                if why:
                    DROPS[group]["dropped_" + why + "_after_resolve"] += 1
                    continue
                got = (r, typed, res, secs)
                break
            if got:
                break
        if not got:
            DROPS[group]["cell_no_passing_candidate"] += 1
            skipped_cells.append(k)
            continue
        r, typed, res, secs = got
        ra, dec = float(r["ra"]), float(r["dec"])
        picks.append({"group": group, "cell": k, "typed_query": typed, "gaia_source_id": int(r["source_id"]), "hip": int(r["hip"]) if group == "medium" else None,
                      "gaia_ra_2016": ra, "gaia_dec_2016": dec, "pmra_mas_yr": rbt.f(r["pmra"]), "pmdec_mas_yr": rbt.f(r["pmdec"]),
                      "phot_g_mean_mag": rbt.f(r["phot_g_mean_mag"]), "phot_rp_mean_mag": rbt.f(r["phot_rp_mean_mag"]),
                      "phot_variable_flag": r["phot_variable_flag"], **coords_info(ra, dec),
                      "resolved_at_sampling": {"oname": res.get("oname"), "ra": res["ra"], "dec": res["dec"], "resolver": res.get("resolver"),
                                               "pm_known": res.get("pm_ra_masyr") is not None, "offset_from_gaia_arcsec": round(rbt.sep_deg(ra, dec, res["ra"], res["dec"]) * 3600, 2),
                                               "seconds": round(secs, 2)}})
    return picks, [str(c) for c in skipped_cells]


def draw_bright() -> tuple[list[dict], list[str]]:
    pool = PROTOCOL["procedure"]["bright"]["pool"]
    resolved: dict[str, dict] = {}
    for name in pool:
        why = name_forbidden(name)
        if why:
            DROPS["bright"]["dropped_" + why] += 1
            continue
        res, err, secs = resolve(name)
        if res is None:
            DROPS["bright"]["dropped_not_resolved"] += 1
            DROPS["bright"].setdefault("not_resolved_detail", {})
            continue
        why = name_forbidden(res.get("oname", "")) or position_forbidden(res["ra"], res["dec"])
        if why:
            DROPS["bright"]["dropped_" + why] += 1
            continue
        resolved[name] = {**res, "_secs": secs}
    by_cell: dict[int, list[str]] = {}
    for name, res in resolved.items():
        by_cell.setdefault(cell_of(res["ra_j2000"], res["dec_j2000"]), []).append(name)
    order = random.Random(f"{SEED}|bright|cells").sample(range(12), 12)
    picks, skipped = [], []
    for k in order:
        if len(picks) >= 10:
            break
        names = list(by_cell.get(k, []))
        if not names:
            skipped.append(str(k))
            continue
        random.Random(f"{SEED}|bright|cell{k}").shuffle(names)
        n = names[0]
        res = resolved[n]
        picks.append({"group": "bright", "cell": k, "typed_query": n, "gaia_source_id": None, "hip": None, "phot_g_mean_mag": None, "phot_rp_mean_mag": None,
                      **coords_info(res["ra_j2000"], res["dec_j2000"]),
                      "resolved_at_sampling": {"oname": res.get("oname"), "ra": res["ra"], "dec": res["dec"], "resolver": res.get("resolver"),
                                               "pm_known": res.get("pm_ra_masyr") is not None, "seconds": round(res["_secs"], 2)}})
    return picks, skipped


def main() -> None:
    out: dict = {"seed": SEED, "drawn_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "app": BASE,
                 "protocol_sha256": __import__("hashlib").sha256((HERE / "protocol.json").read_bytes()).hexdigest(),
                 "protected_name_rows_in_guard": protection.PROTECTED_COUNT}
    stars: list[dict] = []
    skipped: dict[str, list[str]] = {}
    for group, fn in (("bright", draw_bright), ("medium", lambda: draw_catalogue_group("medium")), ("faint", lambda: draw_catalogue_group("faint"))):
        picks, sk = fn()
        stars += picks
        skipped[group] = sk
        print(group, len(picks), "picked", dict(DROPS[group]), flush=True)
    out["stars"] = stars
    out["cells_without_a_pick"] = skipped
    out["drops"] = {g: dict(c) for g, c in DROPS.items()}
    out["catalogue_tables_reachability"] = DR4_STATE
    out["catalogue_query_log"] = dict(TAP_LOG)
    out["n_measured_positions_checked"] = len(_MEASURED)
    out["n_round1_positions_checked"] = len(_R1)
    (HERE / "sample.json").write_text(json.dumps(out, indent=1))
    print("wrote sample.json:", len(stars), "stars")


if __name__ == "__main__":
    main()
