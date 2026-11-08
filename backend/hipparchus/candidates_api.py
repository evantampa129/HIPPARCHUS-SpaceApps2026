"""Read-only Candidate Explorer API: serves the stored candidate evidence, nothing more.

Scientific status rules (strict):
  * a candidate is never a discovery: `is_discovery` is always False;
  * the nominal significance is an uncalibrated score, not a p-value or a probability;
  * this module only loads and re-shapes stored JSON. It computes no science.

Pipeline stage: EXPLAIN (Candidate Explorer API, read-only).
Inputs : stored candidate evidence JSON.
Outputs: re-shaped candidate records; never a discovery claim.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from pathlib import Path
from typing import Any, Literal

import numpy as np
from astropy.io import fits
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, FiniteFloat

from hipparchus import quality

# Evidence directory: submission/benchmark in the repository. Tests point this elsewhere.
EVIDENCE_DIR = Path(__file__).resolve().parents[2] / "submission" / "benchmark"
CANDIDATES_FILE = "discovery_candidates.json"
INVESTIGATION_FILE = "candidate_investigation.json"
SINGLE_PIXEL_FILE = "candidate1_single_pixel_check.json"
SIMULTANEOUS_D4_FILE = "candidate1_simultaneous_d4.json"
MANIFEST_FILE = "discovery_field_manifest.json"  # development field only: lists the exposures and their cache paths

# Cutout stamps: FITS paths come only from the manifest, resolved under REPO_ROOT / CACHE_SUBDIR.
REPO_ROOT = Path(__file__).resolve().parents[2]
CACHE_SUBDIR = "data/cache"
STAMP_DEFAULT = 21
STAMP_MAX = 31          # hard cap: at most 31 x 31 pixels per plane
OBS_ID_PATTERN = r"^[0-9A-Za-z_]{1,64}$"
_OBS_RE = re.compile(OBS_ID_PATTERN)

MAX_FILE_BYTES = 8 * 1024 * 1024  # evidence files are ~100 kB; refuse anything absurd
ID_PATTERN = r"^hc-[0-9a-f]{12}$"
_ID_RE = re.compile(ID_PATTERN)

STATUSES = ("UNCALIBRATED", "INCONCLUSIVE", "REQUIRES_REVIEW", "SUPPORTED_CANDIDATE", "REJECTED")
# The same five names as a type, so the OpenAPI schema carries the enum the frontend declares
# (tests/test_api_contracts.py checks both against each other).
ScientificStatus = Literal["UNCALIBRATED", "INCONCLUSIVE", "REQUIRES_REVIEW", "SUPPORTED_CANDIDATE", "REJECTED"]
NOTICE = "Candidates are not confirmed discoveries; hipparchus is not endorsed by NASA."
VALIDITY_NOT_CALIBRATED = "NOT_CALIBRATED: nominal significance only; no valid p-value"
VALIDITY_ASSUMPTIONS = "assumptions stated, not verified"

router = APIRouter(prefix="/api/candidates", tags=["candidates"])


# ---------- response models ----------

# Response shape for the scientific status of a candidate.
class Status(BaseModel):
    scientific_status: ScientificStatus
    is_discovery: bool                # always False: derive_status never returns True (tests/test_sdk.py relies on this being plain bool)
    statistical_validity: str
    status_reasons: list[str]
    note: str | None                  # always sent (null when absent): the page types it as required


# Response shape for a source file: path, hash and size.
class Provenance(BaseModel):
    path: str
    sha256: str
    size_bytes: int


# Response shape for one candidate in the list.
class CandidateSummary(BaseModel):
    candidate_id: str
    ra: float | None
    dec: float | None
    field: str | None
    state: str | None
    status: Status
    n_measurements: int
    max_abs_nominal_significance: float | None
    headline_limitation: str | None


# Response shape for the candidate list.
class CandidateList(BaseModel):
    notice: str
    candidates: list[CandidateSummary]
    provenance: list[Provenance]


# Response shape for one measurement of a candidate.
class Measurement(BaseModel):
    pair_kind: str | None
    obs_a: str | None
    obs_b: str | None
    mjd_a: float | None
    mjd_b: float | None
    wavelength_a_um: float | None
    wavelength_b_um: float | None
    flux_a: float | None
    flux_b: float | None
    uncertainty_a: float | None
    uncertainty_b: float | None
    delta_flux: float | None
    delta_flux_uncertainty: float | None
    nominal_significance: float | None
    group: str | None
    source_kind: str | None
    quality_note: str | None


# Response shape for one investigation note.
class InvestigationEntry(BaseModel):
    source: str
    label: str | None
    text: str | None
    details: Any | None


# Response shape for the full record of a candidate.
class CandidateDetail(BaseModel):
    notice: str
    candidate_id: str
    ra: float | None
    dec: float | None
    field: str | None
    state: str | None
    status: Status
    statistic: dict[str, Any]
    n_tests_in_run: int | None
    measurements: list[Measurement]
    negative_controls: Any | None
    limitations: list[str]
    investigation: list[InvestigationEntry]
    provenance: list[Provenance]


# Response shape for one exposure that has a cutout.
class CutoutRef(BaseModel):
    obs_id: str
    detector: str | None
    mjd_mid: float | None
    roles: list[str]          # e.g. "measurement 3, epoch a"


# Response shape for the list of cutouts of a candidate.
class CutoutList(BaseModel):
    notice: str
    candidate_id: str
    cutouts: list[CutoutRef]
    max_stamp_pixels: int
    default_stamp_pixels: int


# Response shape for one flag plane in a stamp.
class FlagPlane(BaseModel):
    name: str
    bit: int
    description: str | None   # the pipeline's own MSKD text from the FITS header
    pipeline_class: Literal["reject", "warn", "info"]       # "reject" / "warn" (hipparchus.quality.BAD_PLANES / WARN_PLANES) or "info"
    n_pixels_in_stamp: int
    mask: list[list[int]]     # 1 where the plane is set; same shape and orientation as `image`


# Response shape for one issue found in a cutout.
class CutoutIssue(BaseModel):
    code: str
    severity: str
    message: str


# Response shape for one cutout stamp with its pixels and flags.
class CutoutStamp(BaseModel):
    notice: str
    flag_note: str
    candidate_id: str
    obs_id: str
    size: int
    x0: int                   # FITS-array column of the stamp's left edge (0-based)
    y0: int                   # row of the stamp's bottom row; row 0 of every grid is y0 (FITS order, y up)
    target_xy: tuple[FiniteFloat, FiniteFloat]   # candidate position in cutout pixels (0-based), from the WCS
    cutout_shape: tuple[int, int]    # (ny, nx) of the full stored cutout
    image: list[list[float | None]]  # None outside the cutout or non-finite
    image_unit: str
    mjd: FiniteFloat          # not nullable on the page: a non-finite value is a 500, never invalid JSON
    wavelength_um: FiniteFloat
    flag_planes: list[FlagPlane]
    quality_issues: list[CutoutIssue]   # quality.load's own checks, unchanged
    provenance: Provenance


FLAG_NOTE = ("TRANSIENT, HALO and the other flag planes are pipeline flags set by the SPHEREx processing. "
             "They are not proof of an astrophysical event and not a measurement of one.")
IMAGE_UNIT = "MJy/sr, zodiacal-light model subtracted (as hipparchus.quality.load)"
SYNTHETIC_MARKER = "SYNTHETIC_CUTOUTS.json"
SYNTHETIC_NOTE = "SYNTHETIC FIXTURE: these pixels were generated by backend/scripts/synthetic_cutouts.py. They are not SPHEREx data and not evidence. "


def synthetic_mode(env=None) -> bool:
    """True only in the offline TEST configuration that serves the committed synthetic cutouts.

    The synthetic files must never be taken for real ones, so the two states must agree: HIPPARCHUS_SYNTHETIC_CUTOUTS=1 needs HIPPARCHUS_OFFLINE=1, no
    public mode and a HIPPARCHUS_CACHE_DIR that holds SYNTHETIC_CUTOUTS.json; and a cache directory that holds the marker is never served without the flag.
    Anything else raises (serve.py calls this at import, so the application refuses to start)."""
    env = os.environ if env is None else env
    on = env.get("HIPPARCHUS_SYNTHETIC_CUTOUTS", "").strip().lower() in {"1", "true", "yes", "on"}
    cache = env.get("HIPPARCHUS_CACHE_DIR", "").strip()
    marked = bool(cache) and (Path(cache) / SYNTHETIC_MARKER).is_file()
    if on and not marked:
        raise RuntimeError("HIPPARCHUS_SYNTHETIC_CUTOUTS=1 needs HIPPARCHUS_CACHE_DIR to be a directory that holds " + SYNTHETIC_MARKER)
    if marked and not on:
        raise RuntimeError("HIPPARCHUS_CACHE_DIR holds " + SYNTHETIC_MARKER + ": synthetic cutouts are served only with HIPPARCHUS_SYNTHETIC_CUTOUTS=1")
    if on:
        for name in ("HIPPARCHUS_PUBLIC", "HIPPARCHUS_PUBLIC_LIVE"):
            if env.get(name, "").strip().lower() in {"1", "true", "yes", "on"}:
                raise RuntimeError("synthetic cutouts are refused in public mode")
        if env.get("HIPPARCHUS_OFFLINE", "").strip().lower() not in {"1", "true", "yes", "on"}:
            raise RuntimeError("synthetic cutouts need HIPPARCHUS_OFFLINE=1")
    return on


# ---------- status rule (pure) ----------

def derive_status(record: dict[str, Any]) -> dict[str, Any]:
    """Badge fields from a stored candidate record. Pure: no I/O, no statistics.

    The category is taken from record['reliability']['category'] when it is one of STATUSES,
    otherwise INCONCLUSIVE. is_discovery is False for every input.
    """
    rel = record.get("reliability") if isinstance(record, dict) else None
    rel = rel if isinstance(rel, dict) else {}
    category = rel.get("category")
    status = category if category in STATUSES else "INCONCLUSIVE"
    pvr = rel.get("p_value_record")
    pv_status = pvr.get("status") if isinstance(pvr, dict) else None
    validity = VALIDITY_ASSUMPTIONS if pv_status == "ASSUMPTIONS_STATED_UNVERIFIED" else VALIDITY_NOT_CALIBRATED
    reasons = rel.get("reasons")
    reasons = [str(r) for r in reasons] if isinstance(reasons, list) else []
    if category not in STATUSES:
        reasons = reasons or ["no stored category in the evidence; defaulted to INCONCLUSIVE"]
    note = rel.get("note") if isinstance(rel.get("note"), str) else None
    return {"scientific_status": status, "is_discovery": False, "statistical_validity": validity,
            "status_reasons": reasons, "note": note}


# ---------- loading ----------

def _read_json(name: str) -> tuple[Any, Provenance]:
    """Load one evidence file by fixed name (never from request input), with a size limit and a hash."""
    path = EVIDENCE_DIR / name
    try:
        size = path.stat().st_size
        if size > MAX_FILE_BYTES:
            raise HTTPException(500, f"evidence file {name} exceeds the size limit")
        raw = path.read_bytes()
    except FileNotFoundError:
        raise HTTPException(404, f"evidence file {name} not found")
    except OSError:
        raise HTTPException(500, f"evidence file {name} unreadable")
    # We check the size again after reading, because the file may have grown between stat() and read_bytes().
    if len(raw) > MAX_FILE_BYTES:
        raise HTTPException(500, f"evidence file {name} exceeds the size limit")
    try:
        data = json.loads(raw)
    except ValueError:
        raise HTTPException(500, f"evidence file {name} is not valid JSON")
    # We hash the exact bytes we parsed, so the reported SHA-256 identifies the evidence the response was built from.
    return _clean(data), Provenance(path=_display_path(path), sha256=hashlib.sha256(raw).hexdigest(), size_bytes=len(raw))


# Path shown to the user: relative to the repository, or just the file name.
def _display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(Path(__file__).resolve().parents[2]).as_posix()
    except ValueError:
        return path.name


def _clean(x: Any) -> Any:
    """NaN/inf are not valid JSON: replace them by None."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_clean(v) for v in x]
    return x


