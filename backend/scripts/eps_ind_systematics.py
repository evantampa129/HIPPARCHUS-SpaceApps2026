"""Why does the epsilon Indi B centroid proper motion differ from Gaia DR3 by about 3 sigma? (EXPERIMENTAL, offline)

Three candidate explanations are tested one at a time, none of them tuned to reproduce Gaia:

1. Parallax. proper_motion.py fits a straight line. A star at 3.7 pc moves on the sky by about 0.27 arcsec over a year of parallax, and the two epoch
   groups (Apr-May 2025 and Oct 2026) sit at opposite phases. We subtract the parallactic displacement computed from the Earth's barycentric position
   and the Gaia DR3 parallax of the same source (a different quantity from the proper motion we compare with).
2. A per-epoch, per-detector WCS offset. In the 99 x 99 px cutouts of the same exposures we measure the centroids of isolated Gaia stars and compare them
   with their Gaia positions moved to the epoch with their Gaia proper motions. The robust mean offset of each cutout is subtracted from the
   epsilon Indi B centroid of the same exposure and detector.
3. The two-group geometry. With only two epoch groups, 533 days apart, the line is fixed by two group means. We refit with the errors taken from
   the scatter of each group, with a bootstrap over epochs within each group and with each exposure left out.

Every variant uses the same epochs (those with a wide cutout), so the numbers can be compared. The stored per-epoch centroids come from
submission/evidence/proper_motion.json; the wide cutouts and the Gaia cone are the v1.0 inputs (see scripts/v1_inputs.py).

    python scripts/eps_ind_systematics.py --data DIR [--out DIR] [--check]       writes eps_ind_systematics.json (the stored copy is
                                                                                 submission/evidence/eps_ind_b_systematics.json)
"""
import copy
import dataclasses
import json
import math
import sys
import warnings
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import v1_inputs  # noqa: E402  (parses --data/--out/--check and puts backend/ on sys.path)
import proper_motion as pm  # noqa: E402
from hipparchus import quality  # noqa: E402

warnings.filterwarnings("ignore")
EVID = v1_inputs.EVID
# Gaia DR3 6412596012146801152 (epsilon Indi B), read-only TAP query: parallax 270.6580 +/- 0.6896 mas.
PLX_MAS, PLX_ERR_MAS = 270.6580324694526, 0.6895573
GAIA_PM = {"pmra_cosdec_arcsec_yr": 3.98197666296105, "pmdec_arcsec_yr": -2.4668318147663504}
# Limits for the isolated Gaia stars used to measure each detector's position offset.
G_MAX, MIN_SNR, MAX_STAR_SIGMA_PX, MAX_OFFSET_PX, ISO_ARCSEC = 17.5, 10.0, 0.3, 2.0, 25.0
REF_MJD = 57388.0                # Gaia DR3 reference epoch 2016.0
# Fixed seed so the bootstrap is repeatable.
SEED = 20261206


def parallax_shift(mjd, ra, dec, plx_mas=PLX_MAS):
    """Apparent parallactic displacement (east, north) in arcsec at one epoch, from the Earth's barycentric position.

    A source at distance 1/plx seen from a point b (AU, barycentric) is displaced by -plx * b projected on the sky tangent plane.
    """
    from astropy.coordinates import get_body_barycentric
    from astropy.time import Time
    import astropy.units as u
    b = get_body_barycentric("earth", Time(mjd, format="mjd", scale="tdb")).xyz.to(u.AU).value
    a, d = math.radians(ra), math.radians(dec)
    e_east = np.array([-math.sin(a), math.cos(a), 0.0])
    e_north = np.array([-math.cos(a) * math.sin(d), -math.sin(a) * math.sin(d), math.cos(d)])
    return float(-plx_mas / 1000.0 * (b @ e_east)), float(-plx_mas / 1000.0 * (b @ e_north))


def refit(rows, shifts=None, keep=None):
    """pm.fit_motion on a copy of the rows with (east, north) arcsec subtracted from each selected row's position."""
    rr = copy.deepcopy(rows)
    for r in rr:
        key = (r["obs_id"], r["detector"])
        if keep is not None and key not in keep:
            r["selected"] = False
        if shifts and key in shifts and r.get("fit"):
            e, n = shifts[key]
            r["ra"] -= e / 3600.0 / math.cos(math.radians(r["dec"]))
            r["dec"] -= n / 3600.0
    return pm.fit_motion(rr)


