"""Check the motion of one cold neighbour with WISE / NEOWISE catalogue positions, against a criterion written first.

Pipeline stage: EXPLAIN (positions only; no brightness verdict is read or changed).
Inputs : the AllWISE and NEOWISE single-exposure catalogues at IRSA (small row queries, no images), or the rows stored by an earlier --fetch.
Outputs: submission/experiments/neowise_positions/{allwise_barnard.csv, neowise_wise0855.csv, result.json}.
Criterion: submission/experiments/neowise_positions/PREREGISTRATION.md, committed before the first query. The constants below copy it.

Usage: python backend/scripts/neowise_positions.py            (recompute result.json from the stored rows, no network)
       add --figure to redraw the two pictures (needs matplotlib)
       python backend/scripts/neowise_positions.py --fetch    (ask IRSA again, then recompute)
"""

from __future__ import annotations

import csv
import io
import json
import math
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np

from hipparchus.motion_parallax import compare_catalogue, fit_motion, parallax_factors

OUT = Path(__file__).resolve().parents[2] / "submission" / "experiments" / "neowise_positions"
TAP = "https://irsa.ipac.caltech.edu/TAP/sync"
# The NEOWISE single-exposure table is too large for a synchronous TAP cone search (it timed out), so its rows come from IRSA's Gator service.
GATOR = "https://irsa.ipac.caltech.edu/cgi-bin/Gator/nph-query"
NEOWISE_COLUMNS = ["ra", "dec", "sigra", "sigdec", "mjd", "w2mpro", "cc_flags", "moon_masked", "nb", "qual_frame", "saa_sep"]

BARNARD_CENTRE = (269.450, 4.720)
BARNARD_SEARCH_ARCSEC = 60.0
SATURATED_W1, SATURATED_W2 = 8.0, 7.0
BLEND_ARCSEC = 8.0

REF = {"ra": 133.780984, "dec": -7.243932, "mjd": 57633.39, "pmra": -8123.7, "pmdec": 673.2, "pm_err": 1.3, "plx_arcsec": 0.4390}
SOURCE = "Kirkpatrick et al. 2021, ApJS 253, 7 (arXiv:2011.11616)"
MATCH_ARCSEC = 3.0
VISIT_GAP_DAYS = 30.0
MIN_PER_VISIT = 3
MIN_VISITS = 8
CONTROL_SHIFT_ARCSEC = 30.0
CONTROL_MAX_FRACTION = 0.10

CONE_DEG = (133.775, -7.2434, 0.03)


def query(adql: str) -> str:
    url = TAP + "?" + urllib.parse.urlencode({"QUERY": adql, "FORMAT": "CSV"})
    req = urllib.request.Request(url, headers={"User-Agent": "HIPPARCHUS-neowise-check/1.0"})
    with urllib.request.urlopen(req, timeout=300) as r:
        text = r.read().decode("utf-8")
    if not text.startswith(("ra,", "designation,")):
        raise RuntimeError("IRSA did not return a table: " + text[:300])
    return text


def gator_cone() -> str:
    """NEOWISE rows inside the cone, as CSV with the columns above."""
    from astropy.io import ascii as tables
    ra, dec, radius = CONE_DEG
    url = GATOR + "?" + urllib.parse.urlencode({"catalog": "neowiser_p1bs_psd", "spatial": "cone", "objstr": f"{ra} {dec}", "radius": radius * 3600,
                                                "radunits": "arcsec", "outfmt": 1, "selcols": ",".join(NEOWISE_COLUMNS)})
    req = urllib.request.Request(url, headers={"User-Agent": "HIPPARCHUS-neowise-check/1.0"})
    with urllib.request.urlopen(req, timeout=300) as r:
        text = r.read().decode("utf-8")
    if "|" not in text:
        raise RuntimeError("IRSA did not return a table: " + text[:300])
    table = tables.read(text, format="ipac", converters={"cc_flags": str, "moon_masked": str})
    lines = [",".join(NEOWISE_COLUMNS)]
    for row in sorted(table, key=lambda row: row["mjd"]):
        lines.append(",".join("" if np.ma.is_masked(row[c]) else str(row[c]) for c in NEOWISE_COLUMNS))
    return "\n".join(lines) + "\n"


def cone(ra: float, dec: float, radius_deg: float) -> str:
    return f"CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',{ra},{dec},{radius_deg}))=1"


def fetch() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    a = query("SELECT ra,dec,w1mpro,w2mpro FROM allwise_p3as_psd WHERE " + cone(*BARNARD_CENTRE, BARNARD_SEARCH_ARCSEC / 3600.0))
    (OUT / "allwise_barnard.csv").write_text(a, encoding="utf-8")
    (OUT / "neowise_wise0855.csv").write_text(gator_cone(), encoding="utf-8")


