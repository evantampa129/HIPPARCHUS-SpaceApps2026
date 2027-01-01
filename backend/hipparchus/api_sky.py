# Written mostly by an AI coding assistant (Anthropic Claude); see "The sky film" in docs/details.html.
"""GET /sky/frames: the north-up film of a position (hipparchus.skyview). Display only, never a measurement.

It downloads cutouts through the same loader, cache and budget gate as /analyze (at a wider default field), and the public guard treats it as the same slow
route: the same rate limit, daily allowance and epoch cap (a film over the cap is made with as many exposures as the cap allows).

Pipeline stage: EXPLAIN (display only).
Inputs : RA and Dec in degrees, a detector, a field of view.
Outputs: frames with dates and provenance, or an honest refusal. Nothing is synthesised when the archive is unavailable.
"""

from __future__ import annotations

import json
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from time import monotonic
from threading import Lock
from typing import Literal
from urllib.parse import parse_qsl

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from hipparchus import archive, catalogs, cutouts, filmcut, known_objects, pipeline, skyview, wise_history
from hipparchus import fov as fovmod
from hipparchus import progress as progressmod
from hipparchus.cache_io import atomic_write
from hipparchus.errors import CodedHTTPException

router = APIRouter(tags=["sky"])

# The film's default field is wider than the analysis cutout: a moving object needs room, and a position quoted at an older epoch still falls inside.
DEFAULT_FILM_FOV = 6.0
# The most exposures one film downloads when the caller names no limit.
MAX_EPOCHS = 60
# Finished films kept in memory (each is small: tens of PNGs of about a hundred pixels).
_KEEP = 24
GAIA_MAX = 60                 # the brightest stars sent with a film
GAIA_RETRY_S = 300.0          # how often a kept film without its star list asks for it again
_GAIA_TRIED: dict[tuple, float] = {}
_DONE: OrderedDict[tuple, dict] = OrderedDict()
_LOCK = Lock()


# The answer of GET /sky/frames. frontend/src/skyFilm.ts reads the same shape.
class Frame(BaseModel):
    first_date: str
    last_date: str
    mjd: float
    n_exposures: int
    wavelength_min_um: float
    wavelength_max_um: float
    obs_ids: list[str]
    png: str                      # data: URI
    change_png: str               # data: URI, this frame minus the first one


class Star(BaseModel):
    id: str
    ra: float
    dec: float
    pmra: float | None = None
    pmdec: float | None = None
    g: float | None = None


class Stars(BaseModel):
    status: Literal["ok", "unavailable"]
    server: str | None = None
    sources: list[Star]


class Exposure(BaseModel):
    obs_id: str
    url: str
    sha256: str                   # of the first prefix_bytes bytes of the file at url; of the whole file when prefix_bytes is null
    prefix_bytes: int | None = None   # absent in a prepared film made from whole files
    release: str | None = None
    wavelength_table_url: str | None = None
    wavelength_table_sha256: str | None = None


class DataSource(BaseModel):
    source: str
    doi: list[str]


class Film(BaseModel):
    size_px: int
    pixel_arcsec: float
    native_pixel_arcsec: float
    n_exposures: int
    orientation: str
    is_measurement: Literal[False]
    centre_no_data: bool
    visits: list[Frame]
    days: list[Frame]
    days_truncated: bool
    ra: float
    dec: float
    detector: str
    fov_arcmin: float
    archive_status: str | None
    n_available: int
    limit: int
    n_failed: int
    per_detector: dict[str, int]
    gaia: Stars
    exposures: list[Exposure]
    data: DataSource


