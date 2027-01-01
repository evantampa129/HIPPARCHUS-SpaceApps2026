"""The published Judge Mode (docs/) and its download zip must be built from the CURRENT report PDF, slides and film.

Owner decision, 2026-12-17: a stale Judge Mode must never be published again. The report PDF, the slides and the film are rebuilt by hand; Judge Mode copies them
(backend/scripts/make_judge_site.py) and the zip carries them (backend/scripts/make_download_zip.py). If any copy differs from its source, these tests fail.
They compare SHA-256 hashes of bytes, not timestamps, so they give the same answer in a fresh checkout and in CI.

To fix a failure:  cd backend && HIPPARCHUS_OFFLINE=1 HIPPARCHUS_PUBLIC=1 .venv/bin/python scripts/make_judge_site.py
then  git checkout docs/img/ui_charts.png docs/img/ui_light_tour.png docs/media/manim/ docs/img/style_*.png  and rerun scripts/make_numbers_md.py.
"""
import hashlib
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
FILM = "hipparchus_demo_30s"
CAP = "hipparchus_aethenova_29s"  # the caption files keep their names (the first film's .en.srt name must stay removed)
REBUILD = "rebuild with: cd backend && HIPPARCHUS_OFFLINE=1 HIPPARCHUS_PUBLIC=1 .venv/bin/python scripts/make_judge_site.py"

# Judge Mode file  ->  the source it must be a byte-for-byte copy of.
COPIES = {
    "docs/report.pdf": "report/HIPPARCHUS_AETHENOVA_FINAL.pdf",
    "docs/slides.pdf": "presentation/HIPPARCHUS_AETHENOVA_FINAL.pdf",
    f"docs/media/{FILM}.mp4": f"video/{FILM}.mp4",
}
# zip member  ->  source
ZIP_MEMBERS = {
    "report.pdf": "report/HIPPARCHUS_AETHENOVA_FINAL.pdf",
    "slides.pdf": "presentation/HIPPARCHUS_AETHENOVA_FINAL.pdf",
    f"film/{FILM}.mp4": f"video/{FILM}.mp4",
    f"film/{CAP}.en.vtt": f"video/{CAP}.en.vtt",
}


# A short SHA-256 prefix, enough to compare two files.
def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


# Read a repository file as bytes; fail if it is missing.
def _file(rel: str) -> bytes:
    p = ROOT / rel
    assert p.exists(), f"{rel} is missing"
    return p.read_bytes()


def test_judge_mode_serves_the_current_report_slides_and_film():
    stale = [f"{dst} differs from {src}" for dst, src in COPIES.items() if _sha(_file(dst)) != _sha(_file(src))]
    assert not stale, "Judge Mode is stale: " + "; ".join(stale) + ". " + REBUILD


def test_judge_mode_captions_are_the_current_captions_of_the_film():
    # Judge Mode writes the .vtt from the .srt (same words, WebVTT header and decimal point), and the film's own .vtt is built from the same source.
    srt = (ROOT / "video" / f"{CAP}.en.srt").read_text()
    expect = "WEBVTT\n\n" + re.sub(r"(\d\d:\d\d:\d\d),(\d\d\d)", r"\1.\2", srt)
    got = (DOCS / "media" / f"{CAP}.en.vtt").read_text()
    assert got == expect, "docs/media captions differ from video/*.en.srt. " + REBUILD
    assert (ROOT / "video" / f"{CAP}.en.vtt").read_text() == got, "video/*.en.vtt differs from the captions Judge Mode serves. " + REBUILD


def test_the_download_zip_carries_the_current_report_slides_film_captions_and_evidence():
    z = zipfile.ZipFile(DOCS / "hipparchus_everything.zip")
    names = set(z.namelist())
    stale = []
    for member, src in ZIP_MEMBERS.items():
        assert member in names, f"the zip has no {member}"
        if _sha(z.read(member)) != _sha(_file(src)):
            stale.append(f"zip:{member} differs from {src}")
    for member in sorted(n for n in names if n.startswith("evidence/")):
        src = f"submission/evidence/{member.split('/', 1)[1]}"
        if _sha(z.read(member)) != _sha(_file(src)):
            stale.append(f"zip:{member} differs from {src}")
    assert not stale, "The download zip is stale: " + "; ".join(stale) + ". " + REBUILD


def test_the_page_names_the_size_of_the_zip_it_links_to_and_the_film_it_plays():
    html = (DOCS / "index.html").read_text()
    mb = (DOCS / "hipparchus_everything.zip").stat().st_size / 1e6
    size = f"{mb:.0f} MB" if mb >= 10 else f"{mb:.1f} MB"
    assert f"zip, {size})" in html, f"docs/index.html does not state the current zip size ({size}). " + REBUILD
    assert f"media/{FILM}.mp4" in html, "docs/index.html does not play the current film. " + REBUILD


def test_the_stale_check_really_detects_a_changed_copy(tmp_path):
    # The comparison must fail on one changed byte, or the tests above prove nothing.
    a = tmp_path / "a.pdf"
    a.write_bytes(b"%PDF-1.7 report v1")
    assert _sha(a.read_bytes()) == _sha(b"%PDF-1.7 report v1")
    assert _sha(a.read_bytes()) != _sha(b"%PDF-1.7 report v2")
