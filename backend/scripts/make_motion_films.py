# Written mostly by an AI coding assistant (Anthropic Claude).
"""Films of things that move, from original survey files with real dates, for POSITION only.

Writes frontend/public/motion/<id>.json (pictures as data URIs, one per real observation, north up, one fixed field) and sources.json (address, date,
SHA-256, terms and credit of every file). No picture is invented between two dates. Brightness is never compared: the telescopes and colours differ.

Files: DSS plates (STScI), 2MASS atlas images, WISE and NEOWISE single exposures (IRSA, the median of one visit), SPHEREx cutouts (IRSA).
Run: PYTHONPATH=backend python backend/scripts/make_motion_films.py [barnard eps_indi_b wise0855 eros]   (needs the network the first time)
"""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import math
import re
import sys
import time
import warnings
from datetime import date, timedelta
from pathlib import Path

import httpx
import numpy as np
from astropy.io import fits
from astropy.wcs import WCS
from PIL import Image
from scipy.ndimage import map_coordinates

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from hipparchus import archive, cutouts, quality  # noqa: E402
from hipparchus.wise_history import _listing, yearly_visits  # noqa: E402

OUT = ROOT / "frontend" / "public" / "motion"
STORE = archive.DATA_DIR / "cache" / "motion"
AGENT = {"User-Agent": "HIPPARCHUS-student-project"}

TERMS = {
    "DSS": ("Digitized Sky Survey (STScI/AURA). POSS plates (c) California Institute of Technology. Free for educational and non-profit use; CC BY-NC-SA 4.0 "
            "(https://archive.stsci.edu/dss/copyright.html)."),
    "SERC": ("SERC-I plate, UK Schmidt Telescope, digitised by STScI (DSS). Copyright (c) 1993-2004 Anglo-Australian Observatory Board, distributed by agreement; "
             "CC BY-NC-SA 4.0 (https://archive.stsci.edu/dss/copyright.html)."),
    "2MASS": "Two Micron All Sky Survey (University of Massachusetts and IPAC/Caltech; NASA and NSF). Public data, acknowledgement asked (IRSA).",
    "WISE": "WISE and NEOWISE (UCLA and JPL/Caltech; NASA). Public data, acknowledgement asked (IRSA).",
    "SPHEREx": "SPHEREx (NASA; Caltech/IPAC), IRSA public data release, DOI 10.26131/IRSA652 and later releases.",
}

# Field centre (ICRS, degrees), field width (arcmin), picture size (px), and the published position and motion that draw the path.
# Path positions are (RA, Dec) at J2000 and (pm RA*cos Dec, pm Dec) in mas/yr.
FILMS = {
    "barnard": {"title": "Barnard's Star, 1950 to today", "ra": 269.450, "dec": 4.660, "fov": 18.0, "size": 540,
                "j2000": (269.4520769586, 4.6933649666), "pm": (-801.551, 10362.394), "motion_source": "Gaia DR3"},
    "eps_indi_b": {"title": "Epsilon Indi B, 1997 to today", "ra": 331.075, "dec": -56.792, "fov": 6.0, "size": 432,
                   "j2000": (331.04414659, -56.7828442), "pm": (3981.977, -2466.832), "motion_source": "SIMBAD"},
    "wise0855": {"title": "WISE 0855, 2010 to 2024", "ra": 133.775, "dec": -7.245, "fov": 6.0, "size": 432,
                 "j2000": (133.81890825, -7.247048), "pm": (-8123.7, 673.2), "motion_source": "Kirkpatrick et al. 2021"},
    # Three more fast stars, offered below the five of the challenge.
    "kapteyn": {"title": "Kapteyn's Star, 1999 to today", "ra": 77.952, "dec": -45.039, "fov": 6.0, "size": 432,
           "j2000": (77.91910622, -45.01844108), "pm": (6491.223, -5708.614), "motion_source": "Gaia DR3"},
    "wolf359": {"title": "Wolf 359, 2000 to today", "ra": 164.106, "dec": 7.005, "fov": 6.0, "size": 432,
           "j2000": (164.12050318, 7.01472345), "pm": (-3866.338, -2699.215), "motion_source": "Gaia DR3"},
    "luhman16": {"title": "Luhman 16, 1999 to today", "ra": 162.311, "dec": -53.318, "fov": 6.0, "size": 432,
           "j2000": (162.32804421, -53.319407), "pm": (-2759.0, 354.0), "motion_source": "Luhman 2013"},
}

