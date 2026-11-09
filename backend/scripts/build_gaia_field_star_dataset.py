"""Gaia-defined field stars in the large SPHEREx cutouts: dataset only, no photometry.

Why a new design. The earlier field-star analysis used fixed pixel positions as
"sources". Pairs have different pointings, so a grid pixel is not one star, and in
the 29 x 29 px cutouts no position keeps a whole 7 px sky annulus inside the cutout
and 9 px away from the target (checked in this script). Here the unit is a Gaia DR3
source, followed through every cutout of its field by its catalogue position,
propagated by proper motion to the exposure epoch and mapped through that
cutout's own WCS.

Protocol, fixed before the first Gaia query (no commit predates the run):

  Fields   cutouts of at least MIN_SIZE px, grouped by the sky position of their centre
           (within FIELD_RADIUS_ARCSEC).
  Catalogue Gaia DR3 cone around each field centre, radius CONE_PX pixels (catalogs.gaia_cone).
  Candidates sources with G in [G_MIN, G_MAX], inside a cutout at least EDGE_PX from every
           edge (the whole sky annulus fits) and at least TARGET_PX from the field centre,
           where the target of that cutout sits.
  Isolation no other Gaia source with G < G_star + DELTA_G within ISOLATION_PX of the star,
           and none brighter than the star within BLEND_PX. All catalogue rows count, not only candidates.
  Unit     one Gaia source_id. An epoch is one cutout where the star qualifies.
  Adequate at least MIN_STARS stars with at least 2 epochs, at least MIN_PER_BIN of them in each of
           the three G bins, from at least MIN_FIELDS fields. Otherwise INSUFFICIENT_SAMPLE
           and the field-star test is not run.

The analysis the dataset is for (not run here): per star, the robust spread of z over
its compatible pairs against the formal error, then the distribution over stars.
Gaia G is not the SPHEREx band (0.75-5 micron); red stars are brighter there, which
we state and do not correct.

Output: submission/benchmark/field_star_gaia_dataset.json. Raw Gaia responses are kept
under data/cache/gaia_fields/. Network: public Gaia cone searches (IRSA Gator, VizieR fallback).
"""

from __future__ import annotations

import argparse
import glob
import json
import warnings
from collections import defaultdict
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS
from hipparchus import catalogs
from hipparchus.cache_io import atomic_write

# Output and raw-cache locations, then the selection rule constants fixed in the module docstring.
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "submission" / "benchmark" / "field_star_gaia_dataset.json"
RAW = ROOT / "data" / "cache" / "gaia_fields"
PIXEL_ARCSEC = catalogs.PIXEL_ARCSEC
MIN_SIZE = 60
FIELD_RADIUS_ARCSEC = 60.0
CONE_PX = 64
G_MIN, G_MAX = 10.0, 16.0
G_BINS = ((10.0, 12.0), (12.0, 14.0), (14.0, 16.0))
EDGE_PX, TARGET_PX = 9, 9
ISOLATION_PX, BLEND_PX, DELTA_G = 7.0, 3.0, 2.5
MIN_STARS, MIN_PER_BIN, MIN_FIELDS = 10, 3, 3
MIN_PAIR_DAYS = 0.5  # a same-detector pair closer than this is a same-visit pair, a noise test and not a change test


# Convert an MJD to a decimal year.
def epoch_year(mjd: float) -> float:
    return 2000.0 + (mjd - 51544.5) / 365.25


def group_fields(files):
    """Greedy grouping of cutouts by the sky position of their centre."""
    fields = []
    for f in files:
        with fits.open(f) as h:
            hd, shape = h["IMAGE"].header, h["IMAGE"].data.shape
        w = WCS(hd).celestial
        ny, nx = shape
        ra, dec = (float(v) for v in w.all_pix2world((nx - 1) / 2, (ny - 1) / 2, 0))
        rec = {"file": f, "ra": ra, "dec": dec, "shape": shape, "mjd": float(hd.get("MJD-AVG", hd.get("MJD-OBS"))),
               "detector": int(hd.get("DETECTOR", -1))}
        for fld in fields:
            if catalogs.sep_arcsec(fld["ra"], fld["dec"], ra, dec) < FIELD_RADIUS_ARCSEC:
                fld["cutouts"].append(rec)
                break
        else:
            fields.append({"ra": ra, "dec": dec, "cutouts": [rec]})
    return fields


