"""The HTTP API behind our web page.

Pipeline stage: OBSERVE to EXPLAIN (HTTP front door of the whole pipeline).
Inputs : HTTP requests (position, epochs, options) and the stored evidence files.
Outputs: JSON responses: analyses, photometry, comparisons, provenance and health.
"""

from __future__ import annotations

import json
import math
import platform
import threading
import time
from concurrent.futures import Future
from datetime import UTC, datetime
import hashlib
from uuid import uuid4

import astropy
import astropy.units as u
import numpy as np
import reproject
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel

from hipparchus import (
    __version__,
    archive,
    compare,
    cutouts,
    quality,
    render,
    target_evidence,
)
from hipparchus import fov as fovmod
from hipparchus import calibration_floor, floor_text, position
from hipparchus import guard as guardmod
from hipparchus import progress as progressmod
from hipparchus.errors import CodedHTTPException, install as install_error_codes
from hipparchus.typography import typo_deep
from hipparchus.pipeline import analyze

from hipparchus.repo_links import blob as _blob  # noqa: E402
from hipparchus.method_info import PRIMARY_METHOD_VERSION as _METHOD_VERSION  # noqa: E402  (the primary method version named in the API description)

API_DESCRIPTION = (
    "HIPPARCHUS compares SPHEREx observations of the same sky position taken at different times and reports whether a source changed, with a verdict that follows one fixed display rule. "
    f"Method version {_METHOD_VERSION}. Student project, not NASA. This page lists every route; the three read-only stored routes below (the target list, the stored result of one star "
    "and how to reproduce it) have a one-line description and one example built from stored data. Worked calls with real responses: "
    f"/details.html#api-example-calls"
)
app = FastAPI(title="HIPPARCHUS", version=__version__, description=API_DESCRIPTION)
install_error_codes(app)

# The Vite dev server runs on another port, so the browser needs CORS to call us.
# We only serve GETs and nothing here is private, so a permissive policy is fine.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"], allow_headers=["*"])

# Preset targets. We use these APPROXIMATE coordinates (epoch 2026.0) only to
# centre the cutout. The external catalogues were unreachable when we set them,
# so we don't claim catalogue precision here; we measure the star's position in
# the images themselves.
TARGETS = [
    {"id": "rw_aur", "name": "RW Aurigae", "ra": 76.956, "dec": 30.401, "detector": "SPHEREx-D1",
     "why": "Young star known to vary; unsaturated in detector 1, so a real comparison is possible."},
    {"id": "barnard", "name": "Barnard's Star", "ra": 269.4463, "dec": 4.7667, "detector": "SPHEREx-D6",
     "why": "Very bright and fast-moving. It saturates SPHEREx, so the tool must refuse to compare it."},
    {"id": "wise0855", "name": "WISE 0855-0714", "ra": 133.7600, "dec": -7.2424, "detector": "SPHEREx-D6",
     "why": "The coldest known brown dwarf: faint, so this tests the limit of the data."},
]

# Public presets of the two official targets whose stored cutouts are operator-only (redistribution of SPHEREx cutouts is not stated by IRSA for SPHEREx): they are
# run live from IRSA at the moment of the click and nothing is baked into the image. Listed only when the stored-evidence preset of the same id is NOT available here.
LIVE_PRESETS = [
    {"id": "eps_indi_b", "name": "Epsilon Indi B", "ra": 331.096644, "dec": -56.80066, "detector": "SPHEREx-D3", "live": True,
     "why": "A brown dwarf that moves about 4.7 arcsec a year. The images are fetched live from the archive when you run it, and the quality rules decide per epoch what can be measured."},
    {"id": "r_dra", "name": "R Draconis", "ra": 248.167233, "dec": 66.755024, "detector": "SPHEREx-D1", "live": True,
     "why": "A bright Mira variable. The images are fetched live from the archive when you run it; epochs that fail the quality rules are shown as images with their flags and are never measured."},
]


# Live presets that are not already in the stored list.
def _live_presets(stored: list[dict]) -> list[dict]:
    have = {t["id"] for t in stored}
    return [t for t in LIVE_PRESETS if t["id"] not in have]


# We keep finished analyses in memory so we can serve the images after the JSON.
# One process, a handful of targets: a dict is enough, no database needed.
_RESULTS: dict[str, dict] = {}
_LOCK = threading.Lock()
_IN_FLIGHT: dict[tuple, Future] = {}
_JOB_KEY: dict[str, tuple] = {}     # progress id of a running leader request -> its request key (for POST /cancel/<id>)
_WAITERS: dict[tuple, int] = {}     # requests of other visitors waiting on the same key: a shared run is never stopped by one of them
_COMPLETE_TTL = 15 * 60
_INCOMPLETE_TTL = 15
_LOCAL_RESULT_LIMIT = 32


# Drops in-memory fields and turns numpy values into plain ones so the result can go out as JSON.
def _public(obj):
    # We drop in-memory fields (keys starting with "_", e.g. image arrays) and turn
    # numpy scalars into plain numbers, so the result can go out as JSON.
    if isinstance(obj, dict):
        return {k: _public(v) for k, v in obj.items() if not k.startswith("_")}
    if isinstance(obj, list):
        return [_public(v) for v in obj]
    if isinstance(obj, np.floating):
        obj = float(obj)
    if isinstance(obj, (np.integer, np.bool_)):
        return obj.item()
    if isinstance(obj, float) and not np.isfinite(obj):
        return None
    return obj


