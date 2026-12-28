"""The README and the full text it links to (docs/DETAILS.md), for checks on what the project says in public."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def details_text() -> str:
    """docs/DETAILS.md with its relative links written as seen from the root of the repository, as they were when the text was part of the README."""
    def root(m):
        u = m.group(1)
        if re.match(r"(https?:|mailto:|#)", u):
            return m.group(0)
        return "](" + (u[3:] if u.startswith("../") else "docs/" + u) + ")"

    if not (ROOT / "docs" / "DETAILS.md").exists():   # removed from the repository; only the README is left
        return ""
    return re.sub(r'src="img/', 'src="docs/img/', re.sub(r"\]\(([^)\s]+)\)", root, (ROOT / "docs" / "DETAILS.md").read_text(encoding="utf-8")))


def readme_and_details() -> str:
    return (ROOT / "README.md").read_text(encoding="utf-8") + "\n" + details_text()


def section(name: str) -> str:
    """One former document inside docs/DETAILS.md, between its <!-- doc:name --> markers, with its links written as seen from the root."""
    text = details_text()
    start, end = f"<!-- doc:{name} -->", f"<!-- /doc:{name} -->"
    return text.split(start, 1)[1].split(end, 1)[0].strip("\n") + "\n" if start in text and end in text else ""
