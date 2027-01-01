"""summarise_feedback.py on a SYNTHETIC fixture (never used for public numbers)."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Synthetic feedback table used as input.
FIX = ROOT / "backend" / "tests" / "fixtures" / "feedback_synthetic.csv"
# The script under test.
SCRIPT = ROOT / "backend" / "scripts" / "summarise_feedback.py"


# Run the summary script on the fixture and return the finished process and the output path.
def _run(tmp_path, *extra):
    out = tmp_path / "f.md"
    r = subprocess.run([sys.executable, str(SCRIPT), str(FIX), "--out", str(out), *extra], capture_output=True, text=True)
    return r, out


def test_fixture_rows_are_all_labelled_synthetic():
    lines = FIX.read_text().splitlines()[1:]
    assert lines and all(ln.startswith("SYNTHETIC") for ln in lines)


def test_counts_medians_and_n(tmp_path):
    r, out = _run(tmp_path)
    assert r.returncode == 0, r.stderr
    t = out.read_text()
    assert t.startswith("**SYNTHETIC TEST DATA")
    assert "Answers received: **4**" in t
    assert "| Q3. Could tell without help whether RW Aurigae changed | 4 | 3.5 |" in t
    assert "| Q7. Trust in what the app says about its own limits | 4 | 3.5 |" in t


def test_quotes_only_from_consenting_respondents_and_no_personal_data(tmp_path):
    _, out = _run(tmp_path)
    t = out.read_text()
    assert "Explain refusals earlier" in t and "— a student" in t
    assert "— Test Person" in t
    assert "Make the trust map readable on a phone" not in t  # said no
    assert "@" not in t and "fake@example.org" not in t


def test_criticism_and_praise_both_counted(tmp_path):
    _, out = _run(tmp_path)
    t = out.read_text()
    assert "- too strong a claim: 1" in t and "- clear or helpful: " in t
    assert "- unclear wording or jargon: " in t


def test_synthetic_input_is_refused_for_the_public_file(tmp_path):
    r = subprocess.run([sys.executable, str(SCRIPT), str(FIX)], capture_output=True, text=True)
    assert r.returncode == 2
    assert not (ROOT / "docs" / "FEEDBACK.md").exists()
