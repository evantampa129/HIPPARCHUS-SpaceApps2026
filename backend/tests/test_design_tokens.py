"""One design-token source: the app and Judge Mode use only the colours and fonts in design/tokens.json."""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import make_design_tokens as mdt  # noqa: E402

HEX = re.compile(r"(?<![\w&/\"-])#([0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3})(?![\w-])")


# Lower-case a hex colour and expand the three-digit form.
def _norm(h: str) -> str:
    h = h.lower()
    return "#" + "".join(c * 2 for c in h) if len(h) == 3 else "#" + h


# All colours declared in the design tokens file, normalised.
def _token_hexes() -> set[str]:
    t = json.loads((ROOT / "design" / "tokens.json").read_text())
    out = set()
    for group in t["colors"].values():
        out |= {_norm(v[1:]) for v in group.values() if v.startswith("#")}
    return out


# Frontend, script and docs files that may use colours.
def _used_files():
    fe = ROOT / "frontend"
    files = [*sorted((fe / "src").glob("*.tsx")), *sorted((fe / "src").glob("*.ts")), fe / "src" / "styles.css", fe / "src" / "combine.css",
             fe / "index.html", fe / "combine-host.html", ROOT / "backend" / "scripts" / "make_judge_site.py", ROOT / "docs" / "index.html"]
    return [f for f in files if f.exists()]


def test_the_generated_css_is_current():
    assert (ROOT / "frontend" / "src" / "tokens.css").read_text() == mdt.css()


def test_judge_mode_style_block_comes_from_the_tokens():
    html = (ROOT / "docs" / "index.html").read_text()
    assert mdt.judge_css() in html


def test_no_colour_outside_the_tokens():
    allowed = _token_hexes()
    bad = []
    for f in _used_files():
        for m in HEX.finditer(f.read_text()):
            if _norm(m.group(1)) not in allowed:
                bad.append((f.name, m.group(0)))
    assert not bad, bad


def test_no_font_outside_the_tokens():
    t = json.loads((ROOT / "design" / "tokens.json").read_text())["fonts"]
    allowed = set(t.values())
    bad = []
    for f in _used_files():
        text = re.sub(r"@font-face\{[^}]*\}", "", f.read_text())
        for m in re.finditer(r"font-family:\s*([^;}\n]+)", text):
            v = m.group(1).strip()
            if not v.startswith("var(--font-") and v not in allowed:
                bad.append((f.name, v))
        for m in re.finditer(r"ctx\.font\s*=\s*\"\d+px ([^\"]+)\"", text):
            if m.group(1) not in allowed:
                bad.append((f.name, m.group(1)))
        for m in re.finditer(r"(?<![\w-])font:\s*[^;}\n]*?(system-ui|monospace|sans-serif|serif)[^;}\n]*", text):
            if "var(--font" not in m.group(0):
                bad.append((f.name, m.group(0)))
    assert not bad, bad


def test_fonts_are_bundled_and_nothing_loads_a_font_from_the_network():
    for d in (ROOT / "docs" / "fonts", ROOT / "frontend" / "src" / "assets" / "fonts", ROOT / "design" / "fonts"):
        for n, _, _ in mdt.FACES:
            assert (d / f"{n}.woff").read_bytes() == (ROOT / "backend" / "hipparchus" / "fonts" / f"{n}.woff").read_bytes()
        assert (d / "GUST-FONT-LICENSE.TXT").exists()
    for f in _used_files() + [ROOT / "frontend" / "src" / "tokens.css"]:
        text = f.read_text()
        assert "fonts.googleapis" not in text and "fonts.gstatic" not in text and "use.typekit" not in text, f.name
        for m in re.finditer(r"@font-face\{[^}]*src:url\(\"([^\"]+)\"", text):
            assert not m.group(1).startswith(("http:", "https:", "//")), (f.name, m.group(1))


