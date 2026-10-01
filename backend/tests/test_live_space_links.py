"""The live Space is linked where visitors look, and no text still says it is not deployed."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPACE = "https://huggingface.co/spaces/evantampa129/hipparchus"


def test_readme_and_judge_mode_link_the_space():
    readme = (ROOT / "README.md").read_text()
    page = (ROOT / "docs" / "index.html").read_text()
    assert readme.count(SPACE) >= 3
    assert page.count(SPACE) >= 2 and "class='judgepath'" in page
    judge_path = page[page.index("class='judgepath'"):]
    assert SPACE in judge_path[:judge_path.index("</p>")]


def test_no_text_still_says_it_is_not_deployed_and_the_limits_stay():
    readme = (ROOT / "README.md").read_text()
    assert "not deployed by us" not in readme and "no live server" not in readme.lower() and "We do not host it" not in readme
    assert "about 7 minutes" in readme and "30 epochs" in readme


def test_the_live_lines_say_the_three_cases_open_at_once_and_other_targets_download():
    root = Path(__file__).resolve().parents[2]
    for f in ("README.md", "docs/index.html", "deploy/space_README_live.md", "docs/EXPERT_PACK.md"):
        t = (root / f).read_text()
        assert "open at once from the baked image" in t, f
    judge = (root / "docs/index.html").read_text()
    assert "other targets still download their cutouts" in judge and "30 epochs" in judge
