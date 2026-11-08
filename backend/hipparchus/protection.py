"""Protected-holdout name guard (hash-only).

Pipeline stage: Verify (guards the calibration holdout; it never reads data).
Inputs: a file name, path or star name (str).
Outputs: bool. `is_protected` for path-like text, `contains_protected` for text with all punctuation ignored.

The names of the held-out calibration stars are NOT written in the source: only SHA-256 digests of their
normalised spelling (lowercase, whitespace and `_ . + -` removed) and of their canonical spelling are kept here.
Every refusal in code, scripts and the lab goes through this one module.
"""
from __future__ import annotations

import hashlib
import re

# (sha256 of the normalised name, its length, left-boundary flag, sha256 of the canonical spelling, its length).
# We keep one row per protected star; len(_ROWS) is asserted by the tests so a row cannot vanish silently.
_ROWS: tuple[tuple[str, int, bool, str, int], ...] = (
    ("19c4a93a536055bf29144811f91604fd0c73dfa51448b15a458c0fa0a373caa4", 7, False,
     "a9f1846bc29e318ef114f984ecd9a629178677f9b3fa227a6142149b9185ff54", 8),
    ("ae5f23d9d8f7b4502705ad94d8635a5b11b760ef4e32a9f4c85958b82d936db1", 7, False,
     "3b5851292214504afe24115a769c250c6610ff80b5931c5a75c5716fb491b523", 8),
    ("7cd23fff3f0a9c7afa529cc69d2c08e4ab71883421bd93b343a681704ffbbc0e", 5, True,
     "cc7ae89fa3a4eee89ef8553aa046548f68650a4aa322bde0377faba9fea357e8", 7),
    ("ccf7510e9468e7658344318396b09c2e03c1f2a4d153e64e058513ad0d6796b9", 5, True,
     "2ad95899133c7489133a86a9595509d2ccd90b357c8a3ffeda3a4553f08157e3", 6),
    ("90d66427b3594cf0977a09b9e030549a58f72ead748cf63275db65903216d742", 4, True,
     "85ef3eeb9945f644a44d1a54c62fd7a0cc045c64fb0890093e90994e68881d18", 5),
)
# Generic words (not star names) that were always refused as plain substrings.
_WORDS = re.compile(r"(?i)holdout|protected|calibration_full|(?<![a-z])hold[\s_.+-]*out|calibration[\s_.+-]*full(?![a-z])")
_SEP = re.compile(r"[\s_.+-]")
_MAX_NORM = max(r[1] for r in _ROWS) + 1  # one extra for the optional zero for a zero-padded number


def _h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


# True when the text contains a protected name in its canonical spelling.
def _name_hit(low: str) -> bool:
    # We refuse the exact canonical spelling anywhere in the text, as the old plain-substring rule did.
    canon = {(r[3], r[4]) for r in _ROWS}
    for _, n in canon:
        for i in range(len(low) - n + 1):
            if (_h(low[i:i + n]), n) in canon:
                return True
    # We also refuse separator-tolerant spellings, with a letter boundary on the left for the short names
    # (so 'avgd.5000' passes) and a digit boundary on the right (so 'sigd500' passes).
    norm = {r[0]: (r[2]) for r in _ROWS}
    for i, ch in enumerate(low):
        if not ch.isalnum():
            continue
        acc = ""
        for j in range(i, len(low)):
            c = low[j]
            if _SEP.match(c):
                continue
            if not c.isalnum():
                break
            acc += c
            if len(acc) > _MAX_NORM:
                break
            right_ok = j + 1 >= len(low) or not low[j + 1].isdigit()
            # The optional zero (a zero-padded number) is tolerated only for the names without a left boundary, as before.
            for cand, zero in ((acc, False), (re.sub(r"^([a-z]+)0(\d+)$", r"\1\2", acc), True)):
                left_flag = norm.get(_h(cand))
                if left_flag is None or not right_ok or (zero and left_flag):
                    continue
                if left_flag and i > 0 and low[i - 1].isalpha() and low[i - 1].isascii():
                    continue
                return True
    return False


def is_protected(name: str) -> bool:
    """True when `name` (a file name, path or star name) refers to a protected holdout item."""
    low = str(name).lower()
    return bool(_WORDS.search(low)) or _name_hit(low)


def is_protected_name(text: str) -> bool:
    """Like is_protected but only for the star names (the generic words 'holdout' and 'protected' are not tested)."""
    return _name_hit(str(text).lower())


def contains_protected(text: str) -> bool:
    """True when the text, with every non-alphanumeric character removed, contains a protected star name."""
    norm = re.sub(r"[^a-z0-9]", "", str(text).lower())
    lens = {r[1] for r in _ROWS}
    known = {r[0] for r in _ROWS}
    return any(_h(norm[i:i + n]) in known for n in lens for i in range(len(norm) - n + 1))


class _Matcher:
    """Duck-typed stand-in for a compiled regex: `.search(text)` returns a truthy value when protected."""

    # Mimic a compiled regex: search returns True for protected text and None otherwise.
    @staticmethod
    def search(text: str):
        return True if is_protected(text) else None


PROTECTED_MATCHER = _Matcher()
PROTECTED_COUNT = len(_ROWS)
