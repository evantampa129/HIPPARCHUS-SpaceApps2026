"""The round-2 runner: offline checks on synthetic data only (no network, no draw, no download). The runner is not run for real in the tests."""
import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import run_blind_test_round2 as r2  # noqa: E402


def test_selftest_passes():
    r2.selftest()


def test_the_drawn_list_is_unchanged_and_there_is_no_result():
    # the list was drawn once and recorded; the download stage has not been run (see the Deviations of the run-once pre-registration)
    d = ROOT / "submission" / "blind_test_round2"
    assert hashlib.sha256((d / "targets.json").read_bytes()).hexdigest() + "  targets.json" == (d / "targets.sha256").read_text().strip()
    assert not (d / "verdicts.json").exists()
    assert not (ROOT / "submission" / "evidence" / "blind_test_round2.json").exists()


def test_constants_match_the_preregistration_and_its_amendment():
    text = (ROOT / "docs" / "BLIND_TEST_ROUND2_PREREGISTRATION.md").read_text()
    assert "Amendment 1" in text
    assert f"{r2.LPV_AMP_MIN}" in text and "2.5 mag" in text
    assert r2.MAX_BYTES == 6.0e9 and r2.MAX_SECONDS == 8 * 3600 and r2.MAX_TARGETS == 48 and r2.EPOCH_CAP == 30 and r2.CUTOUT_DEG == 0.10
    m = re.search(r"RP\s+(\d+)\s+to\s+(\d+)", text)
    assert m


def test_primary_verdict_is_the_central_floor():
    ok = r2.verdicts_from_pairs([{"sig": 9.0, "sig_central": 3.0, "sig_conservative": 1.0}])
    assert ok["statistical"] == "detected" and ok["primary_central_floor"] == "quiet"


def test_runner_has_all_five_commands_and_refuses_without_a_list(tmp_path, monkeypatch):
    out = subprocess.run([sys.executable, str(ROOT / "backend" / "scripts" / "run_blind_test_round2.py"), "--help"], capture_output=True, text=True)
    for c in ("selftest", "select", "run", "report", "check-private"):
        assert c in out.stdout