def _fov(raw: str | None) -> fovmod.Fov:
    """The field of view of a request; an unusable value is a 422 that says what is wrong (the public guard checks the same text first)."""
    try:
        return fovmod.parse_fov(raw)
    except fovmod.FovError as e:
        raise HTTPException(422, str(e)) from None


# Settings that change a result, recorded beside it.
def _config(size: float = cutouts.DEFAULT_SIZE_DEG) -> dict:
    # We record everything that changes the result next to it, so anyone can
    # rerun exactly the same analysis.
    return {
        "collections": list(archive.COLLECTIONS),
        "cutout_size_deg": size,
        "aperture_radius_px": quality.APERTURE_PX,
        "sky_annulus_px": [compare.SKY_INNER, compare.SKY_OUTER],
        "bad_flag_planes": sorted(quality.BAD_PLANES),
        "warning_flag_planes": sorted(quality.WARN_PLANES),
        "max_wavelength_shift_fraction_of_bandwidth": compare.MAX_DLAMBDA_FRACTION,
        "default_wavelength_source": quality.DEFAULT_WAVELENGTH_SOURCE,
        "same_visit_days": compare.SAME_VISIT_DAYS,
        "detection_sigma": compare.DETECTION_SIGMA,
        "zodi_subtracted": True,
        "software": {"hipparchus": __version__, "python": platform.python_version(),
                     "astropy": astropy.__version__, "numpy": np.__version__,
                     "reproject": reproject.__version__},
    }


# Liveness check.
@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


# Lists the preset targets, the stored-evidence ones and the live ones.
@app.get("/targets", summary="The targets", description="The list of preset stars with their position, detector, proper motion and how many stored epochs each has. Read-only, from stored data.",
         responses={200: {"description": "A list of targets (the first one is shown).", "content": {"application/json": {"example": [{"id": "rw_aur", "name": "RW Aurigae", "ra": 76.956, "dec": 30.401, "detector": "SPHEREx-D1", "stored_epochs": 56,
                                                                                                                         "has_motion_track": False, "why": "Young star known to vary; unsaturated in detector 1, so a real comparison is possible."}]}}}})
def targets() -> list[dict]:
    # The stored-evidence presets (Epsilon Indi B, R Draconis) are added only when the operator configured and verified the evidence directory; otherwise this is TARGETS.
    # has_motion_track tells the page whether /motion_track/{id} has anything to show, so it never asks (and logs a 404) for a target without that evidence.
    stored = target_evidence.presets()
    return [{**t, "has_motion_track": _has_motion_track(t["id"]), **_stored_facts(t)} for t in TARGETS + stored + _live_presets(stored)]


def _stored_facts(t: dict) -> dict:
    """What this server already holds for a preset, so the page can tell a stored result from a live run and can draw the path of the target without a lookup.

    stored_epochs: the number of verified stored cutouts of the preset (only when every cutout of its listing is stored; absent otherwise).
    proper_motion: the proper motion already stored in the repository for the preset (submission/evidence/catalog_match.json or target_catalog.json), at the 2026.0
    position the preset is given at. Nothing is looked up; absent when nothing is stored."""
    out: dict = {}
    if any(t["id"] == b["id"] for b in TARGETS) and _stored_preset(t["ra"], t["dec"], t["detector"]):
        out["stored_epochs"] = len(cutouts.preset_cutout_files([t]))
    if t.get("live"):
        v = _stored_verdict(t["id"])
        if v is not None:
            out["stored_verdict"] = v
    rec = position.stored_target(t)
    if rec is not None:
        out["proper_motion"] = {"pm_ra": rec["pm_ra"], "pm_dec": rec["pm_dec"], "at_year": position.REFERENCE_EPOCH, "main_id": rec["main_id"]}
    return out


TARGET_VERDICTS = archive.DATA_DIR.parent / "submission" / "evidence" / "target_verdicts.json"
_VERDICT_IDS = {"eps_indi_b": "eps_ind_b"}   # the preset id and the id of the stored verdict file differ for this one target


def _stored_verdict(target_id: str) -> dict | None:
    """The verdict the frozen stored evidence gives for a preset that is run live here (derived from stored evidence only; nothing is measured). Read as it is, never recomputed."""
    try:
        data = json.loads(TARGET_VERDICTS.read_text())
    except (OSError, ValueError):
        return None
    for rec in data.get("targets", []):
        if rec.get("id") == _VERDICT_IDS.get(target_id, target_id):
            return {"verdict": rec["verdict"], "label": rec.get("label")}
    return None


ROBUSTNESS = archive.DATA_DIR.parent / "submission" / "evidence" / "robustness.json"
# NF-01: the same checks recomputed with the current control-star floors. The frozen file above keeps the retired 12.5% floor and is not served as a current value.
ROBUSTNESS_CURRENT = ROBUSTNESS.with_name("robustness_current_floor.json")


