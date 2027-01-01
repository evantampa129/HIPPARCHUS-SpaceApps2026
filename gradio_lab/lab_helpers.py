"""All logic of the experimental hipparchus gradio lab, in plain functions (no gradio import).

Rules this module keeps:
  * no scientific algorithm is written here: every number comes from a hipparchus module
    (archive, cutouts, quality, compare, pipeline, api_explore, motion, candidates_api,
    spectral_cal) or from a stored evidence file read the way candidates_api reads it;
  * the default mode is offline: only files that are already cached are read, and a missing
    file is reported as missing (never replaced by a guess);
  * network use needs BOTH the checkbox and HIPPARCHUS_LAB_ALLOW_NETWORK=1, goes through the
    existing bounded functions only, and writes to a lab cache outside the repository;
  * every result carries the data release and observation ids it came from;
  * a candidate is never a discovery and a nominal significance is never shown as a probability.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import os
import platform
import re
import sys
import tempfile
import threading
import warnings
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

REPO = Path(__file__).resolve().parents[1]
BACKEND = REPO / "backend"
try:
    import hipparchus  # noqa: F401
except ImportError:  # running from a plain checkout without the editable install
    sys.path.insert(0, str(BACKEND))

from fastapi import HTTPException  # noqa: E402

from hipparchus.protection import contains_protected  # noqa: E402
from hipparchus import (__version__ as HIPPARCHUS_VERSION, api, api_explore, archive,  # noqa: E402
                        candidates_api, compare, cutouts, motion, pipeline, quality)

LAB_VERSION = "0.1.0-experimental"
SCHEMA = "hipparchus-lab-evidence/1"

EXPERIMENTAL_BANNER = (
    "EXPERIMENTAL. This is a research lab around hipparchus, not a validated service. Nothing here "
    "is a discovery, a classification or a calibrated probability.")
NASA_NOTICE = "hipparchus is not endorsed by NASA. SPHEREx data come from the public NASA/IPAC IRSA archive."

# ------------------------------------------------------------------ resource caps
NET_TIMEOUT_S = 30.0          # per archive/catalogue request; cutouts get twice this
DEFAULT_ROWS, MAX_ROWS = 25, 200
MAX_EPOCHS = 24               # epochs read for one spectral inspection
LIVE_MAX_EPOCHS = 6           # cutouts that may be downloaded in one job when the network is allowed
MIN_CUTOUT_DEG, MAX_CUTOUT_DEG = 0.02, 0.10
MAX_SB_HALF_WIDTH_DEG = 0.1
MAX_DETECTIONS_SHOWN = 20
MAX_HASH_BYTES = 64 * 1024 * 1024

# Lab cache for anything downloaded here: outside the repository, never in data/cache.
LAB_CACHE = Path(os.environ.get("HIPPARCHUS_LAB_CACHE", Path(tempfile.gettempdir()) / "hipparchus_lab"))
LAB_MANIFESTS = LAB_CACHE / "manifests"
LAB_CUTOUTS = LAB_CACHE / "cutouts"

# Held-out calibration stars are never an input of this lab (their names live only as hashes in hipparchus.protection).


class LabError(Exception):
    """A request the lab cannot serve; the message is shown to the user as is."""


class MissingData(LabError):
    """Required data is not cached (and the network is not allowed)."""


@dataclass
class TabResult:
    ok: bool
    markdown: str
    headers: list[str] = field(default_factory=list)
    rows: list[list] = field(default_factory=list)
    data: dict = field(default_factory=dict)
    record: dict | None = None


# ------------------------------------------------------------------ small utilities

def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def network_allowed(checkbox: bool) -> bool:
    """The checkbox alone is not enough: the host must also opt in with the environment variable."""
    return bool(checkbox) and os.environ.get("HIPPARCHUS_LAB_ALLOW_NETWORK") == "1"


def clamp_int(v, lo: int, hi: int, default: int) -> int:
    try:
        v = int(v)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, v))


def clamp_float(v, lo: float, hi: float, default: float) -> float:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(v):
        return default
    return max(lo, min(hi, v))


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def check_not_protected(*texts) -> None:
    for t in texts:
        n = _norm(t)
        if n and (contains_protected(n) or "holdoutprotected" in n):
            raise LabError("This target belongs to the protected held-out calibration set and is not "
                           "available in the lab.")


def validate_position(ra, dec) -> tuple[float, float]:
    try:
        ra, dec = float(ra), float(dec)
    except (TypeError, ValueError):
        raise LabError("RA and Dec must be numbers (degrees).")
    if not (math.isfinite(ra) and math.isfinite(dec) and 0 <= ra < 360 and -90 <= dec <= 90):
        raise LabError("RA must be in [0, 360) and Dec in [-90, 90] degrees.")
    check_position_not_protected(ra, dec)
    return ra, dec


PROTECTED_RADIUS_DEG = 0.15      # larger than the largest lab cutout (0.10 deg box), so no cutout can contain a held-out star
SURVEY = REPO / "submission" / "benchmark" / "calibration_coverage_v3.json"      # git-ignored: not present in a clean clone


def _protected_positions() -> list[tuple[str, float, float]]:
    """Sky positions (not measurements) of the held-out calibration stars, from the survey's split. Fails closed."""
    try:
        d = json.loads(SURVEY.read_text())
        names = d["proposed_split"]["holdout"]
        return [(n, float(d["candidates"][n]["ra"]), float(d["candidates"][n]["dec"])) for n in names]
    except Exception as e:  # without the list the lab cannot tell what is protected, so it refuses rather than guesses
        raise LabError("The list of protected positions could not be read, so positions are refused.") from e


