"""POST /cancel/<id>: the visitor stops their own running live analysis; it stops at the next safe point, stores nothing and frees the slot."""
import threading
import time

from fastapi.testclient import TestClient
from hipparchus import api, progress

client = TestClient(api.app)
PID = "0123456789abcdef"


def _fresh(monkeypatch):
    monkeypatch.setattr(api, "_RESULTS", {})
    monkeypatch.setattr(api, "_IN_FLIGHT", {})
    monkeypatch.setattr(api, "_JOB_KEY", {})
    monkeypatch.setattr(api, "_WAITERS", {})
    monkeypatch.setattr(progress, "_ENTRIES", {})


def _slow_analyze(started: threading.Event, wrote: list):
    """A stand-in for the pipeline: it finishes one cutout at a time (each one counts, as the real download loop does) until the tracker stops it."""
    def fake(ra, dec, detector, limit, *, progress=None, **kw):
        progress.stage("download", n=100)
        started.set()
        for i in range(100):
            time.sleep(0.02)
            wrote.append(i)          # one whole cutout is written (atomically in the real code) before the next safe point
            progress.bump("downloaded")
        return {"archive_status": "live", "failed_downloads": []}
    return fake


def test_cancel_of_a_running_job_stops_it_stores_nothing_and_frees_the_slot(monkeypatch, tmp_path):
    _fresh(monkeypatch)
    started, wrote = threading.Event(), []
    monkeypatch.setattr(api, "analyze", _slow_analyze(started, wrote))
    out = {}
    t = threading.Thread(target=lambda: out.update(r=client.get("/analyze", params={"ra": 10, "dec": 20, "detector": "SPHEREx-D1", "progress_id": PID})))
    t.start()
    assert started.wait(5)
    r = client.post(f"/cancel/{PID}")
    assert r.status_code == 200 and r.json() == {"status": "cancelled"}
    t.join(10)
    assert out["r"].status_code == 409 and out["r"].json().get("code", out["r"].json().get("detail")) is not None
    assert len(wrote) < 100, "the run stopped before it had finished all its work"
    assert progress.read(PID)["stage"] == "cancelled"
    assert api._RESULTS == {}, "nothing was stored for the cancelled run"
    assert api._IN_FLIGHT == {} and api._JOB_KEY == {}, "the slot is free again"
    assert not list(tmp_path.rglob("*.tmp"))


def test_cancel_of_an_unknown_id_says_unknown(monkeypatch):
    _fresh(monkeypatch)
    assert client.post("/cancel/deadbeef00").json() == {"status": "unknown"}
    assert client.post("/cancel/zz").status_code == 422


def test_cancel_of_a_finished_job_changes_nothing(monkeypatch):
    _fresh(monkeypatch)
    progress.update(PID, stage="done")
    assert client.post(f"/cancel/{PID}").json() == {"status": "already_finished"}
    assert progress.read(PID)["stage"] == "done"


def test_a_run_shared_with_another_visitor_is_not_stopped(monkeypatch):
    _fresh(monkeypatch)
    key = (1.0, 2.0, "SPHEREx-D1", None, "wcs")
    monkeypatch.setitem(api._JOB_KEY, PID, key)
    monkeypatch.setitem(api._WAITERS, key, 1)
    progress.update(PID, stage="download")
    assert client.post(f"/cancel/{PID}").json() == {"status": "shared"}
    assert "_cancel" not in progress._ENTRIES[PID]


def test_no_partial_cache_file_is_left_by_an_interrupted_write(tmp_path):
    """The cache writer publishes a file only after all of it is written, so a stop between two cutouts leaves no half file."""
    from hipparchus.cache_io import atomic_write

    class Boom(Exception):
        pass
    try:
        atomic_write(tmp_path / "a.fits", None)   # raises while writing: not bytes
    except Exception:
        pass
    assert list(tmp_path.iterdir()) == []
