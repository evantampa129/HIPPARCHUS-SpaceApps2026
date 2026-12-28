"""Data for the "Make a false discovery" exercise: two real stored pairs of RW Aurigae, one refused and one that passes.

Nothing is measured here. Fluxes, verdicts and counts are read from the stored evidence; the four pictures are the app's own
rendering of the stored cutouts (offline, same stretch for all four). The fifth is the plain subtraction of the refused pair,
which the app itself never draws: the same alignment and sky level as a comparison, with no compatibility check.
Run: python backend/scripts/make_fooled.py
"""
from __future__ import annotations

import itertools
import json
import math
import os
import sys
from pathlib import Path

os.environ["HIPPARCHUS_OFFLINE"] = "1"
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from hipparchus import pair_check  # noqa: E402

EVIDENCE = ROOT / "submission" / "evidence"
OUT = ROOT / "frontend" / "public" / "fooled"


def pairs() -> dict:
    """The two pairs and the counts, from stored evidence only (no cutouts needed)."""
    ev = json.loads((EVIDENCE / "rw_aur_spherex-d1.json").read_text())
    spectrum = next(t["spectrum"] for t in json.loads((EVIDENCE / "validation.json").read_text())["targets"] if t["id"] == "rw_aur")
    by_id = {e["obs_id"]: e for e in ev["epochs"]}
    z = lambda a, b: abs(a["flux"] - b["flux"]) / math.hypot(a["flux_err"], b["flux_err"])
    # The refused pair: same visit, refused for the wavelength alone (no flagged pixel), the largest apparent difference.
    refused = []
    for a, b in itertools.combinations(spectrum, 2):
        v = pair_check.check_pair(by_id[a["obs_id"]], by_id[b["obs_id"]])
        if v["kind"] == "refused" and v["dt_days"] < pair_check.SAME_VISIT_DAYS and v["codes"] == ["wavelength_mismatch"]:
            refused.append((z(a, b), a, b, v))
    score, a, b, v = max(refused, key=lambda r: r[0])
    # The pair that passes: the published one, the largest ratio among the accepted comparisons.
    best = max(ev["comparisons"], key=lambda c: max(c["flux_ratio"], 1 / c["flux_ratio"]))
    base = json.loads((EVIDENCE / "naive_baseline.json").read_text())["targets"]["rw_aur"]["naive_on_clean_epochs"]
    ratio = best["flux_ratio"]
    day = lambda obs_id: by_id[obs_id]["date_obs"][:10]
    release = lambda *ids: " and ".join(sorted({by_id[i]["provenance"]["obs"]["release"].replace("spherex_", "").upper() for i in ids}))
    return {
        "star": "RW Aurigae",
        "detector": ev["detector"].split("-")[-1],
        "refused": {
            "a": a["obs_id"], "b": b["obs_id"], "date_a": day(a["obs_id"]), "date_b": day(b["obs_id"]), "release": release(a["obs_id"], b["obs_id"]), "minutes_apart": round(v["dt_days"] * 24 * 60),
            "wavelength_a_um": round(a["wavelength_um"], 3), "wavelength_b_um": round(b["wavelength_um"], 3),
            "percent": round(100 * abs(b["flux"] / a["flux"] - 1)), "sigma": round(score, 1), "reason": "wavelength_mismatch",
        },
        "passing": {
            "a": best["a"], "b": best["b"], "date_a": day(best["a"]), "date_b": day(best["b"]), "release": release(best["a"], best["b"]), "days_apart": round(best["dt_days"]),
            "wavelength_a_um": round(best["lambda_a_um"], 3), "wavelength_b_um": round(best["lambda_b_um"], 3),
            "ratio": round(max(ratio, 1 / ratio), 2), "brighter": "second" if ratio > 1 else "first",
            "control_percent": round(100 * abs(best["control_star"]["ratio"] - 1)) if best.get("control_star") else None,
        },
        "counts": {k: base[k] for k in ("clean_pairs", "naive_changes", "naive_changes_in_refused_pairs", "naive_changes_in_comparison_pairs",
                                        "comparison_pairs")},
        "evidence": ["submission/evidence/rw_aur_spherex-d1.json", "submission/evidence/naive_baseline.json", "submission/evidence/validation.json"],
    }


def plain_difference(a, b) -> bytes:
    """Second picture minus the first, aligned and sky-subtracted, with no check at all: what plain subtraction shows."""
    import numpy as np

    from hipparchus import compare, render

    b_img, footprint, b_var, b_bad = compare.reproject_epoch(b, a)
    bad = a.bad | (b_bad > 0) | (footprint == 0) | ~np.isfinite(b_img)
    sky_a = compare.photometry(a.image, a.variance, a.bad, a.x, a.y)["sky"]
    sky_b = compare.photometry(b_img, b_var, bad, a.x, a.y)["sky"]
    return render.diff_png(np.where(bad, np.nan, (b_img - sky_b) - (a.image - sky_a)), a.x, a.y)


def main() -> None:
    from fastapi.testclient import TestClient

    from hipparchus import api

    data = pairs()
    client = TestClient(api.app)
    aid = client.get("/explore/stored_preset/rw_aur/analysis").json()["analysis_id"]
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("refused", "passing"):
        for side in ("a", "b"):
            r = client.get(f"/analysis/{aid}/epoch/{data[name][side]}.png")
            r.raise_for_status()
            (OUT / f"{name}_{side}.png").write_bytes(r.content)
    epochs = {e.obs_id: e for e in api._get(aid)["_epochs"]}
    (OUT / "refused_diff.png").write_bytes(plain_difference(epochs[data["refused"]["a"]], epochs[data["refused"]["b"]]))
    (OUT / "data.json").write_text(json.dumps(data, indent=1) + "\n")
    print(json.dumps(data, indent=1))


if __name__ == "__main__":
    main()
