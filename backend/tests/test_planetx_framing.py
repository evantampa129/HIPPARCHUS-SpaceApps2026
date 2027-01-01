"""The short Planet X section sits before "Results at a glance" in the README and at the top of Judge Mode, and its numbers are the ones the Feasibility text already uses."""
from pathlib import Path
import json


ROOT = Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text()
JUDGE = (ROOT / "docs" / "index.html").read_text()
TITLE = "Planet X and SPHEREx: what this tool answers"


def _block():
    return README.split("## " + TITLE, 1)[1].split("\n<h2", 1)[0]


def test_the_planet_x_section_comes_before_results_at_a_glance():
    assert README.index("## " + TITLE) < README.index('id="results-at-a-glance"')
    assert JUDGE.index(TITLE) < JUDGE.index("aria-label='Results at a glance'")


def test_the_planet_x_section_is_short_and_says_no_planet_x_is_claimed():
    bullets = [ln for ln in _block().splitlines() if ln.startswith("- ")]
    assert 3 <= len(bullets) <= 6
    assert "No Planet X is claimed." in _block()


def test_the_planet_x_section_uses_the_numbers_of_the_feasibility_text():
    for phrase in ("0.6 to 1.5 pixels per day", "19 to 50 days", "182 to 371 days", "29-pixel", "Kleopatra, Tamriko, Eros and Agnes", "EXPERIMENTAL"):
        assert phrase in _block(), phrase


def test_the_objectives_table_has_a_row_for_the_planet_x_section():
    content = json.loads((ROOT / "backend" / "scripts" / "judge_content.json").read_text())["sections"]
    row = [ln for ln in content["Challenge objectives"].splitlines() if ln.startswith("| P1 |")]
    assert row and TITLE in row[0]
    assert TITLE in JUDGE and "planetx-answer" in JUDGE
