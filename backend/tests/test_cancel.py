"""POST /cancel/<id>: the visitor stops their own running live analysis; it stops at the next safe point, stores nothing and frees the slot."""
import threading
import time

from fastapi.testclient import TestClient
from hipparchus import api, progress

client = TestClient(api.app)
PID = "0123456789abcdef"


# Reset the API's result and job tables for one test.
def _fresh(monkeypatch):
    monkeypatch.setattr(api, "_RESULTS", {})
    monkeypatch.setattr(api, "_IN_FLIGHT", {})
    monkeypatch.setattr(api, "_JOB_KEY", {})
    monkeypatch.setattr(api, "_WAITERS", {})
    monkeypatch.setattr(progress, "_ENTRIES", {})


def _slow_analyze(started: threading.Event, wrote: list):
    """A stand-in for the pipeline: it finishes one cutout at a time (each one counts, as the real download loop does) until the tracker stops it."""
    # Slow stand-in analysis that reports download progress until it is cancelled.
    def fake(ra, dec, detector, limit, *, progress=None, **kw):
        progress.stage("download", n=100)
        started.set()
        for i in range(100):
            time.sleep(0.02)
            wrote.append(i)          # one whole cutout is written (atomically in the real code) before the next safe point
            progress.bump("downloaded")
        return {"archive_status": "live", "failed_downloads": []}
    return fake


def test_cancel_of_a_running_job_stops_it_stores_nothing_and_frees_the_slot(monkeypatch):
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


# Fake HTTP response that returns its body in two halves.
class _FakeResponse:
    """What httpx.stream gives the real cutout downloader: a small FITS-looking body, delivered in two chunks."""
    def __init__(self, url, body):
        self.request = type("R", (), {"url": url})()
        self._body = body

    def raise_for_status(self):
        return None

    def iter_bytes(self):
        half = len(self._body) // 2
        yield self._body[:half]
        yield self._body[half:]


# Fake stream context manager around a fake response.
class _FakeStream:
    def __init__(self, url, body):
        self._r = _FakeResponse(url, body)

    def __enter__(self):
        return self._r

    def __exit__(self, *a):
        return False


def test_a_cancelled_run_that_was_writing_cutouts_leaves_no_partial_file_and_no_entry_for_the_rest(monkeypatch, tmp_path):
    """REAL check (round A4, item 14): the run uses the real cutout downloader and its atomic cache writer, into a temporary cache directory.
    After the cancel, the directory holds no temporary or half-written file, every file that is there is whole and matches its recorded checksum,
    and nothing exists for the cutouts the run never reached."""
    import hashlib
    import json

    from hipparchus import cutouts

    _fresh(monkeypatch)
    body = b"SIMPLE  =                    T" + b"x" * 4000
    monkeypatch.setattr(cutouts.httpx, "stream", lambda method, url, **kw: _FakeStream(url, body))
    monkeypatch.setattr(cutouts, "DOWNLOAD_GATE", None)
    started, done = threading.Event(), []

    # Stand-in analysis that downloads through the real cutout writer so the cache can be checked after a cancel.
    def fake(ra, dec, detector, limit, *, progress=None, **kw):
        progress.stage("download", n=100)
        started.set()
        for i in range(100):
            cutouts.fetch(f"https://irsa.example/cutout/{i}.fits", ra, dec, offline=False, cache_dir=tmp_path)   # the real writer: temporary file, then rename
            done.append(i)
            time.sleep(0.01)
            progress.bump("downloaded")                                                                        # the safe point
        return {"archive_status": "live", "failed_downloads": []}

    monkeypatch.setattr(api, "analyze", fake)
    out = {}
    t = threading.Thread(target=lambda: out.update(r=client.get("/analyze", params={"ra": 10, "dec": 20, "detector": "SPHEREx-D1", "progress_id": PID})))
    t.start()
    assert started.wait(5)
    while len(done) < 3:
        time.sleep(0.01)
    assert client.post(f"/cancel/{PID}").json() == {"status": "cancelled"}
    t.join(10)
    assert not t.is_alive() and out["r"].status_code == 409

    files = sorted(tmp_path.iterdir())
    assert not [f for f in files if f.name.endswith(".tmp") or f.name.startswith(".")], f"a temporary or partial file remains: {[f.name for f in files]}"
    fits = [f for f in files if f.suffix == ".fits"]
    assert 3 <= len(fits) < 100, "the run wrote some whole cutouts and was stopped before the rest"
    assert len(fits) >= len(done) - 1 and len(fits) <= len(done), "no cutout exists that the run did not finish"
    for f in fits:
        meta = json.loads(f.with_suffix(".json").read_text())
        assert f.read_bytes() == body and hashlib.sha256(f.read_bytes()).hexdigest() == meta["sha256"], f"{f.name} is not whole"
    assert len(list(tmp_path.glob("*.json"))) == len(fits), "every cutout has its checksum record, and no record exists without its cutout"
    assert api._RESULTS == {} and api._IN_FLIGHT == {}, "no cache entry exists for the cancelled run"
