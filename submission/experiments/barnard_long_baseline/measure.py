# Written mostly by an AI coding assistant (Anthropic Claude).
"""Barnard's Star over 70 years (EXPERIMENTAL): positions in old and new surveys, by the rules of PREREGISTRATION.txt.

  python measure.py pictures <dir>   one PNG of every usable picture, to pick the brightest spot by eye
  python measure.py fit              reads seeds.json (the spots picked by eye) and writes results.json

The pictures are the original FITS files already kept under data/cache/motion by backend/scripts/make_motion_films.py.
The numbers below the protocol leaves open (radii, brightness range of the reference stars) were set here before the first measurement.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import sys
import warnings
from pathlib import Path

import httpx
import numpy as np
from astropy.coordinates import get_body_barycentric, solar_system_ephemeris
from astropy.io import fits
from astropy.time import Time
from astropy.wcs import WCS
from scipy.ndimage import map_coordinates
from scipy.optimize import minimize

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import make_motion_films as films  # noqa: E402

FILM = films.FILMS["barnard"]
_target = next(csv.DictReader(io.StringIO((HERE / "gaia_target.csv").read_text())))          # the Gaia DR3 row of the star, as downloaded
GAIA = {"ra2016": float(_target["ra"]), "dec2016": float(_target["dec"]), "pmra": float(_target["pmra"]), "pmdec": float(_target["pmdec"]),
        "pmra_error": float(_target["pmra_error"]), "pmdec_error": float(_target["pmdec_error"]), "parallax": float(_target["parallax"]), "rv": float(_target["radial_velocity"])}
# Outer radii (arcsec) of the three symmetry searches, and the Gaia G range of the reference stars (not saturated, still seen), per survey.
RADII = {"DSS": (12.0, 18.0, 24.0), "2MASS": (7.0, 10.0, 13.0), "WISE": (12.0, 17.0, 22.0), "SPHEREx": (14.0, 19.0, 24.0)}
RANGE = {"DSS": (12.5, 16.5), "2MASS": (11.5, 16.0), "WISE": (9.5, 14.0), "SPHEREx": (8.5, 13.0)}
MOST_REFERENCES = 80


def tan(ra, dec):
    """East and north (arcsec) from the field centre."""
    r = math.pi / 180
    ra, dec, ra0, dec0 = np.asarray(ra) * r, np.asarray(dec) * r, FILM["ra"] * r, FILM["dec"] * r
    c = np.sin(dec0) * np.sin(dec) + np.cos(dec0) * np.cos(dec) * np.cos(ra - ra0)
    return (np.cos(dec) * np.sin(ra - ra0) / c / r * 3600,
            (np.cos(dec0) * np.sin(dec) - np.sin(dec0) * np.cos(dec) * np.cos(ra - ra0)) / c / r * 3600)


def year(day: str) -> float:
    return 2000.0 + (Time(day + "T06:00:00").jd - 2451545.0) / 365.25


# ---------------------------------------------------------------- the pictures

def one(path: Path, date_key: str) -> tuple[np.ndarray, WCS, str]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with fits.open(path) as h:
            header, data = h[0].header, h[0].data.astype(float)
        day = str(header[date_key])[:10]
        if len(day) == 6:
            day = f"{'19' if day[0] > '5' else '20'}{day[:2]}-{day[2:4]}-{day[4:]}"
        return data, WCS(header), day


def grid_wcs(scale_arcsec: float) -> tuple[WCS, tuple]:
    n = int(FILM["fov"] * 60 / scale_arcsec) + 1
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [FILM["ra"], FILM["dec"]]
    w.wcs.crpix = [(n + 1) / 2, (n + 1) / 2]
    w.wcs.cdelt = [-scale_arcsec / 3600, scale_arcsec / 3600]
    yy, xx = np.mgrid[0:n, 0:n]
    return w, w.all_pix2world(xx, yy, 0)


def pictures() -> list[dict]:
    """Every picture of the study: DSS and 2MASS on their own pixels, one median per WISE and SPHEREx visit on a grid of about their pixel size."""
    built = json.loads((ROOT / "frontend" / "public" / "motion" / "barnard.sources.json").read_text())
    out = []
    for key, name in (("poss1_red", "DSS POSS-I"), ("poss2ukstu_red", "DSS POSS-II")):
        data, w, day = one(films.STORE / f"barnard_{key}.fits", "DATE-OBS")
        out.append({"name": name, "survey": "DSS", "date": day, "image": data, "wcs": w})
    night = {s["url"] for s in built if s["survey"] == "2MASS"}
    w, sky = grid_wcs(1.0)
    tiles, day = [], None
    for url in sorted(night):
        data, wt, day = one(films.STORE / f"barnard_2mass_{hashlib.sha256(url.encode()).hexdigest()[:10]}.fits", "ORDATE")
        tiles.append(films.sample(data, wt, sky))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        out.append({"name": "2MASS J", "survey": "2MASS", "date": day, "image": np.nanmedian(np.stack(tiles), axis=0), "wcs": w})
    out += wise_pictures() + spherex_pictures()
    return out


def wise_pictures() -> list[dict]:
    """The first visit of each year, up to 12 exposures of it (the dates are those of the exposure headers)."""
    frames = []
    for (table,) in films.WISE_SETS:
        url = f"https://irsa.ipac.caltech.edu/ibe/search/{table}?POS={FILM['ra']},{FILM['dec']}&columns=scan_id,frame_num,mjd_obs,band,qual_frame&where=band=2&ct=csv"
        for r in csv.DictReader(io.StringIO(httpx.get(url, headers=films.AGENT, timeout=180).raise_for_status().text)):
            if float(r["qual_frame"] or 0) > 0:
                frames.append((float(r["mjd_obs"]), table, r["scan_id"], int(r["frame_num"])))
    frames.sort()
    visits: list[list] = []
    for f in frames:
        if visits and f[0] - visits[-1][-1][0] <= 20:
            visits[-1].append(f)
        else:
            visits.append([f])
    first: dict[int, list] = {}
    for v in visits:
        y = Time(v[0][0], format="mjd").datetime.year
        if len(v) >= 4:
            first.setdefault(y, v)
    w, sky = grid_wcs(2.75)
    out = []
    for y, visit in sorted(first.items()):
        chosen = visit[:: max(1, len(visit) // 12)][:12]
        stack, days = [], []
        for _, table, scan, num in chosen:
            link = (f"https://irsa.ipac.caltech.edu/ibe/data/{table}/{scan[-2:]}/{scan}/{num:03d}/{scan}{num:03d}-w2-int-1b.fits"
                    f"?center={FILM['ra']},{FILM['dec']}&size={FILM['fov'] * 1.45:.2f}arcmin&gzip=false")
            path, _ = films.fetch(link, f"barnard_wise_{scan}{num:03d}.fits")
            data, wt, day = one(path, "DATE_OBS")
            stack.append(films.sample(data, wt, sky))
            days.append(day)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            out.append({"name": f"WISE {y}", "survey": "WISE", "date": sorted(days)[len(days) // 2], "image": np.nanmedian(np.stack(stack), axis=0), "wcs": w})
    return out


def spherex_pictures() -> list[dict]:
    found = films.archive.query(FILM["ra"], FILM["dec"])
    obs = [films.archive.Observation(**{k: v for k, v in o.items() if k not in ("mjd_mid", "utc_mid")}) for o in found["observations"] if o["detector"] == "SPHEREx-D3"]
    visits: list[list] = []
    for o in sorted(obs, key=lambda o: o.mjd_start):
        if visits and o.mjd_start - visits[-1][-1].mjd_start <= 20:
            visits[-1].append(o)
        else:
            visits.append([o])
    w, sky = grid_wcs(6.15)
    size = round(FILM["fov"] / 60.0 * 1.45, 3)
    out = []
    for visit in visits:
        stack, days = [], []
        for o in visit[:: max(1, len(visit) // 4)][:4]:
            try:
                got = films.cutouts.fetch(o.access_url, FILM["ra"], FILM["dec"], size=size)
                e = films.quality.load(got["path"], o.obs_id, FILM["ra"], FILM["dec"])
            except (RuntimeError, ValueError, KeyError):
                continue
            stack.append(films.sample(np.asarray(e.image, float), e.wcs, sky))
            days.append(e.date_obs[:10])
        if stack:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                out.append({"name": f"SPHEREx {sorted(days)[0]}", "survey": "SPHEREx", "date": sorted(days)[len(days) // 2], "image": np.nanmedian(np.stack(stack), axis=0), "wcs": w})
    return out


# ---------------------------------------------------------------- the centre of 180-degree symmetry

def centre(image: np.ndarray, x0: float, y0: float, radius: float, reach: float) -> tuple[float, float] | None:
    """The point near (x0, y0) about which the picture within `radius` pixels, turned half a turn, differs least from itself."""
    r = int(math.ceil(radius))
    dy, dx = np.mgrid[-r:r + 1, -r:r + 1]
    keep = (dx ** 2 + dy ** 2 <= radius ** 2) & ((dy > 0) | ((dy == 0) & (dx > 0)))     # each pair once
    dx, dy = dx[keep].astype(float), dy[keep].astype(float)
    pad = int(radius + reach) + 3
    ix, iy = int(round(x0)), int(round(y0))
    if ix - pad < 0 or iy - pad < 0 or ix + pad >= image.shape[1] or iy + pad >= image.shape[0]:
        return None
    cut = image[iy - pad:iy + pad + 1, ix - pad:ix + pad + 1]
    good = np.isfinite(cut)
    if good.mean() < 0.6:
        return None
    cut = np.where(good, cut - np.nanmedian(cut), 0.0)
    flag = good.astype(float)

    def differ(c):
        cx, cy = c[0] - ix + pad, c[1] - iy + pad
        if math.hypot(c[0] - x0, c[1] - y0) > reach:
            return 1e30
        a = np.array([cy + dy, cx + dx])
        b = np.array([cy - dy, cx - dx])
        va, vb = map_coordinates(cut, a, order=3, mode="nearest"), map_coordinates(cut, b, order=3, mode="nearest")
        ok = (map_coordinates(flag, a, order=1) > 0.99) & (map_coordinates(flag, b, order=1) > 0.99)
        if ok.sum() < 0.5 * len(dx):
            return 1e30
        total = np.sum((va[ok] - va[ok].mean()) ** 2 + (vb[ok] - vb[ok].mean()) ** 2)
        return float(np.sum((va[ok] - vb[ok]) ** 2) / total) if total > 0 else 1e30          # relative, so that empty sky does not win

    steps = np.arange(-reach, reach + 0.01, max(0.5, reach / 8))
    start = min(((x0 + i, y0 + j) for i in steps for j in steps), key=differ)
    best = minimize(differ, start, method="Nelder-Mead", options={"xatol": 0.005, "fatol": 1e-9, "maxiter": 600, "initial_simplex": [start, (start[0] + 0.5, start[1]), (start[0], start[1] + 0.5)]})
    return (float(best.x[0]), float(best.x[1])) if best.fun < 1e29 else None


def scale_of(w: WCS, x: float, y: float) -> float:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        a = np.array(tan(*w.all_pix2world([x, x + 1], [y, y], 0)))
    return float(math.hypot(a[0][1] - a[0][0], a[1][1] - a[1][0]))


def measure(p: dict, x: float, y: float, reach_arcsec: float):
    """East and north (arcsec) of the centre at three radii, and the pixel size there; None when a radius fails."""
    px = scale_of(p["wcs"], x, y)
    found = []
    for radius in RADII[p["survey"]]:
        c = centre(p["image"], x, y, max(3.0, radius / px), max(2.0, reach_arcsec / px))
        if c is None:
            return None
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            found.append(np.array(tan(*p["wcs"].all_pix2world(c[0], c[1], 0))))
    return np.array(found), px


# ---------------------------------------------------------------- reference stars

def gaia_stars() -> list[dict]:
    kept = HERE / "gaia_references.csv"
    if not kept.exists():
        query = ("SELECT source_id, ra, dec, pmra, pmdec, phot_g_mean_mag FROM gaiadr3.gaia_source WHERE 1=CONTAINS(POINT('ICRS', ra, dec), "
                 f"CIRCLE('ICRS', {FILM['ra']}, {FILM['dec']}, 0.22)) AND phot_g_mean_mag < 17.5 AND pmra IS NOT NULL")
        r = httpx.post("https://gea.esac.esa.int/tap-server/tap/sync", data={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "QUERY": query},
                       headers=films.AGENT, timeout=300, follow_redirects=True)
        r.raise_for_status()
        kept.write_text(r.text)
    return [{k: float(v) for k, v in row.items() if k != "source_id"} for row in csv.DictReader(io.StringIO(kept.read_text()))]


def references(p: dict, stars: list[dict]) -> tuple[np.ndarray, np.ndarray]:
    """(measured, Gaia) east-north pairs: isolated stars of the survey's brightness range, at least 1 arcmin from the target, moved to the picture's date."""
    t = year(p["date"])
    ra = np.array([s["ra"] + s["pmra"] * (t - 2016) / 3.6e6 / math.cos(math.radians(s["dec"])) for s in stars])
    dec = np.array([s["dec"] + s["pmdec"] * (t - 2016) / 3.6e6 for s in stars])
    g = np.array([s["phot_g_mean_mag"] for s in stars])
    e, n = tan(ra, dec)
    target = tan(GAIA["ra2016"] + GAIA["pmra"] * (t - 2016) / 3.6e6 / math.cos(math.radians(GAIA["dec2016"])), GAIA["dec2016"] + GAIA["pmdec"] * (t - 2016) / 3.6e6)
    low, high = RANGE[p["survey"]]
    alone = RADII[p["survey"]][2]
    have, want = [], []
    half = FILM["fov"] * 30 - alone - 10
    for i in np.argsort(g):
        if not (low <= g[i] <= high) or abs(e[i]) > half or abs(n[i]) > half or math.hypot(e[i] - target[0], n[i] - target[1]) < 60:
            continue
        near = np.hypot(e - e[i], n - n[i]) < alone
        near[i] = False
        if np.any(g[near] < g[i] + 2.5):
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            x, y = p["wcs"].all_world2pix(ra[i], dec[i], 0, quiet=True)
        got = measure(p, float(x), float(y), 4.0)
        if got is None:
            continue
        have.append(np.median(got[0], axis=0))
        want.append((e[i], n[i]))
        if len(have) == MOST_REFERENCES:
            break
    return np.array(have), np.array(want)


def align(have: np.ndarray, want: np.ndarray):
    """Six-term linear correction measured -> Gaia with one 3-sigma clipping pass: (terms, rms east, rms north, stars used)."""
    design = np.column_stack([np.ones(len(have)), have])
    use = np.ones(len(have), bool)
    for _ in range(2):
        terms, *_ = np.linalg.lstsq(design[use], want[use], rcond=None)
        rest = want - design @ terms
        rms = np.sqrt(np.mean(rest[use] ** 2, axis=0))
        if _ == 0:
            use = np.all(np.abs(rest) <= 3 * rms, axis=1)
    return terms, float(rms[0]), float(rms[1]), int(use.sum())


# ---------------------------------------------------------------- the fit

def parallax_offset(day: str, ra: float, dec: float) -> tuple[float, float]:
    with solar_system_ephemeris.set("builtin"):
        x, y, z = get_body_barycentric("earth", Time(day + "T06:00:00")).xyz.to_value("au")
    a, d = math.radians(ra), math.radians(dec)
    p = GAIA["parallax"] / 1000
    return (p * (x * math.sin(a) - y * math.cos(a)), p * (x * math.cos(a) * math.sin(d) + y * math.sin(a) * math.sin(d) - z * math.cos(d)))


def line(t: np.ndarray, v: np.ndarray, s: np.ndarray) -> tuple[float, float, float, float]:
    """Weighted straight line: value at 2016, motion, its standard error (scaled up when chi-square says so), reduced chi-square."""
    a = np.column_stack([np.ones(len(t)), t - 2016.0]) / s[:, None]
    cov = np.linalg.inv(a.T @ a)
    fit = cov @ a.T @ (v / s)
    red = float(np.sum((v / s - a @ fit) ** 2) / max(1, len(t) - 2))
    return float(fit[0]), float(fit[1]), float(math.sqrt(cov[1, 1] * max(1.0, red))), red


def fit() -> None:
    seeds = json.loads((HERE / "seeds.json").read_text())
    stars = gaia_stars()
    rows, left_out = [], []
    for p in pictures():
        seed = seeds.get(p["name"])
        if not seed:
            left_out.append({"picture": p["name"], "why": "no spot could be picked by eye"})
            continue
        got = measure(p, *seed, reach_arcsec=8.0)
        if got is None:
            left_out.append({"picture": p["name"], "why": "no centre of symmetry (edge or missing pixels)"})
            continue
        have, want = references(p, stars)
        if len(have) < 8:
            left_out.append({"picture": p["name"], "why": f"only {len(have)} reference stars"})
            continue
        terms, rms_e, rms_n, used = align(have, want)
        if used < 8:
            left_out.append({"picture": p["name"], "why": f"only {used} reference stars after clipping"})
            continue
        centres, px = got
        at = np.median(centres, axis=0)
        spread = np.maximum(np.std(centres, axis=0, ddof=1), 0.1 * px)
        e, n = np.array([1.0, at[0], at[1]]) @ terms
        t = year(p["date"])
        ra = GAIA["ra2016"] + GAIA["pmra"] * (t - 2016) / 3.6e6 / math.cos(math.radians(GAIA["dec2016"]))       # the parallax factor only needs the place roughly
        dec = GAIA["dec2016"] + GAIA["pmdec"] * (t - 2016) / 3.6e6
        pe, pn = parallax_offset(p["date"], ra, dec)
        mu = math.hypot(GAIA["pmra"], GAIA["pmdec"]) / 1000
        grow = -2.05e-6 * GAIA["rv"] * GAIA["parallax"] / 1000          # fraction of the motion gained per year (perspective acceleration)
        ae, an = grow * GAIA["pmra"] / 1000, grow * GAIA["pmdec"] / 1000
        rows.append({"picture": p["name"], "survey": p["survey"], "date": p["date"], "year": round(t, 3),
                     "east": float(e - pe - 0.5 * ae * (t - 2016) ** 2), "north": float(n - pn - 0.5 * an * (t - 2016) ** 2),
                     "sigma_east": float(math.hypot(rms_e, spread[0])), "sigma_north": float(math.hypot(rms_n, spread[1])),
                     "reference_stars": used, "alignment_rms": [round(rms_e, 3), round(rms_n, 3)], "centre_spread": [round(float(x), 3) for x in spread]})
        print(rows[-1]["picture"], rows[-1]["date"], f"E {rows[-1]['east']:.2f} N {rows[-1]['north']:.2f} +/- {rows[-1]['sigma_east']:.2f} {rows[-1]['sigma_north']:.2f} ({used} stars)", flush=True)
    t = np.array([r["year"] for r in rows])
    out = {"label": "EXPERIMENTAL", "protocol": "PREREGISTRATION.txt", "pictures": rows, "left_out": left_out,
           "gaia_dr3": {"east": GAIA["pmra"] / 1000, "north": GAIA["pmdec"] / 1000, "sigma_east": GAIA["pmra_error"] / 1000, "sigma_north": GAIA["pmdec_error"] / 1000}}
    span = float(t.max() - t.min()) if len(t) else 0.0
    if len(rows) >= 4 and span >= 40:
        motion, errors = {}, {}
        for axis in ("east", "north"):
            zero, motion[axis], errors[axis], red = line(t, np.array([r[axis] for r in rows]), np.array([r[f"sigma_{axis}"] for r in rows]))
            out[axis] = {"at_2016": zero, "motion": motion[axis], "sigma": errors[axis], "reduced_chi_square": red}
        total = math.hypot(motion["east"], motion["north"])
        sigma = math.hypot(motion["east"] * errors["east"], motion["north"] * errors["north"]) / total
        within = all(abs(motion[a] - out["gaia_dr3"][a]) < 3 * math.hypot(errors[a], out["gaia_dr3"][f"sigma_{a}"]) for a in ("east", "north"))
        out["total"] = {"motion": total, "sigma": sigma, "gaia": math.hypot(GAIA["pmra"], GAIA["pmdec"]) / 1000}
        out["verdict"] = "NOT INFORMATIVE" if sigma > 0.10 else "PASS" if within else "FAIL"
    else:
        out["verdict"] = "NOT INFORMATIVE"
    out["span_years"] = round(span, 1)
    (HERE / "results.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out.get(k) for k in ("east", "north", "total", "verdict", "span_years", "left_out")}, indent=1))


def show(folder: Path) -> None:
    from PIL import Image
    folder.mkdir(parents=True, exist_ok=True)
    for i, p in enumerate(pictures()):
        v = p["image"]
        have = v[np.isfinite(v)]
        lo, hi = np.percentile(have, 5), np.percentile(have, 99.5)
        grey = (np.clip((np.nan_to_num(v, nan=lo) - lo) / (hi - lo), 0, 1) ** 0.5 * 255).astype(np.uint8)
        im = Image.fromarray(grey[::-1])          # row 0 at the bottom: seeds are given as array (x, y), y counted from the bottom of this picture
        im.save(folder / f"{i:02d}.png")
        print(i, p["name"], p["date"], im.size, f"{scale_of(p['wcs'], v.shape[1] / 2, v.shape[0] / 2):.2f} arcsec/px")


if __name__ == "__main__":
    show(Path(sys.argv[2])) if sys.argv[1] == "pictures" else fit()
