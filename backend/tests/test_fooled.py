"""The "Make a false discovery" exercise says only what the stored evidence says. Written mostly by an AI coding assistant (Anthropic Claude)."""
import importlib.util
import json
import re
from pathlib import Path

from hipparchus import pair_check

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("make_fooled", ROOT / "backend" / "scripts" / "make_fooled.py")
make_fooled = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(make_fooled)
DATA = json.loads((ROOT / "frontend" / "public" / "fooled" / "data.json").read_text())
PAGE = (ROOT / "frontend" / "src" / "Fooled.tsx").read_text()


def test_the_shipped_numbers_are_the_stored_evidence():
    assert make_fooled.pairs() == DATA


def test_the_refused_pair_is_refused_and_the_passing_pair_is_a_published_comparison():
    assert DATA["refused"]["reason"] == "wavelength_mismatch" and DATA["refused"]["minutes_apart"] < 24 * 60 * pair_check.SAME_VISIT_DAYS
    ev = json.loads((ROOT / "submission" / "evidence" / "rw_aur_spherex-d1.json").read_text())
    assert (DATA["passing"]["a"], DATA["passing"]["b"]) in {(c["a"], c["b"]) for c in ev["comparisons"]}


def test_the_count_shown_is_143_of_153_and_the_page_does_not_call_the_refused_changes_false():
    assert (DATA["counts"]["naive_changes"], DATA["counts"]["clean_pairs"]) == (143, 153)
    assert DATA["counts"]["naive_changes_in_refused_pairs"] + DATA["counts"]["naive_changes_in_comparison_pairs"] == DATA["counts"]["naive_changes"]
    assert not re.search(r"\b(false (change|alarm|positive)s?|fake|artefacts?|artifacts?)\b", PAGE, re.I)
    assert "not confirmed" in PAGE and "Refused does not mean the star stayed the same" in PAGE


def test_the_five_pictures_are_shipped():
    for name in ("refused_a", "refused_b", "refused_diff", "passing_a", "passing_b"):
        assert (ROOT / "frontend" / "public" / "fooled" / f"{name}.png").read_bytes().startswith(b"\x89PNG")
