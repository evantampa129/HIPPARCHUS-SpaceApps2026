# Written mostly by an AI coding assistant (Anthropic Claude).
"""WISE and NEOWISE pictures of one position, one per year from 2010, to stand before the SPHEREx pictures. Display only, never a measurement.

Pipeline stage: Explain.
Inputs : RA and Dec (degrees), a field width (arcmin).
Outputs: one north-up picture per year that WISE has, the median of up to PER_VISIT W2 exposures of one real visit of that year, with its dates. Nothing
         is made up between two dates: a year without a usable file has no picture. These are IRSA's single-exposure files, not unWISE coadds (IRSA does
         not serve unWISE per epoch).
Every cutout goes through cutouts.fetch, so it is cached, checked, charged against the server's download budget and refused when the server is offline.
"""
from __future__ import annotations

import base64
import csv
import io
import json
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import httpx
import numpy as np
from astropy.io import fits
from astropy.wcs import WCS
from PIL import Image
from scipy.ndimage import map_coordinates

from hipparchus import archive, cutouts
from hipparchus.cache_io import atomic_write

AGENT = {"User-Agent": "HIPPARCHUS-student-project"}
TABLES = ("wise/allsky/4band_p1bm_frm", "wise/postcryo/2band_p1bm_frm", "wise/neowiser/p1bm_frm")
CREDIT = "WISE and NEOWISE (UCLA and JPL/Caltech; NASA), IRSA single exposures, W2 (4.6 µm). Public data, acknowledgement asked (IRSA)."
PER_VISIT = 4              # exposures in one picture
VISIT_DAYS = 20.0          # exposures closer than this belong to one visit
SIZE_PX = 432
TIME_LIMIT_S = 90.0        # no new download is started after this; what has arrived is shown, and the answer says it is partial
MJD0 = date(1858, 11, 17)


class Unavailable(Exception):
    """The archive could not give the list of exposures (offline, or no answer)."""


def grid(ra: float, dec: float, fov_arcmin: float, n: int) -> tuple[np.ndarray, np.ndarray]:
    """Sky positions of the picture's pixels: first row north, first column east."""
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [ra, dec]
    w.wcs.crpix = [(n + 1) / 2, (n + 1) / 2]
    scale = fov_arcmin / 60.0 / n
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


def _listing(ra: float, dec: float) -> list[list]:
    """[mjd, table, scan, frame] of every good W2 exposure over the position, kept on disk after the first time."""
    path = archive.DATA_DIR / "cache" / "wise_list" / f"{ra:.5f}_{dec:+.5f}.json"
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        pass
    if archive.OFFLINE:
        raise Unavailable
    def one(table: str) -> list[list]:
        url = f"https://irsa.ipac.caltech.edu/ibe/search/{table}?POS={ra},{dec}&columns=scan_id,frame_num,mjd_obs,band,qual_frame&where=band=2&ct=csv"
        for last in (False, True):   # IRSA is sometimes slow to answer; one more try, then give up
            try:
                r = httpx.get(url, headers=AGENT, timeout=60)
                r.raise_for_status()
                return [[float(x["mjd_obs"]), table, x["scan_id"], int(x["frame_num"])] for x in csv.DictReader(io.StringIO(r.text)) if float(x["qual_frame"] or 0) > 0]
            except httpx.HTTPError:
                if last:
                    raise

    try:
        with ThreadPoolExecutor(len(TABLES)) as pool:
            found = [row for rows in pool.map(one, TABLES) for row in rows]
    except (httpx.HTTPError, KeyError, ValueError) as err:
        raise Unavailable from err
    found.sort()
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, json.dumps(found).encode())
    return found


def yearly_visits(listing: list[list]) -> list[list[list]]:
    """The first visit of every calendar year, thinned to PER_VISIT exposures spread over it."""
    visits: list[list[list]] = []
    for row in listing:
        if visits and row[0] - visits[-1][-1][0] <= VISIT_DAYS:
            visits[-1].append(row)
        else:
            visits.append([row])
    first: dict[int, list] = {}
    for v in visits:
        year = (MJD0 + timedelta(days=int(v[0][0]))).year
        if year not in first or len(first[year]) < PER_VISIT <= len(v):      # a fuller visit of the same year replaces a thin first one
            first[year] = v
    return [v[:: max(1, len(v) // PER_VISIT)][:PER_VISIT] for _, v in sorted(first.items())]


def build(ra: float, dec: float, fov_arcmin: float, progress=None, deadline: float | None = None, ready=None) -> dict:
    """The yearly pictures. progress(done, total) is called after each file and may raise to stop the run.

    The oldest and the newest year are fetched first, and ready(picture) is called as soon as one year's picture is made."""
    deadline = time.monotonic() + TIME_LIMIT_S if deadline is None else deadline
    visits = yearly_visits(_listing(ra, dec))
    sky = grid(ra, dec, fov_arcmin, SIZE_PX)
    half = fov_arcmin / 2 * 1.45          # the exposures are turned on the sky: a wider cutout fills the corners
    order = list(dict.fromkeys([0, len(visits) - 1, *range(len(visits))])) if visits else []
    jobs = [(i, row) for i in order for row in visits[i]]
    made: dict[int, dict] = {}
    stacks: dict[int, list] = {}
    days: dict[int, list] = {}
    missed = {"files": 0, "late": 0}

    def one(job):
        _, (mjd, table, scan, num) = job
        if time.monotonic() > deadline:
            return job, None
        link = f"https://irsa.ipac.caltech.edu/ibe/data/{table}/{scan[-2:]}/{scan}/{num:03d}/{scan}{num:03d}-w2-int-1b.fits?gzip=false"
        try:
            got = cutouts.fetch(link, ra, dec, size=2 * half / 60.0, retries=2, timeout=30.0, cache_dir=cutouts.CACHE_DIR / "wise")   # not among the SPHEREx files
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                with fits.open(got["path"]) as h:
                    header, data = h[0].header, h[0].data.astype(float)
                return job, (sample(data, WCS(header), sky), str(header["DATE_OBS"])[:10])
        except (OSError, RuntimeError, ValueError, KeyError, httpx.HTTPError):
            return job, False

    def picture(i: int) -> None:
        if i not in stacks:
            return
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            values = np.nanmedian(np.stack(stacks[i]), axis=0)
        if np.isfinite(values).mean() < 0.75:          # a picture that leaves a quarter of the field empty is not shown
            return
        made[i] = {"date": min(days[i]), "date_last": max(days[i]), "telescope": "WISE", "n_exposures": len(stacks[i]), "image": webp(values)}
        if ready:
            ready(made[i])

    pool = ThreadPoolExecutor(4)          # IRSA answers 503 to more than a few at once
    try:
        for done, ((i, _), got) in enumerate(pool.map(one, jobs), 1):
            if got is None:
                missed["late"] += 1
            elif got is False:
                missed["files"] += 1
            else:
                stacks.setdefault(i, []).append(got[0])
                days.setdefault(i, []).append(got[1])
            if done == len(jobs) or jobs[done][0] != i:      # the answers come in the order asked: this year is complete
                picture(i)
            if progress:
                progress(done, len(jobs))
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    frames = [made[i] for i in sorted(made)]
    return {"ra": ra, "dec": dec, "fov_arcmin": fov_arcmin, "orientation": "north up, east left", "frames": frames,
            "n_years": len(visits), "partial": bool(missed["late"] or missed["files"]), "credit": CREDIT}
