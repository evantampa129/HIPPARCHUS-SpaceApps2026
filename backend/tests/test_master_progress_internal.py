"""Checks of the REAL internal progress tracker (docs/research/HIPPARCHUS_MASTER_PROGRESS.*), which is local-only and not part of the public repository.

In a clean clone these tests are skipped with an explicit reason; the logic they rely on is tested in test_master_progress.py on a public fixture.
Set HIPPARCHUS_REQUIRE_INTERNAL=1 on a machine that is meant to hold the internal files: a missing file then FAILS instead of skipping, so coverage
cannot disappear silently."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "backend" / "scripts" / "render_master_progress.py"
JSON_FILE = ROOT / "docs" / "research" / "HIPPARCHUS_MASTER_PROGRESS.json"
REQUIRE = os.environ.get("HIPPARCHUS_REQUIRE_INTERNAL", "").strip().lower() in {"1", "true", "yes", "on"}

if not JSON_FILE.is_file():
    if REQUIRE:
        pytest.fail(f"HIPPARCHUS_REQUIRE_INTERNAL is set but {JSON_FILE} is missing", pytrace=False)
    pytest.skip("internal local-only progress tracker (docs/research) is not present: expected in a clean clone", allow_module_level=True)


def test_progress_json_is_valid_and_the_markdown_is_rendered_from_it():
    r = subprocess.run([sys.executable, str(SCRIPT), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_no_task_claims_more_than_its_evidence_and_blocked_work_stays_blocked():
    doc = json.loads(JSON_FILE.read_text())
    by = {t["id"]: t for t in doc["tasks"]}
    for t in doc["tasks"]:
        if t["status"] == "DONE":
            assert t["evidence"], t["id"]
            assert all(by[d]["status"] == "DONE" for d in t["depends_on"]), f"{t['id']} is DONE before its dependencies"
    for k in ("D", "E", "F"):
        assert by[k]["status"] == "BLOCKED", f"{k} needs an approval boundary and must not be marked as progressed"
    assert "%" not in JSON_FILE.read_text().replace("%2e", ""), "no completion percentages"
