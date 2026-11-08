"""Gaia DR3 positions drawn on a frame, each moved to the date of that frame (display only; nothing is measured here).

Gaia DR3 (reference epoch 2016.0) is queried through hipparchus.catalogs.gaia_cone around the centre of the cutout; every source is moved to the epoch of
the frame with its own proper motion (a straight line, no parallax) and projected with the WCS of that frame. A source that moves quickly (Barnard's Star,
10 arcsec per year) is therefore drawn where it should be on THIS frame, not where it was in 2016. Gaia has no solution for some objects (WISE 0855): then nothing is
drawn for them and the answer says so only through the absence of a source; it never invents a position. A failed query is "unavailable", never "no sources".
"""
from __future__ import annotations

import math
import threading
import time

from astropy.wcs.utils import proj_plane_pixel_scales

from hipparchus import archive, catalogs
from hipparchus.predicted_motion import mjd_to_year

LABEL = "Gaia DR3 positions moved to the date of this frame (straight-line proper motion); display only, not a detection"
MAX_SOURCES = 150
CACHE_TTL_S = 3600.0
_CACHE: dict[tuple, tuple[float, dict]] = {}
_LOCK = threading.Lock()


# Cone search of the Gaia catalogue with a short in-memory cache.
def _cone(ra: float, dec: float, radius_arcsec: float) -> dict:
    key = (round(ra, 4), round(dec, 4), round(radius_arcsec, 0))
    now = time.monotonic()
    with _LOCK:
        hit = _CACHE.get(key)
        if hit and now - hit[0] < CACHE_TTL_S:
            return hit[1]
    answer = catalogs.gaia_cone(ra, dec, radius_arcsec)
    if answer.get("status") == "ok":     # only a good answer is kept; a failure is asked again next time
        with _LOCK:
            _CACHE[key] = (now, answer)
    return answer


def build(ep) -> dict:
    """The Gaia DR3 sources inside the frame `ep` (an Epoch with image, wcs, mjd), moved to the frame's date."""
    ny, nx = ep.image.shape
    year = mjd_to_year(ep.mjd)
    base = {"label": LABEL, "catalogue": "Gaia DR3 (gaiadr3.gaia_source)", "epoch_year": round(year, 4), "shape": [int(ny), int(nx)]}
    if archive.OFFLINE:
        return {**base, "status": "unavailable", "reason": "This server does not make outgoing requests, so Gaia DR3 cannot be queried here.", "sources": []}
    ra0, dec0 = (float(v) for v in ep.wcs.pixel_to_world_values((nx - 1) / 2.0, (ny - 1) / 2.0))
    scale = float(max(proj_plane_pixel_scales(ep.wcs.celestial))) * 3600.0          # arcsec per pixel
    # The cone must reach the corners and also the 2016 position of a fast mover that has crossed the field by this frame's date (ten years of 10 arcsec).
    radius = 0.5 * math.hypot(nx, ny) * scale + 10.0 * (year - catalogs.GAIA_EPOCH if year > catalogs.GAIA_EPOCH else 0.0) + 2.0
    ans = _cone(ra0, dec0, min(radius, 600.0))
    if ans.get("status") != "ok":
        return {**base, "status": "unavailable", "reason": "Gaia DR3 could not be reached: " + "; ".join(ans.get("errors", [])[:2]), "sources": []}
    out = []
    for r in ans["rows"]:
        if r.get("ra") is None or r.get("dec") is None:
            continue
        ra, dec = catalogs.propagate(r["ra"], r["dec"], r.get("pmra"), r.get("pmdec"), catalogs.GAIA_EPOCH, year)
        x, y = (float(v) for v in ep.wcs.world_to_pixel_values(ra, dec))
        if not (math.isfinite(x) and math.isfinite(y)) or not (-0.5 <= x <= nx - 0.5 and -0.5 <= y <= ny - 0.5):
            continue
        out.append({"id": str(r["source_id"]), "g": r.get("g") if r.get("g") is not None else r.get("phot_g_mean_mag"), "ra": ra, "dec": dec, "x": x, "y": y,
                    "moves": bool(r.get("pmra") is not None and r.get("pmdec") is not None and math.hypot(r["pmra"], r["pmdec"]) > 500.0)})
    out.sort(key=lambda s: (s["g"] is None, s["g"] if s["g"] is not None else 99.0))
    return {**base, "status": "ok", "server": ans.get("server"), "n_in_frame": len(out), "sources": out[:MAX_SOURCES],
            "reason": None if out else "Gaia DR3 lists no source inside this frame."}
