"""The challenge table (README, app source, Judge Mode): every evidence link resolves to a file, and the table is labelled a paraphrase with a link to the official page."""
import re
from pathlib import Path

from public_docs import readme_and_details
from removed_docs import needs  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
TS = (ROOT / "frontend" / "src" / "challenge.ts").read_text()
README = readme_and_details()
JUDGE = (ROOT / "docs" / "index.html").read_text()
OFFICIAL = "https://www.spaceappschallenge.org/2026/challenges/planet-x-and-spherex/"
ROWS = re.findall(r'objective: "([^"]+)",\s*feature: "([^"]+)",\s*evidence: \{ label: "([^"]+)", href: EV \+ "([^"]+)"', TS)
BLOB = "https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/"


# Return the part of the text from start up to end.
def _section(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


def test_every_row_evidence_file_exists():
    assert len(ROWS) == 6
    for _, _, label, f in ROWS:
        assert label == f and (ROOT / "submission" / "evidence" / f).is_file(), f


@needs("docs/DETAILS.md")
def test_readme_table_links_resolve():
    # RULE CHANGE: the README heading "How HIPPARCHUS helps the search for Planet X" is now upper case; only the end marker changed.
    sec = _section(README, "## How HIPPARCHUS answers the Planet X and SPHEREx challenge", "\n## How HIPPARCHUS helps")
    links = re.findall(r"\]\((submission/evidence/[^)\s]+)\)", sec)
    assert len(links) >= 6
    for l in links:
        assert (ROOT / l).is_file(), l
    for _, _, _, f in ROWS:
        assert f"submission/evidence/{f}" in links


def test_judge_mode_table_has_the_same_rows_and_links_resolve():
    sec = _section(JUDGE, "<section id='challenge'", "</section>")
    for o, f, _, _ in ROWS:
        assert o in sec and f.split(". ")[0][:40] in sec
    hrefs = re.findall(r"href='([^']+)'", sec)
    ev = [h for h in hrefs if h.startswith(BLOB)]
    assert len(ev) == 6
    for h in ev:
        assert (ROOT / h[len(BLOB):]).is_file(), h


def test_labelled_paraphrase_and_official_link_everywhere():
    assert OFFICIAL in TS and "paraphrase" in TS
    sec = _section(JUDGE, "<section id='challenge'", "</section>")
    assert "paraphrase" in sec and OFFICIAL in sec
    assert "has not found Planet X" in sec
