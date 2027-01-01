"""The live-QA section (README and Judge Mode) lists all 14 anomalies from one source and never claims more than the report does."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import live_qa_findings as f  # noqa: E402

from public_docs import readme_and_details
from removed_docs import needs  # noqa: E402

README = readme_and_details()
JUDGE = (ROOT / "docs" / "index.html").read_text()
REPORT = (ROOT / "report" / "hipparchus_live_qa_report.tex").read_text()


def test_the_registry_has_the_fourteen_anomalies_with_the_counts_of_the_report():
    ids = [r[0] for r in f.ROWS]
    assert ids == [f"AN-{i:02d}" for i in range(1, 15)]
    sev = [r[1] for r in f.ROWS]
    assert (sev.count("high"), sev.count("medium"), sev.count("low")) == (3, 5, 6)
    assert "14 issues: 3 high, 5 medium, 6 low" in f.INTRO


@needs("docs/DETAILS.md")
def test_the_readme_block_is_exactly_the_generated_one():
    block = README.split("<!-- live-qa:start -->\n")[1].split("<!-- live-qa:end -->")[0]
    assert block == f.markdown()


def test_judge_mode_carries_every_row_and_the_title():
    assert f.TITLE in JUDGE and "id='live-qa'" in JUDGE
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", JUDGE))
    for i, *_ in f.ROWS:
        assert i in text, i


def test_the_status_says_re_checked_on_the_live_app_without_a_date_and_the_open_half_of_an_07_is_said():
    # RULE CHANGE (owner): the status says only what was checked (fixed and deployed, not seen in the later live audit), not an item-by-item live re-check (it used to say "awaiting the live re-test"); no date is written.
    for r in f.ROWS:
        assert r[4] in (f.FIXED, f.PARTLY)
        assert not re.search(r"20\d\d", r[4]) and "awaiting" not in r[4].lower()
    assert f.FIXED == "Fixed and deployed; not seen in the later live audit"
    assert any(r[0] == "AN-07" and r[4] == f.PARTLY for r in f.ROWS)
    assert not re.search(r"\b20\d\d\b", f.INTRO.replace("AETHENOVA-TR-2026-03", "")) and "None is marked verified" not in f.INTRO
    assert "nothing is marked verified until QA is repeated" in REPORT   # the report itself is a frozen document and is not changed here
