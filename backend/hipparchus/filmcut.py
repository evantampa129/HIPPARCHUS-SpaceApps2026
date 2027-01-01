# Written mostly by an AI coding assistant (Anthropic Claude); see "The sky film" in docs/details.html.
"""A shorter download for the sky film.

An IRSA cutout is about 4 MB, and most of it is the point-spread-function cube (EPSF) that the film never reads. The image service ignores HTTP Range
requests, but the file is sent in order: image, flags, variance, zodiacal model, EPSF, wavelength table. So the stream is closed after the four image
planes (about 90 kB). The one thing lost that the film needs is the small wavelength table (WCS-WAVE) at the very end. That table is a property of the
detector, not of the position. One table per detector is shipped with the package (wave_tables/, copied byte for byte from one cutout, with its source
address and checksum): in 3050 cached cutouts of processing versions 196 to 306 each detector had exactly one table. For a version of the same family
(l2b-v27) with no table in the cache the shipped one is attached; for any other family the whole file is downloaded and its own table is used.

Rules:
- Film only. A short file is stored under <cache>/film/ and is never read by the analysis, which needs the EPSF cube.
- A verified full cutout in the normal cache is always used first.
- When the detector or processing version cannot be read from the address, or no table is stored or shipped for them, the whole file is downloaded on the same
  connection, stored in the normal cache, and its table is kept.
- The reported sha256 of a short file is that of the bytes received: the first `prefix_bytes` bytes of the file at `url`.
- Offline mode, the size limit and the live download budget are those of cutouts.py.

Pipeline stage: OBSERVE (display only).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import time
from pathlib import Path

import httpx

from hipparchus import cutouts
from hipparchus.cache_io import atomic_write

BLOCK = 2880
PLANES = ("IMAGE", "FLAGS", "VARIANCE", "ZODI")
TABLE = "WCS-WAVE"
# One table per detector, valid for this family of processing versions only.
SHIPPED = Path(__file__).resolve().parent / "wave_tables"
# .../l2b-v27-2026-232/1/level2_2025W36_1A_0095_1D1_spx_l2b-v27-2026-232.fits
_ADDRESS = re.compile(r"D([1-6])_spx_(l2b-v\d+-\d{4}-\d+)\.fits(?:$|[?#])")


def _hdus(data: bytes):
    """(name, start, end) of every HDU that is complete inside `data`, read from the FITS headers alone."""
    start = 0
    while True:
        cards: dict[str, str] = {}
        pos, ended = start, False
        while not ended:
            block = data[pos:pos + BLOCK]
            if len(block) < BLOCK:
                return
            pos += BLOCK
            for i in range(0, BLOCK, 80):
                card = block[i:i + 80].decode("ascii", "replace")
                key = card[:8].strip()
                if key == "END":
                    ended = True
                    break
                if card[8:10] == "= ":
                    cards[key] = card[10:].split("/")[0].strip().strip("'").strip()
        naxis = int(cards.get("NAXIS", 0))
        size = 0
        if naxis:
            count = math.prod(int(cards[f"NAXIS{n}"]) for n in range(1, naxis + 1))
            size = abs(int(cards["BITPIX"])) // 8 * int(cards.get("GCOUNT", 1)) * (int(cards.get("PCOUNT", 0)) + count)
        end = pos + (size + BLOCK - 1) // BLOCK * BLOCK
        if end > len(data):
            return
        yield cards.get("EXTNAME", ""), start, end
        start = end


def planes_end(data: bytes) -> int | None:
    """Where the last of the four image planes ends, or None while one of them is still incomplete."""
    seen = set()
    for name, _, end in _hdus(data):
        seen.add(name)
        if seen.issuperset(PLANES):
            return end
    return None


def table_bytes(data: bytes) -> bytes | None:
    """The wavelength-table HDU of a whole cutout, header and data, as it stands in the file."""
    return next((data[start:end] for name, start, end in _hdus(data) if name == TABLE), None)


def _table_path(directory: Path, access_url: str) -> Path | None:
    found = _ADDRESS.search(access_url)
    return directory / "film" / f"wave-D{found[1]}-{found[2]}.hdu" if found else None


def _read_checked(path: Path) -> tuple[bytes, dict] | None:
    """The stored bytes and their record, only when the hash still matches."""
    try:
        data = path.read_bytes()
        meta = json.loads(path.with_name(path.name + ".json").read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(meta, dict) or meta.get("file_sha256") != hashlib.sha256(data).hexdigest():
        return None
    return data, meta


def _table_from_cache(directory: Path, table_path: Path) -> tuple[bytes, dict] | None:
    """Take the table from a verified full cutout of the same detector and version that the cache already holds, and keep it."""
    wanted = tuple(table_path.name[len("wave-D"):-len(".hdu")].split("-", 1))
    for record in directory.glob("*.json"):
        try:
            meta = json.loads(record.read_text())
            found = _ADDRESS.search(meta["url"])
            if not found or (found[1], found[2]) != wanted:
                continue
            data = record.with_suffix(".fits").read_bytes()
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if hashlib.sha256(data).hexdigest() == meta.get("sha256") and (own := table_bytes(data)):
            _store(table_path, own, {"url": meta["url"]})
            return own, {"url": meta["url"]}
    return None


def _shipped_table(access_url: str) -> tuple[bytes, dict] | None:
    """The table shipped for this detector, only for the family it was checked on and only when its checksum matches."""
    found = _ADDRESS.search(access_url)
    if not found:
        return None
    try:
        index = json.loads((SHIPPED / "index.json").read_text())
        if not found[2].startswith(index["family"] + "-"):
            return None
        entry = index["tables"][f"D{found[1]}"]
        data = (SHIPPED / f"D{found[1]}.hdu").read_bytes()
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if hashlib.sha256(data).hexdigest() != entry.get("file_sha256"):
        return None
    return data, {"url": entry["url"]}


def _store(path: Path, data: bytes, meta: dict) -> None:
    atomic_write(path, data)
    atomic_write(path.with_name(path.name + ".json"), json.dumps(meta | {"file_sha256": hashlib.sha256(data).hexdigest()}).encode())


def fetch(access_url: str, ra: float, dec: float, size: float = cutouts.DEFAULT_SIZE_DEG, retries: int = 2, timeout: float = 120.0, *,
          offline: bool | None = None, cache_dir: Path | None = None) -> dict:
    """Like cutouts.fetch, for display: {path, sha256, url, cached}, plus prefix_bytes (None when the whole file is used)."""
    offline = cutouts.OFFLINE if offline is None else offline
    directory = cache_dir or cutouts.CACHE_DIR
    if offline or cutouts.is_cached(access_url, ra, dec, size, cache_dir=directory):
        return cutouts.fetch(access_url, ra, dec, size, retries, timeout, offline=offline, cache_dir=directory) | {"prefix_bytes": None}

    key = cutouts._key(access_url, ra, dec, size)
    short = directory / "film" / f"{key}.fits"
    with cutouts._CACHE_LOCKS[int(key, 16) % len(cutouts._CACHE_LOCKS)]:
        kept = _read_checked(short)
        if kept and kept[1].get("wavelength_table_url") and kept[1].get("wavelength_table_sha256"):
            return {k: kept[1][k] for k in ("url", "sha256", "prefix_bytes", "wavelength_table_url", "wavelength_table_sha256")} | {"path": str(short), "cached": True}
        table_path = _table_path(directory, access_url)
        table = _read_checked(table_path) if table_path else None
        short.parent.mkdir(parents=True, exist_ok=True)
        if table_path and table is None:
            table = _shipped_table(access_url) or _table_from_cache(directory, table_path)
        data, url, end = _download(access_url, ra, dec, size, retries, timeout, stop_early=table is not None)
        if end is not None:
            sha = hashlib.sha256(data[:end]).hexdigest()
            meta = {"url": url, "sha256": sha, "prefix_bytes": end,
                    "wavelength_table_url": table[1]["url"], "wavelength_table_sha256": hashlib.sha256(table[0]).hexdigest()}
            _store(short, data[:end] + table[0], meta)
            return meta | {"path": str(short), "cached": False}
        # The whole file arrived: it is a normal cutout, and its table serves the next ones.
        path = directory / f"{key}.fits"
        atomic_write(path, data)
        meta = {"url": url, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        atomic_write(directory / f"{key}.json", json.dumps(meta).encode())
        own = table_bytes(data)
        if own and table_path and table is None:
            _store(table_path, own, {"url": url})
        return meta | {"path": str(path), "cached": False, "prefix_bytes": None}


def _download(access_url, ra, dec, size, retries, timeout, *, stop_early: bool) -> tuple[bytes, str, int | None]:
    """(bytes received, address asked, end of the image planes when the stream was cut short, else None)."""
    params = {"center": f"{ra},{dec}", "size": str(round(size, 6))}
    last_error = None
    for attempt in range(retries + 1):
        data = bytearray()
        gate = cutouts.DOWNLOAD_GATE
        token = gate.reserve(ra, dec, cutouts.MAX_BYTES) if gate is not None else None
        try:
            try:
                end = None
                with httpx.stream("GET", access_url, params=params, timeout=timeout, follow_redirects=True) as r:
                    r.raise_for_status()
                    for chunk in r.iter_bytes():
                        data += chunk
                        if len(data) > cutouts.MAX_BYTES:
                            raise ValueError(f"cutout larger than {cutouts.MAX_BYTES} bytes, refusing")
                        if len(data) >= 6 and not data.startswith(b"SIMPLE"):
                            raise ValueError("response is not a FITS file")
                        if stop_early and (end := planes_end(data)) is not None:
                            break
                    url = str(r.request.url)
            finally:
                if token is not None:
                    gate.settle(token, len(data))
            whole = bytes(data)
            # A stream that ends early without an error (a cut connection) must not be stored as a cutout.
            if end is None and (not whole.startswith(b"SIMPLE") or planes_end(whole) is None or table_bytes(whole) is None):
                raise ValueError("response is not a complete FITS cutout")
            return whole, url, end
        except (httpx.HTTPError, ValueError, KeyError) as e:
            last_error = e
            if attempt < retries:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"cutout download failed: {last_error}")
