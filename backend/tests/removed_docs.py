"""Documents that were removed from the repository, for the tests that used to read them.

A check that is only about the text of one of them is skipped and says so. The paths, and the SHA-256 of each
pre-registration, are in submission/preregistration_hashes.json with the commit that still has the text.
"""
import json
from pathlib import Path

import pytest
from public_docs import exists as _exists

ROOT = Path(__file__).resolve().parents[2]
RECORD = json.loads((ROOT / "submission" / "preregistration_hashes.json").read_text(encoding="utf-8"))
COMMIT = RECORD["commit"]


def reason(path: str) -> str:
    return f"text check of {path}, which is no longer in the repository (read it at commit {COMMIT[:7]})"


def needs(path: str):
    """Skip a test that checks only the text of this document; it runs again if the document comes back."""
    return pytest.mark.skipif(not _exists(path), reason=reason(path))


def skip_module(path: str) -> None:
    """Skip a whole test file that checks only the text of this document."""
    if not _exists(path):
        pytest.skip(reason(path), allow_module_level=True)


def existed(path: str) -> bool:
    """A file of the repository now, or a removed document that the recorded commit has."""
    return _exists(path) or path in RECORD["documents"]


def sha256_of(path: str) -> str:
    """The recorded SHA-256 of a pre-registration."""
    return RECORD["preregistrations"][path]
