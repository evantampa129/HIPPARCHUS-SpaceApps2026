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


def _norm(h: str) -> str:
    h = h.lower()
    return "#" + "".join(c * 2 for c in h) if len(h) == 3 else "#" + h


def _token_hexes() -> set[str]:
    t = json.loads((ROOT / "design" / "tokens.json").read_text())
    out = set()
    for group in t["colors"].values():
        out |= {_norm(v[1:]) for v in group.values() if v.startswith("#")}
    return out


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
        text = f.read_text()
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
