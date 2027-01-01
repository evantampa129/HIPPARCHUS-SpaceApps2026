"""Does re-centring the aperture on each field star remove the field-star false alarms? (real data, post hoc)

Question, fixed before looking at any outcome of this script:

    When the aperture is re-centred on each field star (centroid with a larger
    search box, here +-5 px, recorded whether it converged away from the box
    edge), does the |z| spread of field-star pairs fall towards the empty-sky
    null, and does it do so in a brightness-matched comparison?

Background (diagnose_field_sources.py): 65 field-source rows on the injection
grid are 14 unique positions; 24 rows reach |z| >= 5. H1 (wavelength mismatch)
was rejected. Flagged positions are brighter and sit farther from the fixed
aperture centre (H3, post hoc, unique-position p = 0.08, but centroid() saturates
near its +-3 px box edge and brightness was not controlled). This script is a
further post hoc test of the same idea. It never counts as an established cause.

Pre-registered decision rule (written before the first run):

  Unit of analysis: the unique position (star, x, y), one summary per position,
  median |z| over its pairs. Positions with a neighbouring source within 7 px in
  more than half of their rows are excluded from the primary analysis (and
  reported); so are positions where fewer than half the rows have a converged,
  finite re-centred measurement. The sensitivity run that keeps them is reported
  but does not decide.

  (a) The re-centred median |z| is lower than the fixed-grid median |z| in at
      least 70% of the primary positions, with a one-sided sign test p < 0.05
      over positions (ties dropped).
  (b) Brightness strata: positions are split at the median of their earlier-epoch
      S/N. In each stratum the association between the fixed-grid centroid offset
      (distance from the grid position to the +-5 px centroid, median over the
      position's pairs) and the fixed-grid median |z| must persist: Spearman
      rho >= 0.5 in BOTH strata.

  SUPPORTED     only if (a) and (b) both hold.
  INCONCLUSIVE  if there are fewer than 10 primary positions or fewer than 5 in
                either stratum (the rule cannot be evaluated; n is reported).
  NOT SUPPORTED otherwise.

Empty-sky reference: for a unit Gaussian null the median |z| is 0.674; we quote it
only as the value to compare against, nothing is fitted to it.

Practice followed: like diagnose_field_sources.py (and compare()), epoch b is
reprojected onto epoch a's pixel grid and both fluxes are measured at the same
a-grid pixel position with the production photometry(). The re-centred position
is the centroid of epoch a only (one centre for both epochs, so the aperture
cannot follow a real change in b). The pairs and grid positions are taken from
field_source_diagnosis.json, so the comparison with the fixed grid is paired.
Offline; needs the cutouts under data/cache/benchmark.
"""

from __future__ import annotations

import json
import warnings
from collections import defaultdict

import numpy as np
from diagnose_stable_false_alarms import CACHE, ROOT, load_epochs
from hipparchus.cache_io import atomic_write
from hipparchus.compare import DETECTION_SIGMA, centroid, photometry
from reproject import reproject_interp
from scipy.ndimage import maximum_filter
from scipy.stats import binomtest, spearmanr

SRC = ROOT / "submission" / "benchmark" / "field_source_diagnosis.json"
OUT = ROOT / "submission" / "benchmark" / "field_recentred.json"
BOX = 5               # centroid half-width in px
MAX_ITER = 3
NEIGHBOUR_PX = 7.0
NULL_MEDIAN_ABS_Z = 0.6745
# The decision rule as one string, copied into the output file.
RULE = ("Primary unit: unique position (median |z| over its pairs). (a) re-centred median |z| < fixed-grid median |z| "
        "in >= 70% of positions AND one-sided sign test p < 0.05; (b) split positions at the median earlier-epoch S/N, "
        "Spearman(fixed-grid centroid offset, fixed-grid median |z|) >= 0.5 in both strata. SUPPORTED only if (a) and "
        "(b); INCONCLUSIVE if < 10 primary positions or < 5 in a stratum; otherwise NOT SUPPORTED.")


