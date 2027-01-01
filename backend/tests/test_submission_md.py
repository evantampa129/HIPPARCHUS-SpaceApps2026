"""SUBMISSION.md: every local link resolves, external links are well-formed, and the facts it states (film length, slide count, subtitles) are true."""
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest
from public_docs import exists, read
from removed_docs import needs  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
# Text of SUBMISSION.md.
TEXT = read("SUBMISSION.md")
# Every Markdown link and every link in angle brackets in the text.
LINKS = re.findall(r"\]\(([^)\s]+)\)", TEXT) + re.findall(r"<(https?://[^>]+)>", TEXT)


@needs("SUBMISSION.md")
def test_it_is_the_first_link_of_the_readme_and_lists_every_required_item():
    readme = (ROOT / "README.md").read_text()
    # RULE CHANGE: the app link comes first, then Judge Mode and SUBMISSION.md, all three on the line under the title
    # RULE CHANGE: title, one sentence, the large "Open the live app" link, then Judge Mode, film, report, slides and SUBMISSION.md
    top = "\n".join(readme.splitlines()[:14])
    # RULE CHANGE (owner, after the documents were restored): SUBMISSION.md left the top of the README; the README still links to it.
    assert top.index("Open the live app") < top.index("Judge Mode") and "SUBMISSION.md" not in top
    # RULE CHANGE (owner, final order 12): SUBMISSION.md is now a section of docs/details.html; the README links to the one or the other.
    assert "[SUBMISSION.md](" in readme or "details.html#doc-submission)" in readme
    for needle in ("evantampa129-hipparchus.hf.space", "29.4 seconds", "English subtitles", "7 slides", ".tex", ".pdf", "Judge Mode",
                   "./reproduce.sh", "SPHEREx", "NOTICE", "AI-use statement"):
        assert needle in TEXT, needle


@needs("SUBMISSION.md")
def test_every_link_resolves():
    assert len(LINKS) >= 20
    for link in LINKS:
        if link.startswith("http"):
            assert re.fullmatch(r"https://[A-Za-z0-9.-]+(/[^\s]*)?", link), link
            continue
        path, _, anchor = link.partition("#")
        if path:
            assert exists(path), link
        if anchor:
            heads = [re.sub(r"[^a-z0-9 -]", "", h.lower()).strip().replace(" ", "-") for h in re.findall(r"^#+\s*(.+)$", read(path or "SUBMISSION.md"), re.M)]
            assert anchor in heads, link


def test_the_deck_has_at_most_seven_slides_in_both_formats():
    z = zipfile.ZipFile(ROOT / "presentation" / "HIPPARCHUS_AETHENOVA_FINAL.pptx")
    assert len([n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]) <= 7
    if shutil.which("pdfinfo"):
        out = subprocess.run(["pdfinfo", str(ROOT / "presentation" / "HIPPARCHUS_AETHENOVA_FINAL.pdf")], capture_output=True, text=True).stdout
        assert int(re.search(r"Pages:\s+(\d+)", out).group(1)) <= 7


# RULE CHANGE (owner): the newer 30-second film has the public name. The 29.4 s rules run on the submitted film, kept in submission/original/.
@pytest.mark.skipif(not shutil.which("ffprobe"), reason="ffprobe not installed")
def test_the_demo_film_is_at_most_30_seconds_and_has_a_subtitle_file_with_the_burned_in_text():
    def seconds(f):
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout)

    assert seconds(ROOT / "video" / "hipparchus_demo_30s.mp4") <= 30.0
    assert "has not found Planet X" in (ROOT / "video" / "hipparchus_aethenova_29s.en.srt").read_text()
    d = seconds(ROOT / "submission" / "original" / "hipparchus_demo_30s.mp4")
    assert d <= 30.0
    assert abs(d - 29.4) < 0.1
    srt = (ROOT / "submission" / "original" / "hipparchus_aethenova_29s.en.srt").read_text()
    assert "SPHEREx photographs the same star many times." in srt


def test_the_film_files_named_in_it_exist():
    # RULE CHANGE: the film file is video/hipparchus_demo_30s.mp4; its captions keep their names.
    assert (ROOT / "video" / "hipparchus_demo_30s.mp4").exists()
    for ext in ("en.srt", "en.vtt"):
        assert (ROOT / "video" / f"hipparchus_aethenova_29s.{ext}").exists()
