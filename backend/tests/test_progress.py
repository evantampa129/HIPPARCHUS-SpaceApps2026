"""Live progress of /analyze: stages, counts, bounded registry, and no change to the result."""
from fastapi.testclient import TestClient
from hipparchus import api, pipeline, progress

client = TestClient(api.app)
PID = "0123456789abcdef"


def test_ids_are_validated_and_unknown_ids_answer_unknown():
    assert not progress.valid_id("../x") and not progress.valid_id("") and not progress.valid_id("g" * 12) and not progress.valid_id("a" * 40)
    assert client.get("/progress/..%2fx").status_code in (404, 422)
    assert client.get("/progress/zz").status_code == 422
    assert client.get("/progress/deadbeef00").json()["stage"] == "unknown"


def test_registry_is_bounded_and_forgets_old_ids(monkeypatch):
    monkeypatch.setattr(progress, "_ENTRIES", {})
    for i in range(progress.MAX_ENTRIES + 20):
        progress.update(f"{i:016x}", stage="download")
    assert len(progress._ENTRIES) == progress.MAX_ENTRIES
    clock = [1000.0]
    monkeypatch.setattr(progress.time, "monotonic", lambda: clock[0])
    progress.update("a" * 16, stage="pairs")
    clock[0] += progress.TTL + 1
    progress.update("b" * 16, stage="archive")
    assert progress.read("a" * 16)["stage"] == "unknown"


def test_pipeline_reports_archive_download_checks_and_pairs(monkeypatch):
    monkeypatch.setattr(progress, "_ENTRIES", {})
    seen = []
    tracker = progress.Tracker(PID)
    real_stage = tracker.stage
    tracker.stage = lambda name, **kw: (seen.append(name), real_stage(name, **kw))[1]
    obs = [{"obs_id": f"o{i}", "detector": "SPHEREx-D1", "access_url": f"u{i}"} for i in range(5)]
    out = pipeline.analyze(1.0, 2.0, "SPHEREx-D1", query_archive=lambda ra, dec: {"observations": obs, "archive_status": "live"},
                           fetch_cutout=lambda *a: (_ for _ in ()).throw(OSError("no network in this test")), progress=tracker)
    assert seen[:2] == ["archive", "download"]
    st = progress.read(PID)
    assert st["n"] == 5 and st["downloaded"] == 5 and st["checked"] == 5   # failures still count, so the bar reaches its end
    assert out["n_epochs"] == 0 and len(out["failed_downloads"]) == 5


def test_analyze_endpoint_passes_a_tracker_only_when_asked(monkeypatch):
    monkeypatch.setattr(api, "_RESULTS", {})
    monkeypatch.setattr(progress, "_ENTRIES", {})
    got = {}

    # Stand-in analysis that records its arguments and reports one progress stage.
    def fake(*a, **kw):
        got.update(kw)
        kw["progress"].stage("pairs", pairs_done=3, pairs_total=10) if "progress" in kw else None
        return {"archive_status": "live", "comparisons": [], "null_tests": [], "failed_downloads": []}
    monkeypatch.setattr(api, "analyze", fake)
    base = {"ra": 20, "dec": 30, "detector": "SPHEREx-D1"}
    client.get("/analyze", params=base)
    assert "progress" not in got
    monkeypatch.setattr(api, "_RESULTS", {})
    client.get("/analyze", params={**base, "progress_id": PID})
    assert "progress" in got
    assert progress.read(PID)["stage"] == "done" and progress.read(PID)["pairs_total"] == 10
    assert client.get("/analyze", params={**base, "progress_id": "not hex!"}).status_code == 422
