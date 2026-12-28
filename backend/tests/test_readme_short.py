"""The README stays short, links to the full text, and keeps the sections a reader and old links need."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_the_readme_is_short_and_keeps_its_sections():
    s = (ROOT / "README.md").read_text()
    assert len(s.split()) <= 2050
    for h in ("## Planet X and SPHEREx: what this tool answers", "## Known limits", "## Reproduce the results", "## What was submitted and what came later",
              "## Data, credits and AI use", "### Use of AI"):
        assert f"\n{h}\n" in s, h
    for name in re.findall(r"submission/evidence/[a-z0-9_-]+\.json", s):
        assert (ROOT / name).is_file(), name
