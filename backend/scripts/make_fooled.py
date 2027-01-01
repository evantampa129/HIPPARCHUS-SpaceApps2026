"""Data for the "Make a false discovery" exercise: two real stored pairs of RW Aurigae, one refused and one that passes.

Nothing is measured here. Fluxes, verdicts and counts are read from the stored evidence. The pictures are drawn from the stored
cutouts for display only (offline): north up, one brightness scale per pair, the same circle in both, and a second copy of each
with the ignored pixels in red. The plain subtraction of the refused pair is drawn too, which the app itself never does.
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


# The pictures of the student journey. The answer and the badge of each follow from the state the app already gives the pair:
# refused -> "We can't tell" / can we trust the comparison? No; a "likely" change -> "It changed" / Not sure; a fair pair with no change -> "No clear change" / Yes.
# No new score or probability.
BADGE = {"cant_tell": "distrust", "changed": "unsure", "no_change": "trust"}
# The pair on which the frozen method, with the calibration floor, reads "No clear change" (the same pair as "Can you fool HIPPARCHUS?").
STEADY = ("2025W36_1A_0606_2", "2026W10_1A_0445_2")


def _saturated(epoch: dict) -> bool:
    return any("OVERFLOW" in i["message"] for i in epoch["issues"])


def evidence() -> dict:
    return {s: json.loads((EVIDENCE / f"{s}_spherex-{d}.json").read_text()) for s, d in (("rw_aur", "d1"), ("barnard", "d6"))}


def journey() -> list[dict]:
    """Four real stored pairs of stars that can be seen by eye: the trap, a fair pair with no clear change, the pair that passes, a saturated pair.

    A broken-pixel pair was dropped (owner): the only stored pairs refused for flagged pixels alone are of WISE 0855, which is too faint to see."""
    ev = evidence()
    by_id = {s: {e["obs_id"]: e for e in v["epochs"]} for s, v in ev.items()}
    names = {"rw_aur": "RW Aurigae", "barnard": "Barnard's Star"}
    base = pairs()

    def row(key, star, a, b, answer, cause, **numbers):
        e = by_id[star]
        return {"key": key, "star": star, "name": names[star], "a": a, "b": b, "date_a": e[a]["date_obs"][:10], "date_b": e[b]["date_obs"][:10],
                "time_a": e[a]["date_obs"][11:16], "time_b": e[b]["date_obs"][11:16],
                "wavelength_a_um": round(e[a]["wavelength_um"], 3), "wavelength_b_um": round(e[b]["wavelength_um"], 3),
                "answer": answer, "cause": cause, "badge": BADGE[answer], "img": {"trap": "refused", "change": "passing"}.get(key, key), **numbers}

    # the two saturated exposures of Barnard's Star farthest apart in time, so that its motion can be seen
    _, sat_a, sat_b = max((v["dt_days"], a["obs_id"], b["obs_id"]) for a, b in itertools.combinations(ev["barnard"]["epochs"], 2)
                          for v in [pair_check.check_pair(a, b)] if v["kind"] == "refused" and v["codes"] == ["flagged_pixels"] and _saturated(a) and _saturated(b))
    steady = next(c for c in ev["rw_aur"]["comparisons"] if (c["a"], c["b"]) == STEADY)
    best = base["passing"]
    full = base["refused"]
    return [
        row("trap", "rw_aur", full["a"], full["b"], "cant_tell", "wavelength", percent=full["percent"], minutes_apart=full["minutes_apart"]),
        row("steady", "rw_aur", *STEADY, "no_change", "noise", percent=round(100 * abs(steady["flux_ratio"] - 1))),
        row("change", "rw_aur", best["a"], best["b"], "changed", "calibration", times=best["ratio"], control_percent=best["control_percent"]),
        row("saturated", "barnard", sat_a, sat_b, "cant_tell", "saturation"),
    ]


# ---------------------------------------------------------------- the pictures (display only: nothing is measured from them)
VIEW_ARCMIN = 1.5                       # 15 native SPHEREx pixels across
VIEW_SCALE = 14                         # screen pixels per grid pixel; nearest neighbour, so it adds no detail
CIRCLE_GRID_PX = 4                      # the aperture, 2 native pixels
CIRCLE_RGB, IGNORED_RGB = (127, 212, 255), (150, 24, 24)


def _finish(rgb, mark) -> bytes:
    """North-up picture from a grid array (first row south): flip, enlarge, draw the circle at the same sky position in both pictures."""
    import io

    from PIL import Image, ImageDraw

    n = rgb.shape[0]
    img = Image.fromarray(rgb[::-1], "RGB").resize((n * VIEW_SCALE, n * VIEW_SCALE), Image.NEAREST)
    x, y = (mark[0] + 0.5) * VIEW_SCALE, (n - 0.5 - mark[1]) * VIEW_SCALE
    r = CIRCLE_GRID_PX * VIEW_SCALE
    ImageDraw.Draw(img).ellipse([x - r, y - r, x + r, y + r], outline=CIRCLE_RGB, width=3)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def north_up_pair(a, b, ra: float, dec: float, difference: bool = False, scale_with=()) -> dict[str, bytes]:
    """Both pictures of a pair on one sky grid, north up and east left, with one brightness scale: {"a", "b", "a_marked", "b_marked"[, "diff"]}.

    The square root of the brightness is shown: a 2.5 times brighter star stays visibly brighter, and a faint background stays dark."""
    import numpy as np
    from astropy.wcs.utils import pixel_to_skycoord

    from hipparchus import skyview

    wcs, n = skyview.sky_grid(ra, dec, VIEW_ARCMIN)
    j, i = np.mgrid[:n, :n]
    sky_ra, sky_dec = wcs.all_pix2world(i, j, 0)
    grids = {k: skyview.to_grid(e, sky_ra, sky_dec) for k, e in (("a", a), ("b", b))}
    noise, _ = skyview.stretch([v for v, _ in grids.values()])
    also = [skyview.to_grid(e, sky_ra, sky_dec)[0] for e in scale_with]        # further pictures that must share the scale
    lo, top = -2.0 * noise, max(float(np.nanmax(v)) for v in [g for g, _ in grids.values()] + also)
    pos = pixel_to_skycoord(a.x, a.y, a.wcs, origin=0)
    mark = [float(v) for v in wcs.all_world2pix(pos.ra.deg, pos.dec.deg, 0)]
    out = {}
    for key, (values, clean) in grids.items():
        grey = np.round(255 * np.sqrt(np.clip((np.nan_to_num(values, nan=lo) - lo) / (top - lo), 0, 1))).astype(np.uint8)
        rgb = np.repeat(grey[..., None], 3, axis=2)
        rgb[~np.isfinite(values)] = skyview.NO_DATA_RGB
        out[key] = _finish(rgb, mark)
        marked = rgb.copy()
        marked[~clean & np.isfinite(values)] = IGNORED_RGB
        out[f"{key}_marked"] = _finish(marked, mark)
    if difference:
        d = grids["b"][0] - grids["a"][0]
        t = np.clip(np.nan_to_num(d) / top * 2.0, -1, 1)                       # orange: more light in the second picture; blue: less
        t = np.sign(t) * np.sqrt(np.abs(t))
        up, down = np.clip(t, 0, 1), np.clip(-t, 0, 1)
        rgb = np.stack([255 * up + 40 * down, 150 * up + 140 * down, 20 * up + 255 * down], axis=-1).astype(np.uint8)
        rgb[~np.isfinite(d)] = skyview.NO_DATA_RGB
        out["diff"] = _finish(rgb, mark)
    return out


def main() -> None:
    from hipparchus import pipeline

    data = pairs()
    data["journey"] = journey()
    OUT.mkdir(parents=True, exist_ok=True)
    stars = {}
    for star, ev in evidence().items():
        stars[star] = (ev["ra"], ev["dec"], {e.obs_id: e for e in pipeline.load_epochs(ev["ra"], ev["dec"], ev["detector"], all_if_cached=True)["epochs"]})
    for row in data["journey"]:
        ra, dec, epochs = stars[row["star"]]
        made = north_up_pair(epochs[row["a"]], epochs[row["b"]], ra, dec, difference=row["key"] == "trap")
        for name, png in made.items():
            (OUT / (f"{row['img']}_diff.png" if name == "diff" else f"{row['img']}_{name}.png")).write_bytes(png)
    (OUT / "data.json").write_text(json.dumps(data, indent=1) + "\n")
    print(json.dumps(data["journey"], indent=1))


if __name__ == "__main__":
    main()
