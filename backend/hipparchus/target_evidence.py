"""Stored SPHEREx evidence for the official targets Epsilon Indi B and R Draconis, served through the structures the page already consumes.

Pipeline stage: OBSERVE/EXPLAIN (stored target evidence).
Inputs : Operator-supplied directory with the retrieval ledger, cutouts, MANIFEST.sha256 and listings.
Outputs: Evidence structures for Epsilon Indi B and R Draconis in the form the page consumes.

The cutouts of these two targets (23 FITS files, about 92 MB) were retrieved once by the coordinator and are NOT part of this repository: they cannot
travel in a text patch and their redistribution terms are unverified (register L-31). They stay in a directory the operator supplies:

    HIPPARCHUS_TARGET_EVIDENCE_DIR=<directory with retrieval_ledger.json, cutouts/*.fits, MANIFEST.sha256 and the obs_*.json listings>

Unset (the default) nothing here is active: /targets lists the same three presets as before and the two targets say, in /target-evidence/status and in
the official-targets panel, that no evidence is configured. When it is set we check every file of a target against the SHA-256 and the size of
the ledger BEFORE reading it; one missing, resized or altered file makes that target unavailable, with the file named, and nothing is built from the
rest (a partial series would invent a different series). In public mode the directory is refused unless the operator also sets
HIPPARCHUS_TARGET_EVIDENCE_ALLOW_PUBLIC=1, because anonymous visitors would be handed files whose terms are unverified.

What an analysis built here is. It is the analysis object that pipeline.analyze() makes (same keys, quality.Epoch objects in "_epochs"), so every
endpoint that reads a finished analysis (epoch images, /explore/spectrum, /explore/compat, /explore/pixels, /combine) serves it unchanged. Differences,
all stated in the "target_evidence" block of the result:
  * ONE analysis spans the six detectors (the stored sample is two exposures per detector, so a single-detector analysis would hold two epochs);
    the epoch id is "<IRSA exposure id>-D<n>" because one exposure id belongs to several detectors;
  * every cutout is centred on the SIMBAD position moved linearly to the date of THAT exposure (the stored files are keyed by that centre), so each
    epoch keeps its own target pixel (Epoch.x, Epoch.y); the position of the analysis itself is the SIMBAD position moved to 2026.0 (REFERENCE_EPOCH);
  * quality rules are exactly quality.check: an epoch with a reject-level issue is DISPLAYED (image, flag overlay, plain-language flag explanation) but
    never measured; when no epoch is usable the analysis is display-only and the measurement panels are disabled with the reason.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import os
import re
import threading
from collections import Counter
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path

import numpy as np
from astropy.io import fits

from hipparchus import (
    __version__,
    archive,
    compare,
    position,
    predicted_motion,
    quality,
)
from hipparchus.guard import environment_flag

ENV_DIR = "HIPPARCHUS_TARGET_EVIDENCE_DIR"
ENV_ALLOW_PUBLIC = "HIPPARCHUS_TARGET_EVIDENCE_ALLOW_PUBLIC"
CATALOG_FILE = Path(__file__).with_name("target_catalog.json")
LEDGER_NAME = "retrieval_ledger.json"
MANIFEST_NAME = "MANIFEST.sha256"
PIXEL_ARCSEC = 6.15
# Limits on what an operator-supplied ledger may ask of us (a misconfigured directory must never exhaust memory or time).
MAX_LEDGER_BYTES = 1 << 20
MAX_FILES = 64
MAX_FILE_BYTES = 16 << 20
# The ledger whose real cutouts frontend/e2e/targets.e2e.mjs exercised in the browser (retrieval_ledger.json of the coordinator, 23 files). The
# TEMPORAL and SPECTRAL levels are true only for this ledger: any other directory is a different series the browser suite never saw.
BROWSER_TESTED_LEDGER_SHA256 = "edcac5d0cfa6206a89d65937fe5b60f8438c317be25e48dc3285912809d85c35"
LICENCE_NOTE = ("These cutouts come from the public NASA/IPAC IRSA archive, but their redistribution terms are unverified here (register L-31): they are read only "
                "from a directory the operator supplies and are not part of the repository or of any public bundle.")
_FILE_NAME = re.compile(r"^[A-Za-z0-9_.\-]{1,80}\.fits$")
_NAME = re.compile(r"^[A-Za-z0-9_.\-]{1,80}$")
_SHA = re.compile(r"^[0-9a-f]{64}$")
_DETECTOR = re.compile(r"^SPHEREx-D[1-6]$")

# Plain-language meaning of the SPHEREx flag planes (names from the FLAGS header of each file; the pipeline's own one-line definition, MSKD, is shown next to it).
FLAG_GLOSSARY = {
    "OVERFLOW": "Overflow detected during the readout, typically saturation by a bright source: the pixel reached the detector's limit, so its value is not a brightness.",
    "SUR_ERROR": "Error in the on-board processing of the pixel's up-the-ramp readout; the value cannot be trusted.",
    "BLOOM": "Part of a bloom artefact: charge spilled from a bright pixel into its neighbours, so they are contaminated by the same source.",
    "TRANSIENT": "A sudden spike was seen in the pixel's readout (a cosmic-ray hit or similar).",
    "HALO": "Part of the halo around a transient hit: the neighbourhood of such a hit is also affected.",
    "NONFUNC": "Permanently unusable detector pixel.",
    "MISSING_DATA": "On-board data for this pixel were lost.",
    "HOT": "Hot pixel: it reads high whatever the sky does.",
    "COLD": "Anomalously low signal.",
    "NONLINEAR": "The correction for the detector's non-linear response cannot be applied reliably here.",
    "PERSIST": "Persistent charge from an earlier bright exposure is above the threshold.",
    "OUTLIER": "Flagged by the pipeline's outlier detection.",
    "CROSSTALK": "Affected by crosstalk from another pixel.",
    "GHOST": "Affected by a ghost image of a bright source inside the exposure.",
    "GHOST_FPA": "Affected by a ghost of a bright source on another detector.",
    "GHOST_EXT": "Affected by a ghost of a bright source outside the field of view.",
    "STREAK": "Affected by a streak (for example a satellite trail).",
    "SNOWBALL": "Part of a snowball artefact (a large cosmic-ray event).",
    "DICHROIC": "Lower throughput near the dichroic edge: a calibration warning, not a rejection.",
    "PHANMISS": "The phantom correction was not applied: a calibration warning, not a rejection.",
}
NAN_TEXT = "No value at all: the pipeline produced no number for these pixels (for example the core of a saturated source)."

# What our own browser tests (frontend/e2e/targets.e2e.mjs, on the real directory) actually exercised. A level is true only for what is listed here AND only
# while the target is verified on THIS server with the ledger BROWSER_TESTED_LEDGER_SHA256; the test file asserts every entry.
BROWSER_VERIFIED = {
    "eps_indi_b": {"TEMPORAL_VIEW_VERIFIED": True, "SPECTRAL_VIEW_VERIFIED": True},
    "r_dra": {"TEMPORAL_VIEW_VERIFIED": True, "SPECTRAL_VIEW_VERIFIED": False},
}

_LOCK = threading.RLock()
_VERIFY_CACHE: dict[tuple, tuple] = {}
_BUILT: dict[tuple, dict] = {}


# ---------------------------------------------------------------- catalogue and configuration

def catalog() -> dict[str, dict]:
    """{target id: record} from hipparchus/target_catalog.json (the SIMBAD facts we rely on)."""
    return json.loads(CATALOG_FILE.read_text())["targets"]


# Catalogue record of a target.
def _record(target_id: str) -> dict:
    return catalog()[target_id]


# Ids of all targets in the catalogue.
def target_ids() -> list[str]:
    return list(catalog())


def motion_record(target_id: str) -> dict:
    """The record predicted_motion.overlay() and position.stored_target() read (same keys as position._stored_catalog)."""
    c = _record(target_id)
    return {"id": target_id, "main_id": c["main_id"], "ra_j2000": c["ra_j2000"], "dec_j2000": c["dec_j2000"], "pm_ra": c["pmra_masyr"], "pm_dec": c["pmdec_masyr"],
            "evidence": f"backend/hipparchus/target_catalog.json (SIMBAD via CDS Sesame, {c['source_file']} sha256 {c['source_sha256'][:12]}...)"}


def evidence_dir() -> tuple[Path | None, str | None]:
    """(directory, None) when one is configured and allowed; (None, reason) otherwise."""
    raw = os.environ.get(ENV_DIR, "").strip()
    if not raw:
        return None, "No stored cutouts of this target are available on this server."
    if environment_flag(os.environ, "HIPPARCHUS_PUBLIC") and not environment_flag(os.environ, ENV_ALLOW_PUBLIC):
        return None, ("Stored cutouts of this target are not offered on a public server: the redistribution terms of these cutouts are unverified. "
                      "The person who runs the server can enable them deliberately.")
    d = Path(raw).expanduser()
    try:
        ok = d.is_dir()
    except OSError:
        ok = False
    if not ok:
        return None, "The configured evidence directory does not exist or is not a directory."
    return d, None


# SHA-256 hex digest of a file, read in chunks.
def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# Size and modification time of each file, used to notice that a file changed.
def _signature(paths: list[Path]) -> tuple:
    out = []
    for p in paths:
        try:
            s = p.stat()
            out.append((str(p), s.st_size, s.st_mtime_ns))
        except OSError:
            out.append((str(p), None, None))
    return tuple(out)


# True for a finite number that is not a boolean.
def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _check_entry(f) -> str | None:
    """None when one ledger entry has the types and shapes we rely on, else what is wrong (no path in it)."""
    if not isinstance(f, dict):
        return "an entry is not an object"
    checks = (("target", lambda v: isinstance(v, str) and bool(_NAME.match(v))), ("obs_id", lambda v: isinstance(v, str) and bool(_NAME.match(v))),
              ("detector", lambda v: isinstance(v, str) and bool(_DETECTOR.match(v))), ("release", lambda v: isinstance(v, str) and bool(_NAME.match(v))),
              ("mjd_mid", _num), ("center_ra", _num), ("center_dec", _num), ("url", lambda v: isinstance(v, str) and len(v) < 2000),
              ("file", lambda v: isinstance(v, str) and bool(_FILE_NAME.match(v))), ("sha256", lambda v: isinstance(v, str) and bool(_SHA.match(v))),
              ("bytes", lambda v: isinstance(v, int) and not isinstance(v, bool) and 0 < v <= MAX_FILE_BYTES))
    for k, ok in checks:
        if k not in f or not ok(f[k]):
            return f"entry field {k!r} is missing or has the wrong type or form"
    return None


def _read_ledger(d: Path) -> tuple[dict | None, str | None, str | None]:
    """(ledger, its sha256, reason). Any problem is a path-free reason, never an exception."""
    p = d / LEDGER_NAME
    try:
        if not p.is_file():
            return None, None, f"The evidence directory has no {LEDGER_NAME}."
        if p.stat().st_size > MAX_LEDGER_BYTES:
            return None, None, f"{LEDGER_NAME} is larger than {MAX_LEDGER_BYTES} bytes: refused."
        raw = p.read_bytes()
        led = json.loads(raw)
        files = led["files"]
        if not isinstance(files, list) or len(files) > MAX_FILES:
            return None, None, f"{LEDGER_NAME} is not a valid ledger (the file list is missing or longer than {MAX_FILES})."
        seen = set()
        for f in files:
            why = _check_entry(f)
            if why:
                return None, None, f"{LEDGER_NAME} is not a valid ledger ({why})."
            key = (f["obs_id"], f["detector"])
            if key in seen:
                return None, None, f"{LEDGER_NAME} is not a valid ledger (the same exposure and detector is listed twice)."
            seen.add(key)
    except OSError as e:
        return None, None, f"{LEDGER_NAME} could not be read ({e.strerror or type(e).__name__})."
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as e:
        return None, None, f"{LEDGER_NAME} is not a valid ledger ({type(e).__name__})."
    return led, hashlib.sha256(raw).hexdigest(), None


# Files of the ledger that belong to a target, in time order.
def _ledger_files(led: dict, target_id: str) -> list[dict]:
    key = _record(target_id)["ledger_target"]
    return sorted((f for f in led["files"] if f["target"] == key), key=lambda f: (f["mjd_mid"], f["detector"], f["file"]))


def verify(target_id: str) -> dict:
    """See _verify; any I/O or type problem becomes available False with a path-free reason, so an optional directory never breaks another route."""
    try:
        return _verify(target_id)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
        return {"available": False, "reason": f"The evidence directory could not be read ({getattr(e, 'strerror', None) or type(e).__name__}).", "directory": None,
                "ledger_sha256": None, "files": []}


def _verify(target_id: str) -> dict:
    """{"available": bool, "reason": str | None, "directory": Path | None, "ledger_sha256": str | None, "files": [ledger entries]}.

    Every file of the target is checked (present, size, SHA-256) against the ledger; the result is cached while no file changes (size and mtime)."""
    d, reason = evidence_dir()
    if d is None:
        return {"available": False, "reason": reason, "directory": None, "ledger_sha256": None, "files": []}
    led, led_sha, reason = _read_ledger(d)
    if led is None:
        return {"available": False, "reason": reason, "directory": d, "ledger_sha256": None, "files": []}
    files = _ledger_files(led, target_id)
    name = _record(target_id)["name"]
    if not files:
        return {"available": False, "reason": f"The ledger lists no cutout of {name}.", "directory": d, "ledger_sha256": led_sha, "files": []}
    # We key the cache on file size and mtime so a changed file forces a new SHA-256 check instead of reusing a stale verdict.
    paths = [d / LEDGER_NAME] + [d / "cutouts" / f["file"] for f in files]
    key = (str(d), target_id)
    sig = _signature(paths)
    with _LOCK:
        hit = _VERIFY_CACHE.get(key)
        if hit and hit[0] == sig:
            return hit[1]
    # We stop at the first problem and show no partial series, so a target never mixes verified and unverified epochs.
    bad = None
    for f in files:
        p = d / "cutouts" / f["file"]
        if p.is_symlink():
            bad = f"{f['file']} is a symbolic link: refused, {name} is not shown."
        elif not p.is_file():
            bad = f"{f['file']} is listed in the ledger but missing: {name} is not shown (no partial series is built)."
        elif p.stat().st_size != int(f["bytes"]):
            bad = f"{f['file']} has {p.stat().st_size} bytes, the ledger says {f['bytes']}: {name} is not shown."
        else:
            try:
                actual = _sha256(p)
            except OSError as e:
                bad = f"{f['file']} cannot be read ({e.strerror or type(e).__name__}): {name} is not shown."
                break
            if actual != f["sha256"]:
                bad = (f"{f['file']} fails its SHA-256 check (file {actual[:12]}..., ledger {str(f['sha256'])[:12]}...): the file was changed or is not the one "
                       f"that was retrieved, so {name} is not shown.")
        if bad:
            break
    result = {"available": bad is None, "reason": bad, "directory": d, "ledger_sha256": led_sha, "files": files}
    with _LOCK:
        _VERIFY_CACHE[key] = (sig, result)
    return result


def status() -> dict:
    """What this server holds, target by target (no path is returned: it belongs to the operator)."""
    d, reason = evidence_dir()
    out = {"directory_configured": d is not None, "reason": reason, "licence_note": LICENCE_NOTE, "targets": {}}
    for tid in target_ids():
        v = verify(tid)
        out["targets"][tid] = {"name": _record(tid)["name"], "available": v["available"], "reason": v["reason"], "n_files": len(v["files"]),
                               "verified_sha256": v["available"]}
    return out


# ---------------------------------------------------------------- presets and position matching

# Preset sky position of a target.
def preset_position(target_id: str) -> tuple[float, float]:
    c = _record(target_id)
    return c["preset_ra"], c["preset_dec"]


def presets() -> list[dict]:
    """The presets of the targets that are configured AND verified (the others are not listed: a button that can only fail is not a preset; the reason is
    in /target-evidence/status and in the official-targets panel). Empty list = nothing changes in /targets."""
    out = []
    for tid in target_ids():
        v = verify(tid)
        if not v["available"]:
            continue
        c = _record(tid)
        ra, dec = preset_position(tid)
        out.append({"id": tid, "name": c["name"], "ra": ra, "dec": dec, "detector": "all",
                    "why": (f"Stored evidence: {len(v['files'])} cutouts on the six detectors, supplied by the operator, each centred on the position at its own exposure date. "
                            + ("A brown dwarf that moves 4.7 arcsec a year; the quality rules decide per epoch what can be measured."
                               if tid == "eps_indi_b" else
                               "A Mira variable: the quality rules decide per epoch; epochs that fail them are shown as images with their flags and are never measured.")),
                    "evidence": {"kind": "stored_target_evidence", "n_cutouts": len(v["files"]), "ledger_sha256": v["ledger_sha256"]}})
    return out


def match_position(ra: float, dec: float, tol_arcsec: float = 2.0) -> str | None:
    """The id of the stored target whose preset position is within tol_arcsec of (ra, dec) and that is available; None otherwise."""
    for tid in target_ids():
        pra, pdec = preset_position(tid)
        if position.separation_arcsec(ra, dec, pra, pdec) <= tol_arcsec and verify(tid)["available"]:
            return tid
    return None


def stored_listing(ra: float, dec: float) -> dict | None:
    """The stored IRSA listing of a stored target, for /observations: only when the file is listed in MANIFEST.sha256 and matches it. None otherwise."""
    tid = match_position(ra, dec)
    if tid is None:
        return None
    v = verify(tid)
    d = v["directory"]
    rec = _record(tid)
    lp, mp = d / rec["listing_file"], d / MANIFEST_NAME
    try:
        expected = dict(reversed(line.split(None, 1)) for line in mp.read_text().splitlines() if line.strip())
        want = expected[rec["listing_file"]].strip()
        if _sha256(lp) != want:
            return None
        listing = json.loads(lp.read_text())
        assert isinstance(listing["observations"], list)
    except (OSError, ValueError, KeyError, AssertionError, TypeError):
        return None
    n_exposures = len({o["obs_id"] for o in listing["observations"]})
    return {**listing, "archive_status": "cached", "errors": [],
            "target_evidence": {"id": tid, "name": rec["name"], "n_rows": len(listing["observations"]), "n_exposures": n_exposures, "listing_sha256": want,
                                "message": (f"Stored listing of {rec['name']} ({len(listing['observations'])} rows, {n_exposures} distinct exposures; queried "
                                            f"{listing.get('queried_at', 'earlier')}). It is read from the evidence directory, not from the archive. "
                                            "“Analyze epochs” shows the stored cutouts of all six detectors together.")}}


# ---------------------------------------------------------------- building the analysis

def _flag_descriptions(data: bytes) -> dict[str, str]:
    """{plane name: the pipeline's own one-line definition} from the FLAGS header of one file (read from the bytes we hashed)."""
    with fits.open(io.BytesIO(data)) as h:
        hd = h["FLAGS"].header
        return {str(hd[k]).strip(): str(hd.get("MSKD" + k[4:], "")).strip() for k in hd if k.startswith("MSKN")}


# Flag counts of one epoch with a plain-language meaning for each flag.
def _epoch_flags(ep: quality.Epoch, descr: dict[str, str]) -> list[dict]:
    out = []
    for name, n in sorted(ep.flag_counts.items()):
        out.append({"name": name, "pixels_in_aperture": n, "meaning": FLAG_GLOSSARY.get(name, "A bad-pixel flag of the SPHEREx pipeline."),
                    "pipeline_definition": descr.get(name, "")})
    return out


# Number of non-finite pixels inside the aperture of an epoch.
def _nan_pixels(ep: quality.Epoch) -> int:
    ny, nx = ep.image.shape
    yy, xx = np.mgrid[0:ny, 0:nx]
    ap = (xx - ep.x) ** 2 + (yy - ep.y) ** 2 <= quality.APERTURE_PX ** 2
    return int(np.count_nonzero(~np.isfinite(ep.image[ap])))


def _centroid_offset(ep: quality.Epoch) -> dict:
    """Where the Gaussian centroid of a USABLE epoch lies relative to the predicted position (the repository's own fit, compare.gaussian_centroid)."""
    # We reuse the repository's own centroid fit, so the offset is measured the same way as in the pair comparison.
    c = compare.gaussian_centroid(ep.image, ep.variance, ep.bad, ep.x, ep.y)
    if not c["ok"]:
        return {"ok": False, "reason": c.get("reason")}
    return {"ok": True, "dx_px": c["x"] - ep.x, "dy_px": c["y"] - ep.y, "offset_px": math.hypot(c["x"] - ep.x, c["y"] - ep.y)}


# Rejection codes and flag planes that were set aside in display-only mode, or an empty list otherwise.
def _disabled(display_only: bool, epochs=()) -> list[dict]:
    if not display_only:
        return []
    codes = sorted({i.code for e in epochs for i in e.issues if i.severity == "reject"})
    planes = sorted({n for e in epochs for n in e.flag_counts})
    why = (f"Every epoch of this series has reject-level quality issues ({', '.join(codes).replace('_', ' ')}"
           + (f"; flag planes on the target: {', '.join(planes)}" if planes else "") + "), so there is nothing valid to measure.")
    return [{"feature": f, "reason": why} for f in ("photometry", "pair_comparison", "spectrum_points", "combine_images", "coadd_spectrum")]


# Positional agreement with the proper-motion prediction for the one target that has it, or None for the others.
def _identification(target_id: str, usable: list[quality.Epoch], rec: dict, offsets: list[dict]) -> dict | None:
    if target_id != "eps_indi_b":
        return None
    ok = [o for o in offsets if o.get("ok")]
    first, last = (min(usable, key=lambda e: e.mjd), max(usable, key=lambda e: e.mjd)) if usable else (None, None)
    block = {"kind": "positional agreement with the proper-motion prediction", "n_usable_epochs": len(usable), "n_centroids": len(ok), "identity_proven": False,
             "limits": [
                 "Consistent with, but not proof of, identity: no independent catalogue epoch (Gaia, 2MASS) was overlaid, and another high-proper-motion companion cannot be told apart by this test.",
                 f"SPHEREx cannot resolve the Ba/Bb binary: its pixel is {PIXEL_ARCSEC} arcsec, so the pair is one blended source.",
                 "Epsilon Indi A is 6.7 arcmin away and outside the 3-arcmin field.",
                 "The per-epoch spectral points are single exposures taken on different dates not a simultaneous spectrum.",
             ]}
    if ok and usable:
        lo, hi = min(o["offset_px"] for o in ok), max(o["offset_px"] for o in ok)
        # We compare the measured offsets with the shift a static field star would show over the same baseline, which is the only discriminating test here.
        shift = predicted_motion.expected_shift(motion_record(target_id), first.mjd, last.mjd)
        block.update({
            "offset_px_min": lo, "offset_px_max": hi, "offset_arcsec_max": hi * PIXEL_ARCSEC, "baseline_days": last.mjd - first.mjd,
            "predicted_shift_arcsec": shift["total_arcsec"], "static_source_offset_px": shift["total_arcsec"] / PIXEL_ARCSEC,
            "statement": (f"In the {len(usable)} usable epochs (MJD {first.mjd:.0f} to {last.mjd:.0f}, {last.mjd - first.mjd:.0f} days) the centroid of the source lies "
                          f"{lo:.2f} to {hi:.2f} pixel (at most {hi * PIXEL_ARCSEC:.1f} arcsec) from the position predicted by the stored SIMBAD proper motion. "
                          f"The prediction moves {shift['total_arcsec']:.1f} arcsec over that baseline, so a static field star would sit about "
                          f"{shift['total_arcsec'] / PIXEL_ARCSEC:.1f} pixel off at the far end. This is consistent with the source being {rec['name']}; it does not prove it."),
        })
    else:
        block["statement"] = (f"No centroid could be fitted in a usable epoch, so this series gives no positional agreement with the predicted motion of {rec['name']}.")
    return block


def _load_epochs(v: dict, rec: dict, mrec: dict, source: str):
    """Read, hash and parse every stored cutout. Returns (epochs sorted by time, failed files, per-epoch extras, flag descriptions, files hashed)."""
    d = v["directory"]
    epochs, failed, extras, descr = [], [], {}, {}
    n_hashed = 0
    for f in v["files"]:
        path = d / "cutouts" / f["file"]
        meta = {"obs_id": f["obs_id"], "detector": f["detector"], "release": f["release"], "file": f["file"]}
        # One read per file: the bytes we hash are the bytes we parse. A mismatch here (the file changed after verify) refuses the whole target: no partial series.
        try:
            if path.is_symlink():
                raise Unavailable(f"{f['file']} is a symbolic link: refused.")
            data = path.read_bytes()
        except OSError as e:
            raise Unavailable(f"{f['file']} cannot be read ({e.strerror or type(e).__name__}): {rec['name']} is not shown.") from None
        if len(data) != int(f["bytes"]) or hashlib.sha256(data).hexdigest() != f["sha256"]:
            raise Unavailable(f"{f['file']} changed after it was verified: {rec['name']} is not shown (no partial series is built).")
        n_hashed += 1
        try:
            ep = quality.load(io.BytesIO(data), f["obs_id"], f["center_ra"], f["center_dec"], source)
            if f"SPHEREx-D{ep.detector}" != f["detector"]:
                raise ValueError(f"the ledger says {f['detector']} but the file's header says detector {ep.detector}")
            ep.obs_id = f"{f['obs_id']}-D{ep.detector}"
            pra, pdec = predicted_motion.predict(mrec, ep.mjd)
            descr.update(_flag_descriptions(data))
            extras[ep.obs_id] = {"f": f, "pred": (pra, pdec), "centre_offset_arcsec": position.separation_arcsec(f["center_ra"], f["center_dec"], pra, pdec)}
            epochs.append(ep)
        except Exception as e:  # one unreadable file is listed, not hidden, and does not stop the others (as in pipeline.load_epochs); a build with one is never cached
            failed.append({"obs": meta, "error": f"{type(e).__name__}: {str(e).replace(str(d), '<evidence directory>')}"[:300]})
    epochs.sort(key=lambda e: (e.mjd, e.detector))
    return epochs, failed, extras, descr, n_hashed


def _measure_pairs(epochs: list, mrec: dict):
    """Compare every compatible pair. Returns (refusal counts, comparisons, null tests, same-detector pairs, compatible pairs, whether the target moves)."""
    # compare.compare() puts the second image on the first one's grid by sky coordinates, at ONE fixed target position. A target with a stored proper motion
    # moves between exposures, so every pair that is not a same-visit null test is refused (code target_moved) instead of being measured at the wrong place.
    # A measured study of the bias (flux ratio and max |z| against the shift, on synthetic stamps) would be needed before this is relaxed.
    refusals: Counter = Counter()
    comparisons, nulls = [], []
    n_same, n_ok = 0, 0
    moving = math.hypot(mrec["pm_ra"], mrec["pm_dec"]) > 0
    for a, b in combinations(epochs, 2):
        n_same += a.detector == b.detector
        verdict = compare.compatibility(a, b)
        if not verdict.comparable:
            refusals.update(set(verdict.codes))
            continue
        n_ok += 1
        if moving and verdict.kind != "null_test":
            refusals.update(["target_moved"])
            continue
        c = compare.compare(a, b)
        if not c["verdict"]["comparable"]:
            refusals.update(set(c["verdict"]["codes"]))
            continue
        (nulls if verdict.kind == "null_test" else comparisons).append(c)
    return refusals, comparisons, nulls, n_same, n_ok, moving


def _epoch_entries(epochs: list, extras: dict, offsets: dict, descr: dict, listing_obs: dict) -> list:
    """The per-epoch records of the analysis (quality, flags, centre against prediction, provenance)."""
    entries = []
    for e in epochs:
        x = extras[e.obs_id]
        f = x["f"]
        entry = {"obs_id": e.obs_id, "mjd": e.mjd, "date_obs": e.date_obs, "detector": f"SPHEREx-D{e.detector}", "wavelength_um": e.wavelength_um,
                 "bandwidth_um": e.bandwidth_um, "wavelength_source": e.wavelength_source, "usable": e.usable, "issues": [i.__dict__ for i in e.issues],
                 "irsa_obs_id": f["obs_id"],
                 "flags": _epoch_flags(e, descr), "nan_pixels_in_aperture": _nan_pixels(e),
                 "centre_ra": f["center_ra"], "centre_dec": f["center_dec"], "predicted_ra": x["pred"][0], "predicted_dec": x["pred"][1],
                 "centre_vs_prediction_arcsec": x["centre_offset_arcsec"], "shape": list(e.image.shape),
                 "centroid_vs_prediction": offsets.get(e.obs_id),
                 "provenance": {"obs": {"obs_id": f["obs_id"], "release": f["release"], "doi": archive.RELEASE_DOI.get(f["release"], ""),
                                        "detector": f["detector"], "access_url": str(f["url"]).split("?")[0],
                                        "publisher_did": (listing_obs.get((f["obs_id"], f["detector"])) or {}).get("publisher_did", "")},
                                "cutout": {"url": f["url"], "sha256": f["sha256"], "cached": True}}}
        entries.append(entry)
    return entries


# Assemble the evidence record of one target from its stored files.
def _build(target_id: str, v: dict, source: str) -> dict:
    rec = _record(target_id)
    listing_obs = {}
    sl = stored_listing(*preset_position(target_id))
    if sl:
        listing_obs = {(o["obs_id"], o["detector"]): o for o in sl["observations"]}
    mrec = motion_record(target_id)
    epochs, failed, extras, descr, n_hashed = _load_epochs(v, rec, mrec, source)

    refusals, comparisons, nulls, n_same, n_ok, moving = _measure_pairs(epochs, mrec)

    usable = [e for e in epochs if e.usable]
    offsets = {e.obs_id: _centroid_offset(e) for e in usable}
    display_only = bool(epochs) and not usable
    ra26, dec26 = position.propagate(rec["ra_j2000"], rec["dec_j2000"], rec["pmra_masyr"], rec["pmdec_masyr"], position.SIMBAD_EPOCH, position.REFERENCE_EPOCH)
    flagged_names = sorted({n for e in epochs for n in e.flag_counts})
    entries = _epoch_entries(epochs, extras, offsets, descr, listing_obs)

    reasons = _disabled(display_only, epochs)
    identification = _identification(target_id, usable, rec, list(offsets.values()))
    block = {
        "id": target_id, "name": rec["name"], "main_id": rec["main_id"], "source": "stored evidence directory (operator-supplied; terms unverified, register L-31)",
        "ledger_sha256": v["ledger_sha256"], "n_cutouts": len(v["files"]), "all_files_sha256_verified": n_hashed == len(v["files"]),
        "display_only": display_only, "n_flagged": len(epochs) - len(usable),
        "position": {"ra": ra26, "dec": dec26, "epoch": position.REFERENCE_EPOCH, "ra_j2000": rec["ra_j2000"], "dec_j2000": rec["dec_j2000"],
                     "pmra_masyr": rec["pmra_masyr"], "pmdec_masyr": rec["pmdec_masyr"],
                     "note": (f"The position of this analysis is the SIMBAD position moved linearly to {position.REFERENCE_EPOCH:g} with the SIMBAD proper motion "
                              f"(a shift of {position.separation_arcsec(rec['ra_j2000'], rec['dec_j2000'], ra26, dec26):.1f} arcsec). Each cutout is centred on the same position moved "
                              "to the date of its own exposure, and each epoch's target pixel is that per-exposure position: the single position of the analysis is only its label.")},
        "max_centre_vs_prediction_arcsec": max((x["centre_offset_arcsec"] for x in extras.values()), default=None),
        "policy": {"text": ("An epoch with a reject-level quality issue (flagged pixels on the target, missing values, bad variance, bad wavelength) is shown as an image with its "
                            "flags, labelled, but it is never measured. The valid-pair protocol of the comparison view stays the only way to a brightness-change measurement; no rule was relaxed."),
                   "disabled": reasons, "playback_note": "“Play usable epochs” needs two usable epochs. “Show flagged epochs as images (not measurements)” plays every epoch and labels the flagged ones."},
        "flag_glossary": {n: FLAG_GLOSSARY.get(n, "A bad-pixel flag of the SPHEREx pipeline.") for n in flagged_names},
        "nan_text": NAN_TEXT,
        "pairs": {"n_same_detector": n_same, "n_compatible_by_wavelength_rule": n_ok, "n_measured": len(comparisons) + len(nulls),
                  "rule": ("A target with a stored proper motion moves between exposures, and the comparison aligns the two images on one fixed position, so every pair "
                           "except a same-visit null test is refused (target_moved).") if moving else "No stored proper motion: every compatible pair is measured."},
        "identification": identification,
        "notes": (["Single exposures at different dates and on different detectors: the spectral points are not a simultaneous spectrum and the flux values are not a validated flux calibration."]
                  if usable else
                  ["Not measured: no photometry, brightness ratio or variability measure is offered for this target."]),
        "licence_note": LICENCE_NOTE,
    }
    if display_only:
        common = sorted(set.intersection(*[{n for n in e.flag_counts} for e in epochs])) if epochs else []
        n_nan = sum(1 for e in epochs if any(i.code == "nan_pixels" for i in e.issues))
        block["notes"].append(f"In all {len(epochs)} stored epochs the target pixels have reject-level issues: flag planes present in every epoch: {', '.join(common) or 'none'}; "
                              f"NaN pixels on the target in {n_nan} of them.")
    if usable:
        block["notes"].append("The time-ordered frames mix exposures on six detectors at different wavelengths on one brightness scale: a frame-to-frame difference is mostly wavelength, not time.")
    aid = analysis_id(target_id, v["ledger_sha256"], source)
    full = {
        "ra": ra26, "dec": dec26, "detector": "SPHEREx-D1 to D6 (stored evidence)", "archive_status": "cached", "archive_errors": [],
        "archive_queries": (sl or {}).get("sources", []), "wavelength_source": source,
        "n_epochs": len(epochs), "n_usable": len(usable), "epochs": entries, "failed_downloads": failed, "refused_pairs": dict(refusals),
        "null_tests": nulls, "comparisons": comparisons, "analysis_id": aid, "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "config": {"collections": list(archive.COLLECTIONS), "cutout_size_deg": 0.05, "aperture_radius_px": quality.APERTURE_PX,
                   "sky_annulus_px": [compare.SKY_INNER, compare.SKY_OUTER], "bad_flag_planes": sorted(quality.BAD_PLANES), "warning_flag_planes": sorted(quality.WARN_PLANES),
                   "max_wavelength_shift_fraction_of_bandwidth": compare.MAX_DLAMBDA_FRACTION, "default_wavelength_source": quality.DEFAULT_WAVELENGTH_SOURCE,
                   "same_visit_days": compare.SAME_VISIT_DAYS, "detection_sigma": compare.DETECTION_SIGMA, "zodi_subtracted": True,
                   "software": {"hipparchus": __version__}},
        "target_evidence": block,
        "_epochs": epochs, "_motion_records": [mrec],
    }
    for i, c in enumerate(full["comparisons"] + full["null_tests"]):
        c["pair_id"] = i
    if display_only:
        # One brightness scale from the finite, unflagged pixels of every epoch: the default scale of /analysis/{aid}/epoch is built from usable epochs only.
        shown = [np.where(e.bad, np.nan, e.image) for e in epochs]
        full["_limits"] = _stretch(shown)
        full["_display_only_reason"] = reasons[0]["reason"]
    return full


