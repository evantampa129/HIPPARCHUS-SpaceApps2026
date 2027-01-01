"""The README and Judge Mode carry no date of development, testing or publishing (owner, round 1d). Dates of SPHEREx observations and catalogue epochs stay."""
import html
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEV = re.compile(r"\b2026-12-\d\d\b|\b\d{1,2} December 2026\b|\bDecember \d{1,2}, 2026\b|\bDecember 2026\b|\bNovember 2026\b|\b2026-11-\d\d\b")


# Text a reader sees in the file, without markup.
def _visible(rel: str) -> str:
    t = (ROOT / rel).read_text()
    if rel.endswith(".html"):
        t = html.unescape(re.sub(r"<[^>]+>", "\n", re.sub(r"<(script|style)\b.*?</\1>", "", t, flags=re.S)))
    return t


def test_readme_and_judge_mode_have_no_development_or_testing_or_publishing_date():
    for rel in ("README.md", "docs/index.html"):
        found = DEV.findall(_visible(rel))
        assert not found, f"{rel} carries a development date: {found[:5]}"
