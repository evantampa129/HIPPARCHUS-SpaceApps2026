"""CatWISE2020 positions drawn on a frame, each moved to the date of that frame (display only; nothing is measured here).

Same path as gaia_frame.py: CatWISE2020 (WISE and NEOWISE, W1 and W2 at 3.4 and 4.6 micron; Marocco et al. 2021) is read from IRSA Gator
(catalog catwise_2020) around the centre of the cutout; each source is moved from the epoch of its own detections (the catalogue's `meanobsmjd`
column, the mean date of its detections) to the epoch of the frame with the catalogue proper motion (a straight line; the catalogue gives arcsec per year
and we take its pmra as including cos dec, as Gaia's does). WISE sees objects that Gaia does not (WISE 0855, Epsilon Indi B is brighter in the
infrared), so this overlay can show a source where the Gaia overlay shows none. A failed query is "unavailable", never "no sources".
"""
from __future__ import annotations

import math
import threading
import time

import httpx
from astropy.io import ascii as asc
from astropy.wcs.utils import proj_plane_pixel_scales

from hipparchus import archive, catalogs
from hipparchus.predicted_motion import mjd_to_year

CATALOGUE = "CatWISE2020 (IRSA Gator, catwise_2020)"
LABEL = "CatWISE2020 positions moved to the date of this frame (straight-line proper motion); display only, not a detection. Entries for very bright or fast-moving stars can be spurious fits."
DEFAULT_MJD = 57170.0           # about 2015.4, used only for a row without its own meanobsmjd
COLUMNS = ("source_name", "ra", "dec", "pmra", "pmdec", "w1mpro", "meanobsmjd")
MAX_SOURCES = 150
CACHE_TTL_S = 3600.0
_CACHE: dict[tuple, tuple[float, dict]] = {}
_LOCK = threading.Lock()


# Converts a value to a finite float, or None.
def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


# Parses an IPAC table text and checks that the expected columns are present.
def _parse(text: str) -> list[dict]:
    try:
        t = asc.read(text.splitlines(), format="ipac")
    except Exception as e:
        raise ValueError(f"not an IPAC table ({type(e).__name__})") from e
    missing = [c for c in COLUMNS[:5] if c not in t.colnames]
    if missing:
        raise ValueError(f"IPAC table without columns {missing}")
    return [{"source_id": str(r["source_name"]), "ra": _num(r["ra"]), "dec": _num(r["dec"]), "pmra": _num(r["pmra"]), "pmdec": _num(r["pmdec"]),
             "w1": _num(r["w1mpro"]) if "w1mpro" in t.colnames else None, "mjd": _num(r["meanobsmjd"]) if "meanobsmjd" in t.colnames else None} for r in t]


# Cone search of the CatWISE catalogue with a short in-memory cache.
def cone(ra: float, dec: float, radius_arcsec: float, timeout: float = 60.0) -> dict:
    key = (round(ra, 4), round(dec, 4), round(radius_arcsec, 0))
    now = time.monotonic()
    with _LOCK:
        hit = _CACHE.get(key)
        if hit and now - hit[0] < CACHE_TTL_S:
            return hit[1]
    params = {"catalog": "catwise_2020", "spatial": "cone", "objstr": f"{ra} {dec}", "radius": radius_arcsec, "outfmt": 1, "selcols": ",".join(COLUMNS)}
    try:
        r = httpx.get(catalogs.GATOR_URL, params=params, timeout=timeout)
        r.raise_for_status()
        answer = {"status": "ok", "server": catalogs.GATOR_URL, "rows": _parse(r.text), "errors": []}
    except Exception as e:
        return {"status": "unreachable", "errors": [f"{catalogs.GATOR_URL}: {type(e).__name__}"], "rows": []}
    with _LOCK:
        _CACHE[key] = (now, answer)
    return answer


def build(ep) -> dict:
    """The CatWISE2020 sources inside the frame `ep` (an Epoch with image, wcs, mjd), moved to the frame's date."""
    ny, nx = ep.image.shape
    year = mjd_to_year(ep.mjd)
    base = {"label": LABEL, "catalogue": CATALOGUE, "epoch_year": round(year, 4), "shape": [int(ny), int(nx)]}
    if archive.OFFLINE:
        return {**base, "status": "unavailable", "reason": "This server does not make outgoing requests, so CatWISE2020 cannot be queried here.", "sources": []}
    ra0, dec0 = (float(v) for v in ep.wcs.pixel_to_world_values((nx - 1) / 2.0, (ny - 1) / 2.0))
    scale = float(max(proj_plane_pixel_scales(ep.wcs.celestial))) * 3600.0
    radius = 0.5 * math.hypot(nx, ny) * scale + 10.0 * max(0.0, year - 2015.4) + 2.0
    ans = cone(ra0, dec0, min(radius, 600.0))
    if ans.get("status") != "ok":
        return {**base, "status": "unavailable", "reason": "CatWISE2020 could not be reached: " + "; ".join(ans.get("errors", [])[:2]), "sources": []}
    out = []
    for r in ans["rows"]:
        if r.get("ra") is None or r.get("dec") is None:
            continue
        pmra = None if r.get("pmra") is None else r["pmra"] * 1000.0      # arcsec per year -> mas per year
        pmdec = None if r.get("pmdec") is None else r["pmdec"] * 1000.0
        from_year = mjd_to_year(r["mjd"] if r.get("mjd") else DEFAULT_MJD)
        ra, dec = catalogs.propagate(r["ra"], r["dec"], pmra, pmdec, from_year, year)
        x, y = (float(v) for v in ep.wcs.world_to_pixel_values(ra, dec))
        if not (math.isfinite(x) and math.isfinite(y)) or not (-0.5 <= x <= nx - 0.5 and -0.5 <= y <= ny - 0.5):
            continue
        out.append({"id": r["source_id"], "g": r.get("w1"), "ra": ra, "dec": dec, "x": x, "y": y,
                    "moves": bool(pmra is not None and pmdec is not None and math.hypot(pmra, pmdec) > 500.0)})
    out.sort(key=lambda s: (s["g"] is None, s["g"] if s["g"] is not None else 99.0))
    return {**base, "status": "ok", "server": ans.get("server"), "n_in_frame": len(out), "sources": out[:MAX_SOURCES],
            "reason": None if out else "CatWISE2020 lists no source inside this frame."}
