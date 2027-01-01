"""Calibration data only (not blind): re-label the stars of the calibration fields with Gaia DR4 variability and epoch-photometry scatter,
then recompute the false-change rates on DR4-stable stars next to the DR3-based numbers. Frozen method v2.1, the floors and the pair rule are unchanged.
DR4 covers mid-2014 to early 2020, before SPHEREx: a label is evidence of long-term behaviour, not of the SPHEREx epochs.

  python scripts/dr4_relabel.py            # baseline 4 fields (+ the deep-field positions when their tables exist)
"""
from __future__ import annotations
import json, sys
from datetime import UTC, datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import method_v2_calibrate as mc
import run_benchmark as rb
import run_blind_test as bt

ROOT = mc.ROOT
OUT = ROOT / "submission" / "evidence" / "dr4_relabel_calibration.json"
SCATTER_CUTS = (0.005, 0.01)       # fractional robust scatter of G flux (1.4826 x MAD / mean flux); both reported, none tuned on the outcome
# Two stars closer than this many pixels count as confused.
CONFUSION_PX = 2.0


def dr4_rows(ra, dec, rad):
    """Three small queries instead of one join (the joined query timed out on the archive): sources in the cone, then their photometry and classifier rows by source_id."""
    src, _ = bt.tap("SELECT g.source_id, g.ra, g.dec, g.phot_rp_mean_mag, g.phot_variable_flag, g.phot_variable_score, g.phot_variable_best_class, g.phot_g_n_obs "
                    f"FROM gaiadr4.gaia_source AS g WHERE 1 = CONTAINS(POINT('ICRS', g.ra, g.dec), CIRCLE('ICRS', {ra}, {dec}, {rad}))")
    ids = ",".join(str(int(r["source_id"])) for r in src) or "0"
    phot, _ = bt.tap(f"SELECT source_id, phot_g_flux_mad, phot_g_mean_flux FROM gaiadr4.all_source_photometry WHERE source_id IN ({ids})")
    cls, _ = bt.tap(f"SELECT source_id, classifier_best_class_name FROM gaiadr4.vari_classifier_result WHERE source_id IN ({ids})")
    pm = {r["source_id"]: r for r in phot}
    cm = {r["source_id"]: r for r in cls}
    out = []
    for r in src:
        r = dict(r)
        r["phot_g_flux_mad"] = pm.get(r["source_id"], {}).get("phot_g_flux_mad")
        r["phot_g_mean_flux"] = pm.get(r["source_id"], {}).get("phot_g_mean_flux")
        r["classifier_best_class_name"] = cm.get(r["source_id"], {}).get("classifier_best_class_name")
        out.append(r)
    return out


# Match each measured star to the nearest Gaia DR4 source within 3 arcsec and read its variability label and scatter.
def label_field(field, sky):
    rows = dr4_rows(field["ra"], field["dec"], mc.SIZE_DEG * 0.9)
    ref = [(float(r["ra"]), float(r["dec"]), r) for r in rows]
    out = []
    for a, d in sky:
        best = min(ref, key=lambda t: bt.sep_deg(a, d, t[0], t[1]), default=None)
        if best is None or bt.sep_deg(a, d, best[0], best[1]) * 3600 > 3.0:
            out.append({"matched": False})
            continue
        r = best[2]
        mad, fl = bt.f(r.get("phot_g_flux_mad")), bt.f(r.get("phot_g_mean_flux"))
        scat = (1.4826 * mad / fl) if (mad is not None and fl) else None
        var = (r.get("phot_variable_flag") == "VARIABLE") or bool(r.get("classifier_best_class_name")) or bool(r.get("phot_variable_best_class"))
        out.append({"matched": True, "source_id": int(r["source_id"]), "variable": bool(var), "scatter": scat, "n_obs": r.get("phot_g_n_obs"),
                    "class": r.get("classifier_best_class_name") or r.get("phot_variable_best_class") or None})
    return out


def confusion(sky, wcs_pix_scale_px_per_deg=None):
    """Stars with another detected star within CONFUSION_PX pixels (SPHEREx pixel 6.15 arcsec)."""
    import numpy as np
    s = np.array(sky)
    n = 0
    flags = []
    for i in range(len(s)):
        dmin = min((bt.sep_deg(s[i][0], s[i][1], s[j][0], s[j][1]) * 3600 / 6.15 for j in range(len(s)) if j != i), default=99)
        flags.append(dmin < CONFUSION_PX)
    return flags


