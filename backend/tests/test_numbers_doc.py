"""docs/NUMBERS.md is generated from the evidence and the real public files; it must not drift."""
import importlib.util
from pathlib import Path
from removed_docs import needs  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


# Load the numbers-document generator script as a module.
def _gen():
    spec = importlib.util.spec_from_file_location("make_numbers_md", ROOT / "backend" / "scripts" / "make_numbers_md.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@needs("docs/NUMBERS.txt")
def test_numbers_doc_is_current():
    m = _gen()
    assert (ROOT / "docs" / "NUMBERS.txt").read_text() == m.build(), "run: python backend/scripts/make_numbers_md.py"


@needs("docs/NUMBERS.txt")
def test_every_headline_number_is_quoted_somewhere_public():
    text = (ROOT / "docs" / "NUMBERS.txt").read_text()
    for needle in ("| rw_aur.flux_ratio | 2.56 |", "| rw_aur.formal_sigma | 175 |", "| floor.central | 2.3% |", "| floor.conservative | 10.0% |"):
        row = next(line for line in text.splitlines() if line.startswith(needle))
        assert "README" in row and "Judge Mode" in row, row


def test_retired_floor_is_not_used_as_a_current_value():
    """README and Judge Mode may name the retired 12.5% floor as history; the app text and the verdicts must not carry it."""
    for f in ("frontend/src/App.tsx", "frontend/src/homeCases.json", "submission/evidence/target_verdicts.json"):
        assert "12.5%" not in (ROOT / f).read_text(), f
