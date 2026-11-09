"""IRSA and Sesame fail (mocked): the answer says so in plain words, and what was already computed or resolved is kept.

No network is used: every outgoing call is replaced, and the real ones would raise.
"""
import httpx
import pytest
from fastapi.testclient import TestClient

from hipparchus import api, api_explore, archive, cutouts

RW_AUR = {"ra": 76.956, "dec": 30.401, "detector": "SPHEREx-D1"}
SESAME_OK = ('<Sesame><Target><name>X</name><Resolver name="S=Simbad"><jradeg>10.5</jradeg><jdedeg>-20.25</jdedeg></Resolver></Target></Sesame>')


# A test client with the archive switched on, run-time listings in a temporary folder, no sleeping and an empty name-resolve cache.
@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(archive, "OFFLINE", False)
    monkeypatch.setattr(archive, "RUNTIME_MANIFEST_DIR", tmp_path / "runtime")
    monkeypatch.setattr(archive.time, "sleep", lambda s: None)
    for attr in ("_d", "_data", "items", "_items", "store"):
        if isinstance(getattr(api_explore._RESOLVE_CACHE, attr, None), dict):
            getattr(api_explore._RESOLVE_CACHE, attr).clear()
    return TestClient(api.app)


# Stand-in for an HTTP call that always fails with a connection error.
def _down(*a, **k):
    raise httpx.ConnectError("mocked outage")


def test_sesame_outage_is_a_clear_message_and_a_resolved_name_is_kept(client, monkeypatch):
    monkeypatch.setattr(api_explore.httpx, "get", lambda url, **kw: httpx.Response(200, text=SESAME_OK, request=httpx.Request("GET", url)))
    first = client.get("/explore/resolve", params={"name": "Kept Star"})
    assert first.status_code == 200 and first.json()["cached"] is False

    monkeypatch.setattr(api_explore.httpx, "get", _down)
    failed = client.get("/explore/resolve", params={"name": "Another Star"})
    assert failed.status_code == 502
    detail = failed.json()["detail"]
    assert "could not be reached" in detail and "Type the RA/Dec instead" in detail

    kept = client.get("/explore/resolve", params={"name": "kept   star"})
    assert kept.status_code == 200 and kept.json()["cached"] is True and kept.json()["ra"] == first.json()["ra"]


def test_sesame_timeout_is_a_504_with_the_same_advice(client, monkeypatch):
    def slow(*a, **k):
        raise httpx.ReadTimeout("mocked timeout")
    monkeypatch.setattr(api_explore.httpx, "get", slow)
    r = client.get("/explore/resolve", params={"name": "Slow Star"})
    assert r.status_code == 504 and "timeout" in r.json()["detail"] and "Type the RA/Dec instead" in r.json()["detail"]


def test_irsa_outage_refuses_a_new_position_clearly_and_keeps_the_analysis_already_made(client, monkeypatch):
    # First, a normal analysis from stored data.
    monkeypatch.setattr(archive, "OFFLINE", True)
    monkeypatch.setattr(cutouts, "OFFLINE", True)
    monkeypatch.setattr(archive, "RUNTIME_MANIFEST_DIR", archive.MANIFEST_DIR)   # the stored listings of the repository
    api._RESULTS.clear()
    got = client.get("/analyze", params=RW_AUR)
    if got.status_code != 200:
        pytest.skip("the cached RW Aur cutouts are not on this checkout")
    aid = got.json()["analysis_id"]

    # Then IRSA goes down while a new position is asked for.
    monkeypatch.setattr(archive, "RUNTIME_MANIFEST_DIR", archive.MANIFEST_DIR.parent / "no_such_runtime")
    monkeypatch.setattr(archive, "OFFLINE", False)
    monkeypatch.setattr(archive.httpx, "get", _down)
    monkeypatch.setattr(cutouts.httpx, "stream", _down)
    failed = client.get("/analyze", params={"ra": 10.0, "dec": 10.0, "detector": "SPHEREx-D1"})
    assert failed.status_code == 503
    assert failed.json()["detail"] == "The IRSA archive could not be reached and no cached listing exists for this position."

    # The earlier analysis is still served, with its evidence.
    ev = client.get(f"/analysis/{aid}/evidence.json")
    assert ev.status_code == 200 and ev.json()["n_epochs"] == got.json()["n_epochs"]


def test_irsa_outage_for_a_known_position_falls_back_to_the_stored_listing_and_says_so(client, monkeypatch):
    monkeypatch.setattr(archive.httpx, "get", _down)
    monkeypatch.setattr(archive, "MANIFEST_DIR", archive.MANIFEST_DIR)
    r = client.get("/observations", params={"ra": 76.956, "dec": 30.401})
    body = r.json()
    if body["archive_status"] == "unavailable":
        pytest.skip("no stored listing for RW Aur on this checkout")
    assert body["archive_status"] == "cached" and body["observations"]
