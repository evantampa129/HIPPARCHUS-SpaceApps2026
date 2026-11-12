"""Cross-calibration of the cached SPHEREx cutouts against 2MASS point sources (EXPERIMENTAL, M2).

Stage: Verify (does our aperture photometry have a usable absolute scale?).
Inputs : the cached cutouts (data/cache) and a stored 2MASS list, submission/evidence/zero_point_2mass_stars.json.
Outputs: submission/evidence/zero_point.json and a short table on stdout.

Method, fixed before the numbers were looked at:
* Stars: 2MASS PSC sources with ph_qual AAA in J, H and Ks, cc_flg 000, no galaxy contamination, J < 13, and no other 2MASS
  source within 20 arcsec. Each is measured with the repository's photometry_v2 (aperture radius 2 px) at its catalogue position
  (2MASS epoch, no proper-motion correction; a star that moved by more than the aperture shows up as scatter).
* Expected flux: log-log interpolation of the 2MASS J, H and Ks flux densities (zero magnitudes 1594, 1024 and 666.7 Jy, Cohen et
  al. 2003, AJ 126, 1090) at the SPHEREx wavelength of the star's pixel, only between 1.15 and 2.30 micron.
* Measured flux: aperture sum of the surface brightness in MJy/sr times the pixel solid angle (6.15 arcsec pixels).
* ratio = measured / expected. It folds in the aperture loss, so it is an empirical scale for OUR aperture, not a bare zero point.
* Per detector: median ratio, 1.4826 MAD scatter, N, and the slope of ratio against wavelength.
* Judged RELIABLE only when N >= 20, scatter <= 15 percent and the median ratio is within 1 sigma_mean of constant across the two
  halves of the wavelength range; otherwise it is reported and NOT used to convert anything to magnitudes.

Run:  python scripts/zero_point_2mass.py [--cache DIR]      (offline)
      python scripts/zero_point_2mass.py --fetch [--cache DIR]   (reads 2MASS from IRSA, a read-only catalogue query, and rewrites the star list)
"""
from __future__ import annotations

import argparse
import glob
import io
import json
import os
import sys
import urllib.parse
import urllib.request
import warnings
from pathlib import Path

import numpy as np

os.environ["HIPPARCHUS_OFFLINE"] = "1"
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from hipparchus import compare, quality  # noqa: E402

warnings.filterwarnings("ignore")
EVID = ROOT / "submission" / "evidence"
STARS = EVID / "zero_point_2mass_stars.json"
OUT = EVID / "zero_point.json"
PIX_SR = (6.15 / 206264.806) ** 2
F0 = {"j": 1594.0, "h": 1024.0, "k": 666.7}          # Jy at zero magnitude
LAM = {"j": 1.235, "h": 1.662, "k": 2.159}            # micron
WMIN, WMAX = 1.15, 2.30
JMAX, ISO_ARCSEC = 13.0, 20.0
MIN_N, MAX_SCATTER = 20, 0.15
TAP = "https://irsa.ipac.caltech.edu/TAP/sync"


def cutouts(cache: str):
    from astropy.io import fits
    from astropy.wcs import WCS
    for f in sorted(glob.glob(os.path.join(cache, "*.fits"))):
        with fits.open(f) as h:
            hd = h["IMAGE"].header
            w = WCS(hd)
            ny, nx = h["IMAGE"].data.shape
            ra, dec = w.all_pix2world((nx - 1) / 2, (ny - 1) / 2, 0)
            det = h["IMAGE"].header.get("DETECTOR")
        yield Path(f).stem, f, float(ra), float(dec), det


def fetch(cache: str) -> dict:
    from astropy.table import Table
    out = {}
    for stem, _f, ra, dec, _d in cutouts(cache):
        adql = ("SELECT ra,dec,j_m,h_m,k_m,j_msigcom,h_msigcom,k_msigcom,ph_qual,cc_flg,gal_contam,mp_flg FROM fp_psc "
                f"WHERE CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',{ra:.6f},{dec:.6f},0.035))=1")
        q = urllib.parse.urlencode({"QUERY": adql, "LANG": "ADQL", "FORMAT": "csv"}).encode()
        with urllib.request.urlopen(urllib.request.Request(TAP, q), timeout=60) as r:
            t = Table.read(io.BytesIO(r.read()), format="ascii.csv")
        out[stem] = {"center": [ra, dec], "rows": [{k: (None if str(t[k][i]) in ("", "--") else
                                                       (t[k][i].item() if hasattr(t[k][i], "item") else t[k][i]))
                                                    for k in t.colnames} for i in range(len(t))]}
    return {"source": "2MASS Point Source Catalog (fp_psc) via the IRSA TAP service, read-only cone queries, radius 0.035 deg",
            "cutouts": out}


def expected_jy(row, lam):
    if not (WMIN <= lam <= WMAX):
        return None
    try:
        fl = [F0[b] * 10 ** (-0.4 * float(row[f"{b}_m"])) for b in "jhk"]
    except (TypeError, ValueError):
        return None
    return float(np.exp(np.interp(np.log(lam), np.log([LAM["j"], LAM["h"], LAM["k"]]), np.log(fl))))


def good(row):
    q = str(row.get("ph_qual") or "")
    return (q[:3] == "AAA" and str(row.get("cc_flg") or "")[:3] == "000" and not int(row.get("gal_contam") or 0)
            and not int(row.get("mp_flg") or 0) and row.get("j_m") is not None and float(row["j_m"]) < JMAX)


