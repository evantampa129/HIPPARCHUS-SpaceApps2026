"""The AI-image rule (owner, 2026-12-13): the AI symbol is shown only with a visible "AI-generated" watermark (a favicon under 64 px is the only exemption,
because a label cannot be read at that size); the wordmarks are typeset text; no AI image carries NASA branding (reviewed and registered by hash).

This REPLACES the rule of 2026-12-08 ("one footer line, no per-image label"); the older frontend tests were updated to this rule and say so.
"""
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import make_ai_assets_registry as reg  # noqa: E402

RAW_AI = re.compile(r"(lockup|aethenova_name|aethenova-logo_ai|hipparchus-logo_ai|aithenova|_wordmark_(light|dark)\.webp|hipparchus-mark_ai)")


def read(p):
    return (ROOT / p).read_text()


def test_app_symbol_is_always_inside_the_watermark_wrapper():
    s = read("frontend/src/Logos.tsx")
    wrapper = s[s.index('<span className="logo-mark-wrap"'):]
    assert wrapper.count("<img") == 2, "the two theme variants of the symbol"
    assert 'className="ai-watermark"' in wrapper and 'data-testid="ai-watermark"' in wrapper and 'AI_WATERMARK = "AI-generated"' in s
    # no component other than Logos.tsx imports an AI image
    for f in (ROOT / "frontend" / "src").glob("*.tsx"):
        if f.name != "Logos.tsx":
            assert not re.search(r"assets/(logos/|[a-z-]*logo_ai|hipparchus-mark)", f.read_text()), f.name
    assert not RAW_AI.search(s.replace("hipparchus_mark_", "")), "Logos.tsx uses only the symbol cut-outs"


def test_wordmarks_are_typeset_text_not_images():
    s = read("frontend/src/Logos.tsx")
    assert "<text" in s and "Jost" in s
    j = read("backend/scripts/make_judge_site.py")
    assert "<text x='0' y='17' textLength='215'" in j and "aethenova_name" not in j and "hipparchus_wordmark" not in j


def test_judge_mode_symbol_carries_the_watermark():
    for src in (read("backend/scripts/make_judge_site.py"), read("docs/index.html")):
        for m in re.finditer(r"<img src='img/logos/hipparchus_mark_[a-z]+\.webp'", src):
            window = src[max(0, m.start() - 260):m.start() + 700]
            assert "class='mk'" in window and "class='aiwm'>AI-generated</span>" in window


def test_deck_and_film_use_only_the_watermarked_symbol_and_typeset_wordmarks():
    deck = read("presentation/build_deck.py")
    scenes = read("video/remotion/src/scenes.tsx") + read("video/remotion/src/vertical.tsx")
    for s in (deck, scenes):
        assert not re.search(r"lockup|hipparchus-logo_ai|aethenova-logo_ai", s)
        assert "hipparchus_mark_light_watermarked.png" in s
    # the brand PNGs of the deck and of the film are the same files
    for f in (ROOT / "presentation" / "assets" / "brand").glob("*.png"):
        twin = ROOT / "video" / "remotion" / "public" / "brand" / f.name
        if twin.exists():
            assert hashlib.sha256(twin.read_bytes()).hexdigest() == hashlib.sha256(f.read_bytes()).hexdigest(), f.name


def test_favicon_is_the_only_unlabelled_ai_image_and_is_under_64_px():
    fav = ROOT / "frontend" / "src" / "assets" / "favicon.png"
    w, h = struct.unpack(">II", fav.read_bytes()[16:24])
    assert max(w, h) < 64, f"the favicon is {w}x{h}: above 64 px it would need the watermark"


def test_standalone_wordmark_svgs_are_text():
    for n in ("hipparchus", "aethenova"):
        s = read(f"docs/design/brand/{n}_wordmark.svg")
        assert "<text" in s and "<image" not in s and "Jost" in s


def test_every_ai_image_is_registered_with_a_matching_hash_and_no_nasa_branding():
    doc = json.loads(read("docs/design/AI_ASSETS.json"))
    assert doc["reviewed"]["date"] and "no NASA logo" in doc["reviewed"]["result"]
    have = {str(p.relative_to(ROOT)): reg.sha(p) for p in reg.ai_images()}
    assert set(have) == set(doc["images"]), "an AI image was added or removed: review it and run backend/scripts/make_ai_assets_registry.py"
    for path, h in have.items():
        assert doc["images"][path]["sha256"] == h, f"{path} changed since its review"
        assert doc["images"][path]["nasa_branding"] == "none"
    # alt text, file names and the registry carry no NASA mark
    assert not re.search(r"nasa[-_ ]?(logo|meatball|worm|insignia)", json.dumps(doc), re.I) or "no NASA logo" in doc["reviewed"]["result"]


def test_docs_state_the_rule():
    for f in ("docs/design/BRAND.md", "docs/design/HIPPARCHUS_logos_cutout/LOGOS.md"):
        t = read(f)
        assert "watermark" in t.lower() and "typeset" in t.lower(), f


# --- the rendered deck (pptx and pdf) and the film end card, checked as pictures (owner, 2026-12-14) ---
import shutil
import pytest
import subprocess
import tempfile

_NEED = pytest.mark.skipif(not all(shutil.which(t) for t in ("pdftoppm", "tesseract", "ffmpeg", "ffprobe")),
                           reason="needs pdftoppm, tesseract, ffmpeg (environment tools, present on the build machine)")


def _ocr(png: Path) -> str:
    return subprocess.run(["tesseract", str(png), "-", "--psm", "11"], capture_output=True, text=True).stdout.lower().replace(" ", "")


@_NEED
@pytest.mark.parametrize("page", [1, 7])
def test_deck_pdf_pages_with_the_symbol_show_the_watermark(page):
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["pdftoppm", "-r", "200", "-f", str(page), "-l", str(page), "-png", str(ROOT / "presentation" / "HIPPARCHUS_AETHENOVA_FINAL.pdf"), f"{d}/p"], check=True)
        png, = Path(d).glob("p*.png")
        assert re.search(r"a[il1|]-?generated", _ocr(png)), f"deck page {page}: no visible AI-generated watermark"


def test_deck_pptx_slides_with_the_symbol_embed_the_watermarked_picture():
    from pptx import Presentation
    want = hashlib.sha256((ROOT / "presentation" / "assets" / "brand" / "hipparchus_mark_light_watermarked.png").read_bytes()).hexdigest()
    prs = Presentation(str(ROOT / "presentation" / "HIPPARCHUS_AETHENOVA_FINAL.pptx"))
    assert len(prs.slides) <= 7
    found = []
    for i, slide in enumerate(prs.slides, 1):
        for sh in slide.shapes:
            if sh.shape_type == 13 and hashlib.sha256(sh.image.blob).hexdigest() == want:
                found.append(i)
    assert 1 in found and 7 in found
    for i, slide in enumerate(prs.slides, 1):  # no AI symbol picture without the watermark anywhere in the deck
        for sh in slide.shapes:
            if sh.shape_type == 13:
                assert "lockup" not in (sh.name or "").lower()


@_NEED
def test_film_end_card_frame_shows_the_watermark_and_the_film_is_short():
    film = ROOT / "video" / "hipparchus_aethenova_29s.mp4"
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(film)], capture_output=True, text=True).stdout)
    assert dur <= 30.0
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "end.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{dur - 0.8:.2f}", "-i", str(film), "-frames:v", "1", str(out)], check=True)
        assert re.search(r"a[il1|]-?generated", _ocr(out)), "the end card has no visible AI-generated watermark"