# A finite float, or None.
def _num(x: Any) -> float | None:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None


# Candidate records from the evidence file, with their provenance.
def _records() -> tuple[list[dict[str, Any]], Provenance]:
    data, prov = _read_json(CANDIDATES_FILE)
    cands = data.get("candidates") if isinstance(data, dict) else None
    if not isinstance(cands, list):
        raise HTTPException(500, f"evidence file {CANDIDATES_FILE} has no candidate list")
    return [c for c in cands if isinstance(c, dict) and _ID_RE.match(str(c.get("candidate_id", "")))], prov


# Converts one stored measurement into the response shape.
def _measurement(m: dict[str, Any]) -> Measurement:
    s = lambda k: m.get(k) if isinstance(m.get(k), str) else None
    return Measurement(
        pair_kind=s("pair_kind"), obs_a=s("obs_a"), obs_b=s("obs_b"),
        mjd_a=_num(m.get("mjd_a")), mjd_b=_num(m.get("mjd_b")),
        wavelength_a_um=_num(m.get("lambda_a_um")), wavelength_b_um=_num(m.get("lambda_b_um")),
        flux_a=_num(m.get("flux_a")), flux_b=_num(m.get("flux_b")),
        uncertainty_a=_num(m.get("err_a")), uncertainty_b=_num(m.get("err_b")),
        delta_flux=_num(m.get("delta_flux")), delta_flux_uncertainty=_num(m.get("delta_flux_err")),
        nominal_significance=_num(m.get("significance")),
        group=s("group"), source_kind=s("source_kind"), quality_note=s("reason"))


