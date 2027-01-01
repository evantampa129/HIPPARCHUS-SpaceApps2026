"""Rank archival fields for the first INDEPENDENT blind-discovery evaluation (metadata only; no cutouts are downloaded).

Criteria, fixed before the ranking and recorded in the output:
  1. The field centre is a calibration FIT star, never a holdout star (a blind detector would measure the holdout star
     in its own field; the holdout stays untouched until the uncertainty model is frozen).
  2. The centre star is not saturated in the photometric probe (no field centred on a star with G < 11): bright
     centres add halos, ghosts and bleeds to the whole cutout.
  3. At least MIN_VISITS independent visits of D1 (a gap of more than 0.5 d starts a new visit), from the archive manifest.
  4. No exposure of the field was used in the project's development (the registry of
     survey_calibration_coverage.development_exposures); fields of the development field (WD 0947+857) are excluded.
  5. Reference-star density: at least MIN_REF_STARS isolated Gaia stars with G <= 15.5 inside a 0.2 degree square, so that a
     common-mode flux offset per exposure can be estimated from stars other than the candidate (the 0.1 degree development field has about 3).
  6. Every D1 exposure should have a simultaneous exposure of another detector (checked from the manifest) to allow the
     simultaneous-detector consistency check.
The acquisition itself is not run here. The estimate of the download is size-based and labelled as such.

Output: submission/benchmark/independent_field_candidates.json.
"""

from __future__ import annotations

import glob
import json
import time
from pathlib import Path

import numpy as np
from hipparchus import catalogs
from hipparchus.cache_io import atomic_write

ROOT = Path(__file__).resolve().parents[2]
SURVEY = ROOT / "submission" / "benchmark" / "calibration_coverage_v3.json"
OUT = ROOT / "submission" / "benchmark" / "independent_field_candidates.json"
MIN_VISITS, MIN_REF_STARS, BOX_DEG, G_REF = 15, 10, 0.2, 15.5
DEVELOPMENT_FIELD = "wd_0947p857"


# IDs of the stars already used while developing the model, which must not count as independent.
def dev_ids() -> set:
    ids = set()
    for f in glob.glob(str(ROOT / "data/cache/calibration_followup/*.json")) + glob.glob(str(ROOT / "data/cache/benchmark/results/*.json")):
        try:
            ids |= {e["obs_id"] for e in json.loads(Path(f).read_text()).get("epochs", [])}
        except (OSError, ValueError, KeyError):
            pass
    return ids


