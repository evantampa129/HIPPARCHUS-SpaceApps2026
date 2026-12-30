"""Download small FITS cutouts around a target and keep them in a local cache.

Pipeline stage: OBSERVE (cutout retrieval and caching).
Inputs : an observation record from the archive query, a target position, a cutout size.
Outputs: cutout FITS files in the local cache, with SHA-256 hashes for the evidence manifest.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from threading import Lock

import httpx

from hipparchus.archive import DATA_DIR, PUBLIC_STORED_ONLY
from hipparchus.cache_io import atomic_write

CACHE_DIR = Path(os.environ.get("HIPPARCHUS_CACHE_DIR", DATA_DIR / "cache"))
# With HIPPARCHUS_OFFLINE=1 we never open a network connection: a cutout is served only from the verified local cache.
OFFLINE = os.environ.get("HIPPARCHUS_OFFLINE", "").strip().lower() in {"1", "true", "yes", "on"} or PUBLIC_STORED_ONLY
_CACHE_LOCKS = tuple(Lock() for _ in range(64))

# A full SPHEREx detector image is about 70 MB. A cutout of 0.05 deg (about 29
# pixels at 6.15 arcsec/px) is a few MB and covers the target plus enough sky
# around it to estimate the local background.
DEFAULT_SIZE_DEG = 0.05
# The image series can be asked for another field of view (hipparchus/fov.py: 2 to 12 arcmin). `size` is then part of the key of the stored file (_key),
# so a cutout of one size is never served for another, and only the default size is ever stored by this repository.

# We cap every file, so a wrong URL can never fill the disk with a full image.
MAX_BYTES = 20 * 1024 * 1024

# Bounded-live budget (hipparchus/budget.py): serve.py sets a DownloadGate only when HIPPARCHUS_LIVE_BUDGET=1. None = no accounting (the default). The
# gate is consulted only for a REAL download: a verified cached cutout is served before it, so stored presets never consume the budget.
DOWNLOAD_GATE = None


class FovUnavailable(RuntimeError):
    """An offline server has no verified cutout of this size (a non-default field of view): the analysis is refused as unavailable, not emptied."""

    def __init__(self, size: float):
        super().__init__(f"no verified cached cutout of {size} deg")
        self.size = size


def is_cached(access_url: str, ra: float, dec: float, size: float = DEFAULT_SIZE_DEG, *, cache_dir: Path | None = None) -> bool:
    """True when a verified cutout of exactly this size is stored (the same check as the first step of fetch; it never connects)."""
    directory = cache_dir or CACHE_DIR
    key = _key(access_url, ra, dec, size)
    try:
        meta = json.loads((directory / f"{key}.json").read_text())
        checksum = hashlib.sha256((directory / f"{key}.fits").read_bytes()).hexdigest()
    except (OSError, ValueError):
        return False
    return isinstance(meta, dict) and meta.get("sha256") == checksum and "url" in meta


def preset_cutout_files(targets, size: float = DEFAULT_SIZE_DEG) -> frozenset[str]:
    """File names (<key>.fits) of the cutouts that belong to the preset targets, from their tracked and runtime listings.

    The live-mode LRU pruning must never delete these (they are the stored data the presets answer from). Unreadable listings contribute nothing."""
    from hipparchus import archive
    names: set[str] = set()
    for t in targets:
        for directory in (archive.MANIFEST_DIR, archive.RUNTIME_MANIFEST_DIR):
            try:
                m = json.loads(archive._manifest_path(t["ra"], t["dec"], directory).read_text())
                for o in m["observations"]:
                    if o.get("detector") == t["detector"]:
                        names.add(f"{_key(o['access_url'], t['ra'], t['dec'], size)}.fits")
            except (OSError, ValueError, KeyError, TypeError):
                continue
    return frozenset(names)


# Cache key built from everything that defines a cutout.
def _key(access_url: str, ra: float, dec: float, size: float) -> str:
    # We build the cache key from everything that defines the cutout, so the
    # same request always maps to the same file, and a different one never does.
    raw = f"{access_url}|{ra:.6f}|{dec:.6f}|{size:.4f}"
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def fetch(access_url: str, ra: float, dec: float, size: float = DEFAULT_SIZE_DEG,
          retries: int = 2, timeout: float = 120.0, *, offline: bool | None = None,
          cache_dir: Path | None = None) -> dict:
    """Return {path, sha256, url, cached} for a cutout centred on (ra, dec).

    IRSA's image service cuts the file on the server when the product URL gets
    `center` and `size` parameters, so only the small piece is transferred.
    """
    offline = OFFLINE if offline is None else offline
    directory = cache_dir or CACHE_DIR
    if not offline:
        directory.mkdir(parents=True, exist_ok=True)
    key = _key(access_url, ra, dec, size)
    with _CACHE_LOCKS[int(key, 16) % len(_CACHE_LOCKS)]:
        return _fetch(directory, key, access_url, ra, dec, size, retries, timeout, offline)


# Gets one cutout from the cache or the archive, with retries and a hash check, or refuses when offline.
def _fetch(directory, key, access_url, ra, dec, size, retries, timeout, offline):
    path = directory / f"{key}.fits"
    meta_path = directory / f"{key}.json"

    try:
        meta = json.loads(meta_path.read_text())
        checksum = hashlib.sha256(path.read_bytes()).hexdigest()
        if isinstance(meta, dict) and meta.get("sha256") == checksum and "url" in meta:
            return meta | {"path": str(path), "cached": True}
    except (FileNotFoundError, ValueError):
        pass
    if offline:
        raise FileNotFoundError("No verified cached FITS cutout for this request.")

    # httpx replaces an address's own query with `params`, so what the address already asks for (WISE: gzip=false) is carried over.
    params = {**dict(httpx.URL(access_url).params), "center": f"{ra},{dec}", "size": str(round(size, 6))}
    last_error = None
    for attempt in range(retries + 1):
        total = 0
        # Bounded live: reserve the worst case before any connection (BudgetExhausted propagates: no connection is made), return the unused part in
        # the finally below whatever happens (success, error, cancellation), so bytes that were never received are never charged.
        token = DOWNLOAD_GATE.reserve(ra, dec, MAX_BYTES) if DOWNLOAD_GATE is not None else None
        try:
            try:
                with httpx.stream("GET", access_url, params=params, timeout=timeout,
                                  follow_redirects=True) as r:
                    r.raise_for_status()
                    chunks = []
                    for chunk in r.iter_bytes():
                        total += len(chunk)
                        if total > MAX_BYTES:
                            raise ValueError(f"cutout larger than {MAX_BYTES} bytes, refusing")
                        chunks.append(chunk)
                    url = str(r.request.url)
            finally:
                if token is not None:
                    DOWNLOAD_GATE.settle(token, total)
            data = b"".join(chunks)
            # Every FITS file starts with the 6-character keyword SIMPLE. An HTML
            # error page served with status 200 would fail this check.
            if not data.startswith(b"SIMPLE"):
                raise ValueError("response is not a FITS file")
            atomic_write(path, data)
            meta = {"url": url, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
            atomic_write(meta_path, json.dumps(meta).encode())
            return meta | {"path": str(path), "cached": False}
        except (httpx.HTTPError, ValueError) as e:
            last_error = e
            if attempt < retries:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"cutout download failed: {last_error}")