# Largest absolute statistic of a record, from its summary or its measurements.
def _max_abs(rec: dict[str, Any]) -> float | None:
    stat = rec.get("statistic")
    v = _num(stat.get("max_abs")) if isinstance(stat, dict) else None
    if v is not None:
        return v
    vals = [abs(x) for m in rec.get("measurements") or [] if isinstance(m, dict)
            if (x := _num(m.get("significance"))) is not None]
    return max(vals) if vals else None


# Limitations listed on a record, as text.
def _limitations(rec: dict[str, Any]) -> list[str]:
    lim = rec.get("limitations")
    return [str(x) for x in lim] if isinstance(lim, list) else []


# Converts one stored record into a list entry.
def _summary(rec: dict[str, Any]) -> CandidateSummary:
    lim = _limitations(rec)
    meas = rec.get("measurements") if isinstance(rec.get("measurements"), list) else []
    return CandidateSummary(
        candidate_id=rec["candidate_id"], ra=_num(rec.get("ra")), dec=_num(rec.get("dec")),
        field=rec.get("field") if isinstance(rec.get("field"), str) else None,
        state=rec.get("state") if isinstance(rec.get("state"), str) else None,
        status=Status(**derive_status(rec)), n_measurements=len(meas),
        max_abs_nominal_significance=_max_abs(rec), headline_limitation=lim[0] if lim else None)