def test_both_pages_set_the_title_in_the_display_sans_and_the_serif_stays_in_the_reports():
    app = (ROOT / "frontend" / "src" / "styles.css").read_text() + (ROOT / "frontend" / "src" / "hero.css").read_text()
    judge = (ROOT / "docs" / "index.html").read_text()
    assert "font-family: var(--font-display)" in app and "font-family:var(--font-display)" in judge
    # Latin Modern is used in the app only under "Aa Paper" (html.paper); no other rule may use the serif.
    app = app.replace("html.paper body { font-family: var(--font-serif); }", "")
    assert "var(--font-serif)" not in app and "var(--font-serif)" not in judge.split("</style>")[0].replace("--font-serif:", ""), "the serif is for the PDF/LaTeX reports only"


def test_the_display_font_is_bundled_with_its_licence_and_the_identity_colours_are_tokens():
    for d in (ROOT / "docs" / "fonts", ROOT / "frontend" / "src" / "assets" / "fonts", ROOT / "design" / "fonts"):
        for n, _ in mdt.DISPLAY_FACES:
            assert (d / f"{n}.woff2").read_bytes() == (ROOT / "design" / "fonts" / f"{n}.woff2").read_bytes(), (d, n)
        assert "SIL OPEN FONT LICENSE Version 1.1" in (d / "Jost-OFL.txt").read_text()
    for d in (ROOT / "docs" / "fonts", ROOT / "frontend" / "src" / "assets" / "fonts", ROOT / "design" / "fonts"):
        n = mdt.MONO_FACE[0]
        assert (d / f"{n}.woff2").read_bytes() == (ROOT / "design" / "fonts" / f"{n}.woff2").read_bytes(), (d, n)
        assert "SIL OPEN FONT LICENSE Version 1.1" in (d / "JetBrainsMono-OFL.txt").read_text()
    t = json.loads((ROOT / "design" / "tokens.json").read_text())
    assert "JetBrains Mono" in t["fonts"]["mono"]
    assert {"id-space", "id-limb", "id-sunrise", "id-swoosh"} <= set(t["colors"]["identity"])
    assert "Jost" in t["fonts"]["display"]
    for text in ((ROOT / "frontend" / "src" / "tokens.css").read_text(), (ROOT / "docs" / "index.html").read_text()):
        assert "--id-sunrise:" in text and "--font-display:" in text and 'font-family:"Jost"' in text


def test_the_hero_is_one_source_for_the_app_and_judge_mode_and_the_aethenova_logo_is_on_both_space_readmes():
    css = (ROOT / "frontend" / "src" / "hero.css").read_text()
    html = (ROOT / "docs" / "index.html").read_text()
    assert css.strip() in html, "Judge Mode does not carry the hero stylesheet of the app"
    svg = (ROOT / "frontend" / "src" / "assets" / "hero_art.svg").read_text()
    assert svg.strip() in html
    # RULE CHANGE: Judge Mode has plain factual headings and no slogans; the logo appears once.
    # The app keeps its own heading and tagline; both still carry the AI-generated mark.
    app = (ROOT / "frontend" / "src" / "App.tsx").read_text()
    for needle in ("HIPPARCHUS</h1>", "Ancient curiosity. Infinite discovery."):
        assert needle in app, needle
    assert "AI-generated" in html and "AI-generated" in app
    for slogan in ("Ancient curiosity. Infinite discovery.", "The universe is never still", "THE UNIVERSE IS NEVER STILL"):
        assert slogan.lower() not in html.lower(), f"Judge Mode must not carry the slogan {slogan!r}"
    assert html.count("class='brand'") == 1, "the logo must appear once in the Judge Mode header"
    assert "url(" not in css and "<image" not in svg, "the hero must not use a raster image"
    for name in ("space_README.txt", "space_README_live.txt"):
        text = (ROOT / "deploy" / name).read_text()
        assert "docs/img/aethenova-logo_ai.png" in text and "banner" not in text.lower() and "AI-generated" in text.split("**HIPPARCHUS**")[0] + text[:900], name