def _gaia(ra: float, dec: float, fov_arcmin: float) -> dict:
    """Gaia DR3 stars that can fall on the film, for an optional overlay. A failed or impossible query is "unavailable", never "no stars"."""
    if archive.OFFLINE:
        return {"status": "unavailable", "sources": []}
    # Half the diagonal, plus room for a star that has crossed into the field since the catalogue's epoch.
    radius = min(fov_arcmin * 60 * 0.71 + 120.0, 600.0)
    answer = catalogs.gaia_cone(ra, dec, radius, timeout=15.0)
    if answer.get("status") != "ok":
        return {"status": "unavailable", "sources": []}
    rows = [{"id": str(r["source_id"]), "ra": r["ra"], "dec": r["dec"], "pmra": r.get("pmra"), "pmdec": r.get("pmdec"),
             "g": r.get("g") if r.get("g") is not None else r.get("phot_g_mean_mag")} for r in answer["rows"] if r.get("ra") is not None and r.get("dec") is not None]
    rows.sort(key=lambda r: r["g"] if r["g"] is not None else 99.0)
    return {"status": "ok", "server": answer.get("server"), "sources": rows[:GAIA_MAX]}


def _with_stars(key: tuple, film: dict) -> dict:
    """A kept film whose star query failed asks again, now and then: one outage must not hide the overlay until a restart."""
    if film["gaia"]["status"] == "ok" or archive.OFFLINE:
        return film
    with _LOCK:
        if monotonic() - _GAIA_TRIED.get(key, float("-inf")) < GAIA_RETRY_S:
            return film
        _GAIA_TRIED[key] = monotonic()
    film = {**film, "gaia": _gaia(film["ra"], film["dec"], film["fov_arcmin"])}
    with _LOCK:
        if key in _DONE:
            _DONE[key] = film
    return film


def _key(ra: float, dec: float, detector: str, arcmin: float, cap: int) -> tuple:
    return (ra, dec, detector, arcmin, cap)


def film_is_cached(query: str) -> bool:
    """True when this query string is answered from memory (the public guard does not count such a request)."""
    p = dict(parse_qsl(query))
    try:
        fov = fovmod.parse_fov(p.get("fov_arcmin") or str(DEFAULT_FILM_FOV))
        key = _key(float(p["ra"]), float(p["dec"]), p.get("detector", "SPHEREx-D3"), fov.arcmin, int(p.get("limit") or MAX_EPOCHS))
    except (KeyError, ValueError, fovmod.FovError):
        return False
    with _LOCK:
        return key in _DONE


def _load(ra: float, dec: float, detector: str, cap: int, size_deg: float, progress_id: str | None, tracker) -> dict:
    """pipeline.load_epochs with the film's short download (filmcut); a stop asked for by the visitor also prevents downloads not yet started."""
    extra: dict = {}
    sources: dict[str, dict] = {}
    if tracker:
        extra["progress"] = tracker
    if not archive.OFFLINE:
        def fetch(url, r, d, size):
            if tracker:
                progressmod._check(progress_id)
            got = filmcut.fetch(url, r, d, size)
            sources[got["url"]] = {k: got[k] for k in ("prefix_bytes", "wavelength_table_url", "wavelength_table_sha256") if k in got}
            return got
        extra["fetch_cutout"] = fetch
    return pipeline.load_epochs(ra, dec, detector, cap, size=size_deg, **extra) | {"film_sources": sources}


