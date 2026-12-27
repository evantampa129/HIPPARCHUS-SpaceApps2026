"""M15 (owner 2026-12-17): Judge Mode carries the Challenge objectives table of the README and the heading of the pilot section."""
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_judge_mode_has_the_objectives_table_and_the_pilot_heading():
    page = (ROOT / "docs" / "index.html").read_text()
    content = json.loads((ROOT / "backend" / "scripts" / "judge_content.json").read_text())["sections"]
    block = content["Challenge objectives"].split("## Challenge objectives", 1)[1].split("\n## ", 1)[0]
    ids = re.findall(r"^\| ((?:R|C)\d+) \|", block, flags=re.M)
    assert len(ids) == 21
    sec = page.split("id='objectives'", 1)[1].split("</section>", 1)[0]
    for i in ids:
        assert f"<td>{i}</td>" in sec, i
    assert "<h2>Pilot use, review and community impact</h2>" in page


def test_judge_mode_has_no_expert_review_contradiction():
    page = (ROOT / "docs" / "index.html").read_text()
    assert "not an expert review" not in page and "not a user test" not in page


def test_judge_mode_shows_the_parallax_corrected_motion_first():
    page = (ROOT / "docs" / "index.html").read_text()
    sec = page.split("id='proper-motion'", 1)[1].split("</section>", 1)[0]
    first = sec.index("Speed with parallax removed")
    assert first < sec.index("Without parallax (the earlier straight-line fit")
    for v in ("10.29", "4.68", "8.23"):
        assert v in sec[first:first + 2500]