def _investigation(cid: str) -> tuple[list[InvestigationEntry], list[Provenance]]:
    """Stored investigation text for this id, from the files that mention it. Missing files are skipped."""
    entries: list[InvestigationEntry] = []
    provs: list[Provenance] = []
    inv_cid = None
    try:
        inv, p = _read_json(INVESTIGATION_FILE)
    except HTTPException:
        inv = None
    if isinstance(inv, dict):
        for key, block in inv.items():
            if isinstance(block, dict) and block.get("candidate_id") == cid:
                inv_cid = key
                text = block.get("reading") if isinstance(block.get("reading"), str) else None
                entries.append(InvestigationEntry(source=p.path, label=f"{inv.get('label')} ({key})",
                                                  text=text, details=block))
                provs.append(p)
    if inv_cid == "candidate_1":  # the single-pixel file names "candidate 1" without an id
        try:
            sp, p = _read_json(SINGLE_PIXEL_FILE)
            entries.append(InvestigationEntry(source=p.path, label=sp.get("label"),
                                              text=sp.get("reading"), details=sp))
            provs.append(p)
        except HTTPException:
            pass
    try:
        d4, p = _read_json(SIMULTANEOUS_D4_FILE)
        if isinstance(d4, dict) and cid in str(d4.get("label", "")):
            entries.append(InvestigationEntry(source=p.path, label=d4.get("label"), text=d4.get("rule"), details=d4))
            provs.append(p)
    except HTTPException:
        pass
    return entries, provs