# Display limits for a set of images.
def _stretch(images) -> tuple[float, float]:
    from hipparchus import render
    return render.stretch_limits(*images)


def analysis_id(target_id: str, ledger_sha256: str | None, source: str) -> str:
    """16 hex characters that are a function of the target, the verified ledger and the wavelength source: stable across restarts, so a pair or epoch URL keeps working."""
    return hashlib.sha256(f"target-evidence|{target_id}|{ledger_sha256}|{source}".encode()).hexdigest()[:16]


class Unavailable(RuntimeError):
    """The target has no verified evidence on this server; the message is the reason, shown to the user as it is."""


def get_analysis(target_id: str, wavelength_source: str | None = None) -> dict:
    """The full analysis of a stored target (built once per verified ledger and wavelength source, then kept). Raises Unavailable with the reason."""
    if target_id not in catalog():
        raise Unavailable("No such stored target.")
    v = verify(target_id)
    if not v["available"]:
        raise Unavailable(v["reason"])
    source = wavelength_source or quality.DEFAULT_WAVELENGTH_SOURCE
    key = (str(v["directory"]), target_id, v["ledger_sha256"], source)
    with _LOCK:
        if key in _BUILT:
            return _BUILT[key]
    try:
        built = _build(target_id, v, source)
    except OSError as e:
        raise Unavailable(f"The stored files could not be read ({e.strerror or type(e).__name__}).") from None
    if built["failed_downloads"]:
        return built     # a build with a file that did not parse is shown with that failure listed, but is never kept
    with _LOCK:
        _BUILT[key] = built
        # Only a configuration that is still verified is kept: a replaced ledger gives a new key, the old build is dropped here.
        for k in [k for k in _BUILT if k[:2] == key[:2] and k != key]:
            del _BUILT[k]
    return built


