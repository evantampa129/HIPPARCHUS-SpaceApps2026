"""Judge Mode clarity rules (owner, 2026-12-14): at most five nav items, large buttons, floor-aware wording first."""
import re
from pathlib import Path

PAGE = (Path(__file__).resolve().parents[2] / "docs" / "index.html").read_text()


def test_five_nav_items_and_three_big_buttons_in_order():
    nav = re.search(r"<nav[^>]*>(.*?)</nav>", PAGE, re.S).group(1)
    assert re.findall(r"<a [^>]*>([^<]+)</a>", nav) == ["Cases", "Film", "Report", "Slides", "Reproduce"]
    btn = re.search(r"class='bigbuttons'.*?</div>", PAGE, re.S).group(0)
    assert re.findall(r"<b>([^<]+)</b>", btn) == ["Read the report (PDF)", "Slides (PDF)", "Open the live app"]  # RULE CHANGE (owner 2026-12-14, video + report): the Start-here block holds the film and three buttons; cases and Reproduce stay in the nav
    assert PAGE.index("class='bigbuttons'") < PAGE.index("id='cases'")
    assert "Checklist" not in nav


def test_one_barnard_wording_and_floor_first_for_rw_aur():
    assert "flagged pixels on the star in all 58 epochs (saturation and related flags)" in PAGE
    assert "58 of 58 epochs saturated" not in PAGE and "OVERFLOW in 56" not in PAGE
    i = PAGE.index("25.7σ central floor, 6.1σ conservative floor")
    assert PAGE.index("175σ is statistical only", i - 200) > i - 200
    assert "175σ statistical," not in PAGE
