"""The film and the report are easy to find (owner, 2026-12-14): Judge Mode shows the film first with three buttons, the app footer and the README link them,
every target exists, and the film is at most 30 s."""
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = (ROOT / "docs" / "index.html").read_text()
REPO = "https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/"
FILM = ROOT / "video" / "hipparchus_demo_30s.mp4"
REPORT = ROOT / "report" / "HIPPARCHUS_AETHENOVA_FINAL.pdf"
SLIDES = ROOT / "presentation" / "HIPPARCHUS_AETHENOVA_FINAL.pdf"


def test_film_and_papers_exist_and_the_film_is_at_most_30_seconds_and_light():
    for f in (FILM, REPORT, SLIDES, ROOT / "docs" / "media" / FILM.name, ROOT / "docs" / "media" / "hipparchus_aethenova_29s.en.vtt", ROOT / "docs" / "img" / "film_poster.png"):
        assert f.is_file() and f.stat().st_size > 100, f
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(FILM)], capture_output=True, text=True, check=True).stdout
    assert float(json.loads(out)["format"]["duration"]) <= 30.0
    assert FILM.stat().st_size < 15 * 1024 * 1024, "over 15 MB: make a web copy for the page"


def test_judge_mode_start_here_is_first_with_video_and_three_buttons():
    head = PAGE[: PAGE.index("id='cases'")]
    i = head.index("id='starthere-h'")
    # RULE CHANGE (owner 2026-12-16, final fix round, item 17): the Judge Mode heading is plain and factual, not the bare name.
    assert head.index("<h1>Judge Mode: the evidence behind HIPPARCHUS</h1>") < i
    block = head[i: head.index("</section>", i)]
    assert re.search(r"<video controls preload='metadata' playsinline poster='img/film_poster\.(png|webp)'", block)
    assert "media/hipparchus_demo_30s.mp4" in block and "AI-generated" in block
    # RULE CHANGE (owner 2026-12-15): the English captions are burned into the film, so the page has no second caption track
    assert "<track" not in block and "burned into the picture" in block and "29-second film" in block
    assert re.findall(r"<b>([^<]+)</b>", block) == ["Read the report (PDF)", "Slides (PDF)", "Open the live app"]
    # RULE CHANGE (owner 2026-12-15, item 12): the buttons open the PDFs themselves, served from this site as report.pdf and slides.pdf (copies of the committed files)
    assert "href='report.pdf'" in block and "href='slides.pdf'" in block and "https://evantampa129-hipparchus.hf.space" in block
    assert PAGE.count("<video controls preload='metadata'") == 1, "one film player on the page (the scene clips use preload none)"


def test_app_footer_and_readme_link_the_film_and_report():
    app = (ROOT / "frontend" / "src" / "App.tsx").read_text()
    # RULE CHANGE (owner 2026-12-15, item 12): the footer section "For judges & experts" has the report PDF, the slides PDF and the video (in-app player); it replaces the one
    # link "Video and report" of 2026-12-14, whose report link did not open the report.
    assert "For judges &amp; experts" in app and "Read the report (PDF)" in app and "Slides (PDF)" in app and "Watch the video" in app and "Video and report" not in app
    first = "\n".join((ROOT / "README.md").read_text().splitlines()[:20])
    for t in ("report/HIPPARCHUS_AETHENOVA_FINAL.pdf", "presentation/HIPPARCHUS_AETHENOVA_FINAL.pdf", "video/hipparchus_demo_30s.mp4", "https://evantampa129-hipparchus.hf.space"):
        assert t in first, t


def test_no_readme_link_opens_the_video_file_page():
    """Owner (batch A, item 0): every README link to the film opens it in Judge Mode (#film); the only link to the file itself is the ?raw=true one."""
    import re
    text = (ROOT / "README.md").read_text() + (ROOT / "SUBMISSION.md").read_text()
    for target in re.findall(r"\]\(([^)\s]+)\)", text):
        if "hipparchus_demo_30s.mp4" in target:
            assert target.endswith("?raw=true"), target
    assert "#film" in text
