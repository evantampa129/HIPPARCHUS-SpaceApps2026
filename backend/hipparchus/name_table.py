"""The stored table of names a visitor is likely to try (hipparchus/name_table.json, built from SIMBAD by scripts/build_name_table.py).

It is the answer of last resort for /explore/resolve: when CDS Sesame and its mirrors cannot be reached in time, a name in this table still
resolves, with the SIMBAD position and proper motion that were stored with the date of the query. A name that is not here is never guessed.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).with_name("name_table.json")
_PREFIXES = ("name ", "v* ", "* ")


def key(name: str) -> str:
    """The form of a name used to find it: lower case, one space between words, no SIMBAD type prefix (NAME, V*, *)."""
    k = " ".join(name.lower().replace("’", "'").split())
    for p in _PREFIXES:
        if k.startswith(p):
            k = k[len(p):].lstrip()
    return k


@lru_cache(maxsize=1)
def _load() -> tuple[dict, dict]:
    t = json.loads(FILE.read_text())
    index: dict[str, dict] = {}
    for e in t["entries"]:
        for n in e["names"]:
            index.setdefault(key(n), e)
    return t, index


def lookup(name: str) -> dict | None:
    """The stored entry for a typed name (already normalised by api_explore.normalize_name), or None."""
    _, index = _load()
    return index.get(key(name))


def provenance() -> dict:
    t, _ = _load()
    return {"source": t["source"], "retrieved": t["retrieved"], "frame": t["frame"]}
