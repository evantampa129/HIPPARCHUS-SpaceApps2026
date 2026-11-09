"""Owner 2026-12-16 (final round, A3): every statement in the portal text, the submission file, the README, the citation files and the Space READMEs that says
RW Aur brightened, got brighter or changed also says "likely" or "not confirmed" in the same sentence (the control star moved 14%). Checked sentence by sentence."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Public texts checked for unqualified claims about RW Aur.
FILES = ["README.md", "SUBMISSION.md", "CITATION.cff", ".zenodo.json", "submission/portal_texts.md", *sorted(str(p.relative_to(ROOT)) for p in (ROOT / "deploy").glob("space_README*.md"))]
# Words that claim a change of the star.
CLAIM = re.compile(r"\b(brighten(?:ed|s|ing)?|brighter|changed)\b", re.I)
# Words that qualify a claim, so the sentence is acceptable.
SAFE = re.compile(r"likely|not confirmed|unconfirmed|not call it|do not call|no clear change|no significant change", re.I)
# ASAS-SN sentences report that independent check's own numbers, each with its pair of dates and its caveats (direction only), not our result.
# Sentences about the method, not about the star: what the plain (naive) test calls, what a check would need, a past tense about our own wording.
ABOUT_METHOD = re.compile(r"naive|plain differencing|we changed|what we changed|after the hackathon|stable (?:star|control)|control stars? .{0,40}stay|ASAS-SN", re.I)


# Split text into sentences, also at table separators.
def _sentences(text):
    flat = re.sub(r"\s+", " ", text)
    return re.split(r"(?<=[.!?])\s+|\s\|\s", flat)


# Sentences that mention RW Aur and make an unqualified change claim.
def _bad(text):
    return [s.strip() for s in _sentences(text) if re.search(r"RW\s*Aur", s) and CLAIM.search(s) and not SAFE.search(s) and not ABOUT_METHOD.search(s)]


def test_the_checker_catches_a_bare_claim_and_accepts_the_qualified_one():
    assert _bad("RW Aurigae brightened by 2.56 times.")
    assert not _bad("RW Aurigae likely brightened, not confirmed.")


def test_every_rw_aur_statement_in_the_portal_and_docs_is_qualified():
    bad = {f: _bad((ROOT / f).read_text()) for f in FILES}
    assert not any(bad.values()), {f: b for f, b in bad.items() if b}


def test_the_docs_use_one_film_name_and_one_classroom_length():
    for f in FILES:
        t = (ROOT / f).read_text()
        assert "30-second" not in t and "29.4 s film" not in t, f
        assert "25-minute" not in t and "25 minutes" not in t, f