def read(name: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO((OUT / name).read_text(encoding="utf-8"))))


def num(value: str) -> float:
    try:
        return float(value)
    except ValueError:
        return math.nan


def separation_arcsec(ra1, dec1, ra2, dec2) -> float:
    return math.hypot((ra1 - ra2) * math.cos(math.radians(dec2)), dec1 - dec2) * 3600.0


def barnard_check(rows: list[dict]) -> dict:
    found = [r for r in rows if math.isfinite(num(r["w2mpro"]))]
    if not found:
        return {"usable": False, "reason": "no AllWISE source found"}
    star = min(found, key=lambda r: num(r["w2mpro"]))
    near = [r for r in rows if r is not star and separation_arcsec(num(r["ra"]), num(r["dec"]), num(star["ra"]), num(star["dec"])) <= BLEND_ARCSEC]
    w1, w2 = num(star["w1mpro"]), num(star["w2mpro"])
    saturated = bool(w1 < SATURATED_W1 or w2 < SATURATED_W2)
    return {"usable": not saturated and not near, "w1mpro": w1, "w2mpro": w2, "saturated": saturated, "blended": bool(near),
            "ra": num(star["ra"]), "dec": num(star["dec"])}


def clean(row: dict) -> bool:
    """The quality cuts of the criterion. cc_flags and moon_masked have one character per band; W2 is the second."""
    return (num(row["qual_frame"]) > 0 and num(row["saa_sep"]) > 0 and row["cc_flags"][1:2] == "0" and row["moon_masked"][1:2] == "0"
            and num(row["nb"]) == 1 and all(math.isfinite(num(row[k])) for k in ("w2mpro", "sigra", "sigdec")))


