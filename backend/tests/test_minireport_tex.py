"""LaTeX mini reports: every number in the compiled PDF text comes from the evidence."""
import json
import re
import shutil
import subprocess
from collections import Counter

import pytest
from hipparchus import bundle, minireport_tex

EVID = bundle.EVIDENCE
SECTIONS = ["Data", "Method", "Result", "Checks", "Limits", "References"]
needs_tex = pytest.mark.skipif(not shutil.which("latexmk") or not shutil.which("pdftotext"), reason="latexmk and pdftotext are not installed")

NUM = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w])")


# Collect every number found in the leaves of a nested evidence structure.
def _leaves(o, out):
    if isinstance(o, bool):
        return
    if isinstance(o, str):                      # numbers written inside evidence text (an observer code, a limitation) are evidence too
        out.update(float(t) for t in NUM.findall(o))
    elif isinstance(o, (int, float)):
        out.add(float(o))
    elif isinstance(o, dict):
        for v in o.values():
            _leaves(v, out)
    elif isinstance(o, list):
        out.add(float(len(o)))
        for v in o:
            _leaves(v, out)


# Every number the evidence of the case and the files the report reads holds, plus list lengths.
def _allowed(case):
    """Every number the evidence of the case (and the files the report reads) holds, plus counts of lists and of issue codes."""
    spec = bundle.CASES[case]
    out: set[float] = set()
    names = [spec["evidence"], "validation.json", "robustness.json"]
    for n in names:
        _leaves(json.loads((EVID / n).read_text()), out)
    ev = json.loads((EVID / spec["evidence"]).read_text())
    if spec["kind"] == "change":
        out |= {float(v) for v in Counter(i["code"] for e in ev["epochs"] for i in e["issues"] if i["severity"] == "reject").values()}
        out |= {float(sum(c["changed"] for c in ev["comparisons"]))}
    return out


# Strip DOIs, URLs and similar text so only real numbers remain.
def _clean(text):
    t = text.replace("−", "-")
    t = re.sub(r"10\.\d{4,}/\S+", " ", t)                       # DOIs
    t = re.sub(r"https?://\S+", " ", t)                          # URLs
    t = re.sub(r"\b[0-9a-f]{12,}\b", " ", t)                     # hashes (also when a line break splits them, see _join)
    t = re.sub(r"\d{4}-\d{2}-\d{2}", " ", t)                     # ISO dates
    t = re.sub(r"\d{4}W\d+_\w+", " ", t)                         # exposure identifiers
    t = re.sub(r"\b(?:Figure|Table)\s+\d+", " ", t)              # captions numbering
    t = re.sub(r"^\s*\d+(\.\d+)?\s+[A-Z][A-Za-z ]+$", " ", t, flags=re.M)   # section headings
    t = re.sub(r"\[\d+\]|^\s*\d+\.\s", " ", t, flags=re.M)       # reference numbers
    t = re.sub(r"^\s*\d+\s*$", " ", t, flags=re.M)               # page numbers
    t = re.sub(r"\b\d+\s*[x×]\s*10\s*-?\d+", " ", t)             # powers of ten written in the text
    return t


# True if the token matches an allowed number at the precision it is written.
def _matches(tok, allowed):
    d = len(tok.split(".")[1]) if "." in tok else 0
    v = float(tok)
    return any(round(a, d) == v or abs(abs(a) - abs(v)) < 10 ** -d / 2 + 1e-12 for a in allowed)


def test_sections_are_numbered_and_in_order():
    for case in bundle.CASES:
        tex = minireport_tex.render_tex(case)
        idx = [tex.index(f"\\section{{{s}}}") for s in SECTIONS]
        assert idx == sorted(idx), case
        assert "\\documentclass[10pt,a4paper]{article}" in tex and "lmodern" in tex


def test_numbers_are_read_not_typed(tmp_path):
    d = tmp_path / "ev"
    shutil.copytree(EVID, d)
    p = d / "wise0855_spherex-d6.json"
    ev = json.loads(p.read_text())
    ev["n_epochs"] = 12345
    p.write_text(json.dumps(ev))
    assert "12345 exposures" in minireport_tex.render_tex("wise0855", d)


def test_escaping_is_safe():
    assert minireport_tex.esc("a_b & 50% #1 {x}") == r"a\_b \& 50\% \#1 \{x\}"
    assert "\\" not in minireport_tex.esc("σ ± µ").replace("\\sigma", "").replace("\\pm", "").replace("\\mu", "").replace("$", "")


@needs_tex
@pytest.mark.parametrize("case", list(bundle.CASES))
def test_every_number_in_the_pdf_matches_the_evidence(case, tmp_path):
    pdf = tmp_path / f"{case}.pdf"
    assert minireport_tex.build_pdf(case, pdf)
    text = subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
    assert all(s in text for s in ("Data", "Method", "Result", "Checks", "Limits", "References"))
    allowed = _allowed(case)
    stray = sorted({t for t in NUM.findall(_clean(text)) if not _matches(t, allowed)})
    assert not stray, f"{case}: numbers in the PDF that are not in the evidence: {stray[:20]}"
