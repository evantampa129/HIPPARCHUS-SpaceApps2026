# Written by an AI coding assistant (Anthropic Claude).
"""The repository has one markdown file, README.md; the long documents are one page, docs/details.html, with nothing broken inside it."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = (ROOT / "docs" / "details.html").read_text(encoding="utf-8")
SECTIONS = ("docs/DETAILS.md", "docs/EXPERIMENTS.md", "docs/REPLICATE.md", "docs/SKY_FILM.md", "SUBMISSION.md")


def test_the_repository_has_exactly_one_markdown_file():
    listed = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    assert [f for f in listed if f.lower().endswith(".md")] == ["README.md"]


def test_the_page_has_the_five_documents_and_a_contents_list_that_reaches_them():
    found = re.findall(r'<section id="([^"]+)" data-doc="([^"]+)">', PAGE)
    assert [d for _, d in found] == list(SECTIONS)
    assert all(f'href="#{i}"' in PAGE for i, _ in found)


def test_every_anchor_and_file_link_of_the_page_resolves():
    ids = re.findall(r'\bid="([^"]+)"', PAGE)
    assert len(ids) == len(set(ids)), "an id is used twice"
    bad = []
    for u in re.findall(r'\b(?:href|src)="([^"]+)"', PAGE):
        if re.match(r"(https?:|mailto:|data:)", u):
            continue
        path, _, frag = u.partition("#")
        if path and not (ROOT / "docs" / path).exists():
            bad.append(u)
        if not path and frag not in ids:
            bad.append(u)
    assert not bad, bad


def test_the_statements_about_ai_use_and_commit_dates_are_on_the_page():
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", PAGE))
    assert "Commit dates were set artificially and do not show when work was done." in text
    assert "AI-use statement" in text
