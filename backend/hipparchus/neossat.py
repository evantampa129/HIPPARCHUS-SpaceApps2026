"""NEOSSat observations that cover a position, from the CADC archive (metadata only; no image is downloaded).

NEOSSat is the Canadian Space Agency's Near-Earth Object Surveillance Satellite; its data are held by the Canadian Astronomy Data Centre (CADC).
We ask the CADC TAP service (ADQL on the CAOM2 tables) which NEOSSat planes overlap a small circle around the target and list the date,
the exposure and a link to the CADC page. A failed query is "unavailable", never "none found".
"""
from __future__ import annotations

import csv
import io
import math
import threading
import time

import httpx

from hipparchus import archive

TAP_URL = "https://ws.cadc-ccda.hia-iha.nrc-cnrc.gc.ca/argus/sync"
VIEW_URL = "https://www.cadc-ccda.agency.gc.ca/caom2ui/obs/view/NEOSSAT/"
RADIUS_DEG = 0.1
MAX_ROWS = 25
CACHE_TTL_S = 3600.0
TIMEOUT_S = 45.0
MJD_UNIX_EPOCH = 40587.0
CREDIT = ("NEOSSat is operated by the Canadian Space Agency; its data are distributed by the Canadian Astronomy Data Centre (CADC) of the "
          "National Research Council Canada, which is funded by the Canadian Space Agency.")
_CACHE: dict[tuple, tuple[float, dict]] = {}
_LOCK = threading.Lock()


def adql(ra: float, dec: float, radius_deg: float = RADIUS_DEG) -> str:
    return (f"SELECT TOP {MAX_ROWS} o.observationID, p.time_bounds_lower, p.time_exposure "
            "FROM caom2.Observation AS o JOIN caom2.Plane AS p ON p.obsID = o.obsID "
            f"WHERE o.collection = 'NEOSSAT' AND INTERSECTS(CIRCLE('ICRS', {ra:.6f}, {dec:.6f}, {radius_deg}), p.position_bounds) = 1 "
            "ORDER BY p.time_bounds_lower DESC")


def mjd_to_iso(mjd: float) -> str:
    t = (mjd - MJD_UNIX_EPOCH) * 86400.0
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(t))


def parse(text: str) -> list[dict]:
    """Rows of a CADC CSV answer. Raises ValueError for anything that is not a table with the three columns (an error page is not "no observations")."""
    rows = list(csv.reader(io.StringIO(text)))
    if not rows or [c.strip() for c in rows[0]] != ["observationID", "time_bounds_lower", "time_exposure"]:
        raise ValueError("not a CADC table")
    out = []
    for r in rows[1:]:
        if len(r) < 3 or not r[0]:
            continue
        try:
            mjd, exp = float(r[1]), float(r[2])
        except ValueError:
            mjd, exp = math.nan, math.nan
        out.append({"observation_id": r[0], "date": mjd_to_iso(mjd) if math.isfinite(mjd) else None, "exposure_s": exp if math.isfinite(exp) else None,
                    "url": VIEW_URL + r[0]})
    return out


def lookup(ra: float, dec: float) -> dict:
    base = {"archive": "CADC (NEOSSat collection)", "credit": CREDIT, "radius_deg": RADIUS_DEG, "note": "Metadata only; HIPPARCHUS downloads no NEOSSat image."}
    if archive.OFFLINE:
        return {**base, "status": "unavailable", "reason": "This server does not make outgoing requests, so the CADC archive cannot be queried here.", "observations": []}
    key = (round(ra, 3), round(dec, 3))
    now = time.monotonic()
    with _LOCK:
        hit = _CACHE.get(key)
        if hit and now - hit[0] < CACHE_TTL_S:
            return hit[1]
    try:
        for attempt in (1, 2):   # one short retry: the archive sometimes drops the first connection
            try:
                r = httpx.post(TAP_URL, data={"LANG": "ADQL", "QUERY": adql(ra, dec), "FORMAT": "csv"}, timeout=TIMEOUT_S, follow_redirects=True)
                r.raise_for_status()
                break
            except httpx.TransportError:
                if attempt == 2:
                    raise
                time.sleep(1.0)
        obs = parse(r.text)
    except Exception as e:
        return {**base, "status": "unavailable", "reason": f"The CADC archive could not be reached ({type(e).__name__}).", "observations": []}
    out = {**base, "status": "ok", "observations": obs, "reason": None if obs else "CADC lists no NEOSSat observation that covers this position."}
    with _LOCK:
        _CACHE[key] = (now, out)
    return out