def lookup(aid: str) -> dict | None:
    """The analysis with this id, when it belongs to a verified stored target of this server (api._get falls back to this); None otherwise."""
    if not re.fullmatch(r"[0-9a-f]{16}", aid or ""):
        return None
    for tid in target_ids():
        v = verify(tid)
        if v["available"] and aid == analysis_id(tid, v["ledger_sha256"], quality.DEFAULT_WAVELENGTH_SOURCE):
            try:
                return get_analysis(tid)
            except Unavailable:
                return None
    return None


def display_only_reason(r: dict) -> str | None:
    """The reason the measurement panels are disabled for this analysis (None for every ordinary analysis)."""
    return r.get("_display_only_reason")


# Clear the caches so a test starts from scratch.
def reset_for_tests() -> None:
    with _LOCK:
        _VERIFY_CACHE.clear()
        _BUILT.clear()


# ---------------------------------------------------------------- support levels (official-targets panel)

LEVELS = ("SEARCH_SUPPORTED", "OBSERVATIONS_AVAILABLE", "TEMPORAL_VIEW_VERIFIED", "SPECTRAL_VIEW_VERIFIED", "SCIENTIFIC_MEASUREMENT_VALIDATED")


def _plain_reason(reason: str | None) -> str:
    """The reason an operator directory is not usable, in the words a visitor reads: no file names or settings of the server."""
    r = reason or ""
    if not r or LEDGER_NAME in r or "evidence directory" in r.lower() or r.startswith("HIPPARCHUS_"):
        return "No stored cutouts of this target are available on this server."
    return r


