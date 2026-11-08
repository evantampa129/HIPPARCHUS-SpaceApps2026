"""Display-side typography for text that comes from frozen evidence files (the files themselves are never edited). Mirrors frontend/src/typography.ts.

Only text a person reads goes through it; machine formats (VOTable units, CSV headers, the Latin-1 PDF) never do."""
from __future__ import annotations

import re

_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(\d)\s*(?:um|microns?)\b"), r"\1 µm"),
    (re.compile(r"\+/-"), "±"),
    (re.compile(r"\bepsilon Indi\b"), "ε Indi"),
    (re.compile(r"\bnan pixels\b"), "pixels with no data (NaN)"),
    (re.compile(r"(\d)\s*sigma\b"), r"\1σ"),
    (re.compile(r">="), "≥"),
    (re.compile(r"<="), "≤"),
    (re.compile(r"(^|[\s(])x(\d)"), r"\1×\2"),
]


# A date of when something was queried, retrieved or downloaded is never shown ("..., queried through the archive on <date>)" loses the date).
_RUN_DATES = [
    (re.compile(r"(\b(?:queried|retrieved|downloaded|fetched|accessed)\b[^;)]{0,200}?)\s+on\s+20\d\d-\d\d-\d\d"), r"\1"),
    (re.compile(r",?\s*\b(?:queried|retrieved|downloaded|fetched|accessed)\s+20\d\d-\d\d-\d\d"), ""),
]


# Remove the date of when a value was queried, retrieved or downloaded from a text.
def no_run_dates(text: str) -> str:
    for pat, rep in _RUN_DATES:
        text = pat.sub(rep, text)
    return text


# Apply the display typography rules to a text.
def typo(text: str) -> str:
    for pat, rep in _RULES:
        text = pat.sub(rep, text)
    return text


def typo_deep(obj):
    """typo() applied to every string inside a JSON-like value (dicts, lists, strings); numbers, booleans and None are returned as they are. For routes that serve stored text for display only."""
    if isinstance(obj, str):
        return typo(no_run_dates(obj))
    if isinstance(obj, dict):
        return {k: typo_deep(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [typo_deep(v) for v in obj]
    return obj
