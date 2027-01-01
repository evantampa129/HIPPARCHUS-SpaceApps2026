# Written mostly by an AI coding assistant (Anthropic Claude); see "The sky film" in docs/details.html.
"""Where JPL predicts known asteroids and comets to be inside one picture of the sky film.

These are predictions from catalogued orbits, not detections: nothing here looks at a SPHEREx pixel.

The observer is SPHEREx itself (its position from JPL Horizons), then the JPL Small-Body Identification API with its accurate second pass. That pass
takes one to two minutes, so a lookup runs in the background and the caller asks again. JPL asks for one request at a time and for results to be reused:
one lookup runs at any moment and finished answers are kept.

Pipeline stage: EXPLAIN (display only).
Inputs : RA and Dec in degrees, the width of the field, a time (MJD).
Outputs: {status: "ok" | "working" | "busy" | "unavailable", objects}. A failed lookup is "unavailable", never an empty list of objects.
"""

from __future__ import annotations

import math
import re
from collections import OrderedDict
from threading import Lock, Thread

import httpx

from hipparchus import archive

HORIZONS_URL = "https://ssd.jpl.nasa.gov/api/horizons.api"
IDENTIFY_URL = "https://ssd-api.jpl.nasa.gov/sb_ident.api"
SPHEREX_ID = "-163182"
LIMIT_MAG = 19.0                     # fainter objects are not asked for: a single SPHEREx exposure does not show them
HEADERS = {"User-Agent": "HIPPARCHUS-sky-film/1.0"}
TIMEOUT_S = 180.0
_KEEP = 64
_DONE: OrderedDict[tuple, dict] = OrderedDict()
_RUNNING: set[tuple] = set()
_LOCK = Lock()


def sexagesimal(value: float, hours: bool) -> str:
    """The API's form: hh-mm-ss.ss (or dd-mm-ss.ss), a leading M for a negative value."""
    total = round(abs(value) / (15.0 if hours else 1.0) * 360000)           # hundredths of a second, so 59.999 never prints as 60.00
    whole, rest = divmod(total, 360000)
    minutes, hundredths = divmod(rest, 6000)
    return f"{'M' if value < 0 else ''}{whole:02d}-{minutes:02d}-{hundredths / 100:05.2f}"


def parse_ra(text: str) -> float:
    h, m, s = (float(v) for v in text.split(":"))
    return 15.0 * (h + m / 60 + s / 3600)


def parse_dec(text: str) -> float:
    d, m, s = (float(v) for v in re.findall(r"\d+(?:\.\d+)?", text)[:3])
    return (-1 if text.strip().startswith("-") else 1) * (d + m / 60 + s / 3600)


def _number(text) -> float | None:
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def parse(answer: dict) -> list[dict]:
    """The objects of a second-pass answer. A missing table with a zero count is an empty field; anything else that is not understood raises."""
    if answer.get("n_second_pass") in (0, "0"):
        return []
    fields, rows = answer["fields_second"], answer["data_second_pass"]
    column = {name.split(" (")[0].strip(): i for i, name in enumerate(fields)}
    out = []
    for row in rows:
        rates = [_number(row[i]) for name, i in column.items() if name in ("RA rate", "Dec rate")]
        out.append({"name": row[column["Object name"]].strip(), "ra": parse_ra(row[column["Astrometric RA"]]),
                    "dec": parse_dec(row[column["Astrometric Dec"]]), "v": _number(row[column["Visual magnitude"]]),
                    "rate_arcsec_h": math.hypot(*rates) if len(rates) == 2 and None not in rates else None})
    return out


def _spacecraft(client: httpx.Client, jd: float) -> str:
    """SPHEREx's position and velocity about the Earth's centre (km, km/s, ICRF)."""
    r = client.get(HORIZONS_URL, params={"format": "json", "COMMAND": f"'{SPHEREX_ID}'", "EPHEM_TYPE": "VECTORS", "CENTER": "'500@399'",
                                         "TLIST": f"'{jd:.6f}'", "VEC_TABLE": "'2'", "CSV_FORMAT": "YES", "OBJ_DATA": "NO",
                                         "REF_PLANE": "FRAME", "OUT_UNITS": "'KM-S'"})
    r.raise_for_status()
    row = r.json()["result"].split("$$SOE")[1].split("$$EOE")[0].strip()
    values = [float(v) for v in row.split(",")[2:8]]
    if len(values) != 6:
        raise ValueError("no state vector for SPHEREx at this time")
    return ",".join(f"{v:.9g}" for v in values)


def query(ra: float, dec: float, fov_arcmin: float, mjd: float) -> list[dict]:
    """One lookup, blocking. Raises on any failure."""
    jd = mjd + 2400000.5
    half = fov_arcmin / 120.0
    with httpx.Client(timeout=TIMEOUT_S, headers=HEADERS) as client:
        r = client.get(IDENTIFY_URL, params={
            "obs-time": f"{jd:.6f}", "xobs": _spacecraft(client, jd), "fov-ra-center": sexagesimal(ra, True), "fov-dec-center": sexagesimal(dec, False),
            "fov-ra-hwidth": f"{min(half / max(math.cos(math.radians(dec)), 0.01), 10):.4f}", "fov-dec-hwidth": f"{half:.4f}",
            "two-pass": "true", "mag-required": "false", "vmag-lim": str(LIMIT_MAG)})
        r.raise_for_status()
        return parse(r.json())


def _run(key: tuple) -> None:
    try:
        result = {"status": "ok", "objects": query(*key)}
    except Exception:          # the archive service failed or answered something unknown: say so, never "no objects"
        result = {"status": "unavailable", "objects": []}
    with _LOCK:
        _RUNNING.discard(key)
        _DONE[key] = result
        while len(_DONE) > _KEEP:
            _DONE.popitem(last=False)


def lookup(ra: float, dec: float, fov_arcmin: float, mjd: float, *, start=None) -> dict:
    """The kept answer, or start a background lookup. A failure is reported once and may then be asked again."""
    key = (round(ra, 5), round(dec, 5), round(fov_arcmin, 2), round(mjd, 4))
    if archive.OFFLINE:
        return {"status": "unavailable", "objects": []}
    with _LOCK:
        done = _DONE.get(key)
        if done:
            if done["status"] != "ok":
                del _DONE[key]
            return done
        if key in _RUNNING:
            return {"status": "working", "objects": []}
        if _RUNNING:
            return {"status": "busy", "objects": []}
        _RUNNING.add(key)
    (start or (lambda k: Thread(target=_run, args=(k,), daemon=True).start()))(key)
    return {"status": "working", "objects": []}
