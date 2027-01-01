"""The seven new slides (owner 2027-01-01): every number comes from the evidence files, measurements say EXPERIMENTAL,
RW Aurigae is never shown as confirmed, and the failed test, "not found Planet X" and "Not NASA" are on them."""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
pptx = pytest.importorskip("pptx")
NAMES = re.compile(r"\b(?:2MASS|DR3)\b|SpaceApps2026|evantampa129")   # names that contain digits, not numbers


def _slides():
    prs = pptx.Presentation(str(ROOT / "presentation" / "HIPPARCHUS_AETHENOVA_FINAL.pptx"))
    return ["\n".join(sh.text_frame.text for sh in s.shapes if sh.has_text_frame) for s in prs.slides]


def _load(path):
    return json.loads((ROOT / path).read_text())


def test_there_are_seven_slides_of_at_most_25_shown_words():
    prs = pptx.Presentation(str(ROOT / "presentation" / "HIPPARCHUS_AETHENOVA_FINAL.pptx"))
    assert len(prs.slides) == 7
    for s in prs.slides:
        shown = [sh.text_frame.text for sh in s.shapes if sh.has_text_frame and sh._element.xpath("string(./*/p:cNvPr/@hidden)") != "1"]
        assert len(" ".join(shown).split()) <= 25, shown


def test_every_number_on_the_slides_is_read_from_the_evidence():
    found = _load("frontend/src/found.json")
    ours = found["stars"][1]
    frames = _load("frontend/public/motion/barnard.json")["frames"]
    allowed = set(re.findall(r"\d+(?:\.\d+)?", ours["ours"] + " " + ours["published"] + " " + ours["from"]))
    allowed |= {frames[0]["date"][:4], frames[-1]["date"][:4]}
    allowed.add(str(_load("frontend/public/fooled/data.json")["refused"]["percent"]))
    audience = re.search(r"Students aged (\d+) to (\d+)", (ROOT / "frontend" / "src" / "App.tsx").read_text())
    allowed |= set(audience.groups())
    allowed |= {str(n) for n in found["failed"]["shuffled"]}
    text = re.sub(r"(?<=\d),(?=\d{3})", "", NAMES.sub(" ", "\n".join(_slides())))
    shown = re.findall(r"\d+(?:\.\d+)?", text)
    assert shown, "no numbers were read"
    assert [n for n in shown if n not in allowed] == []
    assert ours["ours"] in text and ours["published"] in text


def test_every_motion_measurement_says_experimental():
    measured = [s for s in _slides() if "″/year" in s or "arcsec" in s.lower()]
    assert measured
    assert all("EXPERIMENTAL" in s for s in measured)


def test_rw_aurigae_is_never_shown_as_confirmed():
    assert all("not confirmed" in s for s in _slides() if re.search(r"RW\s*Aur", s))


def test_the_failed_test_planet_x_and_not_nasa_are_there():
    text = "\n".join(_slides())
    assert "failed its test" in text
    assert "not found Planet X" in text
    assert "Not NASA" in text