def _stored_run(target_id: str) -> dict | None:
    """The stored run the stability table was computed on: its epoch count, read from the stored evidence file of the same target."""
    for path in sorted(ROBUSTNESS.parent.glob(f"{target_id}_spherex-d*.json")):
        try:
            ev = json.loads(path.read_text())
            return {"kind": "stored", "n_epochs": int(ev["n_epochs"]), "n_usable": int(ev["n_usable"]), "detector": str(ev.get("detector", "")), "file": path.name}
        except (OSError, ValueError, KeyError, TypeError):
            return None
    return None


@app.get("/robustness/{target_id}")
def robustness(target_id: str) -> dict:
    """Stability checks for a preset, precomputed by scripts/reproduce_robustness.py.

    Served from the saved file (real SPHEREx cutouts, archive listing from the
    cache), so it answers instantly and says so; it is not a live query.
    """
    if not ROBUSTNESS.exists():
        raise HTTPException(404, "No stability report has been computed yet.")
    d = json.loads((ROBUSTNESS_CURRENT if ROBUSTNESS_CURRENT.exists() else ROBUSTNESS).read_text())
    if target_id not in d["targets"]:
        raise HTTPException(404, f"No stability report for {target_id}.")
    e = d["targets"][target_id]
    return {"source": "precomputed from cached real SPHEREx cutouts (not a live archive query)",
            "run": _stored_run(target_id),
            "settings": d["settings"], "verdict": e["verdict"], "claims": e.get("claims", []),
            "stability": e.get("stability", []), "floors": e.get("floors"),
            "floor_note": d.get("floors", {}).get("note"),
            "trials": e.get("trials")}


PROPER_MOTION = archive.DATA_DIR.parent / "submission" / "evidence" / "proper_motion.json"
PROPER_MOTION_IDS = {"wise0855": "wise0855", "barnard": "barnard", "eps_ind_b": "eps_ind_b", "eps_indi_b": "eps_ind_b"}


# One epoch of a motion track: its time and its measured position.
class TrackEpoch(BaseModel):
    obs_id: str
    mjd: float
    ra: float
    dec: float
    sx_px: float
    sy_px: float
    pix_arcsec: float
    selected: bool


# Response shape of a motion track: fit, published values and epochs.
class MotionTrackResponse(BaseModel):
    label: str
    name: str
    fit: dict[str, float | int | str]
    published: dict[str, float | str] | None
    epochs: list[TrackEpoch]


def _has_motion_track(target_id: str) -> bool:
    """True when a measured proper-motion fit is stored for this target (the same condition under which /motion_track answers 200)."""
    key = PROPER_MOTION_IDS.get(target_id)
    if key is None or not PROPER_MOTION.exists():
        return False
    try:
        t = json.loads(PROPER_MOTION.read_text())["targets"].get(key)
    except (OSError, ValueError, KeyError):
        return False
    return bool(t) and t["fit"].get("status") == "measured"


@app.get("/motion_track/{target_id}", response_model=MotionTrackResponse)
def motion_track(target_id: str) -> dict:
    """The measured per-epoch positions and the fitted proper motion of a target (EXPERIMENTAL), from the stored evidence file.

    Display data only: positions are the stored centroids in RA/Dec, and nothing is measured here. 404 when no proper-motion evidence exists for the target
    or the target could not be measured (the page then draws nothing).
    """
    key = PROPER_MOTION_IDS.get(target_id)
    if key is None or not PROPER_MOTION.exists():
        raise HTTPException(404, f"No proper-motion evidence for {target_id}.")
    t = json.loads(PROPER_MOTION.read_text())["targets"].get(key)
    if not t or t["fit"].get("status") != "measured":
        raise HTTPException(404, f"No proper-motion measurement for {target_id}.")
    keep = ("obs_id", "mjd", "ra", "dec", "sx_px", "sy_px", "pix_arcsec", "selected")
    return {"label": "EXPERIMENTAL", "name": t["name"], "fit": t["fit"], "published": typo_deep(t.get("published")),
            "epochs": [{k: r[k] for k in keep} for r in t["epochs"] if r.get("fit")]}


PROPER_MOTION_PARALLAX = archive.DATA_DIR.parent / "submission" / "evidence" / "proper_motion_parallax.json"


RDRA_OPTICAL = archive.DATA_DIR.parent / "submission" / "evidence" / "rdra_optical.json"


@app.get("/optical_check/{target_id}")
def optical_check(target_id: str) -> dict:
    """The ASAS-SN optical light curve of R Draconis on the SPHEREx dates (stored evidence, display only; SPHEREx itself gives no measurement for this star)."""
    if target_id != "r_dra" or not RDRA_OPTICAL.exists():
        raise HTTPException(404, f"No optical check for {target_id}.")
    out = json.loads(RDRA_OPTICAL.read_text())
    # Display additions (the stored file stays frozen): the card is labelled EXPERIMENTAL and carries the same ASAS-SN acknowledgement as the RW Aurigae card, read from its stored file.
    out.setdefault("label", "EXPERIMENTAL")
    if RW_AUR_EXTERNAL.exists():
        out.setdefault("acknowledgement", json.loads(RW_AUR_EXTERNAL.read_text()).get("acknowledgement", ""))
    return typo_deep(out)


RW_AUR_EXTERNAL = archive.DATA_DIR.parent / "submission" / "evidence" / "external_check_rw_aur.json"
_MONTHS = {"sep2025": "September 2025", "mar2026": "March 2026", "sep2026": "September 2026"}


