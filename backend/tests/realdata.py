"""Shared access to the checksum-verified SPHEREx cutouts in data/cache.

These tests run on real archive products. Without the local cache (a fresh
clone) they are skipped, not passed: the skip reason says so.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from astropy.io import fits

CACHE = Path(__file__).resolve().parents[2] / "data" / "cache"


def sample(n_per_detector: int = 4) -> list[Path]:
    """A deterministic sample of every (detector, release) combination present in the cache."""
    files = sorted(CACHE.glob("*.fits"))
    if not files:
        pytest.skip("no SPHEREx cutouts in data/cache (real-data tests need the local cache)", allow_module_level=True)
    by_key: dict[tuple, list[Path]] = {}
    for f in files:
        url = json.loads(f.with_suffix(".json").read_text())["url"]
        rel = "dr1" if "/dr1/" in url else "qr3"
        det = url.split("_spx_")[0][-1]
        by_key.setdefault((det, rel), []).append(f)
    out = []
    for key in sorted(by_key):
        out.extend(by_key[key][:: max(1, len(by_key[key]) // n_per_detector)][:n_per_detector])
    return out


# Read the JSON sidecar that sits next to a cutout file.
def sidecar(path: Path) -> dict:
    return json.loads(path.with_suffix(".json").read_text())


# SHA-256 of a file's bytes.
def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# Open a FITS file.
def open_fits(path: Path) -> fits.HDUList:
    return fits.open(path)
