"""API tests that need no network: they use the cached manifests and fixtures."""

from concurrent.futures import Future, ThreadPoolExecutor
from threading import Event

from fastapi.testclient import TestClient
from hipparchus import api

client = TestClient(api.app)


def test_targets_are_labelled():
    t = client.get("/targets").json()
    assert {x["id"] for x in t} >= {"rw_aur", "barnard"}
    assert all("why" in x for x in t)


def test_bad_coordinates_are_rejected():
    assert client.get("/observations", params={"ra": 400, "dec": 0}).status_code == 422
    assert client.get("/analyze", params={"ra": 10, "dec": 0, "detector": "D9"}).status_code == 422


def test_public_strips_arrays_and_nan():
    import numpy as np
    out = api._public({"a": 1, "_arrays": [1], "x": float("nan"), "y": np.float64(2.5),
                       "z": [np.float32("nan"), np.float64("inf"), np.int32(3), np.bool_(True)]})
    assert out == {"a": 1, "x": None, "y": 2.5, "z": [None, None, 3, True]}


def test_unknown_analysis_is_404():
    assert client.get("/analysis/nope/evidence.json").status_code == 404


PARAMS = {"ra": 20, "dec": 30, "detector": "SPHEREx-D1"}


# Minimal analysis result used by the expiry tests.
def _result(status="live", failures=()):
    return {"archive_status": status, "comparisons": [], "null_tests": [], "failed_downloads": list(failures)}


def test_incomplete_analysis_expires(monkeypatch):
    clock = [0]
    results = iter([_result("partial", ["timed out"]), _result()])
    monkeypatch.setattr(api, "_RESULTS", {})
    monkeypatch.setattr(api, "time", type("Clock", (), {"monotonic": lambda: clock[0]}))
    monkeypatch.setattr(api, "analyze", lambda *a, **kw: next(results))
    original = client.get("/analyze", params=PARAMS).json()
    assert original["archive_status"] == "partial"
    clock[0] = api._INCOMPLETE_TTL - 1
    assert client.get("/analyze", params=PARAMS).json()["archive_status"] == "partial"
    clock[0] = api._INCOMPLETE_TTL
    refreshed = client.get("/analyze", params=PARAMS).json()
    assert refreshed["archive_status"] == "live"
    assert refreshed["analysis_id"] != original["analysis_id"]
    assert client.get(f"/analysis/{original['analysis_id']}/evidence.json").json()["archive_status"] == "partial"


def test_concurrent_analyses_share_the_same_job(monkeypatch):
    queued = Event()
    finish = Event()
    started = Event()
    calls = []

    # Future that signals when the test thread starts waiting on its result.
    class TrackedFuture(Future):
        def result(self, timeout=None):
            queued.set()
            return super().result(timeout)

    # Stand-in analysis that records its call, then waits until the test lets it finish.
    def analyze(*args, **kwargs):
        calls.append(args)
        started.set()
        assert finish.wait(5)
        return _result()

    monkeypatch.setattr(api, "_RESULTS", {})
    monkeypatch.setattr(api, "Future", TrackedFuture)
    monkeypatch.setattr(api, "analyze", analyze)
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(client.get, "/analyze", params=PARAMS)
        assert started.wait(5)
        second = pool.submit(client.get, "/analyze", params=PARAMS)
        try:
            assert queued.wait(5)
        finally:
            finish.set()
        assert first.result().json() == second.result().json()
    assert len(calls) == 1