def predicted(mjd: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Where the published astrometry puts the object at each time, parallax included."""
    fe, fn = parallax_factors(mjd, REF["ra"], REF["dec"])
    years = (mjd - REF["mjd"]) / 365.25
    east = REF["pmra"] / 1000.0 * years + REF["plx_arcsec"] * fe
    north = REF["pmdec"] / 1000.0 * years + REF["plx_arcsec"] * fn
    return REF["ra"] + east / 3600.0 / math.cos(math.radians(REF["dec"])), REF["dec"] + north / 3600.0


def matches(rows: list[dict], shift_east: float = 0.0, shift_north: float = 0.0) -> list[dict]:
    if not rows:
        return []
    ra, dec = predicted(np.array([num(r["mjd"]) for r in rows]))
    cosd = math.cos(math.radians(REF["dec"]))
    return [r for r, a, d in zip(rows, ra, dec)
            if separation_arcsec(num(r["ra"]), num(r["dec"]), a + shift_east / 3600.0 / cosd, d + shift_north / 3600.0) <= MATCH_ARCSEC]


def visits(rows: list[dict]) -> list[dict]:
    """One weighted mean position per visit, in the shape fit_motion reads (sigmas in arcsec, so the pixel scale is 1)."""
    groups: list[list[dict]] = []
    for r in sorted(rows, key=lambda r: num(r["mjd"])):
        if groups and num(r["mjd"]) - num(groups[-1][-1]["mjd"]) < VISIT_GAP_DAYS:
            groups[-1].append(r)
        else:
            groups.append([r])
    out = []
    for g in groups:
        if len(g) < MIN_PER_VISIT:
            continue
        wx = np.array([1.0 / num(r["sigra"]) ** 2 for r in g])
        wy = np.array([1.0 / num(r["sigdec"]) ** 2 for r in g])
        out.append({"ra": float(np.average([num(r["ra"]) for r in g], weights=wx)), "dec": float(np.average([num(r["dec"]) for r in g], weights=wy)),
                    "mjd": float(np.average([num(r["mjd"]) for r in g], weights=wx + wy)), "sx_px": float(wx.sum() ** -0.5),
                    "sy_px": float(wy.sum() ** -0.5), "pix_arcsec": 1.0, "selected": True, "n": len(g)})
    return out


def evaluate(allwise: list[dict], neowise: list[dict]) -> dict:
    good = [r for r in neowise if clean(r)]
    on_track = matches(good)
    shifts = [(0, CONTROL_SHIFT_ARCSEC), (0, -CONTROL_SHIFT_ARCSEC), (CONTROL_SHIFT_ARCSEC, 0), (-CONTROL_SHIFT_ARCSEC, 0)]
    controls = [len(matches(good, e, n)) for e, n in shifts]
    per_visit = visits(on_track)
    result = {"criterion": "PREREGISTRATION.md", "kind": "consistency check, partly circular", "reference": {**REF, "source": SOURCE}, "barnard": barnard_check(allwise),
              "rows_in_cone": len(neowise), "rows_after_quality_cuts": len(good), "detections_on_track": len(on_track),
              "control_detections": controls, "counted_visits": len(per_visit),
              "visits": [{k: v[k] for k in ("mjd", "ra", "dec", "sx_px", "sy_px", "n")} for v in per_visit]}
    fit = fit_motion(per_visit, REF["plx_arcsec"])
    chance_ok = bool(on_track) and float(np.mean(controls)) < CONTROL_MAX_FRACTION * len(on_track)
    if len(per_visit) < MIN_VISITS or fit["status"] != "measured":
        result.update(fit=fit, verdict="not measurable")
        return result
    compared = compare_catalogue(fit, REF["pmra"], REF["pmdec"], REF["pm_err"], REF["pm_err"])
    passed = compared["agrees_within_3_sigma"] and chance_ok
    result.update(fit=fit, comparison=compared, chance_matches_ok=chance_ok, verdict="pass" if passed else "fail",
                  fit_without_parallax=fit_motion(per_visit, 0.0))
    return result


def figure(result: dict) -> None:
    """Two panels, in a wide and a phone layout: the track on the sky, and the yearly parallax wobble left after removing the published motion."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    v = result["visits"]
    mjd = np.array([x["mjd"] for x in v])
    ra, dec = np.array([x["ra"] for x in v]), np.array([x["dec"] for x in v])
    cosd = math.cos(math.radians(REF["dec"]))
    east, north = (ra - REF["ra"]) * cosd * 3600.0, (dec - REF["dec"]) * 3600.0
    years = (mjd - REF["mjd"]) / 365.25
    calendar = 2000.0 + (mjd - 51544.5) / 365.25
    line_mjd = np.linspace(mjd.min() - 60, mjd.max() + 60, 1500)
    fe, _ = parallax_factors(line_mjd, REF["ra"], REF["dec"])
    pra, pdec = predicted(line_mjd)
    blue, grey, ink, muted, surface = "#2a78d6", "#8a8986", "#0b0b0b", "#52514e", "#fcfcfb"
    for name, size, grid in (("figure_wide.png", (11, 4.6), (1, 2)), ("figure_phone.png", (3.9, 6.6), (2, 1))):
        fig, (a, b) = plt.subplots(*grid, figsize=size, dpi=200, facecolor=surface)
        a.plot((pra - REF["ra"]) * cosd * 3600.0, (pdec - REF["dec"]) * 3600.0, color=grey, lw=1.2, label="published motion")
        a.plot(east, north, "o", ms=6, color=blue, mec=surface, mew=1, label="NEOWISE visit")
        a.invert_xaxis()
        a.set_title("WISE 0855 on the sky", color=ink, fontsize=11, loc="left")
        a.set_xlabel("arcsec east of the 2016 position", color=muted, fontsize=9)
        a.set_ylabel("arcsec north", color=muted, fontsize=9)
        b.plot(2000.0 + (line_mjd - 51544.5) / 365.25, REF["plx_arcsec"] * fe, color=grey, lw=1.2)
        err = [x["sx_px"] for x in v]
        b.errorbar(calendar, east - REF["pmra"] / 1000.0 * years, yerr=err, fmt="o", ms=5, color=blue, mec=surface, mew=0.8, lw=1)
        b.set_title("Yearly parallax wobble (east)", color=ink, fontsize=11, loc="left")
        b.set_xlabel("year", color=muted, fontsize=9)
        b.set_ylabel("arcsec, motion removed", color=muted, fontsize=9)
        for ax in (a, b):
            ax.set_facecolor(surface)
            ax.grid(color="#e4e3df", lw=0.6)
            ax.tick_params(colors=muted, labelsize=8)
            for side in ax.spines.values():
                side.set_visible(False)
        fig.legend(*a.get_legend_handles_labels(), loc="lower center", ncol=2, frameon=False, fontsize=9, labelcolor=ink)
        fig.tight_layout(rect=(0, 0.06, 1, 1))
        fig.savefig(OUT / name, facecolor=surface, metadata={"Software": None})
        plt.close(fig)


def main() -> None:
    if "--fetch" in sys.argv:
        fetch()
    result = evaluate(read("allwise_barnard.csv"), read("neowise_wise0855.csv"))
    (OUT / "result.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    if "--figure" in sys.argv:
        figure(result)
    print(json.dumps({k: v for k, v in result.items() if k != "visits"}, indent=1))


if __name__ == "__main__":
    main()
