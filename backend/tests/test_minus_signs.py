"""Judge Mode shows a real minus sign and never "-0.0"."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
from hipparchus import archive  # noqa: E402

_saved = archive.query                  # the generator replaces archive.query at import; we put it back for the other tests
try:
    from make_judge_site import typeset_minus  # noqa: E402
finally:
    archive.query = _saved


def test_typeset_minus_keeps_dates_ids_and_code():
    page = '<td>-3.1σ</td><td>-0.0</td><td>0 / -0</td><p>2025-11-10 AST-2407205 0.75-5 µm</p><code>-0.5</code><a href="x?d=-7.2">(-2.47)</a>'
    assert typeset_minus(page) == ('<td>\u22123.1σ</td><td>0.0</td><td>0 / 0</td><p>2025-11-10 AST-2407205 0.75-5 µm</p><code>-0.5</code>'
                                   '<a href="x?d=-7.2">(\u22122.47)</a>')


def test_the_judge_page_has_no_negative_zero():
    text = re.sub(r"<(script|style|code|pre)\b.*?</\1>|<[^>]*>", " ", (ROOT / "docs" / "index.html").read_text(), flags=re.S)
    assert not re.search(r"(?<![\w.\-/])[-\u2212]0(\.0+)?(?![\w.\-])", text)


def test_a_small_negative_before_a_unit_keeps_its_sign():
    out = typeset_minus("<td>+0.4σ, -0.3σ and -0.0σ, -0.04 mag, -0.12σ</td>")
    assert out == "<td>+0.4σ, \u22120.3σ and 0.0σ, \u22120.04 mag, \u22120.12σ</td>"
