"""Apply the pre-written selection rule (candidates_and_rule.md) to the fixed candidate list.

Uses names only; positions, Gaia G and SPHEREx dates come from catalogues and the IRSA listing. Downloads no cutouts and reads no flux.
Run from backend/:  .venv/bin/python ../submission/experiments/fainter_stars/select_stars.py
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

from hipparchus import archive
from hipparchus.catalogs import gaia_cone, sep_arcsec
from hipparchus.sesame import SesameClient

CANDIDATES = ["T Tau", "WASP-18", "RU Lup", "WASP-12", "SU Aur", "HAT-P-7", "RY Tau", "WASP-4", "UX Ori", "WASP-19", "GM Aur", "HAT-P-13"]
KIND = {n: ("variable" if i % 2 == 0 else "stable") for i, n in enumerate(CANDIDATES)}
OUT = Path(__file__).with_name("selection.json")
G_MIN, G_MAX, MAX_SEP, MIN_GAP_DAYS, WANT = 9.0, 13.0, 3.0, 30.0, 5


def evaluate(name: str, sesame: SesameClient) -> dict:
    rec = {"name": name, "kind": KIND[name], "kept": False, "reason": None}
    r = sesame.resolve(name)
    if r.get("status") != "ok":
        rec["reason"] = f"name not resolved ({r.get('status')})"
        return rec
    ra, dec = r["ra"], r["dec"]
    rec.update(simbad_name=r["simbad_name"], ra=ra, dec=dec, pm_mas_yr=r["pm_mas_yr"])
    g = gaia_cone(ra, dec, radius_arcsec=MAX_SEP)
    rows = [x for x in g.get("rows", []) if x.get("g") is not None]
    if g["status"] != "ok" or not rows:
        rec["reason"] = f"no Gaia DR3 source with a G magnitude within {MAX_SEP} arcsec ({g['status']})"
        return rec
    best = min(rows, key=lambda x: sep_arcsec(ra, dec, x["ra"], x["dec"]))
    rec.update(gaia_source_id=best["source_id"], gaia_g=best["g"])
    if not (G_MIN <= best["g"] <= G_MAX):
        rec["reason"] = f"Gaia G {best['g']:.2f} outside {G_MIN}-{G_MAX}"
        return rec
    q = archive.query(ra, dec)
    obs = q["observations"] if isinstance(q, dict) else q.observations
    by_det = defaultdict(list)
    for o in obs:
        by_det[o["detector"] if isinstance(o, dict) else o.detector].append(o["mjd_mid"] if isinstance(o, dict) and "mjd_mid" in o else
                                                                             (0.5 * (o["mjd_start"] + o["mjd_end"]) if isinstance(o, dict) else o.mjd_mid))
    rec["n_observations"] = len(obs)
    rec["by_detector"] = {d: len(v) for d, v in sorted(by_det.items())}
    good = {d: v for d, v in by_det.items() if len(v) >= 2 and max(v) - min(v) >= MIN_GAP_DAYS}
    if not good:
        rec["reason"] = "no detector with 2+ observations at least 30 days apart"
        return rec
    d = max(good, key=lambda k: (len(good[k]), k))
    rec.update(detector=d, n_in_detector=len(good[d]), span_days=round(max(good[d]) - min(good[d]), 1), kept=True)
    return rec


def main() -> int:
    sesame = SesameClient()
    results, kept = [], 0
    for n in CANDIDATES:
        if kept >= WANT:
            results.append({"name": n, "kind": KIND[n], "kept": False, "reason": "not needed: 5 stars were already kept"})
            continue
        rec = evaluate(n, sesame)
        kept += rec["kept"]
        results.append(rec)
        print(n, "KEPT" if rec["kept"] else "dropped: " + str(rec["reason"]), flush=True)
    OUT.write_text(json.dumps({"rule": "candidates_and_rule.md", "results": results}, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
