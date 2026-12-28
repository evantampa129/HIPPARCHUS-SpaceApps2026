"""Round A8, guard G5 (files): README.md, docs/DETAILS.md, its API section, the text of the built Judge Mode page and the stored check rows of the stored results equal their golden files under tests/golden/.

A golden file is changed only in a commit whose message contains "RULE CHANGE: golden <file> — <why>", only for text an item of the current round changed on purpose.
Set HIPPARCHUS_GOLDEN_WRITE=1 to record. No value is masked here: nothing in these files is volatile."""
from __future__ import annotations

import difflib
import html
import os
import re
from pathlib import Path

import pytest
from public_docs import section
from removed_docs import needs  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
GOLD = ROOT / "tests" / "golden"


# The visible text of the Judge Mode page, one non-empty line per row.
def _judge_text() -> str:
    t = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    t = re.sub(r"<(script|style)\b.*?</\1>", "", t, flags=re.S | re.I)
    t = re.sub(r"<[^>]+>", "\n", t)
    return "\n".join(ln.strip() for ln in html.unescape(t).splitlines() if ln.strip()) + "\n"


# The check rows of the stored result of a target as text, or None when the stored cutouts are not present.
def _checks_text(target: str) -> str:
    from fastapi.testclient import TestClient

    from hipparchus import api

    c = TestClient(api.app)
    j = c.get(f"/explore/stored_preset/{target}/analysis").json()
    if "analysis_id" not in j:   # without the stored cutouts (CI: data/cache is not in git) the stored route answers without an analysis
        return None
    rows = c.get(f"/analysis/{j['analysis_id']}/checks").json()["rows"]
    return "".join(f"{r['id']} | {r['title']} | {r['state']} | {r['value']} | {r['why']}\n" for r in rows)


# Compare text with its golden file, or rewrite the golden file when the write switch is set.
def _compare(name: str, now: str) -> None:
    f = GOLD / name
    if os.environ.get("HIPPARCHUS_GOLDEN_WRITE") == "1":
        GOLD.mkdir(parents=True, exist_ok=True)
        f.write_text(now, encoding="utf-8")
        return
    assert f.is_file(), f"golden file {name} is missing"
    want = f.read_text(encoding="utf-8")
    if want != now:
        d = "\n".join(list(difflib.unified_diff(want.splitlines(), now.splitlines(), f"golden/{name}", "now", lineterm="", n=1))[:60])
        pytest.fail(f"{name} differs from its golden file (a change needs a commit that says RULE CHANGE: golden {name}):\n{d}")


@needs("tests/golden/README.txt")
def test_readme_matches_golden():
    _compare("README.txt", (ROOT / "README.md").read_text(encoding="utf-8"))


@needs("docs/DETAILS.md")
def test_details_page_matches_golden():
    _compare("DETAILS.txt", (ROOT / "docs" / "DETAILS.md").read_text(encoding="utf-8"))


@needs("docs/DETAILS.md")
def test_api_page_matches_golden():
    _compare("API.txt", section("api"))


def test_judge_mode_text_matches_golden():
    _compare("judge_mode.txt", _judge_text())


@pytest.mark.parametrize("target", ["rw_aur", "barnard", "wise0855"])
def test_stored_check_rows_match_golden(target):
    now = _checks_text(target)
    if now is None:   # CI has no stored cutouts: covered live by live_smoke (see tests/regression_ledger.json)
        pytest.skip("stored files of this preset are not on this machine")
    _compare(f"checks_{target}.txt", now)


@pytest.mark.parametrize("target", ["rw_aur", "barnard", "wise0855"])
def test_the_golden_check_rows_are_in_git_and_name_a_state_for_every_row(target):
    """Runs everywhere (also without the stored cutouts): the golden file exists and each of its rows is 'id | title | state | value | why' with a known state."""
    rows = [ln for ln in (GOLD / f"checks_{target}.txt").read_text(encoding="utf-8").splitlines() if ln]
    assert len(rows) >= 5
    for ln in rows:
        parts = ln.split(" | ")
        assert len(parts) >= 5 and parts[2] in {"passed", "refused", "caution", "na"}, ln
