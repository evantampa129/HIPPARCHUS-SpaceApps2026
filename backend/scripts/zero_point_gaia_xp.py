"""Cross-calibration of the cached SPHEREx cutouts against Gaia DR3 XP synthetic photometry (EXPERIMENTAL, M2).

Stage: Verify (does our aperture photometry have a usable absolute scale at 0.75-0.90 micron, where 2MASS cannot reach?).
Inputs : the cached cutouts (data/cache) and a stored Gaia list, submission/evidence/zero_point_gaia_xp_stars.json
         (Gaia DR3 catalogue rows and the XP sampled mean spectra, read-only catalogue queries, no image is downloaded).
Outputs: submission/evidence/zero_point_gaia_xp.json and a short table on stdout.

Method, fixed before the numbers were looked at (the reliability rule is the one of zero_point_2mass.py):
* Stars: Gaia DR3 sources with G <= 17, an XP sampled spectrum, not flagged VARIABLE, and no other Gaia source with G < 20.5 within
  20 arcsec. Each is measured with photometry_v2 (aperture radius 2 px) at its catalogue position moved to the epoch with its
  Gaia proper motion.
* Expected flux: the XP sampled mean spectrum (336-1020 nm, 2 nm steps) averaged over the exposure's channel
  (wavelength at the star's pixel +/- half the channel width, top hat), converted to a flux density in Jy.
* Measured flux: aperture sum of the surface brightness in MJy/sr times the pixel solid angle (6.15 arcsec pixels).
* Only epochs whose wavelength at the star lies in 0.75-0.90 micron are used; only stars with S/N >= 10.
* ratio = measured / expected. It folds in the aperture loss, so it is an empirical scale for OUR aperture, not a bare zero point.
* Per detector: median ratio, 1.4826 MAD scatter, N, ratio in the two halves of the wavelength range.
* Judged RELIABLE only when N >= 20, scatter <= 15 percent and the two halves agree (the 2MASS rule); otherwise it is reported and
  NOT used to convert anything to magnitudes.

Run:  python scripts/zero_point_gaia_xp.py [--cache DIR]               (offline)
      python scripts/zero_point_gaia_xp.py --fetch [--cache DIR]       (read-only Gaia archive queries; rewrites the star list)
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys
import urllib.parse
import urllib.request
import warnings
import zipfile
from pathlib import Path

import numpy as np

os.environ["HIPPARCHUS_OFFLINE"] = "1"
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from hipparchus import compare, quality  # noqa: E402
import zero_point_2mass as zp  # noqa: E402  (same cutout iterator, solid angle and reliability rule)

warnings.filterwarnings("ignore")
EVID = ROOT / "submission" / "evidence"
STARS = EVID / "zero_point_gaia_xp_stars.json"
OUT = EVID / "zero_point_gaia_xp.json"
TAP = "https://gea.esac.esa.int/tap-server/tap/sync"
DATA = "https://gea.esac.esa.int/data-server/data"
C_LIGHT = 2.99792458e8
GMAX_XP, GMAX_NEIGHBOUR, ISO_ARCSEC = 17.0, 20.5, 20.0
WMIN, WMAX = 0.75, 0.90
CONTRAST_MAG = 3.0                # exploratory variant: neighbours fainter than the star by more than this add < 6 percent
REF_EPOCH_MJD = 57388.0          # Gaia DR3 reference epoch 2016.0


def _post(url, params, timeout=120):
    return urllib.request.urlopen(urllib.request.Request(url, urllib.parse.urlencode(params).encode()), timeout=timeout).read()


def fetch(cache: str) -> dict:
    centres = {}
    for _stem, _f, ra, dec, _d in zp.cutouts(cache):
        centres[(round(ra, 3), round(dec, 3))] = (ra, dec)
    fields, ids = [], []
    for ra, dec in centres.values():
        adql = ("SELECT source_id,ra,dec,pmra,pmdec,parallax,phot_g_mean_mag,bp_rp,phot_variable_flag,has_xp_sampled FROM gaiadr3.gaia_source "
                f"WHERE CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',{ra:.6f},{dec:.6f},0.035))=1 AND phot_g_mean_mag<{GMAX_NEIGHBOUR}")
        raw = _post(TAP, {"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "QUERY": adql}).decode()
        rows = list(csv.DictReader(io.StringIO(raw)))
        for r in rows:
            for k in ("ra", "dec", "pmra", "pmdec", "parallax", "phot_g_mean_mag", "bp_rp"):
                r[k] = float(r[k]) if r[k] not in ("", None) else None
            r["has_xp_sampled"] = r["has_xp_sampled"].lower() == "true"
        fields.append({"center": [ra, dec], "rows": rows})
        ids += [r["source_id"] for r in rows if r["has_xp_sampled"] and r["phot_g_mean_mag"] is not None and r["phot_g_mean_mag"] <= GMAX_XP
                and r["phot_variable_flag"] != "VARIABLE"]
    ids = sorted(set(ids))
    xp, grid = {}, None
    for i in range(0, len(ids), 40):
        b = _post(DATA, {"RETRIEVAL_TYPE": "XP_SAMPLED", "ID": ",".join(ids[i:i + 40]), "FORMAT": "csv",
                         "DATA_STRUCTURE": "DATAMODEL_STANDARD", "RELEASE": "Gaia DR3"}, timeout=300)
        if b[:2] == b"PK":
            z = zipfile.ZipFile(io.BytesIO(b))
            files = [z.read(n).decode() for n in z.namelist()]
        else:
            files = [b.decode()]
        for t in files:
            rr = list(csv.DictReader(io.StringIO(t)))
            if not rr:
                continue
            w = [float(r["wavelength"]) for r in rr]
            grid = grid or w
            xp[rr[0]["source_id"]] = [float(r["flux"]) for r in rr]
    return {"source": "Gaia DR3 (gaiadr3.gaia_source via the Gaia archive TAP service; XP sampled mean spectra via the Gaia archive data server), "
                      "read-only queries, radius 0.035 deg around each cutout centre; no image data",
            "units": {"xp_flux": "W m-2 nm-1", "wavelength": "nm"}, "wavelength_nm": grid,
            "fields": fields, "xp_flux": {k: [float(f"{x:.5g}") for x in v] for k, v in xp.items()}}


def expected_jy(xp_flux, grid_nm, lam_um, bw_um):
    """Mean XP flux over the channel, as a flux density in Jy at the channel centre (None when the channel leaves the XP range)."""
    lo, hi = (lam_um - bw_um / 2) * 1000, (lam_um + bw_um / 2) * 1000
    g = np.asarray(grid_nm)
    if lo < g[0] or hi > g[-1]:
        return None
    m = (g >= lo) & (g <= hi)
    if m.sum() < 2:
        return None
    flam = float(np.mean(np.asarray(xp_flux)[m]))                     # W m-2 nm-1
    lam_m = lam_um * 1e-6
    return flam * 1e9 * lam_m ** 2 / C_LIGHT * 1e26                    # W m-3 -> W m-2 Hz-1 -> Jy


def measure(cache: str, cat: dict, mode: str = "strict"):
    rows = []
    funnel = {"gaia_sources": 0, "xp_G17_not_variable": 0, "isolated": 0, "cutout_usable": 0, "wavelength_0.75_0.90": 0, "measured": 0, "snr_ge_10": 0}
    waves = []
    grid = cat["wavelength_nm"]
    fields = [(np.array(f["center"]), f["rows"]) for f in cat["fields"]]
    seen_isolated = set()
    by_det = {}
    for stem, f, ra0, dec0, _det in zp.cutouts(cache):
        field = min(fields, key=lambda c: np.hypot(c[0][0] - ra0, c[0][1] - dec0))[1]
        pos = np.array([[r["ra"], r["dec"]] for r in field])
        for r in field:
            if not (r["has_xp_sampled"] and r["phot_g_mean_mag"] <= GMAX_XP and r["phot_variable_flag"] != "VARIABLE" and r["source_id"] in cat["xp_flux"]):
                continue
            d = np.hypot((pos[:, 0] - r["ra"]) * np.cos(np.radians(r["dec"])), pos[:, 1] - r["dec"]) * 3600
            by_det.setdefault(str(_det), {"xp_stars": set(), "isolated": set()})["xp_stars"].add(r["source_id"])
            if mode == "strict":
                if (d < ISO_ARCSEC).sum() > 1:
                    continue
            else:      # contrast: a neighbour within 20 arcsec counts only when it is within CONTRAST_MAG of the star
                near = (d < ISO_ARCSEC) & (d > 0.05)
                gs = np.array([x["phot_g_mean_mag"] for x in field])
                if (near & (gs < r["phot_g_mean_mag"] + CONTRAST_MAG)).any():
                    continue
            seen_isolated.add(r["source_id"])
            by_det[str(_det)]["isolated"].add(r["source_id"])
            ep = quality.load(f, stem, r["ra"], r["dec"])
            if not ep.usable:
                continue
            funnel["cutout_usable"] += 1
            lam = float(ep.wavelength_um)
            waves.append(lam)
            if not (WMIN <= lam <= WMAX):
                continue
            funnel["wavelength_0.75_0.90"] += 1
            dt_yr = (ep.mjd - REF_EPOCH_MJD) / 365.25
            ra = r["ra"] + (r["pmra"] or 0.0) * dt_yr / 3.6e6 / np.cos(np.radians(r["dec"]))
            dec = r["dec"] + (r["pmdec"] or 0.0) * dt_yr / 3.6e6
            exp = expected_jy(cat["xp_flux"][r["source_id"]], grid, lam, float(ep.bandwidth_um))
            if exp is None:
                continue
            x, y = ep.wcs.all_world2pix(ra, dec, 0)
            ny, nx = ep.image.shape
            if not (8 < x < nx - 9 and 8 < y < ny - 9):
                continue
            p = compare.photometry_v2(ep.image, ep.variance, ep.bad, float(x), float(y))
            if not np.isfinite(p["flux"]) or p["neighbour_in_aperture"]:
                continue
            meas = p["flux"] * zp.PIX_SR * 1e6
            rows.append({"cutout": stem, "source_id": r["source_id"], "detector": int(ep.detector), "wavelength_um": round(lam, 4), "g_mag": r["phot_g_mean_mag"],
                         "snr": round(p["flux"] / p["flux_err"], 1), "expected_jy": exp, "measured_jy": meas, "ratio": meas / exp})
    funnel["distinct_stars_by_detector"] = {k: {"xp_G17_not_variable": len(v["xp_stars"]), "isolated": len(v["isolated"])} for k, v in sorted(by_det.items())}
    funnel["gaia_sources"] = sum(len(c[1]) for c in fields)
    funnel["xp_G17_not_variable"] = sum(1 for c in fields for r in c[1] if r["has_xp_sampled"] and r["phot_g_mean_mag"] <= GMAX_XP and r["phot_variable_flag"] != "VARIABLE")
    funnel["isolated"] = len(seen_isolated)
    funnel["measured"] = len(rows)
    funnel["snr_ge_10"] = sum(1 for r in rows if r["snr"] >= 10)
    return rows, funnel, waves


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cache", default=str(ROOT / "data" / "cache"))
    ap.add_argument("--fetch", action="store_true")
    a = ap.parse_args()
    if a.fetch:
        STARS.write_text(json.dumps(fetch(a.cache), separators=(",", ":")) + "\n")
        print("wrote", STARS.relative_to(ROOT))
    cat = json.loads(STARS.read_text())
    rows, funnel, waves = measure(a.cache, cat)
    summ = zp.summarise(rows)
    rows2, funnel2, waves2 = measure(a.cache, cat, "contrast")
    summ2 = zp.summarise(rows2)
    per_star = {}
    for r in rows:
        if r["snr"] >= 10:
            per_star.setdefault(r["source_id"], []).append(r["ratio"])
    reliable = any(v["reliable"] for v in summ.values())
    out = {"label": "EXPERIMENTAL, M2 (empirical scale of OUR 2-pixel-radius aperture photometry against Gaia DR3 XP synthetic photometry, 0.75-0.90 micron)",
           "method_fixed_in_advance": {"min_n": zp.MIN_N, "max_relative_scatter": zp.MAX_SCATTER, "snr_min": 10, "wavelength_range_um": [WMIN, WMAX],
                                       "g_max": GMAX_XP, "isolation_arcsec": ISO_ARCSEC, "isolation_g_limit": GMAX_NEIGHBOUR,
                                       "expected_flux": "mean of the XP sampled mean spectrum over the channel (top hat), at the channel centre"},
           "funnel": funnel, "wavelength_of_usable_stars_um": ({"min": round(min(waves), 3), "median": round(float(np.median(waves)), 3), "max": round(max(waves), 3)} if waves else None),
           "n_stars_measured": len(per_star),
           "per_detector": summ, "n_measurements": len(rows), "any_reliable": bool(reliable), "rows": rows,
           "exploratory_variant_added_after_the_first_run": {
               "status": "EXPLORATORY: the strict 20 arcsec rule above left one isolated star, so this variant relaxes isolation to a contrast rule; it was not fixed in advance",
               "isolation": f"a Gaia source within {ISO_ARCSEC} arcsec counts only if it is brighter than the star's G + {CONTRAST_MAG}",
               "funnel": funnel2, "n_stars_measured": len({r["source_id"] for r in rows2 if r["snr"] >= 10}),
               "wavelength_of_usable_stars_um": ({"min": round(min(waves2), 3), "median": round(float(np.median(waves2)), 3), "max": round(max(waves2), 3)} if waves2 else None),
               "per_detector": summ2, "n_measurements": len(rows2), "any_reliable": any(v["reliable"] for v in summ2.values()), "rows": rows2}}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print("funnel", funnel)
    for d, v in summ.items():
        print(f"detector {d}: N={v['n']:3d} stars={len(per_star)} median ratio {v['median_ratio']:.3f} scatter {v['relative_scatter']} "
              f"halves {v['median_ratio_short_half']}, {v['median_ratio_long_half']} flat={v['ratio_flat_across_wavelength']} reliable={v['reliable']}")
    print("measurements:", len(rows), "wrote", OUT.relative_to(ROOT))
    print("EXPLORATORY contrast-isolation variant:", funnel2)
    for d, v in summ2.items():
        print(f"  detector {d}: N={v['n']:3d} median ratio {v['median_ratio']:.3f} scatter {v['relative_scatter']} mag offset {v['mag_offset']} "
              f"halves {v['median_ratio_short_half']}, {v['median_ratio_long_half']} flat={v['ratio_flat_across_wavelength']} reliable={v['reliable']}")


if __name__ == "__main__":
    main()