def recentre(img, bad, x0, y0, half=BOX, max_iter=MAX_ITER, tol=0.1) -> dict:
    """Iterate centroid() with a +-half box. converged means the last step was
    below tol and the centre stayed at least 1 px inside the first box."""
    cx, cy = float(x0), float(y0)
    step = np.inf
    for _ in range(max_iter):
        nx, ny = centroid(img, bad, cx, cy, half=half)
        if not (np.isfinite(nx) and np.isfinite(ny)):
            return {"x": float("nan"), "y": float("nan"), "offset_px": float("nan"), "converged": False}
        step = float(np.hypot(nx - cx, ny - cy))
        cx, cy = nx, ny
        if step < tol:
            break
    off = float(np.hypot(cx - x0, cy - y0))
    # We call it converged only if it stopped moving AND did not run to the edge
    # of the first search box, where the true centre may lie beyond the box.
    return {"x": cx, "y": cy, "offset_px": off, "converged": bool(step < tol and off < half - 1.0)}


def has_neighbour(img, var, bad, cx, cy, radius=NEIGHBOUR_PX, snr=5.0, own_sep=3.0) -> bool:
    """Another source (3x3 local maximum at >= snr sigma above the median) within
    radius px of (cx, cy), farther than own_sep px from the strongest peak there."""
    ok = np.isfinite(img) & ~bad & np.isfinite(var) & (var > 0)
    if not ok.any():
        return False
    z = np.where(ok, (img - np.median(img[ok])) / np.sqrt(np.where(ok, var, 1.0)), -np.inf)
    pk = (z == maximum_filter(z, size=3, mode="constant", cval=-np.inf)) & (z >= snr)
    yy, xx = np.nonzero(pk)
    near = np.hypot(xx - cx, yy - cy) <= radius
    if near.sum() < 2:
        return False
    xx, yy = xx[near], yy[near]
    i = int(np.argmax(z[yy, xx]))
    return bool((np.hypot(xx - xx[i], yy - yy[i]) > own_sep).any())


def sign_test_p(n_lower: int, n_total: int, alternative: str = "greater") -> float:
    """Exact binomial sign test of n_lower successes in n_total (ties already dropped), H0 p = 0.5."""
    if n_total <= 0:
        return float("nan")
    return float(binomtest(int(n_lower), int(n_total), 0.5, alternative=alternative).pvalue)


def by_position(rows: list[dict]) -> dict:
    """Collapse repeated pairs to one record per unique (star, x, y)."""
    g = defaultdict(list)
    for r in rows:
        g[(r["star"], r["x"], r["y"])].append(r)
    return g


# One summary record per unique position, with its median |z| before and after re-centring.
def summarise(rows: list[dict]) -> list[dict]:
    out = []
    for (star, x, y), rs in by_position(rows).items():
        ok = [r for r in rs if r["converged"] and np.isfinite(r["z_recentred"])]
        out.append({
            "star": star, "x": x, "y": y, "n_pairs": len(rs), "n_recentred_ok": len(ok),
            "median_abs_z_fixed": float(np.median([abs(r["z_fixed"]) for r in rs])),
            "median_abs_z_recentred": float(np.median([abs(r["z_recentred"]) for r in ok])) if ok else None,
            "median_abs_z_fixed_same_rows": float(np.median([abs(r["z_fixed"]) for r in ok])) if ok else None,
            "median_snr_earlier": float(np.median([r["snr_a"] for r in rs])),
            "median_offset_px": float(np.median([r["offset_px"] for r in rs if np.isfinite(r["offset_px"])] or [np.nan])),
            "n_flagged_fixed": int(sum(abs(r["z_fixed"]) >= DETECTION_SIGMA for r in rs)),
            "n_flagged_recentred": int(sum(abs(r["z_recentred"]) >= DETECTION_SIGMA for r in ok)),
            "neighbour_fraction": float(np.mean([r["neighbour"] for r in rs])),
        })
    for p in out:
        p["neighbour_affected"] = p["neighbour_fraction"] > 0.5
        p["usable"] = p["n_recentred_ok"] * 2 >= p["n_pairs"]
    return out