def support_levels(target_id: str) -> dict[str, dict]:
    """{level: {"value": True | False | None, "evidence": sentence}}. None = not established. The levels describe THIS server: without verified evidence nothing is
    claimed for the views. SCIENTIFIC_MEASUREMENT_VALIDATED is false for both targets (no calibration against an independent spectrum or catalogue)."""
    rec = _record(target_id)
    v = verify(target_id)
    n = len(v["files"])
    avail = v["available"]
    cat = "backend/hipparchus/target_catalog.json"
    lv = {}
    sl = stored_listing(*preset_position(target_id)) if avail else None
    ident = (f"SIMBAD identity, J2000 position and proper motion are stored ({cat}). The name was found with the CDS Sesame resolver when the evidence was collected; "
             "the live name resolver was not run for this target here.")
    if sl is not None:
        lv["SEARCH_SUPPORTED"] = {"value": True, "evidence": f"{ident} The coordinate search at the 2026.0 position {preset_position(target_id)} is answered from the verified stored listing."}
    elif not archive.OFFLINE:
        lv["SEARCH_SUPPORTED"] = {"value": True, "evidence": f"{ident} This server is live: the position search is sent to the IRSA archive (not run for this target here)."}
    else:
        lv["SEARCH_SUPPORTED"] = {"value": False, "evidence": (f"{ident} But this server is in stored-only/offline mode and holds no verified stored listing of the target, so a search at its "
                                                              "position answers 'archive unavailable'.")}
    if avail:
        lv["OBSERVATIONS_AVAILABLE"] = {"value": True, "evidence": (
            f"{n} cutouts verified against the ledger SHA-256 in the operator evidence directory" + (f"; stored listing of {sl['target_evidence']['n_exposures']} exposures." if sl else "; no verified stored listing."))}
    else:
        lv["OBSERVATIONS_AVAILABLE"] = {"value": False, "evidence": f"{_plain_reason(v['reason'])} " + (
            "The SPHEREx archive still lists the observations of this target when it is searched live; a live run uses only some of them (the app's limit)." if not archive.OFFLINE
            else "This server is in stored-only mode, so it cannot ask the archive either.")}
    for lvl in ("TEMPORAL_VIEW_VERIFIED", "SPECTRAL_VIEW_VERIFIED"):
        ok = BROWSER_VERIFIED.get(target_id, {}).get(lvl, False)
        tested = v["ledger_sha256"] == BROWSER_TESTED_LEDGER_SHA256
        what = "time-ordered display" if lvl.startswith("TEMPORAL") else "per-epoch spectral view"
        if not avail:
            lv[lvl] = {"value": False, "evidence": f"Cannot be shown here: {_plain_reason(v['reason'])}"}
        elif ok and not tested:
            lv[lvl] = {"value": False, "evidence": "Not established for this directory: the browser suite exercised a different ledger (the 23 cutouts retrieved for the browser test), and this series was never seen in a browser."}
        elif ok:
            lv[lvl] = {"value": True, "evidence": (f"The {what} was exercised end to end in the browser (frontend/e2e/targets.e2e.mjs) on the real stored cutouts"
                       + (": images with flags, labelled as not measurements." if lvl.startswith("TEMPORAL") and target_id == "r_dra" else
                          "; single exposures at different dates, not a simultaneous spectrum." if lvl.startswith("SPECTRAL") else "."))}
        else:
            lv[lvl] = {"value": False, "evidence": ("No measurable flux exists (every epoch is saturated), so the spectral view is disabled with its reason; "
                                                    "that disabled state was exercised in the browser." if lvl.startswith("SPECTRAL") else "Not exercised.")}
    lv["SCIENTIFIC_MEASUREMENT_VALIDATED"] = {"value": False, "evidence": (
        "Not validated: the values were not checked against an independent spectrum or catalogue magnitude, and the single exposures are at different dates."
        if target_id == "eps_indi_b" else "Not validated and not obtainable from these cutouts: every epoch is saturated, so no photometry exists.")}
    assert tuple(lv) == LEVELS
    return lv
