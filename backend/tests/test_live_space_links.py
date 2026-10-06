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


def test_every_required_place_uses_exactly_the_direct_app_url():
    """Owner 2026-12-14: README (under the title), SUBMISSION.md (first line), CITATION.cff, .zenodo.json, the report (title page and data section),
    the title slide, Judge Mode (first button) and both Space READMEs (back-links) carry the direct URL, and no other hf.space address appears there."""
    import json
    import re
    rd = (ROOT / "README.md").read_text().splitlines()
    assert SPACE in "\n".join(rd[:5])
    assert (ROOT / "SUBMISSION.md").read_text().splitlines()[0] == f"**Open the app: {SPACE}**"
    assert f'url: "{SPACE}"' in (ROOT / "CITATION.cff").read_text()
    z = json.loads((ROOT / ".zenodo.json").read_text())
    assert any(i["identifier"] == SPACE and i["relation"] == "isSupplementedBy" for i in z["related_identifiers"])
    tex = (ROOT / "report" / "HIPPARCHUS_AETHENOVA_FINAL.tex").read_text()
    title_block = tex[tex.index("\\title"):tex.index("\\maketitle")]
    assert SPACE in title_block
    data = tex[tex.index("\\section{Data}"):][:600]
    assert SPACE in data
    from pptx import Presentation
    slide1 = " ".join(sh.text_frame.text for sh in Presentation(str(ROOT / "presentation" / "HIPPARCHUS_AETHENOVA_FINAL.pptx")).slides[0].shapes if sh.has_text_frame)
    assert "evantampa129-hipparchus.hf.space" in slide1
    page = (ROOT / "docs" / "index.html").read_text()
    # RULE CHANGE (owner 2026-12-14, video + report): the Start-here block lists the report and the slides first and "Open the live app" third; the direct URL is one of its buttons.
    buttons = re.findall(r"class='bigbtn' href='([^']+)'", page)
    assert SPACE in buttons and len(buttons) == 3
    for f in ("deploy/space_README.md", "deploy/space_README_live.md"):
        t = (ROOT / f).read_text()
        assert "github.com/evantampa129/HIPPARCHUS-SpaceApps2026" in t and "evantampa129.github.io/HIPPARCHUS-SpaceApps2026/" in t, f
    for f in ("README.md", "SUBMISSION.md", "CITATION.cff", ".zenodo.json", "docs/index.html", "report/HIPPARCHUS_AETHENOVA_FINAL.tex"):
        for m in re.findall(r"https?://[\w.-]*hf\.space[^\s'\")\\}<>]*", (ROOT / f).read_text()):
            assert m.rstrip("/.,;*") in (SPACE, SPACE + "/og.png"), (f, m)