# Round a proper-motion fit into the compact form stored in the result, with its difference from Gaia.
def summarize(f):
    if f.get("status") != "measured":
        return {"status": f.get("status")}
    dE, dN = f["mu_E_arcsec_yr"] - GAIA_PM["pmra_cosdec_arcsec_yr"], f["mu_N_arcsec_yr"] - GAIA_PM["pmdec_arcsec_yr"]
    return {"mu_E": round(f["mu_E_arcsec_yr"], 3), "mu_E_err": round(f["mu_E_err"], 3), "mu_N": round(f["mu_N_arcsec_yr"], 3),
            "mu_N_err": round(f["mu_N_err"], 3), "diff_E": round(dE, 3), "diff_N": round(dN, 3),
            "diff_E_sigma": round(dE / f["mu_E_err"], 2), "diff_N_sigma": round(dN / f["mu_N_err"], 2),
            "jitter_E_arcsec": round(f["jitter_E_arcsec"], 3), "jitter_N_arcsec": round(f["jitter_N_arcsec"], 3),
            "chi2_red_E": round(f["chi2_red_E"], 2), "chi2_red_N": round(f["chi2_red_N"], 2), "n_used": f["n_used_E"]}


def field_offsets(D, led, gaia_rows):
    """Per wide cutout: robust mean (east, north) offset in arcsec of isolated Gaia stars, measured minus expected."""
    pos = np.array([[r["ra"], r["dec"]] for r in gaia_rows])
    out = {}
    for f in led:
        if f["target"] != "epsilon_indi_B":
            continue
        det = int(f["detector"].split("D")[-1])
        ep = quality.load(str(D / "cutouts" / f["file"]), f["obs_id"], f["center_ra"], f["center_dec"])
        dt = (ep.mjd - REF_MJD) / 365.25
        ny, nx = ep.image.shape
        res = []
        for s in gaia_rows:
            if s["g"] is None or s["g"] > G_MAX or s["source_id"] == "6412596012146801152":
                continue
            d = np.hypot((pos[:, 0] - s["ra"]) * math.cos(math.radians(s["dec"])), pos[:, 1] - s["dec"]) * 3600
            if (d < ISO_ARCSEC).sum() > 1:
                continue
            ra = s["ra"] + (s["pmra"] or 0.0) * dt / 3.6e6 / math.cos(math.radians(s["dec"]))
            de = s["dec"] + (s["pmdec"] or 0.0) * dt / 3.6e6
            x, y = ep.wcs.all_world2pix(ra, de, 0)
            if not (6 < x < nx - 7 and 6 < y < ny - 7):
                continue
            c = pm.centroid(dataclasses.replace(ep, x=float(x), y=float(y)))
            if not c or c["amp"] <= 0 or c["amp_snr"] < MIN_SNR or max(c["sx_px"], c["sy_px"]) > MAX_STAR_SIGMA_PX or math.hypot(c["dx"], c["dy"]) > MAX_OFFSET_PX:
                continue
            e = (c["ra"] - ra) * math.cos(math.radians(de)) * 3600
            n = (c["dec"] - de) * 3600
            res.append((e, n))
        key = (f["obs_id"], det)
        if len(res) < 3:
            out[key] = {"n_stars": len(res), "usable": False}
            continue
        a = np.array(res)
        med = np.median(a, axis=0)
        mad = 1.4826 * np.median(np.abs(a - med), axis=0)
        out[key] = {"n_stars": len(res), "usable": True, "offset_E": float(med[0]), "offset_N": float(med[1]),
                    "scatter_E": float(mad[0]), "scatter_N": float(mad[1]), "err_E": float(1.2533 * mad[0] / math.sqrt(len(res))),
                    "err_N": float(1.2533 * mad[1] / math.sqrt(len(res))), "pix_arcsec": float(c["pix_arcsec"])}
    return out


# Assign an exposure to the earlier (0) or later (1) group of epochs.
def group_of(mjd):
    return 0 if mjd < 61000 else 1