# ---------- endpoints ----------

# Lists the candidates.
@router.get("", response_model=CandidateList)
def list_candidates() -> CandidateList:
    recs, prov = _records()
    return CandidateList(notice=NOTICE, candidates=[_summary(r) for r in recs], provenance=[prov])


# Returns the full record of one candidate.
@router.get("/{candidate_id}", response_model=CandidateDetail)
def get_candidate(candidate_id: str) -> CandidateDetail:
    # Validated before anything else; the id is only ever compared with stored ids, never used as a path.
    if not _ID_RE.match(candidate_id):
        raise HTTPException(404, "unknown candidate")
    recs, prov = _records()
    rec = next((r for r in recs if r["candidate_id"] == candidate_id), None)
    if rec is None:
        raise HTTPException(404, "unknown candidate")
    inv, inv_prov = _investigation(candidate_id)
    seen: set[str] = set()
    provenance = [p for p in [prov, *inv_prov] if not (p.path in seen or seen.add(p.path))]
    stat = rec.get("statistic") if isinstance(rec.get("statistic"), dict) else {}
    ntests = rec.get("n_tests_in_run")
    return CandidateDetail(
        notice=NOTICE, candidate_id=candidate_id, ra=_num(rec.get("ra")), dec=_num(rec.get("dec")),
        field=rec.get("field") if isinstance(rec.get("field"), str) else None,
        state=rec.get("state") if isinstance(rec.get("state"), str) else None,
        status=Status(**derive_status(rec)), statistic=stat,
        n_tests_in_run=ntests if isinstance(ntests, int) and not isinstance(ntests, bool) else None,
        measurements=[_measurement(m) for m in rec.get("measurements") or [] if isinstance(m, dict)],
        negative_controls=rec.get("negative_controls"), limitations=_limitations(rec),
        investigation=inv, provenance=provenance)


# ---------- cutouts (development field only; existing quality.load does the decoding) ----------

# Exposures of the manifest by observation id.
def _manifest_exposures() -> dict[str, dict[str, Any]]:
    data, _ = _read_json(MANIFEST_FILE)
    ex = data.get("exposures") if isinstance(data, dict) else None
    if not isinstance(ex, list):
        raise HTTPException(500, f"evidence file {MANIFEST_FILE} has no exposure list")
    return {e["obs_id"]: e for e in ex if isinstance(e, dict) and isinstance(e.get("obs_id"), str)}