# Compute the false-change rates of one field's flux table for each DR3 and DR4 stability label.
def run_table(tag, field, path, floors):
    import numpy as np
    from hipparchus import ensemble_v2 as ev
    t = np.load(path)
    flux, err, mjd = t["flux"], t["err"], t["mjd"]
    lf, sg = ev.log_table(flux, err)
    pairs = ev.pairs_from_times(mjd, list(range(len(mjd))))
    ffr = ev.false_change_rate(lf, sg, mjd, pairs)
    rows = ffr["rows"]
    n_s = flux.shape[1]
    dr3 = mc.gaia_flags(field, t["sky"])
    dr4 = label_field(field, t["sky"])
    conf = confusion(t["sky"])
    stats = [mc._stat_flags(flux, err, pairs, s, floors) for s in range(n_s)]
    # Count stars, evaluated stars and changes for the stars selected by one label mask.
    def tally(mask):
        idx = [i for i in range(n_s) if mask[i]]
        has = [i for i in idx if stats[i]["n_pairs"] > 0]
        ev_ok = [i for i in idx if rows[i]["verdict"] != "refused"]
        return {"stars": len(idx), "with_valid_pair": len(has), "v2_evaluated": len(ev_ok), "v2_refused": len(idx) - len(ev_ok),
                "v2_changed": sum(rows[i]["verdict"] == "changed" for i in ev_ok),
                "statistical": sum(stats[i]["statistical"] for i in has), "central_floor": sum(stats[i]["central_floor"] for i in has),
                "conservative_floor": sum(stats[i]["conservative_floor"] for i in has)}
    masks = {"dr3_stable": [g["gaia_source_id"] is not None and not g["variable"] for g in dr3],
             "dr4_matched_not_variable": [g["matched"] and not g["variable"] for g in dr4]}
    for cut in SCATTER_CUTS:
        masks[f"dr4_stable_scatter_le_{cut}"] = [g["matched"] and not g["variable"] and g["scatter"] is not None and g["scatter"] <= cut for g in dr4]
    masks["dr4_stable_and_dr3_stable"] = [a and b for a, b in zip(masks["dr3_stable"], masks["dr4_matched_not_variable"])]
    return {"tag": tag, "ra": field["ra"], "dec": field["dec"], "n_epochs": int(flux.shape[0]), "n_stars_measured": int(n_s), "n_pairs": len(pairs),
            "n_independent_visits": int(1 + sum(b - a > 1.0 for a, b in zip(sorted(mjd), sorted(mjd)[1:]))),
            "stars_with_neighbour_within_2px": int(sum(conf)), "dr4_matched": int(sum(g["matched"] for g in dr4)),
            "dr4_variable_among_matched": int(sum(g["matched"] and g["variable"] for g in dr4)),
            "dr4_scatter_median": (float(np.median([g["scatter"] for g in dr4 if g.get("scatter") is not None])) if any(g.get("scatter") is not None for g in dr4) else None),
            "label_counts": {k: int(sum(v)) for k, v in masks.items()},
            "rates": {k: tally(v) for k, v in masks.items()},
            "columns": {k: [i for i in range(n_s) if v[i]] for k, v in masks.items()}}


def sysrem_off():
    """Frozen v2.1 contains a shape defect in its SysRem branch (never reached on the 4-5 epoch calibration fields; reached with 10 or more epochs and 20 or more stars).
    The frozen file is not edited. SysRem is switched off through the frozen function's own `sysrem_on` argument, for every table (identical on the baseline fields)."""
    import functools
    from hipparchus import ensemble_v2 as ev
    if not getattr(ev._series, "_sysrem_off", False):
        f = functools.partial(ev._series, sysrem_on=False)
        f._sysrem_off = True
        ev._series = f


# Re-label every available calibration table, pool the rates and write the evidence JSON.
def main(argv):
    from hipparchus import calibration_floor as cf
    sysrem_off()
    floors = cf.load()
    jobs = []
    spec = json.loads(mc.FIELDS.read_text())
    for k, f in enumerate(spec["fields"]):
        p = mc.OUT / "tables" / f"field_{k}.npz"
        if p.exists(): jobs.append((f"calibration field {k}", f, p))
    deep = ROOT / "submission" / "experiments" / "deep_field"
    if (deep / "deep_calibration_fields.json").exists():
        dspec = json.loads((deep / "deep_calibration_fields.json").read_text())["fields"]
        add = deep / "selection_addendum.json"
        if add.exists(): dspec = dspec + [json.loads(add.read_text())["field"]]
        for k, f in enumerate(dspec):
            p = deep / "tables" / f"field_{k}.npz"
            if p.exists(): jobs.append((f"deep-field position {f['name']}", f, p))
    res = [run_table(tag, f, p, floors) for tag, f, p in jobs]
    # Add up the counts of the selected fields and attach Wilson intervals to the rates.
    def pool(tags, mask):
        keys = ("stars", "with_valid_pair", "v2_evaluated", "v2_refused", "v2_changed", "statistical", "central_floor", "conservative_floor")
        tot = {k: sum(r["rates"][mask][k] for r in res if tags(r["tag"])) for k in keys}
        return tot | {"rates": {m: rb.wilson(tot[m], tot["with_valid_pair"]) for m in ("statistical", "central_floor", "conservative_floor")} | {"v2": rb.wilson(tot["v2_changed"], tot["v2_evaluated"])}}
    groups = {"calibration_fields": lambda t: t.startswith("calibration"), "deep_fields": lambda t: t.startswith("deep")}
    out = {"title": "Calibration stars re-labelled with Gaia DR4 (calibration data, NOT blind)", "generated_utc": datetime.now(UTC).isoformat(timespec="seconds"),
           "limit": "Gaia DR4 covers mid-2014 to early 2020, before SPHEREx. A DR4 label is evidence of long-term behaviour, not of the SPHEREx epochs.",
           "dr4_release": "2026-12-02 (ESA)", "method": "ensemble-v2.1 (frozen); floors central 2.3%, conservative 10.0%",
           "scatter_definition": "fractional robust scatter of the DR4 G-band epoch flux: 1.4826 x phot_g_flux_mad / phot_g_mean_flux",
           "scatter_cuts_reported": list(SCATTER_CUTS), "fields": res,
           "pooled": {g: {m: pool(fn, m) for m in res[0]["rates"] if any(fn(r["tag"]) for r in res)} for g, fn in groups.items() if any(fn(r["tag"]) for r in res)}}
    OUT.write_text(json.dumps(out, indent=1, default=str))
    for g, d in out["pooled"].items():
        for m, v in d.items():
            print(g, m, {k: v[k] for k in ("stars", "with_valid_pair", "v2_evaluated", "v2_changed", "statistical", "central_floor", "conservative_floor")})

if __name__ == "__main__":
    main(sys.argv[1:])
