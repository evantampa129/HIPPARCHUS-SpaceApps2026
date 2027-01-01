"""The slides never say RW Aur "changed" without "likely" or "not confirmed" (owner 2026-12-15; the same rule as the app, the report and Judge Mode).
Checked on the text of the committed deck (every paragraph of the PPTX, every line of the PDF)."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
# The final slide deck.
DECK = ROOT / "presentation" / "HIPPARCHUS_AETHENOVA_FINAL.pptx"
# The PDF export of the final slide deck.
PDF = ROOT / "presentation" / "HIPPARCHUS_AETHENOVA_FINAL.pdf"
# RULE CHANGE (owner): the slides in use are the new seven short ones (test_new_deck.py). These rules are about the submitted slides, kept byte for byte.
SUBMITTED = ROOT / "submission" / "original" / "HIPPARCHUS_AETHENOVA_FINAL.pptx"
SUBMITTED_PDF = SUBMITTED.with_suffix(".pdf")
# The bare word that makes an unqualified claim.
BARE = re.compile(r"\bchanged\b", re.I)
# Words that qualify a claim, so the line is acceptable.
SAFE = re.compile(r"likely|not confirmed|unconfirmed|not call it|cannot call|do not call|has not changed|not changed", re.I)


# Lines that mention RW Aur and say changed without a qualifier.
def _violations(lines):
    return [ln for ln in lines if re.search(r"RW\s*Aur", ln) and BARE.search(ln) and not SAFE.search(ln)]


# All paragraph texts of all text shapes in the slide deck.
def _pptx_paragraphs(deck=SUBMITTED):
    from pptx import Presentation
    out = []
    for slide in Presentation(str(deck)).slides:
        for sh in slide.shapes:
            if sh.has_text_frame:
                out += [p.text for p in sh.text_frame.paragraphs]
    return out


def test_the_deck_text_never_says_rw_aur_changed_without_likely_or_not_confirmed():
    paras = _pptx_paragraphs()
    assert any("RW Aur" in p for p in paras), "the deck text was not read"
    assert not _violations(paras)
    assert not _violations(_pptx_paragraphs(DECK))   # the rule about unqualified claims holds for both decks


@pytest.mark.skipif(shutil.which("pdftotext") is None, reason="pdftotext is not installed")
def test_the_deck_pdf_never_says_rw_aur_changed_without_likely_or_not_confirmed():
    txt = subprocess.run(["pdftotext", "-layout", str(SUBMITTED_PDF), "-"], capture_output=True, text=True, check=True).stdout
    assert "RW Aur" in txt
    assert not _violations(txt.splitlines())
    new = subprocess.run(["pdftotext", "-layout", str(PDF), "-"], capture_output=True, text=True, check=True).stdout
    assert not _violations(new.splitlines())


def test_the_check_itself_catches_a_bare_claim():
    assert _violations(["RW Aurigae: changed"]) and not _violations(["RW Aurigae: likely changed, not confirmed"])


def test_the_deck_uses_one_film_length_and_one_classroom_length():
    paras = " ".join(_pptx_paragraphs())
    assert "29-second film" in paras and "29.4" not in paras and "30-second" not in paras
    assert "15-minute classroom activity" in paras and "25-minute" not in paras