def check_position_not_protected(ra: float, dec: float) -> None:
    """Refuse a position within PROTECTED_RADIUS_DEG of a held-out calibration star. The name check alone is not enough:
    the same star can be asked for by coordinates, and its cutouts may be in the shared cache."""
    r1, d1 = math.radians(ra), math.radians(dec)
    for name, pra, pdec in _protected_positions():
        r2, d2 = math.radians(pra), math.radians(pdec)
        # We use the haversine form, which is stable for the small separations that matter here.
        h = math.sin((d2 - d1) / 2) ** 2 + math.cos(d1) * math.cos(d2) * math.sin((r2 - r1) / 2) ** 2
        if math.degrees(2 * math.asin(min(1.0, math.sqrt(h)))) <= PROTECTED_RADIUS_DEG:
            raise LabError("This position is within the protected held-out calibration set and is not available in the lab.")


def display_path(p) -> str:
    """Repository-relative path, or '<lab-cache>/...' / the file name; never a home directory."""
    p = Path(p)
    for base, label in ((REPO, ""), (LAB_CACHE, "<lab-cache>/")):
        try:
            return label + p.resolve().relative_to(base.resolve()).as_posix()
        except ValueError:
            continue
    return p.name


def sha256_file(path) -> tuple[str | None, int | None]:
    p = Path(path)
    try:
        size = p.stat().st_size
        if size > MAX_HASH_BYTES:
            return None, size
        return hashlib.sha256(p.read_bytes()).hexdigest(), size
    except OSError:
        return None, None


def describe_source(path, known_sha256: str | None = None) -> dict:
    sha, size = sha256_file(path)
    return {"path": display_path(path), "abs_path": str(path), "sha256": sha or known_sha256,
            "size_bytes": size}


def _num(x, nd: int = 5):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return float(f"{x:.{nd}g}") if math.isfinite(x) else None


def _fmt(x, nd: int = 4) -> str:
    v = _num(x, nd)
    return "n/a" if v is None else str(v)