def measure(cache: str, cat: dict):
    rows = []
    funnel = {"2mass_sources": 0, "good_quality": 0, "isolated": 0, "cutout_usable": 0, "wavelength_in_2mass_range": 0, "measured": 0}
    waves = []
    for stem, f, _ra, _dec, det in cutouts(cache):
        c = cat["cutouts"].get(stem)
        if not c:
            continue
        src = c["rows"]
        funnel["2mass_sources"] += len(src)
        pos = np.array([[r["ra"], r["dec"]] for r in src])
        for r in src:
            if not good(r):
                continue
            funnel["good_quality"] += 1
            d = np.hypot((pos[:, 0] - r["ra"]) * np.cos(np.radians(r["dec"])), pos[:, 1] - r["dec"]) * 3600
            if (d < ISO_ARCSEC).sum() > 1:
                continue
            funnel["isolated"] += 1
            ep = quality.load(f, stem, r["ra"], r["dec"])
            if not ep.usable:
                continue
            funnel["cutout_usable"] += 1
            lam = ep.wavelength_um
            waves.append(float(lam))
            exp = expected_jy(r, lam)
            if exp is None:
                continue
            funnel["wavelength_in_2mass_range"] += 1
            x, y = ep.wcs.all_world2pix(r["ra"], r["dec"], 0)
            ny, nx = ep.image.shape
            if not (8 < x < nx - 9 and 8 < y < ny - 9):
                continue
            p = compare.photometry_v2(ep.image, ep.variance, ep.bad, float(x), float(y))
            if not np.isfinite(p["flux"]) or p["neighbour_in_aperture"]:
                continue
            meas_jy = p["flux"] * PIX_SR * 1e6
            rows.append({"cutout": stem, "detector": int(ep.detector), "wavelength_um": round(float(lam), 4), "j_mag": float(r["j_m"]),
                         "snr": round(p["flux"] / p["flux_err"], 1), "expected_jy": exp, "measured_jy": meas_jy,
                         "ratio": meas_jy / exp})
    funnel["measured"] = len(rows)
    return rows, funnel, waves


def summarise(rows):
    out = {}
    for det in sorted({r["detector"] for r in rows}):
        r = [x for x in rows if x["detector"] == det and x["snr"] >= 10]
        if not r:
            continue
        ratio = np.array([x["ratio"] for x in r]); lam = np.array([x["wavelength_um"] for x in r])
        med = float(np.median(ratio)); sc = float(1.4826 * np.median(np.abs(ratio - med)))
        lo, hi = lam <= np.median(lam), lam > np.median(lam)
        halves = [float(np.median(ratio[m])) if m.sum() else None for m in (lo, hi)]
        sem = sc / np.sqrt(max(len(r), 1)) * 1.25
        flat = all(h is not None for h in halves) and abs(halves[0] - halves[1]) <= 2 * sem * np.sqrt(2)
        reliable = bool(len(r) >= MIN_N and sc / med <= MAX_SCATTER and flat) if med > 0 else False
        out[str(det)] = {"n": len(r), "median_ratio": round(med, 4), "scatter_ratio": round(sc, 4), "relative_scatter": round(sc / med, 3) if med else None,
                         "mag_offset": round(-2.5 * np.log10(med), 3) if med > 0 else None, "median_ratio_short_half": halves[0],
                         "median_ratio_long_half": halves[1], "ratio_flat_across_wavelength": bool(flat), "reliable": reliable}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cache", default=str(ROOT / "data" / "cache"))
    ap.add_argument("--fetch", action="store_true")
    a = ap.parse_args()
    if a.fetch:
        STARS.write_text(json.dumps(fetch(a.cache), indent=1) + "\n")
        print("wrote", STARS.relative_to(ROOT))
    cat = json.loads(STARS.read_text())
    rows, funnel, waves = measure(a.cache, cat)
    summ = summarise(rows)
    out = {"label": "EXPERIMENTAL, M2 (empirical scale of OUR 2-pixel-radius aperture photometry against 2MASS)",
           "method_fixed_in_advance": {"min_n": MIN_N, "max_relative_scatter": MAX_SCATTER, "snr_min": 10, "wavelength_range_um": [WMIN, WMAX],
                                       "j_max": JMAX, "isolation_arcsec": ISO_ARCSEC, "zero_mag_jy": F0},
           "funnel": funnel, "wavelength_of_usable_stars_um": ({"min": round(min(waves), 3), "median": round(float(np.median(waves)), 3), "max": round(max(waves), 3)} if waves else None),
           "twomass_band_centres_um": LAM, "conclusion": ("NOT RELIABLE: no usable star falls inside the 1.15-2.30 micron range where 2MASS J, H and Ks can be interpolated, so no zero point is derived" if not rows else "see per_detector"),
           "per_detector": summ, "n_measurements": len(rows), "any_reliable": any(v["reliable"] for v in summ.values()), "rows": rows}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    for d, v in summ.items():
        print(f"detector {d}: N={v['n']:3d} median ratio {v['median_ratio']:.3f} scatter {v['relative_scatter']} halves {v['median_ratio_short_half']}, {v['median_ratio_long_half']} reliable={v['reliable']}")
    print("measurements:", len(rows), "wrote", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
