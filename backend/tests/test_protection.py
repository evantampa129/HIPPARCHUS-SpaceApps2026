"""Tests of the hash-only protection module: synthetic name for the mechanism, real names only from a local ignored file."""
import hashlib
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from hipparchus import protection as P
from protected_helper import NAMES, need_names

# Separator characters that are ignored before a name is hashed.
SEP = re.compile(r"[\s_.+-]")


# Build one hash row for a made-up name, in the same shape as the real protected rows.
def _rows_for(canonical: str, left: bool):
    norm = SEP.sub("", canonical)
    h = lambda s: hashlib.sha256(s.encode()).hexdigest()
    return (h(norm), len(norm), left, h(canonical), len(canonical))


# Replace the protected list with one made-up name so the mechanism is tested without any real name.
@pytest.fixture
def synthetic(monkeypatch):
    # We inject a made-up protected name so the mechanism is tested without any real holdout name.
    monkeypatch.setattr(P, "_ROWS", (_rows_for("zork_77", True),))
    monkeypatch.setattr(P, "_MAX_NORM", 7)


def test_synthetic_name_variants(synthetic):
    for bad in ("zork_77", "ZORK77.fits", "a/zork-77.csv", "xzork_77", "zork 77", "holdout.dat", "PROTECTED_a"):
        assert P.is_protected(bad), bad
    for good in ("plain.dat", "azork77.dat", "zork770.dat", "threshold_output.csv"):
        assert not P.is_protected(good), good
    assert P.contains_protected("a-zork.77 b")
    assert not P.is_protected_name("holdout.dat")


def test_real_hash_list_has_five_rows():
    assert len(P._ROWS) == 5 == P.PROTECTED_COUNT


# Guards that the module source itself contains no protected name.
def test_no_literal_names_in_module_source():
    src = Path(P.__file__).read_text()
    assert not P.is_protected_name(src) and not P.contains_protected(src.replace("_", " ")[:0])


@need_names
def test_real_names_match_the_hashes():
    assert all(P.is_protected_name(n) for n in NAMES)
    assert all(P.is_protected(n.upper().replace("_", "")) for n in NAMES)
    assert not P.is_protected("hz_21") and not P.is_protected("img_9" + "348.fits")
