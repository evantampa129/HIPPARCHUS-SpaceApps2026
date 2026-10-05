"""The live Space is linked where visitors look, and no text still says it is not deployed."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPACE_PAGE = "https://huggingface.co/spaces/evantampa129/hipparchus"
SPACE = "https://evantampa129-hipparchus.hf.space"  # RULE CHANGE (owner 2026-12-14): direct app URL; the Space page is linked once, as "Space page"


def test_readme_and_judge_mode_link_the_space():
    readme = (ROOT / "README.md").read_text()
    page = (ROOT / "docs" / "index.html").read_text()
    assert readme.count(SPACE) >= 3
    assert readme.count(SPACE_PAGE) == 1 and "[Space page](" + SPACE_PAGE + ")" in readme
    assert page.count(SPACE_PAGE) == 1 and ">Space page<" in page
    assert page.count(SPACE) >= 1 and "class='judgepath'" in page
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


def test_waking_up_note_and_the_other_docs_use_the_direct_url():
    for f in ("README.md", "docs/index.html"):
        t = (ROOT / f).read_text()
        assert "If the app shows \"waking up\", wait about a minute; Judge Mode opens at once." in t, f
    for f in ("docs/TESTER_KIT.md", "docs/CLASSROOM_WORKSHEET.md", "docs/EXPERT_PACK.md"):
        t = (ROOT / f).read_text()
        assert SPACE in t and SPACE_PAGE not in t, f
