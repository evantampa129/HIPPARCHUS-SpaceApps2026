"""The README and the full text it links to (the sections of docs/details.html), for checks on what the project says in public."""
import re
from pathlib import Path

from hipparchus.details_md import section as page_section

ROOT = Path(__file__).resolve().parents[2]
# The five documents that are now one page; their old names still say which section is meant.
ON_THE_PAGE = ("docs/DETAILS.md", "docs/EXPERIMENTS.md", "docs/REPLICATE.md", "docs/SKY_FILM.md", "SUBMISSION.md")


def read(path: str) -> str:
    """The text of a repository file; for one of the five documents, its section of the page as markdown."""
    return page_section(path) if path in ON_THE_PAGE else (ROOT / path).read_text(encoding="utf-8")


def exists(path: str) -> bool:
    return bool(page_section(path)) if path in ON_THE_PAGE else (ROOT / path).exists()


def details_text() -> str:
    """The full text, with its relative links written as seen from the root of the repository, as they were when it was part of the README."""
    def root(m):
        u = m.group(1)
        if re.match(r"(https?:|mailto:|#)", u):
            return m.group(0)
        return "](" + (u[3:] if u.startswith("../") else "docs/" + u) + ")"

    return re.sub(r'src="img/', 'src="docs/img/', re.sub(r"\]\(([^)\s]+)\)", root, page_section("docs/DETAILS.md")))


def readme_and_details() -> str:
    return (ROOT / "README.md").read_text(encoding="utf-8") + "\n" + details_text()


def section(name: str) -> str:
    """One former document inside the full text, between its <!-- doc:name --> markers, with its links written as seen from the root."""
    text = details_text()
    start, end = f"<!-- doc:{name} -->", f"<!-- /doc:{name} -->"
    return text.split(start, 1)[1].split(end, 1)[0].strip("\n") + "\n" if start in text and end in text else ""