FAST = ("kapteyn", "wolf359", "luhman16")


def fetch(url: str, name: str) -> tuple[Path, str]:
    """The file for this address, kept under data/cache/motion; returns (path, sha256)."""
    STORE.mkdir(parents=True, exist_ok=True)
    path = STORE / name
    if not path.exists():
        for attempt in range(4):
            try:
                r = httpx.get(url, headers=AGENT, timeout=180, follow_redirects=True)
                r.raise_for_status()
                if not r.content.startswith((b"SIMPLE", b"\x1f\x8b")):
                    raise ValueError("not a FITS file")
                path.write_bytes(r.content)
                break
            except (httpx.HTTPError, ValueError):
                if attempt == 3:
                    raise
                time.sleep(5 * (attempt + 1))
        time.sleep(0.3)
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def grid(film: dict) -> tuple[np.ndarray, np.ndarray]:
    """Sky positions of the picture's pixels: first row north, first column east."""
    n = film["size"]
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [film["ra"], film["dec"]]
    w.wcs.crpix = [(n + 1) / 2, (n + 1) / 2]
    scale = film["fov"] / 60.0 / n
    w.wcs.cdelt = [-scale, -scale]
    yy, xx = np.mgrid[0:n, 0:n]
    return w.all_pix2world(xx, yy, 0)


