"""Round A8, guard G6: every finding fixed in rounds A7 and A8 has a ledger entry, and each entry names a test that exists and is not skipped."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Entries of the regression ledger, one per fixed finding.
LEDGER = json.loads((ROOT / "tests" / "regression_ledger.json").read_text(encoding="utf-8"))["entries"]
# Text that must never appear in a ledger entry: a date, the word audit, owner or an at sign.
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


# The only reason a test may give when it skips.
SKIP_REASON = "stored files of this preset are not on this machine"
# Source of the live smoke script, which must cover every skipped test.
SMOKE = (ROOT / "backend" / "scripts" / "live_smoke.py").read_text(encoding="utf-8")


def _body(lines: list[str], i: int) -> str:
    """The test function that starts at line i (up to the next line at column 0 that is not a decorator)."""
    j = i + 1
    while j < len(lines) and (not lines[j] or lines[j][0] in " \t)"):
        j += 1
    return "\n".join(lines[i:j])


def test_a_test_may_skip_only_when_the_stored_cutouts_are_absent_and_a_live_smoke_check_covers_it():
    """Round A8b: a python test of the ledger that skips in its body must (a) skip with the one reason "stored files of this preset are not on this machine",
    (b) say in the ledger which live_smoke check covers it ("skips_without_cutouts"), and (c) that check must exist in live_smoke.py. Any other skip fails."""
    for e in LEDGER:
        for t in e["tests"]:
            f = ROOT / t["file"]
            if f.suffix != ".py":
                assert "skips_without_cutouts" not in t, f"{e['id']}: only python tests can skip without cutouts"
                continue
            lines = f.read_text(encoding="utf-8").splitlines()
            for i, ln in enumerate(lines):
                if t["name"] not in ln or "def test_" not in ln:
                    continue
                body = _body(lines, i)
                skips = re.findall(r"pytest\.skip\(\s*([^)]*)\)|skipif|mark\.skip|xfail", body)
                if "skips_without_cutouts" in t:
                    assert SKIP_REASON in body, f"{e['id']}: {t['name']!r} is marked as skipping without cutouts but has no skip with the reason {SKIP_REASON!r}"
                    assert t["skips_without_cutouts"] in SMOKE, f"{e['id']}: live_smoke has no check named {t['skips_without_cutouts']!r}"
                else:
                    assert not skips, f"{e['id']}: {t['name']!r} skips for a reason the ledger does not allow"


def test_the_wise_entry_says_refused_with_reason():
    wise = next(e for e in LEDGER if e["id"] == "a8-wise-refused-with-reason")
    assert "refused" in wise["description"].lower() and "reason" in wise["description"].lower()
