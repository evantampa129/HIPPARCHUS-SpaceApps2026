"""Relative links and in-page anchors in the README and the docs point at something that exists (external links are checked by hand, not here)."""
import re
from pathlib import Path

from public_docs import ON_THE_PAGE, exists, read

ROOT = Path(__file__).resolve().parents[2]
FILES = [ROOT / n for n in ("README.md", "CLAIMS.md", "CHANGELOG.txt", "SUBMISSION.md", "NOTICE")] + [ROOT / "docs" / n for n in ("DETAILS.md", "EXPERIMENTS.md", "REPLICATE.md", "SKY_FILM.md")] + sorted((ROOT / "docs").glob("*.md")) + sorted((ROOT / "docs").glob("*.txt")) + sorted((ROOT / "docs" / "design").glob("*.txt"))
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")


def _name(f):
    p = f.resolve()
    return str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)


# The five documents are sections of docs/details.html; every other file is read as it is.
def _there(f):
    return exists(_name(f)) if _name(f) in ON_THE_PAGE else f.exists()


def _read(f):
    return read(_name(f)) if _name(f) in ON_THE_PAGE else f.read_text()


# All link targets a markdown or HTML page offers: heading slugs, ids and named anchors.
def _anchors(text):
    heads = {re.sub(r"[^\w\- ]", "", h.lower()).strip().replace(" ", "-") for h in re.findall(r"^#+\s+(.*)$", text, flags=re.M)}
    return heads | set(re.findall(r"\bid=\"([^\"]+)\"", text)) | set(re.findall(r"<a name=\"([^\"]+)\"", text))


def test_relative_links_and_anchors_resolve():
    bad = []
    for f in (f for f in FILES if _there(f)):
        text = _read(f)
        for u in LINK.findall(re.sub(r"```.*?```", "", text, flags=re.S)):
            if u.startswith(("http://", "https://", "mailto:")):
                continue
            path, _, frag = u.partition("#")
            target = f if not path else (f.parent / path)
            if not _there(target):
                bad.append(f"{f.relative_to(ROOT)}: {u} (no such file)")
            elif frag and target.suffix in (".md", ".txt") and frag not in _anchors(_read(target)):
                bad.append(f"{f.relative_to(ROOT)}: {u} (no such anchor)")
    assert not bad, "\n".join(bad)