# Rank the candidate fields by how many independent stars they add and write the ranking.
def main() -> None:
    t0 = time.perf_counter()
    survey = json.loads(SURVEY.read_text())
    ps, C = survey["proposed_split"], survey["candidates"]
    dev = dev_ids()
    probe_path = ROOT / "submission" / "benchmark" / "calibration_photometric_feasibility.json"
    probe = json.loads(probe_path.read_text())["stars"] if probe_path.exists() else {}
    rows, excluded = [], []
    for k, r in C.items():
        if r["status"] != "usable":
            continue
        f = glob.glob(str(ROOT / f"data/cache/calibration_coverage/obs_{r['ra']:.4f}_{r['dec']:+.4f}.json"))
        if not f:
            excluded.append({"star": k, "why": "no archive manifest on disk"})
            continue
        obs = json.loads(Path(f[0]).read_text())["observations"]
        d1 = sorted(o["mjd_mid"] for o in obs if o["detector"] == "SPHEREx-D1")
        others = sorted(o["mjd_mid"] for o in obs if o["detector"] != "SPHEREx-D1")
        visits = 1 + sum(b - a > 0.5 for a, b in zip(d1, d1[1:])) if d1 else 0
        sim = sum(any(abs(t - u) < 0.01 for u in others) for t in d1)
        overlap = len({o["obs_id"] for o in obs if o["detector"] == "SPHEREx-D1"} & dev)
        g_star = (probe.get(k, {}).get("gaia") or {}).get("g")
        row = {"star": k, "side": "fit" if k in ps["fit"] else "holdout" if k in ps["holdout"] else "other", "ra": r["ra"], "dec": r["dec"], "d1_exposures": len(d1),
               "independent_visits": visits, "span_days": round(d1[-1] - d1[0]) if d1 else 0, "d1_with_simultaneous_other_detector": sim,
               "development_exposures_overlap": overlap, "centre_star_G": g_star}
        why = [w for w, bad in (("holdout star at the centre", row["side"] != "fit"), ("development field", k == DEVELOPMENT_FIELD),
                                (f"centre star G {g_star} < 11 or unknown (probe)", g_star is None or g_star < 11.0),
                                (f"fewer than {MIN_VISITS} visits", visits < MIN_VISITS), ("development exposures present", overlap > 0)) if bad]
        (excluded if why else rows).append({**row, "excluded_because": why} if why else row)
    # reference-star density only for the fields that pass the metadata criteria (one small Gaia cone each)
    rad = BOX_DEG / 2 * 3600 * np.sqrt(2)
    for row in rows:
        g = catalogs.gaia_cone(row["ra"], row["dec"], radius_arcsec=rad)
        if g["status"] != "ok":
            row["gaia"] = {"status": g["status"], "errors": g.get("errors")}
            continue
        half = BOX_DEG / 2
        inbox = [s for s in g["rows"] if s["ra"] is not None and s["g"] is not None
                 and abs(((s["ra"] - row["ra"] + 180) % 360 - 180) * np.cos(np.radians(row["dec"]))) <= half and abs(s["dec"] - row["dec"]) <= half]
        iso = [s for s in inbox if s["g"] <= G_REF and not any(o is not s and o["g"] is not None and o["g"] < s["g"] + 2.5 and o["ra"] is not None
                                                              and catalogs.sep_arcsec(s["ra"], s["dec"], o["ra"], o["dec"]) < 43.0 for o in g["rows"])]
        row["gaia"] = {"status": "ok", "server": g["server"], "n_rows_in_cone": len(g["rows"]), "n_in_box": len(inbox),
                       "isolated_G_le_15.5_in_0.2deg_box": len(iso), "meets_reference_requirement": len(iso) >= MIN_REF_STARS}
    ranked = sorted(rows, key=lambda r: (-(r.get("gaia", {}).get("meets_reference_requirement", False)), -r["independent_visits"]))
    out = {"schema_version": 1, "label": "archival metadata ranking; nothing acquired", "criteria": __doc__.split("Criteria, fixed before the ranking and recorded in the output:")[1].split("The acquisition itself")[0].strip(),
           "parameters": {"min_visits": MIN_VISITS, "min_reference_stars": MIN_REF_STARS, "box_deg": BOX_DEG, "reference_G_max": G_REF},
           "development_registry": {"n_exposures": len(dev)}, "candidates": ranked, "excluded": excluded,
           "download_estimate": "a 0.2 degree cutout of a D1 exposure is about 117 x 117 pixels; the 0.1 degree field needed 83 cutouts of 58 x 58 pixels; "
                                "the area is four times larger, so expect roughly four times the bytes per exposure (not measured)",
           "status": "CANDIDATE_FIELDS_NOT_ACQUIRED; the first acquisition requires the validation protocol to be reviewed", "runtime_s": time.perf_counter() - t0}
    atomic_write(OUT, (json.dumps(out, indent=1, allow_nan=False, default=str) + "\n").encode())
    print("candidates passing the metadata criteria:", len(ranked), "| excluded:", len(excluded))
    for r in ranked:
        print(f"  {r['star']:14s} visits {r['independent_visits']:2d} D1 {r['d1_exposures']:3d} span {r['span_days']}d simult {r['d1_with_simultaneous_other_detector']}/{r['d1_exposures']} G_centre {r['centre_star_G']} | gaia {r.get('gaia', {}).get('isolated_G_le_15.5_in_0.2deg_box')} ref stars, ok={r.get('gaia', {}).get('meets_reference_requirement')}")
    c = {}
    for e in excluded:
        for w in e.get("excluded_because", [e.get("why")]):
            c[w] = c.get(w, 0) + 1
    print("exclusion reasons:", c)


if __name__ == "__main__":
    main()