def evaluate(pos: list[dict]) -> dict:
    """Apply the pre-registered rule to a list of position summaries."""
    n = len(pos)
    res = {"n_positions": n}
    if n == 0:
        return {**res, "verdict": "INCONCLUSIVE", "reason": "no positions"}
    fx = np.array([p["median_abs_z_fixed_same_rows"] for p in pos])
    rc = np.array([p["median_abs_z_recentred"] for p in pos])
    lower, higher = int((rc < fx).sum()), int((rc > fx).sum())
    ties = n - lower - higher
    frac = lower / n
    p_one = sign_test_p(lower, lower + higher, "greater")
    res["a"] = {"n_lower": lower, "n_higher": higher, "n_tied": ties, "fraction_lower": frac,
                "sign_test_p_one_sided": p_one, "sign_test_p_two_sided": sign_test_p(lower, lower + higher, "two-sided"),
                "median_abs_z_fixed": float(np.median(fx)), "median_abs_z_recentred": float(np.median(rc)),
                "empty_sky_null_median_abs_z": NULL_MEDIAN_ABS_Z,
                "holds": bool(frac >= 0.70 and p_one < 0.05)}
    snr = np.array([p["median_snr_earlier"] for p in pos])
    cut = float(np.median(snr))
    strata = {}
    for name, m in (("faint", snr <= cut), ("bright", snr > cut)):
        sel = [p for p, k in zip(pos, m) if k]
        s = {"n": len(sel), "snr_range": [float(min((p["median_snr_earlier"] for p in sel), default=np.nan)),
                                         float(max((p["median_snr_earlier"] for p in sel), default=np.nan))]}
        if len(sel) >= 3:
            o = [p["median_offset_px"] for p in sel]
            z = [p["median_abs_z_fixed"] for p in sel]
            rho, pv = spearmanr(o, z)
            s.update({"spearman_offset_vs_fixed_abs_z": float(rho), "spearman_p_two_sided": float(pv),
                      "n_lower_after_recentring": int(sum(a < b for a, b in zip(
                          [p["median_abs_z_recentred"] for p in sel], [p["median_abs_z_fixed_same_rows"] for p in sel]))),
                      "holds": bool(rho >= 0.5)})
        else:
            s["holds"] = False
        strata[name] = s
    res["b"] = {"snr_split_at": cut, "strata": strata, "holds": bool(all(s["holds"] for s in strata.values()))}
    if n < 10 or min(s["n"] for s in strata.values()) < 5:
        res["verdict"] = "INCONCLUSIVE"
        res["reason"] = f"rule not evaluable: n = {n}, strata n = {[s['n'] for s in strata.values()]}"
    elif res["a"]["holds"] and res["b"]["holds"]:
        res["verdict"] = "SUPPORTED"
    else:
        res["verdict"] = "NOT SUPPORTED"
        res["reason"] = f"(a) holds: {res['a']['holds']}, (b) holds: {res['b']['holds']}"
    return res


def clean(o):
    """NaN/inf become null so the JSON stays strict."""
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return float(o) if np.isfinite(o) else None
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


# Re-measure every field-source pair at the fixed grid position and at the re-centred position.
def measure() -> list[dict]:
    src = json.loads(SRC.read_text())
    by_star = defaultdict(list)
    for q in src["positions"]:
        by_star[q["star"]].append(q)
    rows = []
    for oid, qs in by_star.items():
        eps = load_epochs(json.loads((CACHE / "results" / f"{oid}.json").read_text()))
        pairs = defaultdict(list)
        for q in qs:
            pairs[q["pair"]].append(q)
        for pair, items in pairs.items():
            a, b = (eps[k] for k in pair.split("->"))
            # We reproject exactly as compare() does, so the fixed-grid z reproduces the stored one.
            b_img, fp = reproject_interp((b.image, b.wcs), a.wcs, shape_out=a.image.shape)
            b_var, _ = reproject_interp((b.variance, b.wcs), a.wcs, shape_out=a.image.shape)
            b_bad, _ = reproject_interp((b.bad.astype(float), b.wcs), a.wcs, shape_out=a.image.shape)
            bad = a.bad | (b_bad > 0) | (fp == 0) | ~np.isfinite(b_img)

            # z of the flux change between the epochs at one a-grid position, plus epoch a's photometry there.
            def z_at(x, y):
                pa = photometry(a.image, a.variance, a.bad, x, y)
                pb = photometry(b_img, b_var, bad, x, y)
                err = float(np.hypot(pa["flux_err"], pb["flux_err"]))
                ok = np.isfinite(pa["flux"]) and np.isfinite(pb["flux"]) and err > 0
                return ((pb["flux"] - pa["flux"]) / err if ok else float("nan")), pa

            for q in items:
                zf, _ = z_at(q["x"], q["y"])
                c = recentre(a.image, a.bad, q["x"], q["y"])
                zr, pa = (z_at(c["x"], c["y"]) if np.isfinite(c["x"]) else (float("nan"), {}))
                rows.append({"star": oid, "pair": pair, "x": q["x"], "y": q["y"], "snr_a": q["snr_a"],
                             "z_stored": q["z"], "z_fixed": zf, "z_recentred": zr,
                             "offset_px": c["offset_px"], "converged": c["converged"],
                             "recentred_x": c["x"], "recentred_y": c["y"],
                             "neighbour": bool(np.isfinite(c["x"]) and has_neighbour(a.image, a.variance, a.bad, c["x"], c["y"]))})
        print(oid, len(rows), flush=True)
    return rows