@router.get("/sky/frames", response_model=Film, response_model_exclude_unset=True)
def sky_frames(ra: float = Query(..., ge=0, lt=360), dec: float = Query(..., ge=-90, le=90),
               detector: str = Query("SPHEREx-D3", pattern=r"^SPHEREx-D[1-6]$"),
               limit: int | None = Query(None, ge=2, le=200),
               fov_arcmin: str | None = Query(None, max_length=64),
               progress_id: str | None = Query(None, max_length=32)) -> dict:
    """Every visit SPHEREx made to this patch of sky, as frames with north up. Slow the first time (it downloads cutouts from IRSA)."""
    try:
        fov = fovmod.parse_fov(fov_arcmin if fov_arcmin not in (None, "") else str(DEFAULT_FILM_FOV))
    except fovmod.FovError as e:
        raise HTTPException(422, str(e)) from None
    if progress_id is not None and not progressmod.valid_id(progress_id):
        raise HTTPException(422, "progress_id must be 8 to 32 hexadecimal digits.")
    cap = limit or MAX_EPOCHS
    key = _key(ra, dec, detector, fov.arcmin, cap)
    with _LOCK:
        kept = _DONE.get(key)
        if kept:
            _DONE.move_to_end(key)
    if kept:
        return _with_stars(key, kept)
    tracker = progressmod.Tracker(progress_id) if progress_id else None
    from hipparchus import api  # here, not at import: api imports this module
    if tracker:
        with api._LOCK:
            api._JOB_KEY[progress_id] = ("film", *key)      # so that POST /cancel/<id> finds this run
    stars = ThreadPoolExecutor(1)          # the Gaia list is asked while the pictures download, not after them
    pending = stars.submit(_gaia, ra, dec, fov.arcmin)
    try:
        try:
            loaded = _load(ra, dec, detector, cap, fov.size_deg, progress_id, tracker)
        except cutouts.FovUnavailable:
            raise CodedHTTPException(503, "fov_unavailable", fovmod.stored_only_message(fov, archive.PUBLIC_STORED_ONLY)) from None
        except progressmod.Cancelled:
            tracker.stage("cancelled")
            raise CodedHTTPException(409, "cancelled", "This run was cancelled.") from None
    finally:
        stars.shutdown(wait=False)
        if tracker:
            with api._LOCK:
                api._JOB_KEY.pop(progress_id, None)
    status = loaded["manifest"].get("archive_status")
    if status == "unavailable":
        if archive.OFFLINE:
            raise CodedHTTPException(503, "stored_only" if archive.PUBLIC_STORED_ONLY else "offline", archive.OFFLINE_MESSAGE)
        raise CodedHTTPException(503, "archive_down", "The IRSA archive could not be reached and no cached listing exists for this position.")
    if loaded["failed"] and not loaded["epochs"]:
        # Pictures are listed but none could be fetched: saying "no picture of this position" would be false.
        raise CodedHTTPException(503, "download_failed", "SPHEREx has pictures of this position, but none of them could be downloaded just now. Please try again later.")
    film = skyview.build(loaded["epochs"], ra, dec, fov.arcmin)
    counts: dict[str, int] = {}
    for o in loaded["manifest"]["observations"]:
        counts[o["detector"]] = counts.get(o["detector"], 0) + 1
    ids = {i for f in film["visits"] for i in f["obs_ids"]}
    out = {**film, "ra": ra, "dec": dec, "detector": detector, "fov_arcmin": fov.arcmin, "archive_status": status,
           "n_available": loaded["n_available"], "limit": cap, "n_failed": len(loaded["failed"]), "per_detector": counts,
           "gaia": pending.result(),
           "exposures": [{"obs_id": i, "url": p["cutout"]["url"], "sha256": p["cutout"]["sha256"],
                          "prefix_bytes": None, **loaded.get("film_sources", {}).get(p["cutout"]["url"], {}), "release": p["obs"].get("release")}
                         for i, p in sorted(loaded["provenance"].items()) if i in ids],
           "data": {"source": "NASA/IPAC Infrared Science Archive, SPHEREx Level-2 spectral images",
                    "doi": [archive.RELEASE_DOI[c] for c in archive.COLLECTIONS]}}
    if tracker:
        tracker.stage("done")
    # An incomplete film is not kept, so the next visit tries the missing files again.
    if status == "live" and not loaded["failed"] or archive.OFFLINE and not loaded["failed"]:
        with _LOCK:
            _DONE[key] = out
            _GAIA_TRIED[key] = monotonic()
            while len(_DONE) > _KEEP:
                _GAIA_TRIED.pop(_DONE.popitem(last=False)[0], None)
    return out


class OldPicture(BaseModel):
    date: str
    date_last: str
    telescope: str
    n_exposures: int
    image: str                    # data: URI


class History(BaseModel):
    ra: float
    dec: float
    fov_arcmin: float
    orientation: str
    frames: list[OldPicture]
    n_years: int                  # years the archive lists; fewer pictures than this means some could not be made
    partial: bool
    credit: str


def _history_file(ra: float, dec: float, arcmin: float):
    return archive.DATA_DIR / "cache" / "wise_film" / f"{ra:.5f}_{dec:+.5f}_{arcmin:g}.json"


