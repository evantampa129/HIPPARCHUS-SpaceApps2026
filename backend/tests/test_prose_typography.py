"""Round A8, guard G2: the typography rules for text a person reads in README.md, docs/*.md and the built Judge Mode page (code blocks, inline code, URLs and file paths are skipped).

Machine formats are never scanned (VOTable units, CSV headers, the Latin-1 PDF)."""
from __future__ import annotations

import html
import re
from pathlib import Path

from public_docs import readme_and_details

ROOT = Path(__file__).resolve().parents[2]
# Owner-decision records are kept word for word and never edited.
RECORDS = {"BLIND_TEST_ROUND2_DISPLAY_RULE_NOTE.md", "BLIND_TEST_PREREGISTRATION.md", "BLIND_TEST_ROUND2_PREREGISTRATION.md", "EXPERIMENTS_DATA.md"}
# Typography patterns that text read by a person must not contain, each with the message shown when one is found.
RULES = [
    (re.compile(r"(?<![\w/.\-])x\d"), "x1.5 instead of ×1.5"), (re.compile(r">="), ">= instead of ≥"), (re.compile(r"<="), "<= instead of ≤"),
    (re.compile(r"\+/-"), "+/- instead of ±"), (re.compile(r"\bum\b"), "um instead of µm"), (re.compile(r"micron", re.I), "micron instead of µm"),
    (re.compile(r"\bnan\b"), "lowercase nan"), (re.compile(r"\bsigma\b", re.I), "the word sigma instead of σ"), (re.compile(r"undefined"), "undefined"),
]
# A label that an existing test pins word for word (reported to the owner as a question, left unchanged).
# The acknowledgements line is the providers' own requested wording (2MASS, WISE and others), kept as they ask.
PINNED = [re.compile(r"This research has made use of the")]
# Exact strings kept in three docs, reason for each: "pinned by an existing test" (open owner questions, see tests/regression_ledger.json).
# A line is excused only if it contains the exact string; every other occurrence in these files, and any occurrence in any other file, still fails.
EXCEPTIONS = {
    "METHOD_V2.md": ["| x1.5 |"],                                  # test_method_v2_frozen asserts "x1.5"
    "JOINT_MODEL_PLAN.md": ["5 sigma rule"],                   # test_joint_model_plan asserts "5 sigma rule"
    "WORKSHEET_WHY_NOT_COMPARE.md": ["1.069 um and 1.094 um. The shift of 0.026 um is larger than the 0.014 um allowed"], # test_worksheets asserts the app's raw text "1.069 um and 1.094 um"
}
# Matches the product name written in lowercase outside paths and URLs.
LOWER = re.compile(r"(?<![\w/.\-@#=:])hipparchus(?![\w/.\-])")


# Strip code, links and URLs from Markdown so only prose lines are scanned.
def _prose_md(text: str) -> list[str]:
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"`[^`\n]*`", "", text)
    text = re.sub(r"\]\([^)]*\)", "]", text)
    text = re.sub(r"https?://\S+", "", text)
    return text.splitlines()


# Strip scripts, tags and URLs from an HTML page and return its visible text lines.
def _prose_html(text: str) -> list[str]:
    text = re.sub(r"<(script|style|code|pre)\b.*?</\1>", "", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", "\n", text)
    text = re.sub(r"https?://\S+", "", html.unescape(text))
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


# Return one message per line that breaks a typography rule, after removing the excused strings.
def _scan(name: str, lines: list[str]) -> list[str]:
    bad = []
    for ln in lines:
        for kept in EXCEPTIONS.get(name, []):
            ln = ln.replace(kept, "")
        for pat, why in RULES:
            if pat.search(ln) and not any(p.search(ln) for p in PINNED):
                bad.append(f"{name}: {why}: {ln.strip()[:120]}")
        if LOWER.search(ln):
            bad.append(f"{name}: lowercase hipparchus: {ln.strip()[:120]}")
    return bad


def test_readme_and_docs_follow_the_typography_rules():
    bad: list[str] = []
    for p in [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]:
        if p.name in RECORDS:
            continue
        bad += _scan(p.name, _prose_md(p.read_text(encoding="utf-8")))
    assert not bad, "\n".join(bad[:60]) + f"\n({len(bad)} lines)"


def test_judge_mode_follows_the_typography_rules():
    page = ROOT / "docs" / "index.html"
    assert not (bad := _scan("docs/index.html", _prose_html(page.read_text(encoding="utf-8")))), "\n".join(bad[:60]) + f"\n({len(bad)} lines)"


# Flatten markup and links to plain words so README and Judge Mode text can be compared.
def _plain(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\[`?([^\]`]*)`?\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\([^()]*\.json\)", "", text)
    return re.sub(r"\s+", " ", html.unescape(text)).replace(" .", ".").replace(" ,", ",").strip()


def test_irsa_36_images_sentence_is_the_same_in_readme_and_judge_mode():
    """Round A8, item 13: the sentence about IRSA's 36 Kleopatra images has the same words in the README and in Judge Mode."""
    sent = "Tool lists 36 Kleopatra images, all among the 38 exposures of our blind search, and 31 of those 36 carry our own measurement. The other 2 exposures (one exposure on two detectors) are not on IRSA's list"
    assert sent in _plain(readme_and_details())
    assert sent in _plain((ROOT / "docs" / "index.html").read_text(encoding="utf-8"))


def test_readme_has_the_results_at_a_glance_heading_and_keeps_the_old_anchor():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert '\n<h2 id="results-at-a-glance"><a id="at-a-glance"></a>Results at a glance</h2>\n' in text
