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


# The five pictures of the student journey. The answer and the badge of each follow from the state the app already gives the pair:
# refused -> "We can't tell" / Don't trust it; a "likely" change -> "It changed" / Not sure; a fair pair with no change -> "No clear change" / Trust it.
# No new score or probability.
BADGE = {"cant_tell": "distrust", "changed": "unsure", "no_change": "trust"}


def _saturated(epoch: dict) -> bool:
    return any("OVERFLOW" in i["message"] for i in epoch["issues"])


def journey() -> list[dict]:
    """Five real stored pairs, chosen by rules from the evidence: the trap, a fair pair with no change, the pair that passes, a saturated pair, a flagged pair."""
    ev = {s: json.loads((EVIDENCE / f"{s}_spherex-{d}.json").read_text()) for s, d in (("rw_aur", "d1"), ("wise0855", "d6"), ("barnard", "d6"))}
    by_id = {s: {e["obs_id"]: e for e in v["epochs"]} for s, v in ev.items()}
    names = {"rw_aur": "RW Aurigae", "wise0855": "WISE 0855", "barnard": "Barnard's Star"}
    base = pairs()

    def refused(star, wanted):
        found = [(v["dt_days"], a["obs_id"], b["obs_id"]) for a, b in itertools.combinations(ev[star]["epochs"], 2)
                 for v in [pair_check.check_pair(a, b)] if v["kind"] == "refused" and v["codes"] == ["flagged_pixels"] and wanted(a, b)]
        _, a, b = max(found)   # the farthest apart in time
        return a, b

    def row(key, star, a, b, answer, cause, **numbers):
        e = by_id[star]
        return {"key": key, "star": star, "name": names[star], "a": a, "b": b, "date_a": e[a]["date_obs"][:10], "date_b": e[b]["date_obs"][:10],
                "wavelength_a_um": round(e[a]["wavelength_um"], 3), "wavelength_b_um": round(e[b]["wavelength_um"], 3),
                "answer": answer, "cause": cause, "badge": BADGE[answer], "img": {"trap": "refused", "change": "passing"}.get(key, key), **numbers}

    # both pictures must show the star (S/N of 3 or more): below that the app says "barely detected", never "no change" (calibration.ts)
    seen = lambda c: min(c[k]["flux"] / c[k]["flux_err"] for k in ("flux_a", "flux_b")) >= 3
    quiet = max((c for c in ev["wise0855"]["comparisons"] if not c["changed"] and seen(c)), key=lambda c: max(c["flux_ratio"], 1 / c["flux_ratio"]))
    best = base["passing"]
    full = base["refused"]
    return [
        row("trap", "rw_aur", full["a"], full["b"], "cant_tell", "wavelength", percent=full["percent"], minutes_apart=full["minutes_apart"]),
        row("noise", "wise0855", quiet["a"], quiet["b"], "no_change", "noise", times=round(max(quiet["flux_ratio"], 1 / quiet["flux_ratio"]), 1),
            sigma=round(abs(quiet["significance"]), 1)),
        row("change", "rw_aur", best["a"], best["b"], "changed", "calibration", times=best["ratio"], control_percent=best["control_percent"]),
        row("saturated", "barnard", *refused("barnard", lambda a, b: _saturated(a) and _saturated(b)), "cant_tell", "saturation"),
        row("flagged", "wise0855", *refused("wise0855", lambda a, b: not (_saturated(a) or _saturated(b))), "cant_tell", "flagged"),
    ]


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
    data["journey"] = journey()
    aids = {s: client.get(f"/explore/stored_preset/{s}/analysis").json()["analysis_id"] for s in ("rw_aur", "wise0855", "barnard")}
    OUT.mkdir(parents=True, exist_ok=True)

    def picture(star, obs_id, name):
        r = client.get(f"/analysis/{aids[star]}/epoch/{obs_id}.png")
        r.raise_for_status()
        (OUT / name).write_bytes(r.content)

    for name in ("refused", "passing"):
        for side in ("a", "b"):
            picture("rw_aur", data[name][side], f"{name}_{side}.png")
    for row in data["journey"]:
        if row["img"] in ("refused", "passing"):
            continue   # already drawn above
        for side in ("a", "b"):
            picture(row["star"], row[side], f"{row['key']}_{side}.png")
    epochs = {e.obs_id: e for e in api._get(aids["rw_aur"])["_epochs"]}
    (OUT / "refused_diff.png").write_bytes(plain_difference(epochs[data["refused"]["a"]], epochs[data["refused"]["b"]]))
    (OUT / "data.json").write_text(json.dumps(data, indent=1) + "\n")
    print(json.dumps(data["journey"], indent=1))


if __name__ == "__main__":
    main()