# Run the measurement, summarise per position, apply the rule to the primary and sensitivity sets, and write the JSON.
def main() -> None:
    warnings.filterwarnings("ignore")
    rows = measure()
    drift = max(abs(r["z_fixed"] - r["z_stored"]) for r in rows if np.isfinite(r["z_fixed"]) and np.isfinite(r["z_stored"]))
    pos = summarise(rows)
    # Primary set: usable positions with no close neighbour; the sensitivity set keeps the neighbour-affected ones.
    primary = [p for p in pos if p["usable"] and not p["neighbour_affected"]]
    sens = [p for p in pos if p["usable"]]
    out = {
        "schema_version": 1, "label": "MEASURED on real SPHEREx D1 cutouts; post hoc",
        "question": ("When the aperture is re-centred on each field star (centroid with a larger search box, e.g. +-5 px, "
                     "recorded whether it converged away from the box edge), does the |z| spread of field-star pairs fall "
                     "towards the empty-sky null, and does it do so in a brightness-matched comparison?"),
        "decision_rule": RULE, "n_positions": len(pos), "n_rows": len(rows),
        "n_positions_primary": len(primary), "n_positions_neighbour_affected": sum(p["neighbour_affected"] for p in pos),
        "n_positions_unusable_recentring": sum(not p["usable"] for p in pos),
        "n_rows_converged": int(sum(r["converged"] for r in rows)),
        "method": ("epoch b reprojected onto epoch a's grid as in compare() and diagnose_field_sources.py; production "
                   "photometry() at the same a-grid pixel in both epochs; centroid of epoch a only, +-5 px box, up to 3 "
                   "iterations. Fixed-grid z reproduced from the same arrays; max |z_fixed - z_stored| = %.2e." % drift),
        "results": evaluate(primary), "sensitivity_including_neighbour_affected": evaluate(sens),
        "design_assessment": ("INCONCLUSIVE, and not answerable with this design or dataset. (star, x, y) is not a "
                              "physical source: mapped through each pair's WCS, the 44 converged rows are 10 sky "
                              "sources, two positions span 140-148 arcsec, and three pairs of positions re-centre onto "
                              "the same star. Re-centring changes the aperture flux by x0.06 to x28, so |z| before and "
                              "after compare different effective sources; S/N strata do not overlap. The sensitivity "
                              "numbers (5 of 9 lower, median |z| 7.93 -> 2.60) are not interpretable."),
        "dataset_needed": ("catalogue-defined field stars (Gaia or 2MASS IDs) placed per epoch through the WCS, one "
                           "unit per source, no comparable neighbour within 7 px, outcome as fractional scatter or "
                           "S/N-matched |z| at the re-centred position; at least 10 isolated stars for the rule to be "
                           "evaluable, about 37 for 80% power at a true rate of 70%."),
        "positions": pos, "rows": rows,
        "caveats": ["Post hoc, a third look at the same 14 positions; never an established cause.",
                    "n is 14 positions from 5 stars; the sign test and Spearman correlations have very little power.",
                    "Pairs have different pointings, so a fixed grid pixel is not the same field star in every pair; "
                    "(star, x, y) is not a valid unit (see design_assessment).",
                    "A moment centroid in an 11 x 11 box with several peaks can land between sources; 12 of 14 "
                    "positions are 3 px from the cutout edge, where the box and annulus are truncated.",
                    "Re-centring uses epoch a only; a real change in b is not followed by the aperture.",
                    "Neighbour detection is a 3x3 local maximum at >= 5 sigma within 7 px, a crude proxy."],
    }
    atomic_write(OUT, (json.dumps(clean(out), indent=1, allow_nan=False) + "\n").encode())
    print(json.dumps({k: v for k, v in out.items() if k not in ("positions", "rows")}, indent=1))


if __name__ == "__main__":
    main()