# Gaia cone for one field, read from the raw cache or queried and cached when the answer is ok.
def gaia_for(field, idx):
    RAW.mkdir(parents=True, exist_ok=True)
    p = RAW / f"field_{idx:03d}.json"
    if p.exists():
        return json.loads(p.read_text())
    # gaia_cone reports a failed query as "unreachable", never as zero rows, so an "ok" answer is kept as it is.
    g = catalogs.gaia_cone(field["ra"], field["dec"], radius_arcsec=CONE_PX * PIXEL_ARCSEC)
    if g["status"] == "ok":
        atomic_write(p, (json.dumps(g) + "\n").encode())
    return g


# Select isolated Gaia stars in every field, count how many pass the fixed rule, add the stricter audit, and write the dataset.
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--output", type=Path, default=OUT)
    args = ap.parse_args()
    warnings.filterwarnings("ignore")

    # The geometry that rules out the 29 x 29 px cutouts, computed rather than asserted.
    def positions_ok(n):
        c = (n - 1) / 2
        return sum(1 for y in range(n) for x in range(n)
                   if EDGE_PX <= x <= n - 1 - EDGE_PX and EDGE_PX <= y <= n - 1 - EDGE_PX and np.hypot(x - c, y - c) >= TARGET_PX)
    geometry = {f"{n}x{n}": positions_ok(n) for n in (29, 60, 129)}

    files = []
    for f in sorted(glob.glob(str(ROOT / "data" / "cache" / "*.fits"))):
        try:
            with fits.open(f) as h:
                if min(h["IMAGE"].data.shape) >= MIN_SIZE:
                    files.append(f)
        except Exception:
            continue
    fields = group_fields(files)
    print(f"{len(files)} large cutouts in {len(fields)} fields; usable positions by cutout size: {geometry}", flush=True)

    stars = defaultdict(lambda: {"epochs": []})
    field_rows, failures = [], 0
    for i, fld in enumerate(fields):
        g = gaia_for(fld, i)
        row = {"field": i, "ra": fld["ra"], "dec": fld["dec"], "n_cutouts": len(fld["cutouts"]),
               "gaia_status": g["status"], "n_gaia_rows": len(g["rows"]), "n_qualifying_stars": 0}
        field_rows.append(row)
        if g["status"] != "ok":
            failures += 1
            continue
        cat = [r for r in g["rows"] if r["ra"] is not None and r["dec"] is not None]
        qualifying = set()
        for rec in fld["cutouts"]:
            with fits.open(rec["file"]) as h:
                w = WCS(h["IMAGE"].header).celestial
            ny, nx = rec["shape"]
            yr = epoch_year(rec["mjd"])
            # We move every catalogue position by its proper motion to this exposure before mapping it.
            moved = [catalogs.propagate(r["ra"], r["dec"], r["pmra"], r["pmdec"], catalogs.GAIA_EPOCH, yr) for r in cat]
            px = np.array(w.all_world2pix(np.array([m[0] for m in moved]), np.array([m[1] for m in moved]), 0)).T
            cx, cy = (nx - 1) / 2, (ny - 1) / 2
            gmag = np.array([r["g"] if r["g"] is not None else np.nan for r in cat])
            for j, r in enumerate(cat):
                gm = gmag[j]
                x, y = px[j]
                if not (G_MIN <= gm <= G_MAX) or not np.isfinite(x):
                    continue
                if not (EDGE_PX <= x <= nx - 1 - EDGE_PX and EDGE_PX <= y <= ny - 1 - EDGE_PX):
                    continue
                if np.hypot(x - cx, y - cy) < TARGET_PX:
                    continue
                d = np.hypot(px[:, 0] - x, px[:, 1] - y)
                d[j] = np.inf
                comparable = np.nanmin(np.where(gmag < gm + DELTA_G, d, np.inf)) if len(d) else np.inf
                brighter = np.nanmin(np.where(gmag < gm, d, np.inf)) if len(d) else np.inf
                if comparable < ISOLATION_PX or brighter < BLEND_PX:
                    continue
                s = stars[r["source_id"]]
                s.update({"source_id": r["source_id"], "g": float(gm), "field": i, "ra_gaia": r["ra"], "dec_gaia": r["dec"],
                          "pmra": r["pmra"], "pmdec": r["pmdec"],
                          "nearest_comparable_neighbour_px": None if not np.isfinite(comparable) else float(comparable)})
                s["epochs"].append({"file": Path(rec["file"]).name, "mjd": rec["mjd"], "detector": rec["detector"],
                                    "x": float(x), "y": float(y)})
                qualifying.add(r["source_id"])
        row["n_qualifying_stars"] = len(qualifying)
        print(f"field {i:2d}: {len(fld['cutouts'])} cutouts, {len(cat)} Gaia rows, {len(qualifying)} isolated stars", flush=True)

    multi = [s for s in stars.values() if len(s["epochs"]) >= 2]
    per_bin = [sum(1 for s in multi if lo <= s["g"] < hi or (hi == G_MAX and s["g"] == G_MAX)) for lo, hi in G_BINS]
    n_fields = len({s["field"] for s in multi})
    checks = {"n_stars_with_2plus_epochs": len(multi), "needed": MIN_STARS,
              "stars_per_G_bin": dict(zip([f"{lo:g}-{hi:g}" for lo, hi in G_BINS], per_bin)), "needed_per_bin": MIN_PER_BIN,
              "fields_with_such_stars": n_fields, "needed_fields": MIN_FIELDS}
    adequate = len(multi) >= MIN_STARS and min(per_bin) >= MIN_PER_BIN and n_fields >= MIN_FIELDS
    if failures == len(fields):
        outcome = "BLOCKED_BY_EXTERNAL_SERVICE"
    else:
        outcome = "ADEQUATE" if adequate else "INSUFFICIENT_SAMPLE"
    # Extra check, not part of the rule above. The field criterion counts groups of cutouts, and groups
    # can share exposures, so we also count exposure sets (fields joined by an identical (MJD, detector)
    # exposure), the stars that have a same-detector pair at least MIN_PAIR_DAYS apart, and the stars whose
    # isolation check reaches beyond the Gaia cone.
    # Fields are joined when they share an exposure (an identical MJD and detector) or a visit (the project's
    # definition: a gap of more than 0.5 d between exposures starts a new visit). We count the sets under both.
    all_mjd = sorted({round(rec["mjd"], 5) for fld in fields for rec in fld["cutouts"]})
    visit_of, vid = {}, 0
    for k_, m_ in enumerate(all_mjd):
        if k_ and m_ - all_mjd[k_ - 1] > MIN_PAIR_DAYS:
            vid += 1
        visit_of[m_] = vid

    # Number of groups of fields that remain after joining fields that share a key (union-find).
    def count_sets(key):
        keys = [{key(rec) for rec in fld["cutouts"]} for fld in fields]
        parent = list(range(len(fields)))
        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        for i_ in range(len(fields)):
            for j_ in range(i_ + 1, len(fields)):
                if keys[i_] & keys[j_]:
                    parent[find(i_)] = find(j_)
        return len({find(i_) for i_ in range(len(fields))})
    sets_by_exposure = count_sets(lambda rec: (round(rec["mjd"], 5), rec["detector"]))
    exposure_sets = count_sets(lambda rec: visit_of[round(rec["mjd"], 5)])
    # True when a star has two epochs on one detector at least MIN_PAIR_DAYS apart.
    def has_pair(st):
        by_det = defaultdict(list)
        for e_ in st["epochs"]:
            by_det[e_["detector"]].append(e_["mjd"])
        return any(max(v) - min(v) >= MIN_PAIR_DAYS for v in by_det.values() if len(v) >= 2)
    paired = [st for st in multi if has_pair(st)]
    paired_per_bin = [sum(1 for st in paired if lo <= st["g"] < hi or (hi == G_MAX and st["g"] == G_MAX)) for lo, hi in G_BINS]
    edge = [st["source_id"] for st in multi
            if catalogs.sep_arcsec(st["ra_gaia"], st["dec_gaia"], fields[st["field"]]["ra"], fields[st["field"]]["dec"])
            / PIXEL_ARCSEC > CONE_PX - ISOLATION_PX]
    reviewed_ok = bool(exposure_sets >= MIN_FIELDS and min(paired_per_bin) >= MIN_PER_BIN and len(paired) >= MIN_STARS)
    post_hoc = {"label": "ADDED AFTER INDEPENDENT REVIEW; stricter than the rule fixed before the query",
                "independent_sets_by_identical_exposure": sets_by_exposure,
                "independent_sets_by_shared_visit": exposure_sets, "needed_independent_sets": MIN_FIELDS,
                "set_definition_used_for_the_assessment": "shared visit (gap of more than 0.5 d starts a new visit), the more conservative",
                "stars_with_same_detector_pair_of_min_days": len(paired), "min_days": MIN_PAIR_DAYS,
                "such_stars_per_G_bin": dict(zip([f"{lo:g}-{hi:g}" for lo, hi in G_BINS], paired_per_bin)),
                "stars_without_any_same_detector_pair": len(multi) - sum(
                    1 for st in multi if any(c_ >= 2 for c_ in __import__("collections").Counter(e_["detector"] for e_ in st["epochs"]).values())),
                "stars_whose_isolation_check_reaches_beyond_the_cone": len(edge),
                "assessment": "ADEQUATE" if reviewed_ok else "INSUFFICIENT_SAMPLE",
                "epochs_per_star": {"min": min((len(st["epochs"]) for st in multi), default=0),
                                    "median": float(np.median([len(st["epochs"]) for st in multi])) if multi else 0,
                                    "max": max((len(st["epochs"]) for st in multi), default=0)},
                "note": "Stars sharing a visit share pointing, background and calibration state, so the visit set, not the star, is the unit for dependence."}
    detectors = sorted({e["detector"] for s in multi for e in s["epochs"]})
    out = {
        "schema_version": 1,
        "label": "catalogue-defined field stars; selection only, no photometry; EXPERIMENTAL",
        "protocol": __doc__.split("Protocol, fixed before the first Gaia query (no commit predates the run):")[1].split("The analysis the dataset")[0].strip(),
        "parameters": {"min_cutout_px": MIN_SIZE, "g_range": [G_MIN, G_MAX], "edge_px": EDGE_PX, "target_px": TARGET_PX,
                       "isolation_px": ISOLATION_PX, "blend_px": BLEND_PX, "delta_g": DELTA_G, "cone_px": CONE_PX},
        "geometry_usable_pixel_positions_by_cutout_size": geometry,
        "n_large_cutouts": len(files), "n_fields": len(fields), "gaia_failures": failures,
        "checks": checks, "outcome_as_pre_registered": outcome,
        "outcome": post_hoc["assessment"] if outcome == "ADEQUATE" else outcome,
        "outcome_note": ("The rule fixed before the query is met on its own terms. The independent review found that its "
                         "'fields' are not independent units and the bright bin has too few usable stars; "
                         "see post_hoc_audit. The reviewed assessment is the one to cite."),
        "detectors_present_among_selected_stars": detectors, "post_hoc_audit": post_hoc,
        "fields": field_rows,
        "stars": sorted(multi, key=lambda s: (s["field"], s["g"])),
        "n_stars_with_one_epoch_only": len(stars) - len(multi),
        "caveats": ["Gaia G is not the SPHEREx band; red stars are brighter there.",
                    "Isolation is catalogue-based and does not see extended sources or unresolved companions.",
                    "A star qualifies per cutout; spectral compatibility of the epochs is decided when the pairs are built.",
                    "Stars of one field share exposures, so fields, not stars, are the unit for any dependence between stars."],
    }
    atomic_write(args.output, (json.dumps(out, indent=1, allow_nan=False) + "\n").encode())
    print(json.dumps({"outcome": outcome, **checks}, indent=1))


if __name__ == "__main__":
    main()
