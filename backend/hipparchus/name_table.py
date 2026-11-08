"""The stored table of names a visitor is likely to try (hipparchus/name_table.json, built from SIMBAD by scripts/build_name_table.py).

It is the answer of last resort for /explore/resolve: when CDS Sesame and its mirrors cannot be reached in time, a name in this table still
resolves, with the SIMBAD position and proper motion that were stored with the date of the query. A name that is not here is never guessed.
"""
from __future__ import annotations

import difflib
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


# Load the name table once and index its entries by every normalised name.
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


@lru_cache(maxsize=1)
def _spellings() -> dict[str, str]:
    """Every stored spelling by its key, with the form we show (first one wins)."""
    t, _ = _load()
    out: dict[str, str] = {}
    for e in t["entries"]:
        for n in e["names"]:
            out.setdefault(key(n), n.removeprefix("NAME ").removeprefix("V* ").removeprefix("* ") if n.startswith(("NAME ", "V* ", "* ")) else n)
    return out


def suggest(name: str, limit: int = 3) -> list[str]:
    """Close matches of a misspelled name among the STORED names only (no network, nothing guessed from outside the table).

    Identifiers with digits (HD 10069, HIP 91262, Gaia numbers) are never fuzzed: one wrong digit is a different star, not a typo."""
    k = key(name)
    if len(k) < 4 or sum(c.isdigit() for c in k) >= 3:
        return []
    sp = _spellings()
    shown: list[str] = []
    for m in difflib.get_close_matches(k, [x for x in sp if sum(c.isdigit() for c in x) < 3], n=limit * 2, cutoff=0.8):
        if sp[m] not in shown:
            shown.append(sp[m])
    return shown[:limit]


def provenance() -> dict:
    t, _ = _load()
    return {"source": t["source"], "retrieved": t["retrieved"], "frame": t["frame"]}