def sample(image: np.ndarray, wcs: WCS, sky: tuple[np.ndarray, np.ndarray]) -> np.ndarray:
    """The image at the picture's sky positions, its sky level removed; NaN where the file has no data."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        x, y = wcs.all_world2pix(sky[0], sky[1], 0, quiet=True)
    finite = np.isfinite(image)
    filled = np.where(finite, image - np.median(image[finite]), 0.0)
    ny, nx = image.shape
    inside = (x >= -0.5) & (x <= nx - 0.5) & (y >= -0.5) & (y <= ny - 0.5)
    at = np.array([np.where(inside, y, 0.0), np.where(inside, x, 0.0)])
    value = map_coordinates(filled, at, order=1, mode="nearest")
    weight = map_coordinates(finite.astype(float), at, order=0, mode="nearest")
    return np.where(inside & (weight > 0.5), value, np.nan)


def webp(values: np.ndarray, black: float = -1.5) -> str:
    """One picture with its own stretch (brightness is not compared between telescopes); dark blue where there is no data."""
    have = values[np.isfinite(values)]
    noise = float(1.4826 * np.median(np.abs(have - np.median(have)))) or 1e-6
    top = max(float(np.percentile(have, 99.3)), noise * 12)
    soft = 3.0 * noise
    lo = np.arcsinh(black * noise / soft)
    grey = np.clip((np.arcsinh(np.nan_to_num(values) / soft) - lo) / (np.arcsinh(top / soft) - lo), 0, 1)
    rgb = np.repeat(np.round(grey * 255).astype(np.uint8)[..., None], 3, axis=2)
    rgb[~np.isfinite(values)] = (24, 34, 52)
    buf = io.BytesIO()
    Image.fromarray(rgb, "RGB").save(buf, format="WEBP", quality=82, method=6)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()


def record(sources: list, url: str, sha: str, day: str, survey: str) -> None:
    sources.append({"url": url, "sha256": sha, "date": day, "survey": survey, "terms": TERMS[survey]})


def simple(film_id: str, film: dict, sky, url: str, name: str, survey: str, telescope: str, sources: list, date_key: str = "DATE-OBS") -> dict:
    path, sha = fetch(url, name)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with fits.open(path) as h:
            header, data = h[0].header, h[0].data.astype(float)
        day = str(header[date_key])[:10]
        if re.fullmatch(r"\d{6}", day):          # 2MASS writes the night as YYMMDD
            day = f"{'19' if day[0] > '5' else '20'}{day[:2]}-{day[2:4]}-{day[4:]}"
        values = sample(data, WCS(header), sky)
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", day):
        raise ValueError(f"{name}: no usable date in the header")
    record(sources, url, sha, day, survey)
    return {"date": day, "telescope": telescope, "values": values}


def dss(film_id, film, sky, sources):
    width = math.ceil(film["fov"])
    out = []
    for key, label in (("poss1_red", "Palomar plate (POSS-I)"), ("poss2ukstu_red", "Palomar plate (POSS-II)")):
        url = f"https://archive.stsci.edu/cgi-bin/dss_search?v={key}&r={film['ra']}&d={film['dec']}&e=J2000&h={width}&w={width}&f=fits&c=none"
        out.append(simple(film_id, film, sky, url, f"{film_id}_{key}.fits", "DSS", label, sources))
    return out


def serc(film_id, film, sky, sources):
    """The UK Schmidt infrared plate of the 1990s (SERC-I). Epsilon Indi B stands where its published motion puts it (0.8 arcsec, checked by hand)."""
    url = f"https://archive.stsci.edu/cgi-bin/dss_search?v=poss2ukstu_ir&r={film['ra']}&d={film['dec']}&e=J2000&h={math.ceil(film['fov'])}&w={math.ceil(film['fov'])}&f=fits&c=none"
    return [simple(film_id, film, sky, url, f"{film_id}_serc_i.fits", "SERC", "SERC-I plate (UK Schmidt)", sources)]


def twomass(film_id, film, sky, sources):
    """The J atlas images of one night that cover the field, joined on the grid."""
    sia = f"https://irsa.ipac.caltech.edu/cgi-bin/2MASS/IM/nph-im_sia?POS={film['ra']},{film['dec']}&SIZE={2 * film['fov'] / 60.0:.4f}&type=at"          # wider than the field: the neighbouring image of the same night
    xml = httpx.get(sia, headers=AGENT, timeout=120).raise_for_status().text
    urls = []
    for row in re.findall(r"<TR>(.*?)</TR>", xml, re.S):
        c = [x.replace("<![CDATA[", "").replace("]]>", "").strip() for x in re.findall(r"<TD>(.*?)</TD>", row, re.S)]
        if c[7] == "image/fits" and c[11] == "J":
            urls.append(c[1])
    tiles = []
    for url in urls:
        name = f"{film_id}_2mass_{hashlib.sha256(url.encode()).hexdigest()[:10]}.fits"
        tile = simple(film_id, film, sky, url, name, "2MASS", "2MASS", sources, date_key="ORDATE")
        tiles.append(tile)
    if not tiles:
        return []
    # One night: the night with the most coverage, so that one picture has one date.
    days = {d: [t for t in tiles if t["date"] == d] for d in {t["date"] for t in tiles}}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        joined = {d: np.nanmedian(np.stack([t["values"] for t in ts]), axis=0) for d, ts in days.items()}
    best = max(joined, key=lambda d: np.isfinite(joined[d]).sum())
    sources[:] = [s for s in sources if s["survey"] != "2MASS" or s["date"] == best]
    return [{"date": best, "telescope": "2MASS", "values": joined[best]}]


WISE_SETS = (("wise/allsky/4band_p1bm_frm",), ("wise/postcryo/2band_p1bm_frm",), ("wise/neowiser/p1bm_frm",))


def wise(film_id, film, sky, sources, wanted: list[tuple[str, str]]):
    """One picture per wanted window of dates (first, last): the median of up to 12 good W2 exposures of that visit."""
    frames = []
    for (table,) in WISE_SETS:
        url = f"https://irsa.ipac.caltech.edu/ibe/search/{table}?POS={film['ra']},{film['dec']}&columns=scan_id,frame_num,mjd_obs,band,qual_frame&where=band=2&ct=csv"
        text = httpx.get(url, headers=AGENT, timeout=180).raise_for_status().text
        for r in csv.DictReader(io.StringIO(text)):
            if float(r["qual_frame"] or 0) > 0:
                frames.append((float(r["mjd_obs"]), table, r["scan_id"], int(r["frame_num"])))
    frames.sort()
    out = []
    for first, last in wanted:
        lo, hi = (date.fromisoformat(first) - date(1858, 11, 17)).days, (date.fromisoformat(last) - date(1858, 11, 17)).days + 1
        inside = [f for f in frames if lo <= f[0] < hi]
        if not inside:
            print(f"{film_id}: no WISE exposure between {first} and {last}")
            continue
        inside = inside[:: max(1, len(inside) // 12)][:12]
        stack, days = [], []
        half = film["fov"] / 2 * 1.45          # the exposures are turned on the sky: a wider cutout fills the corners
        for mjd, table, scan, num in inside:
            link = (f"https://irsa.ipac.caltech.edu/ibe/data/{table}/{scan[-2:]}/{scan}/{num:03d}/{scan}{num:03d}-w2-int-1b.fits"
                    f"?center={film['ra']},{film['dec']}&size={2 * half:.2f}arcmin&gzip=false")
            path, sha = fetch(link, f"{film_id}_wise_{scan}{num:03d}.fits")
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                with fits.open(path) as h:
                    header, data = h[0].header, h[0].data.astype(float)
                day = str(header["DATE_OBS"])[:10]
                stack.append(sample(data, WCS(header), sky))
            days.append(day)
            record(sources, link, sha, day, "WISE")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            out.append({"date": min(days), "date_last": max(days), "telescope": "WISE", "values": np.nanmedian(np.stack(stack), axis=0)})
    return out


def spherex(film_id, film, sky, sources, detector: str):
    """One picture per SPHEREx visit: the median of up to 4 exposures of that visit in one detector."""
    found = archive.query(film["ra"], film["dec"])
    observations = [archive.Observation(**{k: v for k, v in o.items() if k not in ("mjd_mid", "utc_mid")}) for o in found["observations"] if o["detector"] == detector]
    visits: list[list] = []
    for o in sorted(observations, key=lambda o: o.mjd_start):
        if visits and o.mjd_start - visits[-1][-1].mjd_start <= 20:
            visits[-1].append(o)
        else:
            visits.append([o])
    size = round(film["fov"] / 60.0 * 1.45, 3)
    out = []
    for visit in visits:
        stack, days = [], []
        for o in visit[:: max(1, len(visit) // 4)][:4]:
            try:
                got = cutouts.fetch(o.access_url, film["ra"], film["dec"], size=size)
                e = quality.load(got["path"], o.obs_id, film["ra"], film["dec"])
            except (RuntimeError, ValueError, KeyError) as err:
                print(f"{film_id}: SPHEREx {o.obs_id} not used ({type(err).__name__})")
                continue
            values = sample(np.asarray(e.image, float), e.wcs, sky)
            if np.isfinite(values).any():
                stack.append(values)
                days.append(e.date_obs[:10])
                record(sources, o.access_url, got["sha256"], e.date_obs[:10], "SPHEREx")
        if stack:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                out.append({"date": min(days), "date_last": max(days), "telescope": "SPHEREx", "values": np.nanmedian(np.stack(stack), axis=0)})
    return out


def where(film: dict, day: str) -> tuple[float, float]:
    """The published position on that date (straight line; parallax is smaller than a picture pixel)."""
    years = (date.fromisoformat(day) - date(2000, 1, 1)).days / 365.25
    ra0, dec0 = film["j2000"]
    dec = dec0 + film["pm"][1] * years / 3.6e6
    return ra0 + film["pm"][0] * years / 3.6e6 / math.cos(math.radians(dec0)), dec


def percent(film: dict, ra: float, dec: float) -> dict:
    """Left and top of a sky position on the picture, in percent."""
    r = math.pi / 180
    d, d0, da = dec * r, film["dec"] * r, (ra - film["ra"]) * r
    c = math.sin(d0) * math.sin(d) + math.cos(d0) * math.cos(d) * math.cos(da)
    east = math.cos(d) * math.sin(da) / c / r * 60
    north = (math.cos(d0) * math.sin(d) - math.sin(d0) * math.cos(d) * math.cos(da)) / c / r * 60
    return {"x": round(50 - east / film["fov"] * 100, 2), "y": round(50 - north / film["fov"] * 100, 2)}


def whole_enough(film: dict, frame: dict) -> bool:
    """At least half of the field has data, and 70% around the place of the object (a saturated core is a few pixels): a cut star is not shown."""
    at, n = percent(film, *where(film, frame["date"])), film["size"]
    x, y, r = int(at["x"] * n / 100), int(at["y"] * n / 100), round(n * 0.05)
    have = np.isfinite(frame["values"])
    return bool(have.mean() >= 0.5 and have[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1].mean() >= 0.7)


def beside() -> None:
    """WISE 0855 is faint in SPHEREx, so it is not a picture of the film. One stored SPHEREx picture (frontend/public/sky, detector D6, 6 exposures)
    is written beside the film, with the published place of the object on it. No download."""
    days = json.loads((ROOT / "frontend/public/sky/wise0855.days.json").read_text())
    sky = json.loads((ROOT / "frontend/public/sky/wise0855.json").read_text())
    day = next(d for d in days if d["first_date"] == "2025-11-10" and d["n_exposures"] == 6)
    path = OUT / "wise0855.json"
    out = json.loads(path.read_text())
    out["beside"] = {"image": day["png"], "date": day["first_date"], "n_exposures": day["n_exposures"],
                     "um": [round(day["wavelength_min_um"], 1), round(day["wavelength_max_um"], 1)],
                     "at": percent({**FILMS["wise0855"], "ra": sky["ra"], "dec": sky["dec"]}, *where(FILMS["wise0855"], day["first_date"]))}
    path.write_text(json.dumps(out, separators=(",", ":")) + "\n")


def poster(film_id: str) -> None:
    """The first picture of a film as its own small file, byte for byte the one inside the film, so the screen can show it while the film is still on its way."""
    film = json.loads((OUT / f"{film_id}.json").read_text())
    (OUT / f"{film_id}.first.webp").write_bytes(base64.b64decode(film["frames"][0]["image"].split(",", 1)[1]))


def build(film_id: str) -> None:
    film, sources = FILMS[film_id], []
    sky = grid(film)
    if film_id == "barnard":
        years = [("2010-03-01", "2010-04-30"), ("2014-03-01", "2014-04-30"), ("2018-03-01", "2018-04-30"), ("2022-03-01", "2022-04-30")]
        frames = dss(film_id, film, sky, sources) + twomass(film_id, film, sky, sources) + wise(film_id, film, sky, sources, years) \
            + spherex(film_id, film, sky, sources, "SPHEREx-D3")
    elif film_id == "eps_indi_b":
        years = [("2010-04-01", "2010-04-30")] + [(f"{y}-04-01", f"{y}-05-31") for y in (2014, 2017, 2020, 2023)]
        frames = serc(film_id, film, sky, sources) + twomass(film_id, film, sky, sources) + wise(film_id, film, sky, sources, years) + spherex(film_id, film, sky, sources, "SPHEREx-D3")
    elif film_id in FAST:
        visits = yearly_visits(_listing(film["ra"], film["dec"]))   # one visit a year, on the dates WISE really passed
        day = lambda mjd: (date(1858, 11, 17) + timedelta(days=int(mjd))).isoformat()
        years = [(day(v[0][0]), day(v[-1][0])) for v in visits if day(v[0][0])[:4] in ("2010", "2014", "2017", "2020", "2023")]
        frames = twomass(film_id, film, sky, sources) + wise(film_id, film, sky, sources, years) + spherex(film_id, film, sky, sources, "SPHEREx-D3")
    else:
        years = [("2010-05-01", "2010-05-31"), ("2010-11-01", "2010-11-30")] + [(f"{y}-10-20", f"{y}-11-30") for y in (2014, 2016, 2018, 2020, 2022, 2023)] + [("2024-04-01", "2024-04-30")]
        frames = wise(film_id, film, sky, sources, years)          # SPHEREx is shown beside the film, not in it: beside()
    frames = sorted((f for f in frames if whole_enough(film, f)), key=lambda f: f["date"])
    out = {"id": film_id, "title": film["title"], "fov_arcmin": film["fov"], "size_px": film["size"], "orientation": "north up, east left",
           "motion_source": film["motion_source"], "frames": []}
    for f in frames:
        ra, dec = where(film, f["date"])
        out["frames"].append({"date": f["date"], "date_last": f.get("date_last", f["date"]), "telescope": f["telescope"], "at": percent(film, ra, dec),
                              "image": webp(f["values"], 0.5 if "plate" in f["telescope"] else -1.5)})
    out["credits"] = sorted({s["terms"] for s in sources})
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{film_id}.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")
    (OUT / f"{film_id}.sources.json").write_text(json.dumps(sources, indent=1) + "\n")
    print(film_id, [(f["date"], f["telescope"]) for f in out["frames"]], (OUT / f"{film_id}.json").stat().st_size)


def eros() -> None:
    """(433) Eros in the SPHEREx exposures where the blind search already found it (submission/evidence/motion_followup.json): one per time."""
    case = json.loads((ROOT / "submission" / "evidence" / "motion_followup.json").read_text())["validation_cases"][1]
    assert case["object"] == "(433) Eros"
    ra0, dec0, size = case["field"]["ra_center"], case["field"]["dec_center"], case["field"]["cutout_size_deg"]
    chosen = [x for x in case["exposures"] if x["detector"] in ("SPHEREx-D1", "SPHEREx-D2")]
    place = [(x["horizons_spherex"]["ra"], x["horizons_spherex"]["dec"]) for x in chosen]
    film = {"ra": sum(p[0] for p in place) / len(place), "dec": sum(p[1] for p in place) / len(place), "fov": 24.0, "size": 480}
    film["ra"], film["dec"] = (min(p[0] for p in place) + max(p[0] for p in place)) / 2, (min(p[1] for p in place) + max(p[1] for p in place)) / 2
    sky = grid(film)
    found = archive.query(ra0, dec0)
    urls = {(o["obs_id"], o["detector"]): o["access_url"] for o in found["observations"]}
    out = {"id": "eros", "title": "(433) Eros, about 16 hours in July 2025", "fov_arcmin": film["fov"], "size_px": film["size"],
           "orientation": "north up, east left", "motion_source": "JPL Horizons, as seen from SPHEREx", "frames": []}
    sources: list = []
    for x, (ra, dec) in zip(chosen, place):
        url = urls[(x["obs_id"], x["detector"])]
        got = cutouts.fetch(url, ra0, dec0, size=size)
        e = quality.load(got["path"], x["obs_id"], ra0, dec0)
        values = sample(np.asarray(e.image, float), e.wcs, sky)
        if np.isfinite(values).mean() < 0.75:          # an exposure that leaves a quarter of the field empty is not shown
            continue
        record(sources, url, got["sha256"], e.date_obs[:10], "SPHEREx")
        sources[-1]["matches_evidence_checksum"] = got["sha256"] == x["cutout_sha256"]
        out["frames"].append({"date": e.date_obs[:10], "date_last": e.date_obs[:10], "time_utc": e.date_obs[11:16], "telescope": "SPHEREx",
                              "at": percent(film, ra, dec), "image": webp(values)})
    out["credits"] = [TERMS["SPHEREx"]]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "eros.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")
    (OUT / "eros.sources.json").write_text(json.dumps(sources, indent=1) + "\n")
    print("eros", len(out["frames"]), sum(s["matches_evidence_checksum"] for s in sources), "checksums match", (OUT / "eros.json").stat().st_size)


if __name__ == "__main__":
    for name in sys.argv[1:] or ["barnard", "eps_indi_b", "wise0855", "eros"]:
        eros() if name == "eros" else build(name)
        if name == "wise0855":
            beside()
        poster(name)