@app.get("/external_check/{target_id}")
def external_check(target_id: str) -> dict:
    """The independent ASAS-SN check of RW Aurigae (stored evidence file, display only: nothing is measured or fetched here; frozen file external_check_rw_aur.json)."""
    if target_id != "rw_aur" or not RW_AUR_EXTERNAL.exists():
        raise HTTPException(404, f"No external check for {target_id}.")
    e = json.loads(RW_AUR_EXTERNAL.read_text())
    pairs = []
    for key, p in e["primary"]["pairs"].items():
        a, b = key.split("->")
        if not p.get("covered"):
            continue
        pairs.append({"from": _MONTHS.get(a, a), "to": _MONTHS.get(b, b), "delta_mag": p["delta_mag"], "ground_direction": p["ground_direction"],
                      "spherex_direction": p["spherex_direction"], "outcome": p["outcome"]})
    out = {"name": "RW Aurigae", "label": e["label"], "service": e["source"]["service"], "verdict": e["verdict"], "pairs": pairs,
            "caveats": e["caveats"], "saturated_rows_after_mjd_60800": e.get("saturated_rows_after_mjd_60800"), "acknowledgement": e["acknowledgement"]}
    return typo_deep(out)


from .shift_stack_summary import Summary as ShiftStackSummaryModel

SHIFT_STACK_EVIDENCE = archive.DATA_DIR.parent / "submission" / "evidence" / "shift_stack_real.json"


@app.get("/shift_stack_summary", response_model=ShiftStackSummaryModel)
def shift_stack_summary() -> dict:
    """The stored shift-and-stack study with its false-alarm rates on real cutouts (EXPERIMENTAL, simulated movers; stored file, display only)."""
    if not SHIFT_STACK_EVIDENCE.exists():
        raise HTTPException(404, "No stored shift-and-stack study on this server.")
    from .shift_stack_summary import summarize
    return typo_deep(summarize(json.loads(SHIFT_STACK_EVIDENCE.read_text())))


@app.get("/motion_summary/{target_id}")
def motion_summary(target_id: str) -> dict:
    """The motion-first summary of a mover: speed and direction of the parallax-corrected fit, the catalogue values with their sources, and the old fit for comparison.

    Display data from the stored evidence file (submission/evidence/proper_motion_parallax.json, a separate path from the frozen proper_motion.json). Nothing is measured here.
    404 when no such evidence exists for the target."""
    key = PROPER_MOTION_IDS.get(target_id)
    if key is None or not PROPER_MOTION_PARALLAX.exists():
        raise HTTPException(404, f"No proper-motion summary for {target_id}.")
    t = json.loads(PROPER_MOTION_PARALLAX.read_text())["targets"].get(key)
    if not t or t["new_fit_with_parallax"].get("status") != "measured":
        raise HTTPException(404, f"No proper-motion summary for {target_id}.")
    f, old = t["new_fit_with_parallax"], t["old_fit_stored"]
    cats = [{"label": c["catalogue"]["label"], "source": c["catalogue"]["source"], "reliable": c["catalogue"]["reliable"],
             "speed_arcsec_yr": c["new_fit"]["catalogue_total_arcsec_yr"], "bearing_deg": c["new_fit"]["catalogue_bearing_deg"],
             "difference_sigma": max((c["new_fit"]["diff_E_sigma"], c["new_fit"]["diff_N_sigma"]), key=abs), "agrees": c["new_fit"]["agrees_within_3_sigma"]} for c in t["comparisons"]]
    out = {"name": t["name"], "label": "EXPERIMENTAL", "speed_arcsec_yr": f["mu_total_arcsec_yr"], "speed_err": f["mu_total_err"],
            "bearing_deg": f["bearing_deg"], "compass": f["compass"], "baseline_days": f["baseline_days"], "n_epochs": f["n_selected"],
            "parallax_mas": t["parallax"]["value_mas"], "parallax_source": t["parallax"]["source"],
            "old_speed_arcsec_yr": old["mu_total_arcsec_yr"], "old_speed_err": old["mu_total_err"],
            "catalogues": cats, "gaia_note": t.get("gaia_note")}
    return typo_deep(out)


@app.get("/observations")
def observations(ra: float = Query(..., ge=0, lt=360), dec: float = Query(..., ge=-90, le=90),
                 fov_arcmin: str | None = Query(None, max_length=64)) -> dict:
    """Every SPHEREx exposure covering the position, grouped later by the UI.

    The listing is a position search (a circle of 3.6 arcsec), so it does not depend on the field of view and is the same listing for every value. A non-default
    field adds a `fov` block that says whether the cutouts of that size can be served here; the default field adds nothing."""
    choice = _fov(fov_arcmin)
    m = target_evidence.stored_listing(ra, dec) or archive.query(ra, dec)     # a stored target's verified listing, else exactly what it always was
    counts: dict[str, int] = {}
    for o in m["observations"]:
        counts[o["detector"]] = counts.get(o["detector"], 0) + 1
    out = {**m, "per_detector": counts}
    if not choice.is_default:
        live = not (archive.OFFLINE or cutouts.OFFLINE)
        out["fov"] = {"fov_arcmin": choice.arcmin, "cutout_size_deg": choice.size_deg, "cutouts_available": live,
                      "message": ("Cutouts of this size are downloaded from the archive when you analyse." if live else
                                  fovmod.stored_only_message(choice, archive.PUBLIC_STORED_ONLY))}
    return out