def json_safe(x):
    """NaN/inf -> None, numpy scalars -> python, so the bundle is strict JSON."""
    if isinstance(x, dict):
        return {str(k): json_safe(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [json_safe(v) for v in x]
    if hasattr(x, "item") and not isinstance(x, (str, bytes)):
        try:
            x = x.item()
        except (ValueError, AttributeError):
            pass
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


# ------------------------------------------------------------------ provenance ids and records

def ids_from_observations(obs: list[dict]) -> tuple[dict, list[str]]:
    releases = {o["release"]: o.get("doi") for o in obs if o.get("release")}
    return releases, [o["obs_id"] for o in obs if o.get("obs_id")]


def ids_footer(releases: dict, obs_ids: list[str], note: str = "") -> str:
    rel = ", ".join(f"{k} (doi {v})" if v else k for k, v in sorted(releases.items())) or "not resolved"
    shown = ", ".join(obs_ids[:8]) + (f", ... ({len(obs_ids)} in total)" if len(obs_ids) > 8 else "")
    return (f"\n\n**data release ids:** {rel}  \n**observation ids:** {shown or 'none'}"
            + (f"  \n{note}" if note else ""))


def make_record(tab: str, inputs: dict, outputs: dict, releases: dict, obs_ids: list[str],
                sources: list[dict], caveats: list[str], release_note: str | None = None) -> dict:
    if not obs_ids and not releases:
        raise ValueError("a result without any release or observation id cannot be recorded")
    return json_safe({
        "tab": tab, "created_at": now_utc(), "experimental": True, "inputs": inputs,
        "data_release_ids": releases, "observation_ids": obs_ids,
        "release_note": release_note, "source_files": sources, "caveats": caveats, "outputs": outputs})


def ledger_add(ledger: list | None, result: TabResult) -> list:
    out = list(ledger or [])
    if result.record is not None:
        out.append(result.record)
    return out


def release_lookup(obs_ids: list[str]) -> tuple[dict, list[str]]:
    """Releases of observation ids found in the cached archive listings (data/manifests, lab cache)."""
    want, found, files = set(obs_ids), {}, []
    for d in (archive.MANIFEST_DIR, LAB_MANIFESTS):
        for p in sorted(Path(d).glob("obs_*.json")) if Path(d).is_dir() else []:
            try:
                m = json.loads(p.read_text())
            except (OSError, ValueError):
                continue
            for o in m.get("observations", []) if isinstance(m, dict) else []:
                if o.get("obs_id") in want and o.get("release"):
                    found[o["release"]] = o.get("doi")
                    if str(p) not in files:
                        files.append(str(p))
    return found, files


# ------------------------------------------------------------------ archive, cutouts, epochs

def presets() -> list[dict]:
    return list(api.TARGETS)


def preset_position(preset_id: str) -> tuple[float | None, float | None, str | None]:
    for t in api.TARGETS:
        if t["id"] == preset_id:
            return t["ra"], t["dec"], t["detector"]
    return None, None, None


def resolve_name(name: str, allow_network: bool) -> dict:
    """Preset by id or name (offline), otherwise CDS Sesame through api_explore.resolve (network)."""
    check_not_protected(name)
    key = _norm(name)
    for t in api.TARGETS:
        if key in (_norm(t["id"]), _norm(t["name"])):
            return {"ra": t["ra"], "dec": t["dec"], "source": "preset (api.TARGETS)", "name": t["name"]}
    if not allow_network:
        raise MissingData(f"DATA MISSING: '{name}' is not a preset and the network is off, so it cannot be "
                          "resolved. Type RA/Dec, or enable the network (checkbox and "
                          "HIPPARCHUS_LAB_ALLOW_NETWORK=1).")
    try:
        r = api_explore.resolve(name)
    except HTTPException as e:
        raise LabError(f"Name resolution failed: {e.detail}")
    return {"ra": r["ra"], "dec": r["dec"], "name": r.get("oname") or name,
            "source": f"CDS Sesame via api_explore.resolve ({r.get('note', '')})"}


def load_manifest(ra: float, dec: float, allow_network: bool) -> dict:
    """The archive listing of a position: live (bounded) if allowed, else the saved one."""
    if allow_network:
        m = archive.query(ra, dec, timeout=NET_TIMEOUT_S, retries=0, manifest_dir=LAB_MANIFESTS)
        if m.get("archive_status") != "unavailable":
            return m
    for d in (archive.MANIFEST_DIR, LAB_MANIFESTS):
        p = archive._manifest_path(ra, dec, d)
        try:
            m = json.loads(p.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(m, dict) and isinstance(m.get("observations"), list):
            return {**m, "archive_status": "cached", "_manifest_file": str(p)}
    raise MissingData(
        f"DATA MISSING: no saved archive listing for RA {ra:.4f}, Dec {dec:+.4f} (listings are saved per "
        "position rounded to 4 decimals). Use a preset, or enable the network.")


def _manifest_sources(m: dict) -> list[dict]:
    out = []
    if m.get("_manifest_file"):
        out.append(describe_source(m["_manifest_file"]))
    for s in m.get("sources", []):
        out.append({"path": s.get("url"), "abs_path": None, "sha256": s.get("sha256"), "size_bytes": None,
                    "note": "raw VOTable answer of the archive query (hash of the response)"})
    return out


def cutout_for(access_url: str, ra: float, dec: float, size: float, allow_network: bool,
               budget: dict | None = None) -> dict:
    """A verified cutout from the repository cache or the lab cache; downloaded only if allowed."""
    for d in (None, LAB_CUTOUTS):
        try:
            return cutouts.fetch(access_url, ra, dec, size, offline=True, cache_dir=d)
        except FileNotFoundError:
            continue
    if not allow_network:
        raise MissingData("DATA MISSING: this cutout is not in the cache and the network is off.")
    if budget is not None:
        with budget["lock"]:
            if budget["used"] >= LIVE_MAX_EPOCHS:
                raise LabError(f"live download cap reached ({LIVE_MAX_EPOCHS} cutouts per job)")
            budget["used"] += 1
    try:
        return cutouts.fetch(access_url, ra, dec, size, retries=0, timeout=2 * NET_TIMEOUT_S,
                             cache_dir=LAB_CUTOUTS)
    except RuntimeError as e:
        raise LabError(f"cutout download failed: {e}")


def new_budget() -> dict:
    return {"used": 0, "lock": threading.Lock()}


def _wavelength_source(src: str | None) -> str:
    src = src or quality.DEFAULT_WAVELENGTH_SOURCE
    if src not in quality.WAVELENGTH_SOURCES:
        raise LabError(f"wavelength source must be one of {quality.WAVELENGTH_SOURCES}")
    return src


def _find_obs(m: dict, obs_id: str, detector: str | None = None) -> dict:
    """The archive entry for an observation id. One observation id is shared by the products of several detectors, so an
    id that matches more than one detector is refused unless the detector is given: guessing would silently measure
    another detector (found when the full regression failed after the listing order changed)."""
    hits = [o for o in m["observations"] if o["obs_id"] == obs_id and (not detector or o["detector"] == detector)]
    if not hits:
        raise LabError(f"Observation {obs_id!r}{' on ' + detector if detector else ''} is not in this archive listing.")
    detectors = sorted({o["detector"] for o in hits})
    if len(detectors) > 1:
        raise LabError(f"Observation id {obs_id!r} exists for several detectors ({', '.join(detectors)}): choose the detector.")
    return hits[0]


def _detector_arg(detector) -> str | None:
    """The detector chosen in the interface: empty or 'auto' means 'not given'."""
    d = str(detector or "").strip()
    return None if d.lower() in ("", "auto", "none") else d


def _size(size_deg) -> float:
    return clamp_float(size_deg, MIN_CUTOUT_DEG, MAX_CUTOUT_DEG, cutouts.DEFAULT_SIZE_DEG)


def load_one_epoch(m: dict, obs_id: str, ra: float, dec: float, size: float, src: str,
                   allow_network: bool, detector: str | None = None):
    o = _find_obs(m, obs_id, detector)
    c = cutout_for(o["access_url"], ra, dec, size, allow_network)
    ep = quality.load(c["path"], o["obs_id"], ra, dec, src)
    return ep, o, c


# ------------------------------------------------------------------ tab 1: observation exploration

def explore_observations(ra, dec, detector: str | None, row_limit, allow_network: bool) -> TabResult:
    try:
        ra, dec = validate_position(ra, dec)
        net = network_allowed(allow_network)
        m = load_manifest(ra, dec, net)
    except LabError as e:
        return TabResult(False, f"**{e}**")
    obs = m["observations"]
    if detector and detector != "all":
        obs = [o for o in obs if o["detector"] == detector]
    limit = clamp_int(row_limit, 1, MAX_ROWS, DEFAULT_ROWS)
    per_det: dict[str, int] = {}
    for o in m["observations"]:
        per_det[o["detector"]] = per_det.get(o["detector"], 0) + 1
    shown = obs[:limit]
    headers = ["obs_id", "release", "doi", "detector", "mjd_start", "utc_mid", "exptime_s", "em_min_um", "em_max_um"]
    rows = [[o["obs_id"], o["release"], o["doi"], o["detector"], _num(o["mjd_start"], 10), o.get("utc_mid"),
             _num(o["exptime_s"]), _num(o["em_min_um"]), _num(o["em_max_um"])] for o in shown]
    releases, obs_ids = ids_from_observations(shown)
    all_rel, _ = ids_from_observations(m["observations"])
    status = m.get("archive_status")
    md = (f"### Archive listing for RA {ra:.4f}, Dec {dec:+.4f}\n"
          f"Source: **{status}** listing ({'queried now' if status in ('live', 'partial') else 'saved file, no network'}"
          f"; saved/queried at {m.get('queried_at', 'unknown')}).  \n"
          f"{len(m['observations'])} exposures in the listing, {len(obs)} after the detector filter, "
          f"{len(shown)} shown (row limit {limit}, hard cap {MAX_ROWS}). Per detector: "
          f"{', '.join(f'{k}: {v}' for k, v in sorted(per_det.items()))}.\n\n"
          "This is archive metadata only. It says what was observed, not that the target is measurable "
          "(saturation, flags and wavelength are checked in the other tabs)."
          + (f"\n\nArchive errors: {m['errors']}" if m.get("errors") else "")
          + ids_footer(all_rel or releases, obs_ids))
    rec = make_record("observation_exploration",
                      {"ra": ra, "dec": dec, "detector": detector, "row_limit": limit, "network": net},
                      {"archive_status": status, "n_in_listing": len(m["observations"]),
                       "n_after_filter": len(obs), "n_shown": len(shown), "per_detector": per_det},
                      all_rel or releases, obs_ids, _manifest_sources(m),
                      ["archive metadata only", f"listing status: {status}"])
    return TabResult(True, md, headers, rows, {"per_detector": per_det, "archive_status": status}, rec)


# ------------------------------------------------------------------ tab 2: production photometry

def production_photometry(ra, dec, obs_id: str, wavelength_source: str | None, size_deg,
                          allow_network: bool, detector: str | None = None) -> TabResult:
    """Aperture photometry of ONE cutout at ONE position with compare.photometry (production code)."""
    try:
        ra, dec = validate_position(ra, dec)
        if not obs_id or not str(obs_id).strip():
            raise LabError("Give one observation id (see the observation tab).")
        net = network_allowed(allow_network)
        src, size = _wavelength_source(wavelength_source), _size(size_deg)
        m = load_manifest(ra, dec, net)
        ep, o, c = load_one_epoch(m, str(obs_id).strip(), ra, dec, size, src, net, _detector_arg(detector))
    except LabError as e:
        return TabResult(False, f"**{e}**")
    except (ValueError, OSError) as e:  # quality.load: a file without the required extensions, etc.
        return TabResult(False, f"**The cutout could not be read: {e}**")
    ph = compare.photometry(ep.image, ep.variance, ep.bad, ep.x, ep.y)
    flux, err = ph["flux"], ph["flux_err"]
    snr = flux / err if math.isfinite(flux) and math.isfinite(err) and err > 0 else None
    sr = api_explore._sr_per_pixel(ep)
    measured = math.isfinite(flux)
    reject = [i for i in ep.issues if i.severity == "reject"]
    warn = [i for i in ep.issues if i.severity != "reject"]
    sat_note = ("Flagged pixels in the aperture: " + ", ".join(f"{k} ({v} px)" for k, v in sorted(ep.flag_counts.items()))
                + ". The pipeline refuses such apertures, which is how it refuses saturated stars."
                if ep.flag_counts else
                "No pixel of the aperture carries a bad flag plane (this is the only saturation test the "
                "pipeline applies; a star can still be affected below the flag threshold).")
    headers = ["quantity", "value", "unit / note"]
    rows = [
        ["flux (aperture sum, sky removed)", _num(flux, 6) if measured else None, "MJy/sr summed over aperture pixels"],
        ["formal uncertainty (1 sigma)", _num(err, 6) if measured else None, "MJy/sr; formal, not calibrated"],
        ["formal S/N = flux / uncertainty", _num(snr, 4), "formal S/N, not a probability"],
        ["flux in aperture", _num(flux * sr * 1e9, 6) if measured else None,
         "mJy; no aperture correction, NOT the total flux density"],
        ["local sky", _num(ph["sky"], 6) if measured else None, "MJy/sr (median of the annulus)"],
        ["aperture pixels / sky pixels / bad aperture pixels", f"{ph['n_pix']} / {ph['n_sky']} / {ph['n_bad']}", ""],
        ["aperture radius, sky annulus", f"{quality.APERTURE_PX} px, {compare.SKY_INNER}-{compare.SKY_OUTER} px", "production settings"],
        ["target pixel (x, y)", f"{ep.x:.2f}, {ep.y:.2f}", "0-based"],
        ["wavelength at target", f"{_fmt(ep.wavelength_um)} um (bandwidth {_fmt(ep.bandwidth_um)} um)", f"source: {ep.wavelength_source}"],
        ["mid-exposure", f"MJD {_fmt(ep.mjd, 10)} ({ep.date_obs})", ""],
    ]
    flags_md = "\n".join(f"- REJECT `{i.code}`: {i.message}" for i in reject) or "- no rejection issue"
    flags_md += "".join(f"\n- warn `{i.code}`: {i.message}" for i in warn)
    md = (f"### Aperture photometry of one exposure\n"
          f"**Quality verdict:** {'USABLE' if ep.usable else 'REJECTED by the quality checks'}"
          f"{'' if measured else ' (no flux: the aperture or the sky is not clean)'}\n\n{flags_md}\n\n"
          f"**Saturation / flags:** {sat_note}\n\n"
          "The uncertainty is the pipeline's formal error. Validation in the project found formal errors "
          "that can be too small for bright stars (project notes), so treat the S/N as a nominal "
          "figure; it is not a probability."
          + ids_footer({o["release"]: o["doi"]}, [o["obs_id"]]))
    out = {"flux_mjy_per_sr_sum": flux, "flux_err": err, "formal_snr": snr, "sky": ph["sky"],
           "n_pix": ph["n_pix"], "n_sky": ph["n_sky"], "n_bad": ph["n_bad"], "usable": ep.usable,
           "issues": [i.__dict__ for i in ep.issues], "flag_counts": ep.flag_counts,
           "wavelength_um": ep.wavelength_um, "wavelength_source": ep.wavelength_source, "mjd": ep.mjd}
    rec = make_record("production_photometry",
                      {"ra": ra, "dec": dec, "obs_id": o["obs_id"], "wavelength_source": src,
                       "cutout_size_deg": size, "network": net},
                      out, {o["release"]: o["doi"]}, [o["obs_id"]],
                      _manifest_sources(m) + [describe_source(c["path"], c.get("sha256"))],
                      ["formal uncertainty; may underestimate the true scatter",
                       "aperture flux, no aperture correction", "one exposure, one position"])
    return TabResult(True, md, headers, rows, out, rec)


# ------------------------------------------------------------------ tab 3: spectral inspection

SPECTRAL_CAVEATS = [
    "Wavelength: each point's wavelength is read at the target pixel from the exposure itself "
    "(source shown per point). The default 'wcs' source is the first published read and applies the "
    "celestial SIP to the spectral table; the project measured a median shift of 0.58 nm (max 4.0 nm on D1) "
    "against the calibrated map ('cwave', needs the calibration file). It is a label of the channel, "
    "not a per-pixel calibrated value.",
    "Time: every point is a different exposure at a different time. This is a sequence of single-exposure "
    "measurements, not a simultaneous spectrum. A difference between two points at different wavelengths "
    "cannot be read as variability, because the star's spectrum differs; only points within "
    f"{compare.MAX_DLAMBDA_FRACTION} of a bandwidth of each other are ever compared by the pipeline.",
    "Nothing is stacked or co-added; fluxes are aperture sums without aperture correction.",
]


def spectral_inspection(ra, dec, detector: str, max_epochs, wavelength_source: str | None, row_limit,
                        allow_network: bool) -> TabResult:
    try:
        ra, dec = validate_position(ra, dec)
        if detector not in {f"SPHEREx-D{i}" for i in range(1, 7)}:
            raise LabError("Choose a detector SPHEREx-D1 .. SPHEREx-D6.")
        net = network_allowed(allow_network)
        src = _wavelength_source(wavelength_source)
        m = load_manifest(ra, dec, net)
    except LabError as e:
        return TabResult(False, f"**{e}**")
    n_max = clamp_int(max_epochs, 1, MAX_EPOCHS, 8)
    size = cutouts.DEFAULT_SIZE_DEG   # the cached cutouts are keyed by this size
    budget = new_budget()
    used_cutouts: list[dict] = []

    def fetch_cutout(url, ra_, dec_, size_):
        c = cutout_for(url, ra_, dec_, size_, net, budget)
        used_cutouts.append(c)
        return c

    loaded = pipeline.load_epochs(ra, dec, detector, n_max, size, src,
                                  query_archive=lambda *_: m, fetch_cutout=fetch_cutout)
    epochs = sorted(loaded["epochs"], key=lambda e: e.mjd)
    n_asked = len([o for o in m["observations"] if o["detector"] == detector][:n_max])
    if not epochs:
        miss = [f.get("error", "") for f in loaded["failed"]][:1]
        return TabResult(False, f"**DATA MISSING: none of the {n_asked} exposures of {detector} could be read "
                                f"({miss[0] if miss else 'no exposures listed'}). Use a preset with cached "
                                "cutouts or enable the network.**")
    full = {"ra": ra, "dec": dec, "detector": detector, "_epochs": epochs, "comparisons": [], "refused_pairs": {},
            "epochs": [{"obs_id": e.obs_id, "provenance": loaded["provenance"][e.obs_id]} for e in epochs]}
    aid = uuid4().hex[:16]
    with api._LOCK:
        api._RESULTS[aid] = {"request": None, "full": full, "public": {}, "expires_at": 0}
    try:
        sp = api_explore.spectrum(aid)   # per-epoch photometry: the production explorer code
    finally:
        with api._LOCK:
            api._RESULTS.pop(aid, None)
    by_id = {e.obs_id: e for e in epochs}
    headers = ["obs_id", "release", "mjd", "wavelength_um", "bandwidth_um", "wavelength_source", "flux_mjy_in_aperture",
               "flux_err_mjy", "formal_snr", "quality", "flags in aperture"]
    rows, points = [], []
    for p in sp["points"]:
        ep = by_id[p["obs_id"]]
        issues = [i for i in ep.issues]
        q = ("REJECTED: " + ", ".join(p["reasons"]) if not p["usable"] else
             ("OK" if not issues else "OK with warnings: " + ", ".join(i.code for i in issues)))
        snr = (p["flux"] / p["flux_err"] if p["measured"] and p["flux_err"] else None)
        rows.append([p["obs_id"], p["release"], p["mjd"], p["wavelength_um"], p["bandwidth_um"], p["wavelength_source"],
                     p["flux_mjy"], p["flux_err_mjy"], _num(snr, 4), q,
                     ", ".join(f"{k}:{v}" for k, v in sorted(ep.flag_counts.items())) or "none"])
        points.append({**p, "formal_snr": snr, "quality": q, "flag_counts": ep.flag_counts,
                       "issues": [i.__dict__ for i in issues]})
    limit = clamp_int(row_limit, 1, MAX_ROWS, DEFAULT_ROWS)
    n_ok = sum(p["measured"] for p in points)
    lam = [p["wavelength_um"] for p in points if p["wavelength_um"] is not None]
    obs_used = [loaded["provenance"][e.obs_id]["obs"] for e in epochs]
    releases, obs_ids = ids_from_observations(obs_used)
    missing = len(loaded["failed"])
    md = (f"### Spectral inspection of {detector} at RA {ra:.4f}, Dec {dec:+.4f}\n"
          f"{len(epochs)} of {n_asked} requested exposures read ({missing} missing or failed"
          f"{', because they are not cached and the network is off' if missing and not net else ''}); "
          f"{n_ok} have a measured flux. Wavelengths {_fmt(min(lam)) if lam else 'n/a'} to "
          f"{_fmt(max(lam)) if lam else 'n/a'} um. Showing {min(limit, len(rows))} rows. "
          f"Listing: {m.get('archive_status')}.\n\n"
          + "\n".join(f"- {c}" for c in SPECTRAL_CAVEATS)
          + "\n\nPer-point quality: a REJECTED point has no flux by design; warnings are listed, not hidden."
          + ids_footer(releases, obs_ids))
    sources = _manifest_sources(m) + [describe_source(c["path"], c.get("sha256")) for c in used_cutouts]
    rec = make_record("spectral_inspection",
                      {"ra": ra, "dec": dec, "detector": detector, "max_epochs": n_max,
                       "wavelength_source": src, "network": net},
                      {"n_epochs": len(epochs), "n_missing": missing, "points": points, "units": sp["units"]},
                      releases, obs_ids, sources, SPECTRAL_CAVEATS)
    return TabResult(True, md, headers, rows[:limit], {"units": sp["units"], "n_epochs": len(epochs)}, rec)


# ------------------------------------------------------------------ tab 4: known-object diagnostics

MOTION_EVIDENCE = REPO / "submission" / "evidence" / "motion_check.json"
REPRODUCE_MOTION = BACKEND / "scripts" / "reproduce_motion.py"

NEGATIVE_MATCH_SCOPE = [
    "A negative match means only: JPL's small-body identification service listed no catalogued body inside "
    "this box at this time, seen from the geocentre (MPC code 500, not from SPHEREx).",
    "It does not show that nothing moving is there: unknown bodies, bodies fainter than the database or "
    "than SPHEREx can see, comets and objects with poor orbits are not excluded.",
    "It does not use the object's brightness, so it cannot say whether a listed body would be detectable.",
    "A negative match says nothing about the other exposures of the same position (other times).",
    "'Not queried' (network off, or the service failed) is not a negative match.",
]


def _load_reproduce_motion():
    """The existing JPL helpers (Horizons / sb_ident) live in a script; load that file without running main()."""
    spec = importlib.util.spec_from_file_location("hipparchus_lab_reproduce_motion", REPRODUCE_MOTION)
    mod = importlib.util.module_from_spec(spec)
    with warnings.catch_warnings():        # the script silences warnings globally on import
        saved_path = list(sys.path)
        try:
            spec.loader.exec_module(mod)
        finally:
            sys.path[:] = saved_path
    original = mod._get

    def bounded(url, params, timeout=300, tries=6, wait=20):
        # the same function, with one attempt and our timeout
        return original(url, params, timeout=min(timeout, NET_TIMEOUT_S), tries=1, wait=0)

    mod._get = bounded
    return mod


def stored_motion_validation() -> tuple[dict | None, dict | None]:
    sha, size = sha256_file(MOTION_EVIDENCE)
    try:
        d = json.loads(MOTION_EVIDENCE.read_text())
    except (OSError, ValueError):
        return None, None
    return d, describe_source(MOTION_EVIDENCE)


def known_object_diagnostics(ra, dec, mjd, obs_id: str | None, half_width_deg, wavelength_source: str | None,
                             allow_network: bool, detector: str | None = None) -> TabResult:
    try:
        ra, dec = validate_position(ra, dec)
        net = network_allowed(allow_network)
        src = _wavelength_source(wavelength_source)
        m = load_manifest(ra, dec, net)
        ep = o = c = None
        if obs_id and str(obs_id).strip():
            ep, o, c = load_one_epoch(m, str(obs_id).strip(), ra, dec, cutouts.DEFAULT_SIZE_DEG, src, net, _detector_arg(detector))
            mjd = _find_obs(m, o["obs_id"], o["detector"])["mjd_mid"]
        if mjd in (None, ""):
            raise LabError("Give an observation id (its time is used) or an MJD.")
        mjd = clamp_float(mjd, 50000.0, 70000.0, float("nan"))
        if not math.isfinite(mjd):
            raise LabError("MJD must be a number between 50000 and 70000.")
    except LabError as e:
        return TabResult(False, f"**{e}**")
    hw = clamp_float(half_width_deg, 0.005, MAX_SB_HALF_WIDTH_DEG, 0.03)

    # 1. JPL small-body identification, the existing helper, only with the network.
    sb: dict | None = None
    if net:
        try:
            sb = _load_reproduce_motion().sb_ident(mjd, ra, dec, hw)
        except Exception as e:  # noqa: BLE001 - reported to the user, not hidden
            sb = {"error": f"{type(e).__name__}: {e}"}
    if sb is None:
        verdict = "NOT QUERIED (network off). No statement about known objects can be made."
    elif "error" in sb:
        verdict = f"QUERY FAILED ({sb['error'][:160]}). No statement about known objects can be made."
    elif sb["n_objects"] == 0:
        verdict = "NO CATALOGUED BODY LISTED in this box (a negative match, with the scope below)."
    else:
        verdict = f"{sb['n_objects']} catalogued small body(ies) listed in this box (a listing, not a detection)."

    # 2. Sources detected in the one exposure by the existing matched filter (cached epoch only).
    det_rows, n_det = [], 0
    if ep is not None:
        dets = motion.detect(ep.image, ep.variance, ep.bad, ep.wcs, ep.mjd)
        n_det = len(dets)
        for d in sorted(dets, key=lambda d: -d.snr)[:MAX_DETECTIONS_SHOWN]:
            det_rows.append([_num(d.ra, 8), _num(d.dec, 8), _num(d.snr, 4), _num(d.x, 4), _num(d.y, 4)])

    # 3. What the project validated, from the stored evidence (read only).
    stored, stored_src = stored_motion_validation()
    stored_md = ("The project's own validation of moving-object tracking is stored in "
                 f"`{display_path(MOTION_EVIDENCE)}`: {stored.get('claim', '')} "
                 "Limitations recorded there: " + " ".join((stored.get("limitations") or [])[:2])
                 if stored else "The stored validation file is not available in this checkout.")
    headers = ["ra_deg", "dec_deg", "nominal_snr", "x_px", "y_px"]
    releases = {o["release"]: o["doi"]} if o else {}
    obs_ids = [o["obs_id"]] if o else []
    all_rel, _ = ids_from_observations(m["observations"])
    if not obs_ids:
        obs_ids = ["(position listing only, no single exposure selected)"]
        releases = all_rel
    md = (f"### Known-object diagnostics (EXPERIMENTAL component)\n"
          f"Position RA {ra:.4f}, Dec {dec:+.4f}; time MJD {_fmt(mjd, 10)}; box half-width {hw} deg.\n\n"
          f"**JPL small-body identification:** {verdict}\n\n"
          "**Scope of a negative match**\n" + "\n".join(f"- {s}" for s in NEGATIVE_MATCH_SCOPE)
          + (f"\n\n**Sources detected in the selected exposure** (matched filter, nominal S/N, "
             f"{n_det} found, {len(det_rows)} shown): a single exposure cannot show motion, so these are "
             "not classified as static or moving." if ep is not None else
             "\n\nNo exposure selected, so no detections were computed.")
          + f"\n\n**Stored validation:** {stored_md}"
          + ids_footer(releases, [i for i in obs_ids if not i.startswith("(")]
                       if obs_ids and not obs_ids[0].startswith("(") else [],
                       note="position listing only" if o is None else ""))
    outputs = {"jpl_sb_ident": sb, "verdict": verdict, "n_detections_in_exposure": n_det,
               "negative_match_scope": NEGATIVE_MATCH_SCOPE}
    sources = _manifest_sources(m) + ([describe_source(c["path"], c.get("sha256"))] if c else []) \
        + ([stored_src] if stored_src else [])
    rec = make_record("known_object_diagnostics",
                      {"ra": ra, "dec": dec, "mjd": mjd, "obs_id": o["obs_id"] if o else None,
                       "half_width_deg": hw, "network": net},
                      outputs, releases, [i for i in obs_ids if not i.startswith("(")], sources,
                      NEGATIVE_MATCH_SCOPE,
                      release_note=None if o else "position listing only; no single exposure selected")
    return TabResult(True, md, headers, det_rows, outputs, rec)


# ------------------------------------------------------------------ tab 5: candidate investigation

def _candidate_ids_release(obs_ids: list[str]) -> tuple[dict, str | None, list[dict]]:
    rel, files = release_lookup(obs_ids)
    note = None if rel else ("data release not stored in the candidate evidence and not found in the cached "
                             "archive listings; the observation ids identify the exposures")
    return rel, note, [describe_source(f) for f in files]


def _evidence_abs(display: str) -> Path:
    full = REPO / display
    return full if full.exists() else candidates_api.EVIDENCE_DIR / Path(display).name


def _prov_sources(provenance) -> list[dict]:
    return [{"path": p.path, "abs_path": str(_evidence_abs(p.path)), "sha256": p.sha256, "size_bytes": p.size_bytes}
            for p in provenance]


def list_development_candidates() -> TabResult:
    try:
        resp = candidates_api.list_candidates()
    except HTTPException as e:
        return TabResult(False, f"**DATA MISSING: candidate evidence: {e.detail}**")
    headers = ["candidate_id", "field", "state", "scientific_status", "is_discovery", "statistical_validity",
               "n_measurements", "max |nominal significance| (uncalibrated, not a probability)"]
    rows = [[c.candidate_id, c.field, c.state, c.status.scientific_status, c.status.is_discovery,
             c.status.statistical_validity, c.n_measurements, _num(c.max_abs_nominal_significance, 4)]
            for c in resp.candidates]
    md = (f"### Development-field candidates (read-only, EXPERIMENTAL)\n**{resp.notice}**\n\n"
          f"{len(rows)} stored candidate(s). Status words are produced by `candidates_api.derive_status` and "
          "shown unchanged. The significance is a nominal score; no p-value or probability is valid for it.\n\n"
          "Evidence files: " + ", ".join(f"`{p.path}` (sha256 {p.sha256[:12]}...)" for p in resp.provenance))
    cand = resp.model_dump()
    return TabResult(True, md, headers, rows, cand, None)


def candidate_detail(candidate_id: str) -> TabResult:
    try:
        d = candidates_api.get_candidate(str(candidate_id).strip())
    except HTTPException as e:
        return TabResult(False, f"**{e.detail}**")
    obs_ids = sorted({x for m in d.measurements for x in (m.obs_a, m.obs_b) if x})
    if not obs_ids:
        return TabResult(False, "**This candidate record lists no observation ids, so it cannot be shown "
                                "with its provenance.**")
    rel, rel_note, rel_src = _candidate_ids_release(obs_ids)
    headers = ["pair_kind", "obs_a", "obs_b", "mjd_a", "mjd_b", "wavelength_a_um", "wavelength_b_um", "flux_a",
               "flux_b", "delta_flux", "delta_flux_uncertainty",
               "nominal significance (uncalibrated; not a probability)", "quality_note"]
    rows = [[m.pair_kind, m.obs_a, m.obs_b, _num(m.mjd_a, 10), _num(m.mjd_b, 10), _num(m.wavelength_a_um),
             _num(m.wavelength_b_um), _num(m.flux_a), _num(m.flux_b), _num(m.delta_flux),
             _num(m.delta_flux_uncertainty), _num(m.nominal_significance, 4), m.quality_note] for m in d.measurements]
    s = d.status
    md = (f"### Candidate {d.candidate_id} (EXPERIMENTAL, read-only)\n**{d.notice}**\n\n"
          f"- field: {d.field}; state: {d.state}; RA {_fmt(d.ra, 8)}, Dec {_fmt(d.dec, 8)}\n"
          f"- **status: {s.scientific_status}**; is_discovery: {s.is_discovery}\n"
          f"- **statistical validity: {s.statistical_validity}**\n"
          f"- reasons: " + "; ".join(s.status_reasons) + "\n"
          + (f"- note: {s.note}\n" if s.note else "")
          + f"- tests in the run: {d.n_tests_in_run}; statistic: {d.statistic.get('name')} "
          "(a nominal score, not a probability or a p-value)\n"
          "- Limitations:\n" + "\n".join(f"  - {x}" for x in d.limitations)
          + "\n\nInvestigation texts stored with the evidence:\n"
          + "\n".join(f"- {e.label}: {e.text}" for e in d.investigation if e.text)
          + ids_footer(rel, obs_ids, note=rel_note or ""))
    outputs = d.model_dump()
    rec = make_record("candidate_investigation", {"candidate_id": d.candidate_id}, outputs, rel, obs_ids,
                      _prov_sources(d.provenance) + rel_src,
                      [d.notice, s.statistical_validity] + d.limitations, release_note=rel_note)
    return TabResult(True, md, headers, rows, outputs, rec)


# ------------------------------------------------------------------ tab 6: evidence export

def _versions() -> dict:
    from importlib import metadata
    import astropy
    import numpy as np
    import reproject
    out = {"python": platform.python_version(), "platform": platform.platform(), "hipparchus": HIPPARCHUS_VERSION,
           "gradio_lab": LAB_VERSION, "astropy": astropy.__version__, "numpy": np.__version__,
           "reproject": reproject.__version__}
    for pkg in ("gradio", "httpx", "fastapi"):
        try:
            out[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            out[pkg] = None
    return out


def build_bundle(ledger: list | None) -> dict:
    records = [dict(r) for r in (ledger or [])]
    sources: dict[str, dict] = {}
    for r in records:
        clean = []
        for s in r.get("source_files", []):
            entry = {k: v for k, v in s.items() if k != "abs_path"}
            if s.get("abs_path"):
                now_sha, _ = sha256_file(s["abs_path"])
                entry["sha256_at_export"] = now_sha
                entry["unchanged_since_use"] = (now_sha == s.get("sha256")) if now_sha and s.get("sha256") else None
            clean.append(entry)
            sources.setdefault(entry.get("path") or "?", entry)
        r["source_files"] = clean
    return json_safe({
        "schema": SCHEMA, "generated_at": now_utc(), "experimental": True,
        "notices": [EXPERIMENTAL_BANNER, NASA_NOTICE, candidates_api.NOTICE],
        "software": _versions(), "network_allowed_by_host": os.environ.get("HIPPARCHUS_LAB_ALLOW_NETWORK") == "1",
        "data_release_ids": {k: v for r in records for k, v in (r.get("data_release_ids") or {}).items()},
        "observation_ids": sorted({i for r in records for i in r.get("observation_ids", [])}),
        "source_files": list(sources.values()), "records": records,
        "scope": "Only what was shown in this session. Not a scientific claim and not a discovery."})


def export_bundle(ledger: list | None, directory: str | None = None) -> tuple[str | None, str]:
    """Write the bundle to a temporary directory (never the repository). Returns (path, message)."""
    if not ledger:
        return None, "Nothing to export yet: run at least one other tab first."
    bundle = build_bundle(ledger)
    d = Path(directory) if directory else Path(tempfile.mkdtemp(prefix="hipparchus_lab_"))
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"hipparchus_lab_evidence_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.json"
    path.write_text(json.dumps(bundle, indent=1, allow_nan=False))
    return str(path), (f"Wrote {len(bundle['records'])} record(s), {len(bundle['source_files'])} source file hash(es), "
                       f"generated {bundle['generated_at']}.")
