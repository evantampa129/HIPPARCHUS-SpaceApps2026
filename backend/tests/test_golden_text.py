"""Round A8, guard G5 (files): README.md, docs/API.md, the text of the built Judge Mode page and the stored check rows of the stored results equal their golden files under tests/golden/.

A golden file is changed only in a commit whose message contains "RULE CHANGE: golden <file> — <why>", only for text an item of the current round changed on purpose.
Set HIPPARCHUS_GOLDEN_WRITE=1 to record. No value is masked here: nothing in these files is volatile."""
from __future__ import annotations

import difflib
import html
import os
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GOLD = ROOT / "tests" / "golden"


def _judge_text() -> str:
    t = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    t = re.sub(r"<(script|style)\b.*?</\1>", "", t, flags=re.S | re.I)
    t = re.sub(r"<[^>]+>", "\n", t)
    return "\n".join(ln.strip() for ln in html.unescape(t).splitlines() if ln.strip()) + "\n"


def _checks_text(target: str) -> str:
    from fastapi.testclient import TestClient

    from hipparchus import api

    c = TestClient(api.app)
    j = c.get(f"/explore/stored_preset/{target}/analysis").json()
    rows = c.get(f"/analysis/{j['analysis_id']}/checks").json()["rows"]
    return "".join(f"{r['id']} | {r['title']} | {r['state']} | {r['value']} | {r['why']}\n" for r in rows)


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


def test_readme_matches_golden():
    _compare("README.md", (ROOT / "README.md").read_text(encoding="utf-8"))


def test_api_page_matches_golden():
    _compare("API.md", (ROOT / "docs" / "API.md").read_text(encoding="utf-8"))


def test_judge_mode_text_matches_golden():
    _compare("judge_mode.txt", _judge_text())


@pytest.mark.parametrize("target", ["rw_aur", "barnard", "wise0855"])
def test_stored_check_rows_match_golden(target):
    _compare(f"checks_{target}.txt", _checks_text(target))
