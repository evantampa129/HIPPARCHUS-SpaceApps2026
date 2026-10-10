"""Owner 2026-12-15 (items 12 and 20): Judge Mode serves the report and the slides as PDFs under plain names (copies of the committed PDFs, made by make_judge_site.py), the
footer of the app links them, the Start-here block and the page carry the "Validation at a glance" box with the registry's numbers, and the long sections fold."""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sha = lambda p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
PAGE = (ROOT / "docs" / "index.html").read_text()
APP = (ROOT / "frontend" / "src" / "App.tsx").read_text()


def test_the_served_pdfs_are_the_committed_pdfs():
    assert sha("docs/report.pdf") == sha("report/HIPPARCHUS_AETHENOVA_FINAL.pdf")
    assert sha("docs/slides.pdf") == sha("presentation/HIPPARCHUS_AETHENOVA_FINAL.pdf")


def test_the_app_footer_and_judge_mode_link_the_plain_names():
    for name in ("report.pdf", "slides.pdf"):
        assert name in APP and f"href='{name}'" in PAGE, name
    assert "media/hipparchus_aethenova_29s.mp4" in APP and "media/hipparchus_aethenova_29s.mp4" in PAGE, "the app plays the file Judge Mode plays"
    assert (ROOT / "docs" / "media" / "hipparchus_aethenova_29s.en.vtt").exists()
    assert "LaTeX source on GitHub" in APP, "the .tex stays on GitHub only"
    assert not re.search(r"href='[^']*\.tex'", PAGE)


def test_validation_at_a_glance_uses_the_registry():
    reg = {c["id"]: c["display"] for c in json.loads((ROOT / "submission" / "FINAL_CLAIMS_AND_ASSETS.json").read_text())["claims"]}
    box = PAGE[PAGE.index("Validation at a glance"):]
    box = box[:box.index("</aside>")]
    # RULE CHANGE (owner 2026-12-15, Group 5): a sixth line, "Random sample, not a blind test", was added.
    assert box.count("<li>") == 6
    for k in ("random.sampled", "random.planned", "random.no_usable", "random.valid_pairs", "random.changed", "external.change_mar"):
        assert reg[k] in box, k
    for k in ("blind.var_detected", "blind.stable_flagged", "calib.central_false", "calib.central_x2", "multi.any_pair_rate", "multi.bh_q05_rate", "external.change_sep"):
        assert reg[k] in box, k
    assert "failed as published" in box
    assert PAGE.index("Start here") < PAGE.index("Validation at a glance") < PAGE.index("class='fold'")


def test_long_sections_fold_and_the_contents_list_them():
    folds = re.findall(r"<details class='fold' id='fold-([^']+)'><summary>", PAGE)
    assert len(folds) >= 10
    toc = PAGE[PAGE.index("aria-label='Contents'"):]
    toc = toc[:toc.index("</div>")]
    for f in folds:
        assert f"href='#{f}'" in toc, f
    assert "function openFor" in PAGE, "an address inside a closed block opens it"
    assert PAGE.count("<details") == PAGE.count("</details>")


def test_space_readme_short_description():
    # RULE CHANGE (owner 2026-12-15, L3): the Space description is the owner's shorter wording.
    want = "short_description: Has this star really changed? NASA SPHEREx photos compared fairly."
    for n in ("space_README.md", "space_README_live.md"):
        assert want in (ROOT / "deploy" / n).read_text(), n