def result_is_cached(query: str) -> bool:
    """True when this exact /analyze request (as the application will see it, after the guard rewrote it) is already answered from memory.
    The guard uses it so that showing a result again does not count against the rate limit or the daily live allowance."""
    from urllib.parse import parse_qsl
    p = dict(parse_qsl(query))
    try:
        ra, dec, detector = float(p["ra"]), float(p["dec"]), p["detector"]
        limit = int(p["limit"]) if "limit" in p else None
        choice = _fov(p.get("fov_arcmin"))
    except (KeyError, ValueError, HTTPException):
        return False
    src = p.get("wavelength_source") or quality.DEFAULT_WAVELENGTH_SOURCE
    key = (ra, dec, detector, limit, src) if choice.is_default else (ra, dec, detector, limit, src, choice.arcmin)
    with _LOCK:
        return any(item.get("request") == key and item["expires_at"] > time.monotonic() for item in _RESULTS.values())


def _stored_preset(ra: float, dec: float, detector: str) -> bool:
    """True when the request is for one of the preset positions and every cutout of its listing is already in the cache (baked or downloaded earlier).
    Only the file names are checked here (no file is read); pipeline.load_epochs verifies the files themselves before it says "stored" again."""
    for t in TARGETS:
        if (ra, dec, detector) == (t["ra"], t["dec"], t["detector"]):
            names = cutouts.preset_cutout_files([t])
            return bool(names) and all((cutouts.CACHE_DIR / n).is_file() for n in names)
    return False


def _stored_preset_target(ra: float, dec: float, detector: str, r: dict) -> dict | None:
    """The preset whose stored files alone made this analysis: no live listing, no failed download, every stored cutout used. None otherwise (then it is a live run)."""
    cap = r.get("epoch_cap")
    capped = bool(cap and cap.get("available") is not None and cap["available"] > cap.get("used", 0))
    if r.get("archive_status") == "live" or r.get("failed_downloads") or capped or not _stored_preset(ra, dec, detector):
        return None
    return next(t for t in TARGETS if (ra, dec, detector) == (t["ra"], t["dec"], t["detector"]))


def stable_aid(*parts: object) -> str:
    """An analysis id that depends only on what the result is made of (A7 item 7): a stored result keeps the same id on every visit, after a restart and after the memory cache expired."""
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:16]


