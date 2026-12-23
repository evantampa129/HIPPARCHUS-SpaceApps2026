"""The README stays short, links to the full text, and keeps the sections a reader and old links need."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_the_readme_is_short_and_links_to_the_full_text():
    s = (ROOT / "README.md").read_text()
    assert 1400 <= len(s.split()) <= 1600 and "](docs/DETAILS.md)" in s
    for h in ("## Planet X and SPHEREx: what this tool answers", "## Known limits", "## Reproduce the results", "## What was submitted and what came later",
              "## Data, credits and AI use", "### Use of AI"):
        assert f"\n{h}\n" in s, h
    full = (ROOT / "docs" / "DETAILS.md").read_text()
    for name in re.findall(r"submission/evidence/[a-z0-9_-]+\.json", s):
        assert name in full or (ROOT / name).is_file(), name
