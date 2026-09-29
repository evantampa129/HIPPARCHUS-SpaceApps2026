"""Protected original file names: none of them may disappear (owner rule 2026-12-09)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _paths():
    lines = (ROOT / "docs" / "ORIGINAL_FILES.txt").read_text().splitlines()
    return [ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")]


def test_list_is_not_empty():
    assert len(_paths()) >= 70


def test_every_protected_original_file_exists():
    missing = [p for p in _paths() if not (ROOT / p).is_file()]
    assert not missing, f"protected original files missing: {missing}"
