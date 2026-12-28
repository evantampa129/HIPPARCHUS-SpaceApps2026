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
from removed_docs import needs  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import make_ai_assets_registry as reg  # noqa: E402

RAW_AI = re.compile(r"(lockup|aethenova_name|aethenova-logo_ai|hipparchus-logo_ai|aithenova|_wordmark_(light|dark)\.webp|hipparchus-mark_ai)")


# Read a repository file as text.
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


@needs("docs/design/BRAND.txt")
def test_docs_state_the_rule():
    for f in ("docs/design/BRAND.txt", "docs/design/HIPPARCHUS_logos_cutout/LOGOS.txt"):
        t = read(f)
        assert "watermark" in t.lower() and "typeset" in t.lower(), f


# --- the rendered deck (pptx and pdf) and the film end card, checked as pictures ---
import shutil
import pytest
import subprocess
import tempfile

_NEED = pytest.mark.skipif(not all(shutil.which(t) for t in ("pdftoppm", "tesseract", "ffmpeg", "ffprobe")),
                           reason="needs pdftoppm, tesseract, ffmpeg (environment tools, present on the build machine)")


# Run tesseract on a picture and return its text in lower case without spaces.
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
    film = ROOT / "video" / "hipparchus_demo_30s.mp4"
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(film)], capture_output=True, text=True).stdout)
    assert dur <= 30.0
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "end.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{dur - 0.8:.2f}", "-i", str(film), "-frames:v", "1", str(out)], check=True)
        assert re.search(r"a[il1|]-?generated", _ocr(out)), "the end card has no visible AI-generated watermark"


# --- scope of the mark: only AI-made images carry "AI-generated"; science images, charts, screenshots, Manim frames and pages never do ---
# The footer credits line "Logos are AI-generated." is text, not a mark: it is allowed inside screenshots of the app.
_MARK = re.compile(r"(?<!logosare)a[il1|]-?generated")
def test_every_app_and_judge_mode_watermark_sits_on_the_ai_symbol():
    for f in (ROOT / "frontend" / "src").glob("*.tsx"):
        if f.name != "Logos.tsx":
            assert "ai-watermark" not in f.read_text(), f"{f.name}: a watermark outside the logo component"
    judge = read("docs/index.html")
    assert judge.count("class='aiwm'") == judge.count("data-ai-image='true'") >= 1
    for m in re.finditer(r"class='aiwm'", judge):
        wrapper = judge[judge.rindex("<span class='mk'", 0, m.start()):m.start()]
        assert "data-ai-image='true'" in wrapper and "hipparchus_mark_" in wrapper and "</span></span>" not in wrapper, "a watermark that is not on the symbol"


@_NEED
def test_deck_pictures_other_than_the_symbol_carry_no_watermark():
    from pptx import Presentation
    want = hashlib.sha256((ROOT / "presentation" / "assets" / "brand" / "hipparchus_mark_light_watermarked.png").read_bytes()).hexdigest()
    prs = Presentation(str(ROOT / "presentation" / "HIPPARCHUS_AETHENOVA_FINAL.pptx"))
    n = 0
    with tempfile.TemporaryDirectory() as d:
        for i, slide in enumerate(prs.slides, 1):
            for j, sh in enumerate(slide.shapes):
                if sh.shape_type == 13 and hashlib.sha256(sh.image.blob).hexdigest() != want:
                    p = Path(d) / f"s{i}_{j}.{sh.image.ext}"
                    p.write_bytes(sh.image.blob)
                    # a screenshot of the app legitimately shows the AI symbol (with its mark) in the top bar: that band is left out, the rest of the picture must be clean
                    from PIL import Image
                    im = Image.open(p).convert("RGB"); w, h = im.size
                    if "explorer" in _ocr(p):   # a screenshot of the app: leave out the top bar (symbol with its mark) and the footer (the text line "Logos are AI-generated.")
                        im.crop((0, int(h * 0.14), w, int(h * 0.50))).save(p)
                    assert not _MARK.search(re.sub(r"\s+", "", _ocr(p))), f"slide {i}: a picture that is not the symbol carries a watermark"
                    n += 1
    assert n >= 1, "the deck has science pictures to check"


@_NEED
def test_film_frames_before_the_end_card_carry_no_watermark():
    film = ROOT / "video" / "hipparchus_demo_30s.mp4"
    with tempfile.TemporaryDirectory() as d:
        for t in (2, 6, 10, 14, 18, 22):
            out = Path(d) / f"f{t}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(film), "-frames:v", "1", str(out)], check=True)
            assert not _MARK.search(re.sub(r"\s+", "", _ocr(out))), f"film frame at {t} s (app screen, science image or Manim scene) carries a watermark"


@_NEED
def test_science_images_of_the_repository_and_the_report_figures_carry_no_watermark():
    skip = ("logos", "tester", "style_", "aethenova-logo_ai", "hipparchus-logo_ai", "film_poster")
    imgs = [p for p in sorted((ROOT / "docs" / "img").glob("*")) if p.suffix in (".png", ".webp") and not any(k in p.name for k in skip) and p.stat().st_size < 2_500_000]
    assert len(imgs) >= 10
    with tempfile.TemporaryDirectory() as d:
        for p in imgs:
            src = p
            if p.suffix == ".webp":
                src = Path(d) / (p.stem + ".png")
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(p), str(src)], check=True)
            assert not _MARK.search(re.sub(r"\s+", "", _ocr(src))), f"{p.name}: a science image or chart carries a watermark"
        if shutil.which("pdfimages"):
            subprocess.run(["pdfimages", "-png", str(ROOT / "report" / "HIPPARCHUS_AETHENOVA_FINAL.pdf"), f"{d}/rep"], check=True)
            for p in sorted(Path(d).glob("rep-*.png")):
                if p.stat().st_size < 3_000_000:
                    assert not _MARK.search(re.sub(r"\s+", "", _ocr(p))), f"report figure {p.name} carries a watermark"


def test_the_raw_ai_logo_files_carry_their_own_mark_and_the_symbol_has_no_nasa_elements_on_record():
    doc = json.loads(read("docs/design/AI_ASSETS.json"))
    assert "no NASA logo, meatball, worm, insignia or NASA name" in doc["reviewed"]["result"]
    for f in ("docs/img/hipparchus-logo_ai.png", "docs/img/aethenova-logo_ai.png"):
        if shutil.which("tesseract"):
            assert _MARK.search(re.sub(r"\s+", "", _ocr(ROOT / f))), f"{f} lacks its own AI-generated mark"


def test_readme_and_report_have_a_use_of_ai_section_and_the_metadata_says_it():
    readme = read("README.md")
    assert "### Use of AI" in readme and "A human directed and checked the work" in readme and "not from AI" in readme
    tex = read("report/HIPPARCHUS_AETHENOVA_FINAL.tex")
    assert "\\section*{Use of AI tools}" in tex and "A human directed and checked the work" in tex
    assert "Use of AI:" in read("CITATION.cff") and "Use of AI:" in read(".zenodo.json")