def history_is_cached(query: str) -> bool:
    """True when this query string is answered from a kept answer (the public guard does not count such a request)."""
    p = dict(parse_qsl(query))
    try:
        fov = fovmod.parse_fov(p.get("fov_arcmin") or str(DEFAULT_FILM_FOV))
        return _history_file(float(p["ra"]), float(p["dec"]), fov.arcmin).is_file()
    except (KeyError, ValueError, fovmod.FovError):
        return False


@router.get("/sky/wise", response_model=History)
def sky_wise(ra: float = Query(..., ge=0, lt=360), dec: float = Query(..., ge=-90, le=90),
             fov_arcmin: str | None = Query(None, max_length=64), progress_id: str | None = Query(None, max_length=32)) -> dict:
    """One WISE or NEOWISE picture per year from 2010, north up, to stand before the SPHEREx pictures of the same field. Slow the first time."""
    try:
        fov = fovmod.parse_fov(fov_arcmin if fov_arcmin not in (None, "") else str(DEFAULT_FILM_FOV))
    except fovmod.FovError as e:
        raise HTTPException(422, str(e)) from None
    if progress_id is not None and not progressmod.valid_id(progress_id):
        raise HTTPException(422, "progress_id must be 8 to 32 hexadecimal digits.")
    path = _history_file(ra, dec, fov.arcmin)
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        pass
    from hipparchus import api  # here, not at import: api imports this module
    step = None
    if progress_id:
        progressmod.update(progress_id, stage="wise", n=0, checked=0, stored=False, _pictures=[])
        with api._LOCK:
            api._JOB_KEY[progress_id] = ("wise", ra, dec, fov.arcmin)      # so that POST /cancel/<id> finds this run

        def step(done: int, total: int) -> None:
            progressmod._check(progress_id)
            progressmod.update(progress_id, stage="wise", n=total, checked=done)
    try:
        out = wise_history.build(ra, dec, fov.arcmin, progress=step, **({"ready": lambda p: progressmod.add_picture(progress_id, p)} if progress_id else {}))
    except wise_history.Unavailable:
        if archive.OFFLINE:
            raise CodedHTTPException(503, "stored_only" if archive.PUBLIC_STORED_ONLY else "offline", archive.OFFLINE_MESSAGE) from None
        raise CodedHTTPException(503, "archive_down", "The IRSA archive could not be reached, so there is no list of WISE pictures for this position.") from None
    except progressmod.Cancelled:
        progressmod.update(progress_id, stage="cancelled")
        raise CodedHTTPException(409, "cancelled", "This run was cancelled.") from None
    finally:
        if progress_id:
            with api._LOCK:
                api._JOB_KEY.pop(progress_id, None)
            progressmod.update(progress_id, _pictures=[])       # the answer carries them all; no reason to keep them in memory
    if not out["frames"] and out["n_years"]:
        raise CodedHTTPException(503, "download_failed", "WISE has pictures of this position, but none of them could be downloaded just now. Please try again later.")
    if progress_id:
        progressmod.update(progress_id, stage="done")
    # A partial answer is not kept, so the next visit tries the missing files again.
    if not out["partial"]:
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(path, json.dumps(out).encode())
    return out


class KnownObject(BaseModel):
    name: str
    ra: float
    dec: float
    v: float | None
    rate_arcsec_h: float | None


class Known(BaseModel):
    status: Literal["ok", "working", "busy", "unavailable"]
    objects: list[KnownObject]
    limit_mag: float
    source: str


@router.get("/sky/known", response_model=Known)
def sky_known(ra: float = Query(..., ge=0, lt=360), dec: float = Query(..., ge=-90, le=90), fov_arcmin: float = Query(..., ge=2, le=12),
              mjd: float = Query(..., ge=60700, le=65000)):
    """Catalogued asteroids and comets JPL predicts inside the picture at that time. Predictions, not detections; ask again while "working"."""
    return {**known_objects.lookup(ra, dec, fov_arcmin, mjd), "limit_mag": known_objects.LIMIT_MAG,
            "source": "JPL Small-Body Identification API, observer: SPHEREx (position from JPL Horizons)"}
