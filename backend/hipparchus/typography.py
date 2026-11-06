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


def typo(text: str) -> str:
    for pat, rep in _RULES:
        text = pat.sub(rep, text)
    return text


def typo_deep(obj):
    """typo() applied to every string inside a JSON-like value (dicts, lists, strings); numbers, booleans and None are returned as they are. For routes that serve stored text for display only."""
    if isinstance(obj, str):
        return typo(obj)
    if isinstance(obj, dict):
        return {k: typo_deep(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [typo_deep(v) for v in obj]
    return obj
