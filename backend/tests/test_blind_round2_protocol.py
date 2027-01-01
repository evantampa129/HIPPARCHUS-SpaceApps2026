"""The run-once protocol of docs/PREREGISTRATION_BLIND_TEST_FINAL.md: no retry, no class label in the verdicts, hashes pinned first. Synthetic data only."""
import inspect
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_blind_test_round2 as r2  # noqa: E402
from removed_docs import sha256_of  # noqa: E402


def test_run_log_pins_the_three_scripts_and_both_preregistrations(monkeypatch):
    real = r2.bt.sha256_file
    # The two registrations are no longer in the repository; their recorded SHA-256 stands in for the file.
    monkeypatch.setattr(r2.bt, "sha256_file", lambda p: real(p) if p.exists() else sha256_of(f"docs/{p.name}"))
    assert sorted(r2.pinned_hashes()) == sorted(["run_blind_test_round2.py", "run_blind_test.py", "run_benchmark.py",
                                                 "BLIND_TEST_ROUND2_PREREGISTRATION.txt", "PREREGISTRATION_BLIND_TEST_FINAL.txt"])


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


def test_a_query_the_archive_cuts_off_is_asked_in_slices_with_the_same_rows(monkeypatch):
    ids = [5, 2 ** 55, 2 ** 60, 2 ** 61 + 3]

    def fake(q, retries=4):
        parts = re.findall(r"g\.source_id >= (\d+) AND g\.source_id < (\d+)", q)
        lo, hi = map(int, parts[-1]) if parts else (0, r2.SOURCE_ID_END)
        if hi - lo > 2 ** 60:
            raise RuntimeError("HTTP 408")
        return [{"source_id": str(i)} for i in ids if lo <= i < hi], "x"

    monkeypatch.setattr(r2, "_sync_tap", fake)
    q = r2.adql_variables("vari_yso", "amplitude_g", 0.5)
    rows, sha = r2.tap(q)
    assert [int(r["source_id"]) for r in rows] == ids and len(sha) == 64
    one = r2.sliced(q, 0, 10)
    assert one.replace(" AND g.source_id >= 0 AND g.source_id < 10 AND v.source_id >= 0 AND v.source_id < 10", "") == q