def group_estimate(rows, shifts, keep):
    """Slope from the two group means alone: error from the scatter of each group (per exposure), no between-epoch jitter model."""
    pts = {0: [], 1: []}
    for r in rows:
        key = (r["obs_id"], r["detector"])
        if r["selected"] and key in keep:
            e, n = shifts.get(key, (0.0, 0.0)) if shifts else (0.0, 0.0)
            ra = r["ra"] - e / 3600 / math.cos(math.radians(r["dec"]))
            de = r["dec"] - n / 3600
            pts[group_of(r["mjd"])].append((r["mjd"], ra, de))
    ra0 = np.median([p[1] for g in pts.values() for p in g]); dec0 = np.median([p[2] for g in pts.values() for p in g])
    res = {}
    for name, idx, f in (("E", 1, math.cos(math.radians(dec0))), ("N", 2, 1.0)):
        m, s, t = [], [], []
        for g in (0, 1):
            v = np.array([(p[idx] - (ra0 if idx == 1 else dec0)) * f * 3600 for p in pts[g]])
            t.append(np.mean([p[0] for p in pts[g]]))
            m.append(v.mean())
            s.append(v.std(ddof=1) / math.sqrt(len(v)) if len(v) > 1 else float("nan"))
        dt = (t[1] - t[0]) / 365.25
        res[name] = {"mu": (m[1] - m[0]) / dt, "err": math.hypot(s[0], s[1]) / dt, "n": [len(pts[0]), len(pts[1])], "group_scatter_arcsec": [float(np.std([(p[idx] - (ra0 if idx == 1 else dec0)) * f * 3600 for p in pts[g]], ddof=1)) for g in (0, 1)]}
    return res


# Resample exposures within each group and return percentiles of the two-group proper motion.
def bootstrap(rows, shifts, keep, n=2000):
    rng = np.random.default_rng(SEED)
    sel = [r for r in rows if r["selected"] and (r["obs_id"], r["detector"]) in keep]
    groups = [[r for r in sel if group_of(r["mjd"]) == g] for g in (0, 1)]
    mus = []
    for _ in range(n):
        pick = [groups[g][i] for g in (0, 1) for i in rng.integers(0, len(groups[g]), len(groups[g]))]
        # build a resampled row list (duplicates allowed) and take the two-group-mean slope
        sub = [dict(r, selected=True) for r in pick]
        try:
            res = group_estimate(sub, shifts, {(r["obs_id"], r["detector"]) for r in sub})
        except Exception:
            continue
        mus.append((res["E"]["mu"], res["N"]["mu"]))
    a = np.array(mus)
    return {"n": len(a), "mu_E_16_50_84": [round(x, 3) for x in np.percentile(a[:, 0], [16, 50, 84])],
            "mu_N_16_50_84": [round(x, 3) for x in np.percentile(a[:, 1], [16, 50, 84])]}