def _finish_analysis(r: dict, size_deg: float, aid: str | None = None) -> str:
    """The steps every finished analysis gets before it is stored: an id, the time, the configuration, the pair numbers and the calibration floor. Returns the id.
    A live analysis gets a fresh random id; a stored result passes its own stable one."""
    aid = aid or uuid4().hex[:16]
    r["analysis_id"] = aid
    r["generated_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    r["config"] = _config(size_deg)
    # We number the pairs so the UI can ask for their images.
    floor = calibration_floor.load()
    for i, c in enumerate(r["comparisons"] + r["null_tests"]):
        c["pair_id"] = i
        # Next to the statistical significance, never instead of it: the floor measured from the stored control stars, the control-star check against it,
        # and whether the source is barely detected (S/N < 3) in either epoch.
        calibration_floor.annotate(c, floor)
        # The pixel solid angle of the grid the pair was measured on (epoch a's), so the page can offer mJy in the aperture as the Spectral Explorer does.
        ep_a = next((e for e in r["_epochs"] if e.obs_id == c["a"]), None)
        if ep_a is not None:
            c["sr_per_pixel"] = float(u.Quantity(ep_a.wcs.proj_plane_pixel_area(), u.deg ** 2).to_value(u.sr))
    r["calibration_floor"] = ({k: floor[k] for k in ("floor", "interval_68", "upper_95", "n_ratios", "method", "label", "caveats")} if floor else None)
    control = floor_text.control_floor()
    if r["calibration_floor"] and control:
        r["calibration_floor"]["control_floor"] = control   # optional field: the EXPERIMENTAL value shown beside the published one
    return aid


@app.get("/analyze")
def run_analysis(ra: float = Query(..., ge=0, lt=360), dec: float = Query(..., ge=-90, le=90),
                 detector: str = Query(..., pattern=r"^SPHEREx-D[1-6]$"),
                 limit: int | None = Query(None, ge=2, le=200),
                 wavelength_source: str | None = Query(None, pattern=r"^(wcs|wcs_nosip|cwave)$"),
                 fov_arcmin: str | None = Query(None, max_length=64),
                 progress_id: str | None = Query(None, max_length=32)) -> dict:
    """Download, check and compare every epoch of one detector. Slow the first time.

    progress_id (optional): an id the page makes up (8 to 32 hex digits); GET /progress/<id> then tells how far this request is while it runs.

    fov_arcmin (optional, hipparchus.fov): the side of the cutout in arcminutes; absent = the default 3 arcmin. The field is part of the key of the result, of the
    in-flight request and of every cutout, so an answer for one field is never served for another. A non-default field needs a live archive request: a stored-only or
    offline server answers 503 (nothing downloaded) unless it holds verified cutouts of that size."""
    choice = _fov(fov_arcmin)
    if progress_id is not None and not progressmod.valid_id(progress_id):
        raise HTTPException(422, "progress_id must be 8 to 32 hexadecimal digits.")
    tracker = progressmod.Tracker(progress_id, stored=_stored_preset(ra, dec, detector) if choice.is_default else False) if progress_id else None
    src = wavelength_source or quality.DEFAULT_WAVELENGTH_SOURCE
    key = (ra, dec, detector, limit, src) if choice.is_default else (ra, dec, detector, limit, src, choice.arcmin)
    with _LOCK:
        cached = next((item for item in reversed(_RESULTS.values()) if item.get("request") == key), None)
        if cached is not None and cached["expires_at"] > time.monotonic():
            if tracker:
                tracker.stage("done")
            return cached["public"]
        pending = _IN_FLIGHT.get(key)
        leader = pending is None
        if leader:
            pending = _IN_FLIGHT[key] = Future()
            if progress_id:
                _JOB_KEY[progress_id] = key
        else:
            _WAITERS[key] = _WAITERS.get(key, 0) + 1
    if not leader:
        try:
            if tracker:
                tracker.stage("waiting")
            out = pending.result()
        finally:
            with _LOCK:
                _WAITERS[key] = _WAITERS.get(key, 1) - 1
                if _WAITERS[key] <= 0:
                    _WAITERS.pop(key, None)
        if tracker:
            tracker.stage("done")
        return out
    try:
        try:
            # A request without a limit of its own was given the server's cap by the guard; stored cutouts cost no download, so they are all used.
            r = analyze(ra, dec, detector, limit, wavelength_source=src, **({} if choice.is_default else {"size": choice.size_deg}),
                        **({"progress": tracker} if tracker else {}), all_if_cached=limit is None or limit >= guardmod.Settings.from_env().max_epochs)
        except cutouts.FovUnavailable:
            raise CodedHTTPException(503, "fov_unavailable", fovmod.stored_only_message(choice, archive.PUBLIC_STORED_ONLY)) from None
        if r["archive_status"] == "unavailable":
            if archive.OFFLINE:
                raise CodedHTTPException(503, "stored_only" if archive.PUBLIC_STORED_ONLY else "offline", archive.OFFLINE_MESSAGE)
            raise CodedHTTPException(503, "archive_down", "The IRSA archive could not be reached and no cached listing exists for this position.")
        # A pair ID identifies an index within this particular result. Refreshing
        # the same request must not change what an already-open pair URL returns.
        t = _stored_preset_target(ra, dec, detector, r) if choice.is_default else None
        if t is not None:
            r["stored_result"] = {"id": t["id"], "name": t["name"]}
        aid = _finish_analysis(r, choice.size_deg)
        pub = _public(r)
        complete = r["archive_status"] == "live" and not r["failed_downloads"]
        ttl = _COMPLETE_TTL if complete else _INCOMPLETE_TTL
        with _LOCK:
            _RESULTS[aid] = {"request": key, "full": r, "public": pub, "expires_at": time.monotonic() + ttl}
            if len(_RESULTS) > _LOCAL_RESULT_LIMIT:
                _RESULTS.pop(next(iter(_RESULTS)))
        pending.set_result(pub)
        if tracker:
            tracker.stage("done")
        return pub
    except progressmod.Cancelled:
        # The owner stopped this run. Nothing was stored for it (no result, no half-written cache file).
        if tracker:
            tracker.stage("cancelled")
        pending.set_exception(CodedHTTPException(409, "cancelled", "This run was cancelled."))
        raise CodedHTTPException(409, "cancelled", "This run was cancelled.") from None
    except BaseException as error:
        pending.set_exception(error)
        raise
    finally:
        with _LOCK:
            del _IN_FLIGHT[key]
            if progress_id:
                _JOB_KEY.pop(progress_id, None)


@app.post("/cancel/{pid}")
def cancel_run(pid: str) -> dict:
    """Stop the visitor's own running live analysis (the page's progress id is the job id). It stops at the next safe point, stores nothing and frees the slot.

    status: "cancelled" (the run stopped, confirmed here), "not_confirmed" (asked, but it had not stopped within 5 s: it may still finish), "already_finished" (it was done or
    already cancelled), "shared" (another visitor's request waits on the same run, so it is not stopped), "unknown" (no such running job)."""
    if not progressmod.valid_id(pid):
        raise HTTPException(422, "job id must be 8 to 32 hexadecimal digits.")
    with _LOCK:
        key = _JOB_KEY.get(pid)
        shared = key is not None and _WAITERS.get(key, 0) > 0
    if key is None:
        stage = progressmod.read(pid)["stage"]
        return {"status": "already_finished" if stage in ("done", "cancelled") else "unknown"}
    if shared:
        return {"status": "shared"}
    if not progressmod.request_cancel(pid):
        return {"status": "unknown"}
    for _ in range(50):
        if progressmod.read(pid)["stage"] == "cancelled":
            return {"status": "cancelled"}
        time.sleep(0.1)
    return {"status": "not_confirmed"}


@app.get("/progress/{pid}")
def progress(pid: str, pictures_after: int | None = Query(None, ge=0, le=100)) -> dict:
    """How far a running /analyze request is (the page sends its own progress_id). Unknown or expired ids answer stage "unknown", never an error.

    pictures_after (optional): while GET /sky/wise runs, also send "pictures": the yearly pictures made so far, from this one on."""
    if not progressmod.valid_id(pid):
        raise HTTPException(422, "progress id must be 8 to 32 hexadecimal digits.")
    return progressmod.read(pid, pictures_after)


# Finds a stored analysis by id, or rebuilds it for a verified stored target.
def _get(aid: str) -> dict:
    with _LOCK:
        if aid in _RESULTS:
            return _RESULTS[aid]["full"]
    # The analysis of a verified stored target (target_evidence) is rebuilt on demand, so its URLs survive eviction and a restart.
    stored = target_evidence.lookup(aid)
    if stored is None:
        raise HTTPException(404, "Unknown analysis; run /analyze first.")
    return stored


# Serves one epoch of an analysis as a PNG.
@app.get("/analysis/{aid}/epoch/{obs_id}.png")
def epoch_image(aid: str, obs_id: str) -> Response:
    r = _get(aid)
    ep = next((e for e in r["_epochs"] if e.obs_id == obs_id), None)
    if ep is None:
        raise HTTPException(404, "No such epoch in this analysis.")
    # We use one brightness scale for every epoch of the target, so the playback
    # shows real changes and not changes of display stretch.
    if "_limits" not in r:
        r["_limits"] = render.stretch_limits(*[np.where(e.bad, np.nan, e.image) for e in r["_epochs"] if e.usable] or
                                             [r["_epochs"][0].image])
    return Response(render.epoch_png(ep.image, ep.bad, ep.x, ep.y, r["_limits"]), media_type="image/png")


@app.get("/analysis/{aid}/animation.{fmt}")
def epoch_animation(aid: str, fmt: str, speed: float = 1.0, flagged: bool = True) -> Response:
    """The image series of the player as a GIF (or an MP4 when ffmpeg is installed), built from the same epoch images with the date burned into each frame."""
    from hipparchus import animation
    if fmt not in ("gif", "mp4"):
        raise HTTPException(404, "The animation is a GIF or an MP4.")
    if fmt == "mp4" and not animation.ffmpeg_available():
        raise HTTPException(501, "MP4 needs ffmpeg, which is not installed on this server; the GIF is available.")
    r = _get(aid)
    seq = animation.sequence(r["_epochs"], flagged)
    if len(seq) < 2:
        raise HTTPException(409, "An animation needs at least two frames; this series has fewer.")
    if "_limits" not in r:
        r["_limits"] = render.stretch_limits(*[np.where(e.bad, np.nan, e.image) for e in r["_epochs"] if e.usable] or
                                             [r["_epochs"][0].image])
    frames = [animation.burn_label(render.epoch_png(e.image, e.bad, e.x, e.y, r["_limits"]), (e.date_obs or "")[:10], not e.usable) for e in seq]
    try:
        body = animation.build_gif(frames, speed) if fmt == "gif" else animation.build_mp4(frames, speed)
    except RuntimeError as exc:
        raise HTTPException(500, str(exc)) from exc
    return Response(body, media_type="image/gif" if fmt == "gif" else "video/mp4",
                    headers={"Content-Disposition": f'attachment; filename="hipparchus_{aid}.{fmt}"'})


# Serves one image of a pair (A, B, difference or z) as a PNG.
@app.get("/analysis/{aid}/pair/{pid}/{kind}.png")
def pair_image(aid: str, pid: int, kind: str) -> Response:
    r = _get(aid)
    pairs = r["comparisons"] + r["null_tests"]
    if not 0 <= pid < len(pairs) or kind not in ("a", "b", "diff", "z"):
        raise HTTPException(404, "No such pair or image kind.")
    c = pairs[pid]
    arr = c["_arrays"]
    ep_a = next(e for e in r["_epochs"] if e.obs_id == c["a"])
    if kind in ("a", "b"):
        lim = render.stretch_limits(arr["a"], arr["b"])
        bad = ep_a.bad | ~np.isfinite(arr[kind])
        png = render.epoch_png(arr[kind], bad, ep_a.x, ep_a.y, lim)
    elif kind == "diff":
        png = render.diff_png(arr["diff"], ep_a.x, ep_a.y)
    else:
        png = render.z_png(arr["z"], ep_a.x, ep_a.y)
    return Response(png, media_type="image/png")


@app.get("/analysis/{aid}/evidence.json")
def evidence(aid: str) -> Response:
    """The full result as a downloadable file: identifiers, checksums, settings and outputs."""
    r = _get(aid)
    # The run date (generated_at) stays in memory for the page but is never written into the download.
    body = json.dumps({k: v for k, v in _public(r).items() if k != "generated_at"}, indent=1, allow_nan=False)
    return Response(body, media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="hipparchus_{aid}.json"'})

STORED_TARGET_RADIUS_DEG = 0.01   # the same radius the page uses to open a stored star from a position (frontend/src/urlstate.ts PRESET_RADIUS_DEG)


def infer_stored_target(analysis: dict) -> str | None:
    """The id of the stored target (preset) an analysis sits on: same detector and within STORED_TARGET_RADIUS_DEG of its position, else None."""
    try:
        ra, dec, det = float(analysis["ra"]), float(analysis["dec"]), str(analysis.get("detector", ""))
    except (KeyError, TypeError, ValueError):
        return None
    best, best_d = None, STORED_TARGET_RADIUS_DEG
    for t in TARGETS:
        if t["detector"] != det:
            continue
        d = math.hypot((ra - t["ra"]) * math.cos(math.radians(dec)), dec - t["dec"])
        if d <= best_d:
            best, best_d = t["id"], d
    return best


@app.get("/analysis/{aid}/checks")
def analysis_checks(aid: str, target: str | None = Query(None, max_length=64)) -> dict:
    """The "Why not?" checklist: every check this analysis has to survive, from outputs it already has (no new measurement)."""
    from hipparchus import target_checks
    analysis = _get(aid)
    rob = None
    # The page named the target only when the form held the preset's exact text, so a stored analysis opened any other way (a name search,
    # a link, a typed position that falls on the star) said "no stored stability run" while Judge Mode said 25 of 25. The analysis knows where it is: use that.
    target = target or infer_stored_target(analysis)
    if target:
        try:
            rob = robustness(target)
        except HTTPException:
            rob = None
    return _public(target_checks.build(analysis, rob))


def _report_identity(r: dict, pub: dict) -> dict:
    """Name a report of a preset position: the target and its coordinates, and "stored result" when every exposure came from the stored cutouts."""
    if pub.get("target_evidence"):
        return pub
    ra, dec, det = pub.get("ra"), pub.get("dec"), pub.get("detector")
    t = next((t for t in TARGETS + LIVE_PRESETS if (ra, dec, det) == (t["ra"], t["dec"], t["detector"])), None)
    if t is None:
        return pub
    cap = pub.get("epoch_cap")
    stored = (r.get("archive_status") != "live" and not pub.get("failed_downloads") and _stored_preset(ra, dec, det)
              and not (cap and cap.get("available") is not None and cap["available"] > cap.get("used", 0)))
    why = f"Stored result of the preset target {t['name']}." if stored else f"Live analysis of the preset target {t['name']}."
    out = {**pub, "target": {"name": t["name"], "ra": ra, "dec": dec, "why": why}}
    if stored:
        out["target_evidence"] = {"name": t["name"]}
    return out


@app.get("/analysis/{aid}/report.tex.zip")
def report_tex_zip(aid: str) -> Response:
    """The LaTeX source of this analysis as a zip (report.tex, figures, evidence.json). The PDF route compiles the same source when TeX is installed."""
    from hipparchus import minireport_tex
    r = _get(aid)
    pub = _report_identity(r, json.loads(json.dumps(_public(r), allow_nan=False)))
    if not pub.get("comparisons") and not pub.get("epochs"):
        raise HTTPException(404, "This analysis has no epochs to report.")
    return Response(minireport_tex.live_source_zip(pub), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="hipparchus_{aid}_latex.zip"'})


@app.get("/analysis/{aid}/report.pdf", include_in_schema=False)
def report_pdf(aid: str) -> Response:
    """The report of this analysis as a PDF, compiled on the server from the same report.tex the .tex.zip holds (no shell escape, time and size limits)."""
    from hipparchus import minireport, minireport_tex, pdf_compile
    r = _get(aid)
    pub = _report_identity(r, json.loads(json.dumps(_public(r), allow_nan=False)))
    pub.pop("generated_at", None)
    if not pub.get("comparisons") and not pub.get("epochs"):
        raise HTTPException(404, "This analysis has no epochs to report.")
    try:
        data = pdf_compile.compile_pdf(minireport_tex.render_tex_live(pub),
                                       {f"{n}.png": b for n, b in minireport.figures_from_evidence(pub, "change").items()})
    except pdf_compile.PdfUnavailable as e:
        raise HTTPException(503, str(e))
    except pdf_compile.PdfBusy as e:
        raise HTTPException(429, str(e), headers={"Retry-After": "5"})
    except pdf_compile.PdfFailed as e:
        raise HTTPException(500, str(e))
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="hipparchus_{aid}.pdf"'})


# We keep the explorer endpoints (sky, spectrum, native pixels) in their own router.
from hipparchus.api_explore import router as explore_router

app.include_router(explore_router)

# Reproduction bundles and mini reports, served from the published evidence.
from hipparchus import api_repro

app.include_router(api_repro.router)

# Position parsing / proper motion / official-target coverage: pure computation on stored evidence (works in stored-only mode).
from hipparchus import api_position

app.include_router(api_position.router)

# Stored cutouts of Epsilon Indi B and R Draconis from an operator-supplied directory (inactive unless HIPPARCHUS_TARGET_EVIDENCE_DIR is set).
from hipparchus import api_target_evidence

app.include_router(api_target_evidence.router)

# Exploratory image combination, per-detector co-add spectra and the predicted-motion overlay (read-only; derived from an already
# analysed result; every response carries is_measurement=False). Routes: /combine/{aid}, /combine/{aid}/image.png, /motion, /spectrum.
from hipparchus import api_combine

app.include_router(api_combine.router)

# The north-up film of a position (display only). The public guard limits it exactly like /analyze.
from hipparchus import api_sky

app.include_router(api_sky.router)

# Classroom mode: a random class code and anonymous counts per choice, in memory for 24 hours. No request body, no identity.
from hipparchus import api_class

app.include_router(api_class.router)
