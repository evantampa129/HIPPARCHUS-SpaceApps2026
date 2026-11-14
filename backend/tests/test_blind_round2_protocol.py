"""The run-once protocol of docs/PREREGISTRATION_BLIND_TEST_FINAL.md: no retry, no class label in the verdicts, hashes pinned first. Synthetic data only."""
import inspect
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_blind_test_round2 as r2  # noqa: E402


def test_run_log_pins_the_three_scripts_and_both_preregistrations():
    assert sorted(r2.pinned_hashes()) == sorted(["run_blind_test_round2.py", "run_blind_test.py", "run_benchmark.py",
                                                 "BLIND_TEST_ROUND2_PREREGISTRATION.md", "PREREGISTRATION_BLIND_TEST_FINAL.md"])


def test_a_target_cut_off_mid_measurement_is_blocked_and_never_measured_again(tmp_path, monkeypatch):
    monkeypatch.setattr(r2, "CACHE", tmp_path)
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "gaia_7.started").write_text("x")
    r = r2.measure({"gaia_source_id": 7, "detector": "D1"}, budget=None)
    assert r["status"] == "blocked" and "class" not in r
    assert r2.measure({"gaia_source_id": 7, "detector": "D1"}, budget=None) == r


def test_measure_and_verdict_row_do_not_read_the_class():
    for f in (r2.measure, r2.verdict_row, r2.cmd_verdicts):
        assert '["class"]' not in inspect.getsource(f)


def test_the_comparison_needs_committed_verdicts(tmp_path, monkeypatch):
    monkeypatch.setattr(r2, "TARGETS", tmp_path / "targets.json")
    monkeypatch.setattr(r2, "VERDICTS", tmp_path / "verdicts.json")
    monkeypatch.setattr(r2, "CACHE", tmp_path)
    r2.TARGETS.write_text(json.dumps({"targets": []}))
    with pytest.raises(SystemExit, match="commit verdicts.json"):
        r2.cmd_report()


def test_the_long_query_goes_to_the_asynchronous_endpoint_with_the_same_text(monkeypatch):
    class R:
        def __init__(self, code=200, text="", headers=None):
            self.status_code, self.text, self.headers, self.content = code, text, headers or {}, text.encode()

    def sync_fails(q, retries=4):
        raise RuntimeError("HTTP 408")

    sent = []
    monkeypatch.setattr(r2, "_sync_tap", sync_fails)
    monkeypatch.setattr(r2.httpx, "post", lambda url, data, timeout: sent.append((url, data["QUERY"])) or R(303, headers={"location": "job"}))
    monkeypatch.setattr(r2.httpx, "get", lambda url, **kw: R(text="COMPLETED") if url.endswith("/phase") else R(text="a,b\n1,2\n"))
    rows, sha = r2.tap("SELECT 1")
    assert rows == [{"a": "1", "b": "2"}] and len(sha) == 64 and sent == [(r2.TAP_ASYNC, "SELECT 1")]
