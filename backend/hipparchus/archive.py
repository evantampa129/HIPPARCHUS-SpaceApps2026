"""Find SPHEREx observations of a sky position in the NASA/IPAC IRSA archive.

Pipeline stage: OBSERVE (archive query).
Inputs : a sky position (RA, Dec in degrees) and the IRSA archive service.
Outputs: a list of observation records (observation IDs, times, bands, access URLs)
         with a content hash so the query can be reproduced and audited.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx
from astropy.io.votable import parse_single_table

from hipparchus.cache_io import atomic_write

# IRSA's image search service (IVOA SIA v2). We call it with plain HTTP rather
# than pyvo.SIA2Service: pyvo first asks for the service "capabilities" document,
# and that endpoint was returning 502 while the search itself worked fine.
SIA_URL = "https://irsa.ipac.caltech.edu/SIA"

# DR1 is the first full data release and QR3 the latest quick release. QR2 is
# superseded and no longer served, so we leave it out on purpose.
# Order matters: when the same exposure appears in both, we keep the first (DR1
# has the newer processing).
COLLECTIONS = ("spherex_dr1", "spherex_qr3")

# Citation DOIs that IRSA publishes for these products. We put them into every
# report so each image can be traced back to its release.
RELEASE_DOI = {
    "spherex_dr1": "10.26131/IRSA678",
    "spherex_qr3": "10.26131/IRSA662",
}

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
# data/manifests holds the version-controlled listings that the published evidence cites (their raw-answer
# hashes are part of that evidence). We never write there from a query. Live answers go to RUNTIME_MANIFEST_DIR,
# which is ignored by Git, and the tracked listings are only a read-only fallback when IRSA is down.
MANIFEST_DIR = DATA_DIR / "manifests"
# True when the environment variable is set to a yes-like value.
def _flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


# Public mode is STORED-ONLY unless the operator opts in with HIPPARCHUS_PUBLIC_LIVE=1: an anonymous request must not make this server query IRSA or
# download cutouts. The mode is derived from the environment when this module is imported (nothing mutates it later), so reloading hipparchus.serve
# in a test cannot leak state.
PUBLIC_STORED_ONLY = _flag("HIPPARCHUS_PUBLIC") and not _flag("HIPPARCHUS_PUBLIC_LIVE")
# With HIPPARCHUS_OFFLINE=1 (or stored-only public mode) we never query IRSA: only stored listings are used.
OFFLINE = _flag("HIPPARCHUS_OFFLINE") or PUBLIC_STORED_ONLY
# The tracked listings are a read-only fallback when IRSA is down. In offline mode the demonstration must NOT use them (it has its own listing
# directory); the public stored-only mode serves exactly those preset listings. The decision is made per call from OFFLINE and this switch.
TRACKED_LISTINGS_IN_OFFLINE = PUBLIC_STORED_ONLY
OFFLINE_MESSAGE = ("Live archive access is disabled on this public server: only the stored targets are available. Run hipparchus locally or ask the "
                   "operator to enable live analysis." if PUBLIC_STORED_ONLY else
                   "Offline demonstration: no stored listing exists for this position, and the archive is not queried in offline mode.")
# Bounded-live budget (hipparchus/budget.py): serve.py sets a callable (ra, dec) -> bool only when HIPPARCHUS_LIVE_BUDGET=1. False = do not query IRSA for this
# position now (the stored listing is used instead, exactly as when IRSA is down). None = no gate (the default).
LISTING_GATE = None
RUNTIME_MANIFEST_DIR = Path(os.environ.get("HIPPARCHUS_RUNTIME_MANIFEST_DIR") or DATA_DIR / "runtime" / "manifests")


@dataclass
class Observation:
    """One SPHEREx exposure on one detector, as listed by the archive."""

    obs_id: str          # exposure name, e.g. 2025W33_2C_0321_1
    release: str         # spherex_dr1 or spherex_qr3
    doi: str
    detector: str        # SPHEREx-D1 .. D6; each detector covers its own wavelength range
    mjd_start: float     # exposure start, Modified Julian Date (UTC)
    mjd_end: float
    exptime_s: float
    em_min_um: float     # wavelength range of the WHOLE detector, in microns
    em_max_um: float     # (the value at the target pixel is read later from the FITS)
    access_url: str      # full-detector FITS; cutouts are requested from the same URL
    publisher_did: str   # permanent IVOA identifier of the product
    release_date: str

    @property
    def mjd_mid(self) -> float:
        return 0.5 * (self.mjd_start + self.mjd_end)

    @property
    def utc_mid(self) -> str:
        # MJD 40587 is 1970-01-01, so this converts straight to a UNIX timestamp.
        ts = (self.mjd_mid - 40587.0) * 86400.0
        return datetime.fromtimestamp(ts, tz=UTC).isoformat(timespec="seconds")


# Reads the archive's VOTable answer into a list of observations.
def _parse(votable: bytes, release: str) -> list[Observation]:
    # use_names_over_ids: IRSA labels its columns col_0, col_1, ... and keeps the
    # real ObsCore names (s_ra, t_min, ...) in the "name" attribute.
    t = parse_single_table(io.BytesIO(votable)).to_table(use_names_over_ids=True)
    out = []
    for row in t:
        # We keep only calibrated science frames; nothing else in the collection
        # is an image we can compare.
        if str(row["dataproduct_subtype"]) != "science":
            continue
        out.append(
            Observation(
                obs_id=str(row["obs_id"]),
                release=release,
                doi=RELEASE_DOI[release],
                detector=str(row["energy_bandpassname"]),
                mjd_start=float(row["t_min"]),
                mjd_end=float(row["t_max"]),
                exptime_s=float(row["t_exptime"]),
                # ObsCore stores wavelengths in metres; we switch to microns, they are easier to read.
                em_min_um=float(row["em_min"]) * 1e6,
                em_max_um=float(row["em_max"]) * 1e6,
                access_url=str(row["access_url"]),
                publisher_did=str(row["obs_publisher_did"]),
                release_date=str(row["obs_release_date"]),
            )
        )
    return out


# Path of the saved observation list for a position.
def _manifest_path(ra: float, dec: float, directory: Path | None = None) -> Path:
    # We save one manifest per position, rounded to about 0.4 arcsec, so a
    # repeated search for the same target reuses the same file.
    return (directory or MANIFEST_DIR) / f"obs_{ra:.4f}_{dec:+.4f}.json"


def query(ra: float, dec: float, timeout: float = 90.0, retries: int = 2, *,
          manifest_dir: Path | None = None) -> dict:
    """Return every SPHEREx science exposure covering (ra, dec), oldest first.

    The answer says where the list came from: "live" for a fresh archive query,
    or "cached" when IRSA could not be reached and we fell back to the last
    manifest saved for this position. Nothing is invented if both fail.
    """
    # A tiny search circle (about 3.6 arcsec): we only want exposures that
    # contain the target itself, not ones that cover nearby sky.
    pos = f"CIRCLE {ra} {dec} 0.001"
    # We write to the runtime directory, or to the directory the caller names. We read the saved listing from
    # there first and then from the tracked one, so a query can never modify a version-controlled manifest.
    saved_path = _manifest_path(ra, dec, manifest_dir or RUNTIME_MANIFEST_DIR)
    fallbacks = [saved_path] + ([] if manifest_dir or (OFFLINE and not TRACKED_LISTINGS_IN_OFFLINE) else [_manifest_path(ra, dec)])
    observations: list[Observation] = []
    sources = []
    errors = []
    blocked = LISTING_GATE is not None and not OFFLINE and not LISTING_GATE(ra, dec)
    def ask(release: str) -> tuple[list[Observation], dict | None, str | None]:
        params = {"COLLECTION": release, "POS": pos, "RESPONSEFORMAT": "VOTABLE"}
        for attempt in range(retries + 1):
            try:
                r = httpx.get(SIA_URL, params=params, timeout=timeout)
                r.raise_for_status()
                # The checksum of the raw VOTable lets anyone confirm later that
                # the manifest really matches what the archive returned.
                return _parse(r.content, release), {"release": release, "url": str(r.request.url), "sha256": hashlib.sha256(r.content).hexdigest()}, None
            except (httpx.HTTPError, ValueError) as e:
                if attempt == retries:
                    return [], None, f"{release}: {e}"
                time.sleep(2 * (attempt + 1))  # IRSA sometimes returns 502s, so we back off briefly
        raise AssertionError("unreachable")

    # The releases are asked at the same time (one slow query no longer waits for the other); answers are read in the order of COLLECTIONS.
    releases = () if (OFFLINE or blocked) else COLLECTIONS
    if releases:
        with ThreadPoolExecutor(len(releases)) as pool:
            for found, source, error in pool.map(ask, releases):
                observations += found
                if source:
                    sources.append(source)
                if error:
                    errors.append(error)

    if OFFLINE:
        errors = errors or ["offline mode: IRSA is not queried"]
    elif blocked:
        errors = ["live archive queries are paused for this position (daily budget used up or its state unavailable): stored listing only"]
    if errors and not observations:
        for path in fallbacks:
            try:
                m = json.loads(path.read_text())
            except (FileNotFoundError, ValueError):
                continue
            if isinstance(m, dict) and isinstance(m.get("observations"), list):
                m["archive_status"] = "cached"
                m["errors"] = errors
                return m
        return {"archive_status": "unavailable", "errors": errors, "sources": [], "observations": [],
                **({"offline_mode": True} if OFFLINE else {})}

    # The same exposure can be listed in both releases. We keep the first one
    # (DR1, see COLLECTIONS) and drop the rest.
    seen: dict[tuple, Observation] = {}
    for o in observations:
        seen.setdefault((o.obs_id, o.detector), o)
    ordered = sorted(seen.values(), key=lambda o: o.mjd_start)

    manifest = {
        "archive_status": "live" if not errors else "partial",
        "queried_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "ra": ra,
        "dec": dec,
        "sources": sources,
        "errors": errors,
        "observations": [asdict(o) | {"mjd_mid": o.mjd_mid, "utc_mid": o.utc_mid} for o in ordered],
    }
    # We only let a complete answer replace the saved listing. A partial one (one
    # release timed out) would otherwise overwrite a full listing with fewer
    # exposures, and the offline fallback would then silently lose data.
    if not errors:
        saved_path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(saved_path, json.dumps(manifest, indent=1).encode())
    return manifest