# Finds a candidate record by id, or answers 404.
def _candidate_record(candidate_id: str) -> dict[str, Any]:
    if not _ID_RE.match(candidate_id):
        raise HTTPException(404, "unknown candidate")
    recs, _ = _records()
    rec = next((r for r in recs if r["candidate_id"] == candidate_id), None)
    if rec is None:
        raise HTTPException(404, "unknown candidate")
    return rec


def _candidate_obs(rec: dict[str, Any]) -> dict[str, list[str]]:
    """obs_id -> roles, taken only from this candidate's own measurements."""
    roles: dict[str, list[str]] = {}
    for i, m in enumerate(rec.get("measurements") or []):
        if not isinstance(m, dict):
            continue
        for side in ("a", "b"):
            o = m.get(f"obs_{side}")
            if isinstance(o, str) and _OBS_RE.match(o):
                roles.setdefault(o, []).append(f"measurement {i + 1}, epoch {side}")
    return roles


def _fits_path(entry: dict[str, Any]) -> Path:
    """Manifest path -> file, refused unless it stays inside the cache directory. No request input is used."""
    override = os.environ.get("HIPPARCHUS_CACHE_DIR")
    base = (Path(override) if override else REPO_ROOT / CACHE_SUBDIR).resolve()
    rel = entry.get("path")
    if not isinstance(rel, str):
        raise HTTPException(404, "exposure has no local file")
    # With an explicit cache directory (the offline demonstration) we look the file up there by its name.
    p = (base / Path(rel).name).resolve() if override else (REPO_ROOT / rel).resolve()
    if not p.is_relative_to(base) or p.suffix != ".fits":
        raise HTTPException(404, "exposure has no local file")
    if not p.is_file():
        raise HTTPException(404, "exposure file is not available locally")
    return p


# Applies a cast to every cell of a 2-D array.
def _grid(a: np.ndarray, cast) -> list[list[Any]]:
    return [[cast(v) for v in row] for row in a]


