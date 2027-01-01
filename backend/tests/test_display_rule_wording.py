"""Round A8, item 2 (guard G3): README, Judge Mode and the docs never pair the central floor with "Likely changed".
Display rule: both floors pass (comparison star disagrees) -> "Likely changed"; central floor only -> "Not confirmed"."""
import re
from pathlib import Path

from public_docs import readme_and_details
from removed_docs import needs  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FILES = [ROOT / "README.md", ROOT / "docs" / "index.html", *sorted((ROOT / "docs").glob("*.md")), *sorted((ROOT / "docs").glob("*.txt")),
         *sorted((ROOT / "submission" / "preregistrations").glob("*.txt"))]
HISTORY = {"BLIND_TEST_ROUND2_DISPLAY_RULE_NOTE.txt"}  # the pre-registration record keeps its original sentence; its addendum states the current wording


# Split page text into sentence-like pieces after removing tags.
def _segments(text):
    text = re.sub(r"<[^>]+>", " ", text)
    return re.split(r"[.;|\n]", text)


def test_no_sentence_pairs_central_with_likely_changed():
    bad = []
    for f in FILES:
        if f.name in HISTORY:
            continue
        for seg in _segments(f.read_text()):
            low = seg.lower()
            if "central" in low and "likely changed" in low:
                bad.append(f"{f.name}: {seg.strip()[:160]}")
    assert not bad, bad


@needs("docs/DETAILS.md")
def test_readme_states_both_cases():
    t = readme_and_details()
    assert "▲ Likely changed" in t and "≈ Not confirmed" in t
