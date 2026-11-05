"""Round A8, guard G6: every finding fixed in rounds A7 and A8 has a ledger entry, and each entry names a test that exists and is not skipped."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LEDGER = json.loads((ROOT / "tests" / "regression_ledger.json").read_text(encoding="utf-8"))["entries"]
PRIVATE = re.compile(r"\b20\d\d-\d\d-\d\d\b|audit|owner|@")


def test_ledger_is_not_empty_and_ids_are_unique():
    ids = [e["id"] for e in LEDGER]
    assert len(ids) >= 25 and len(ids) == len(set(ids))


def test_no_audit_text_dates_or_names_in_the_ledger():
    for e in LEDGER:
        assert not PRIVATE.search(e["id"] + " " + e["description"]), e["id"]
        assert len(e["description"]) <= 140, e["id"]


def test_every_entry_names_an_existing_unskipped_test():
    for e in LEDGER:
        assert e["tests"], e["id"]
        for t in e["tests"]:
            f = ROOT / t["file"]
            assert f.is_file(), f"{e['id']}: {t['file']} does not exist"
            lines = f.read_text(encoding="utf-8").splitlines()
            hits = [i for i, ln in enumerate(lines) if t["name"] in ln and re.search(r"^\s*(def test_|test\(|it\(|test\.|async def test_)|^\s*test\(|^\s*  test\(", ln) or (t["name"] in ln and "def test_" in ln)]
            assert hits, f"{e['id']}: no test line contains {t['name']!r} in {t['file']}"
            for i in hits:
                window = "\n".join(lines[max(0, i - 2): i + 1])
                assert not re.search(r"skip|todo|xfail", window, re.I), f"{e['id']}: {t['name']!r} in {t['file']} is skipped"


def test_the_wise_entry_says_refused_with_reason():
    wise = next(e for e in LEDGER if e["id"] == "a8-wise-refused-with-reason")
    assert "refused" in wise["description"].lower() and "reason" in wise["description"].lower()