def build_stamp(path: Path, obs_id: str, ra: float, dec: float, size: int) -> dict[str, Any]:
    """Stamp of the zodi-subtracted image and the named flag planes around (ra, dec).

    The image, the target pixel and the quality issues come from quality.load; the plane names and
    bit values from quality.plane_bits (the file's own FLAGS header). Which planes are rejecting or
    warning is read from quality.BAD_PLANES / WARN_PLANES. Nothing is decided here.
    """
    ep = quality.load(str(path), obs_id, ra, dec)
    with fits.open(path) as h:
        flags = h["FLAGS"].data.astype(np.int64)
        hdr = h["FLAGS"].header
        planes = quality.plane_bits(hdr)
        desc = {str(hdr[k]).strip(): str(hdr.get("MSKD" + k[4:], "")) or None for k in hdr if k.startswith("MSKN")}
    ny, nx = ep.image.shape
    # We centre the stamp on the nearest whole pixel of the WCS position, so the grid stays aligned with the detector pixels.
    half = size // 2
    xi, yi = int(round(ep.x)), int(round(ep.y))
    x0, y0 = xi - half, yi - half
    img = np.full((size, size), np.nan)
    fl = np.zeros((size, size), dtype=np.int64)
    # We clip the stamp window to the stored cutout and leave the rest as NaN / unset flags, rather than inventing pixel values.
    sx0, sy0 = max(x0, 0), max(y0, 0)
    sx1, sy1 = min(x0 + size, nx), min(y0 + size, ny)
    inside = sx1 > sx0 and sy1 > sy0
    if inside:
        img[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = ep.image[sy0:sy1, sx0:sx1]
        fl[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = flags[sy0:sy1, sx0:sx1]
    out_planes = []
    for name, bit in sorted(planes.items(), key=lambda t: t[1]):
        # We test each flag plane as a bit of the bitmask, since several planes can be set on the same pixel.
        m = ((fl & bit) != 0).astype(int)
        cls = "reject" if name in quality.BAD_PLANES else "warn" if name in quality.WARN_PLANES else "info"
        out_planes.append({"name": name, "bit": int(bit), "description": desc.get(name), "pipeline_class": cls,
                           "n_pixels_in_stamp": int(m.sum()), "mask": _grid(m, int)})
    return {"size": size, "x0": x0, "y0": y0, "target_xy": (float(ep.x), float(ep.y)), "cutout_shape": (ny, nx),
            "image": _grid(img, lambda v: float(v) if np.isfinite(v) else None), "image_unit": IMAGE_UNIT,
            "mjd": float(ep.mjd), "wavelength_um": float(ep.wavelength_um), "flag_planes": out_planes,
            "quality_issues": [{"code": i.code, "severity": i.severity, "message": i.message} for i in ep.issues]}


# Lists the exposures of a candidate that have a cutout.
@router.get("/{candidate_id}/cutouts", response_model=CutoutList)
def list_cutouts(candidate_id: str) -> CutoutList:
    rec = _candidate_record(candidate_id)
    manifest = _manifest_exposures()
    refs = []
    for obs, roles in sorted(_candidate_obs(rec).items()):
        e = manifest.get(obs)
        if e is None:  # not an exposure of the development-field manifest: not offered
            continue
        if os.environ.get("HIPPARCHUS_CACHE_DIR"):
            # Offline demonstration cache: we offer only the cutouts that are really there, never a dead entry.
            try:
                _fits_path(e)
            except HTTPException:
                continue
        refs.append(CutoutRef(obs_id=obs, detector=e.get("detector") if isinstance(e.get("detector"), str) else None,
                              mjd_mid=_num(e.get("mjd_mid")), roles=roles))
    return CutoutList(notice=NOTICE, candidate_id=candidate_id, cutouts=refs,
                      max_stamp_pixels=STAMP_MAX, default_stamp_pixels=STAMP_DEFAULT)


# Returns one cutout stamp of a candidate with its pixels and flag planes.
@router.get("/{candidate_id}/cutouts/{obs_id}", response_model=CutoutStamp)
def get_cutout(candidate_id: str, obs_id: str,
               size: int = Query(STAMP_DEFAULT, ge=3, le=STAMP_MAX, description="odd stamp side in pixels")) -> CutoutStamp:
    if size % 2 == 0:
        raise HTTPException(422, "size must be odd")
    rec = _candidate_record(candidate_id)
    # obs_id must be one of this candidate's own measurement exposures, and in the manifest.
    if not _OBS_RE.match(obs_id) or obs_id not in _candidate_obs(rec):
        raise HTTPException(404, "unknown exposure for this candidate")
    entry = _manifest_exposures().get(obs_id)
    if entry is None:
        raise HTTPException(404, "unknown exposure for this candidate")
    path = _fits_path(entry)
    ra, dec = _num(rec.get("ra")), _num(rec.get("dec"))
    if ra is None or dec is None:
        raise HTTPException(404, "candidate has no position")
    try:
        st = build_stamp(path, obs_id, ra, dec, size)
    except (ValueError, KeyError, OSError):
        raise HTTPException(500, "the stored cutout could not be read")
    sha = entry.get("sha256") if isinstance(entry.get("sha256"), str) else "not recorded in the manifest"
    prov = Provenance(path=_display_path(path), sha256=sha, size_bytes=path.stat().st_size)  # sha256 as listed by the manifest
    flag_note = FLAG_NOTE
    if synthetic_mode():
        # The manifest's hash describes the REAL exposure, which this file is not: we report the hash of what is served and say so.
        prov = Provenance(path="SYNTHETIC/" + path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest(), size_bytes=path.stat().st_size)
        flag_note = SYNTHETIC_NOTE + FLAG_NOTE
    return CutoutStamp(notice=NOTICE, flag_note=flag_note, candidate_id=candidate_id, obs_id=obs_id, provenance=prov, **st)
