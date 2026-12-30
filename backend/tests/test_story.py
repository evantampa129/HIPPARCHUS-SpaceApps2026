"""The story slides and film say only what the stored journey data says, within the owner's limits."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend" / "scripts"), str(ROOT / "presentation")]
import make_story_film  # noqa: E402

DATA = json.loads((ROOT / "frontend" / "public" / "fooled" / "data.json").read_text())


def test_film_is_three_parts_of_ten_seconds():
    scenes = make_story_film.scenes()
    assert [s[0] for s in scenes] == [4, 6, 10, 5, 5]
    assert "compared wrongly" in scenes[0][1] and scenes[-1][1] == make_story_film.SENTENCE
    trap = next(p for p in DATA["journey"] if p["key"] == "trap")
    assert f"{trap['percent']}% change" in scenes[1][1] and f"{trap['minutes_apart']} minutes" in scenes[1][1]
    assert trap["answer"] == "cant_tell" and "We can't tell" in scenes[3][1]


def test_slides_are_seven_of_at_most_thirty_words():
    pytest.importorskip("pptx")
    pytest.importorskip("qrcode")
    import build_story_deck
    slides = build_story_deck.slides()
    assert len(slides) == 7
    for s in slides:
        assert len((s["title"] + " " + s["body"]).split()) <= 30, s["title"]
    c = DATA["counts"]
    assert f"{c['naive_changes']} of {c['clean_pairs']}" in slides[4]["body"]
    assert slides[-1]["last"] and slides[0]["title"] == "The problem"