def main():
    data, out_dir, check = v1_inputs.parse("Why epsilon Indi B differs from Gaia DR3: parallax, per-detector WCS offsets and the two-group geometry (EXPERIMENTAL).")
    D = data / "targets_d31"
    led = json.load(open(D / "ledger.json"))["files"]
    bad = [f["file"] for f in led if f["target"] == "epsilon_indi_B" and v1_inputs.sha256_file(D / "cutouts" / f["file"]) != f["sha256"]]
    if bad:
        sys.exit(f"{len(bad)} cutouts differ from the SHA-256 in the ledger, e.g. {bad[0]}")
    gaia = json.load(open(D / "gaia" / "gaia_cones.json"))["epsilon_indi_B"]["rows"]
    stored = json.loads((EVID / "proper_motion.json").read_text())["targets"]["eps_ind_b"]
    rows = stored["epochs"]
    off = field_offsets(D, led, gaia)
    usable_off = {k: v for k, v in off.items() if v["usable"]}
    sel_rows = [r for r in rows if r["selected"]]
    all10 = {(r["obs_id"], r["detector"]) for r in sel_rows}
    s4 = all10 & set(usable_off)          # epochs whose cutout has at least 3 isolated Gaia stars
    plx = {(r["obs_id"], r["detector"]): parallax_shift(r["mjd"], r["ra"], r["dec"]) for r in sel_rows}
    wcs = {k: (usable_off[k]["offset_E"], usable_off[k]["offset_N"]) for k in s4}
    both = {k: (plx[k][0] + wcs[k][0], plx[k][1] + wcs[k][1]) for k in s4}
    sets = {
        "stored": (None, all10), "parallax": (plx, all10),
        "stored_subset": (None, s4), "parallax_subset": ({k: plx[k] for k in s4}, s4),
        "wcs_offset_subset": (wcs, s4), "parallax_and_wcs_offset_subset": (both, s4),
    }
    variants = {k: summarize(refit(rows, sh, ks)) for k, (sh, ks) in sets.items()}
    two = {k: group_estimate(rows, sh, ks) for k, (sh, ks) in sets.items()}
    boot = {k: bootstrap(copy.deepcopy(rows), sh, ks) for k, (sh, ks) in sets.items()}
    loo = {}
    for obs in sorted({k[0] for k in all10}):
        k2 = {k for k in all10 if k[0] != obs}
        s = summarize(refit(rows, plx, k2))
        if "mu_E" in s:
            loo[obs] = {"mu_E": s["mu_E"], "mu_N": s["mu_N"], "diff_E_sigma": s["diff_E_sigma"], "diff_N_sigma": s["diff_N_sigma"]}
    offs = np.array([[v["offset_E"], v["offset_N"]] for v in usable_off.values()])
    errs = np.array([[v["err_E"], v["err_N"]] for v in usable_off.values()])
    off_summary = {"n_cutouts_with_offset": len(offs), "n_cutouts_total": len(off),
                   "median_abs_offset_arcsec": [round(float(np.median(np.abs(offs[:, 0]))), 3), round(float(np.median(np.abs(offs[:, 1]))), 3)],
                   "max_abs_offset_arcsec": [round(float(np.abs(offs[:, 0]).max()), 3), round(float(np.abs(offs[:, 1]).max()), 3)],
                   "chi2_of_offsets_about_zero": [round(float(((offs[:, 0] / errs[:, 0]) ** 2).sum()), 2), round(float(((offs[:, 1] / errs[:, 1]) ** 2).sum()), 2)],
                   "dof": len(offs), "note": "cutouts of detector 6 and most of detector 4 have fewer than 3 isolated Gaia stars of G <= 17.5, so no offset can be estimated there"}
    result = {
        "label": "EXPERIMENTAL",
        "question": "Does parallax, a per-detector WCS offset or the two-epoch-group geometry explain the roughly 3 sigma offset of the centroid proper motion of epsilon Indi B from Gaia DR3?",
        "method": __doc__.strip().split("\n\n")[0],
        "gaia_dr3": {"source_id": "6412596012146801152", "parallax_mas": PLX_MAS, "parallax_err_mas": PLX_ERR_MAS, **GAIA_PM,
                     "note": "read-only Gaia archive TAP query on 6 Dec 2026; the parallax is an independent quantity from the proper motion compared with"},
        "selection_fixed_before_running": {"gaia_star_g_max": G_MAX, "min_snr": MIN_SNR, "max_centroid_sigma_px": MAX_STAR_SIGMA_PX, "max_offset_px": MAX_OFFSET_PX,
                                            "isolation_arcsec": ISO_ARCSEC, "min_stars_per_cutout": 3},
        "epoch_sets": {"stored": "the 10 selected epochs of proper_motion.json", "subset": f"the {len(s4)} of them whose wide cutout gives a field-star offset"},
        "parallax_shift_arcsec_by_epoch": {f"{k[0]}|D{k[1]}": [round(v[0], 3), round(v[1], 3)] for k, v in sorted(plx.items())},
        "field_star_wcs_offsets_by_epoch": {f"{k[0]}|D{k[1]}": {kk: (round(vv, 3) if isinstance(vv, float) else vv) for kk, vv in v.items()} for k, v in sorted(off.items())},
        "field_star_offsets_summary": off_summary,
        "fits": variants, "two_group_means": {k: {a: {kk: (round(vv, 3) if isinstance(vv, float) else vv) for kk, vv in b.items()} for a, b in v.items()} for k, v in two.items()},
        "bootstrap_over_epochs_within_groups": boot, "leave_one_exposure_out_parallax_subtracted": loo,
    }
    log = out_dir / "eps_ind_systematics.json"
    log.write_text(json.dumps(result, indent=1) + "\n")
    # The stored evidence file wraps this log (same layout as the other v1.0 files); copy it into submission/evidence/ on purpose, never automatically.
    wrapper = {"name": "eps_ind_b_systematics", "label": "EXPERIMENTAL", "script": "scripts/eps_ind_systematics.py",
               "caveat": "Not blind (the cutouts were centred on the predicted position) and not independent of proper_motion.json, whose per-epoch centroids it refits. "
                         "The parallax is the Gaia DR3 value of the same source. Field-star offsets exist for only 6 of 10 wide cutouts.",
               "inputs": {"cutout_fits_sha256": {f"cutouts/{f['file']}": f["sha256"] for f in led if f["target"] == "epsilon_indi_B"},
                          "proper_motion_json_sha256": v1_inputs.sha256_file(EVID / "proper_motion.json")},
               "log_sha256": {"eps_ind_systematics.json": v1_inputs.sha256_file(log)}, "data": {"eps_ind_systematics": result}}
    (out_dir / "eps_ind_b_systematics.evidence.json").write_text(json.dumps(wrapper, indent=1) + "\n")
    print(json.dumps({"fits": variants, "two_group": result["two_group_means"], "boot": boot}, indent=1))
    if check:
        sys.exit(v1_inputs.compare_with_stored("eps_ind_b_systematics", "eps_ind_systematics", log))


if __name__ == "__main__":
    main()
