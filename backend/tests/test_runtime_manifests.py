"""A query never modifies a version-controlled manifest: live answers go to the runtime directory."""

import hashlib
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from hipparchus import archive

# A saved archive reply for Barnard's Star, used instead of a live query.
FIXTURE = Path(__file__).parent / "fixtures" / "sia_dr1_barnard.xml"
# Barnard's Star sky position (RA, Dec in degrees).
RA, DEC = 269.452, 4.693


# Map each file name in a folder to its SHA-256, to see whether anything was written.
def _tree(d: Path) -> dict:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.glob("*")) if p.is_file()}


# Point the archive at a tracked and a runtime folder inside the temporary path; the tracked one holds one old listing.
@pytest.fixture
def dirs(tmp_path, monkeypatch):
    tracked, runtime = tmp_path / "tracked", tmp_path / "runtime"
    tracked.mkdir()
    old = {"archive_status": "live", "queried_at": "2026-11-15T00:00:00+00:00", "observations": [{"obs_id": "OLD", "detector": "SPHEREx-D1"}]}
    import json
    (tracked / archive._manifest_path(RA, DEC).name).write_text(json.dumps(old))
    monkeypatch.setattr(archive, "MANIFEST_DIR", tracked)
    monkeypatch.setattr(archive, "RUNTIME_MANIFEST_DIR", runtime)
    monkeypatch.setattr(archive.time, "sleep", lambda s: None)
    return tracked, runtime


# Make the archive query answer with the saved reply.
def _live(monkeypatch):
    body = FIXTURE.read_bytes()
    monkeypatch.setattr(archive.httpx, "get", lambda url, params, timeout: httpx.Response(200, content=body, request=httpx.Request("GET", url)))


# Make every archive query fail as if the archive were down.
def _down(monkeypatch):
    def boom(url, params, timeout):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(archive.httpx, "get", boom)


def test_live_query_writes_only_to_the_runtime_directory(dirs, monkeypatch):
    tracked, runtime = dirs
    before = _tree(tracked)
    _live(monkeypatch)
    m = archive.query(RA, DEC)
    assert m["archive_status"] == "live"
    assert _tree(tracked) == before, "a tracked manifest was modified by a query"
    assert archive._manifest_path(RA, DEC, runtime).is_file()


def test_tracked_listing_is_only_a_read_only_fallback_when_the_archive_is_down(dirs, monkeypatch):
    tracked, runtime = dirs
    before = _tree(tracked)
    _down(monkeypatch)
    m = archive.query(RA, DEC, retries=0)
    assert m["archive_status"] == "cached" and m["observations"][0]["obs_id"] == "OLD"
    assert _tree(tracked) == before and not runtime.exists()


def test_a_runtime_listing_is_preferred_over_the_tracked_one(dirs, monkeypatch):
    tracked, runtime = dirs
    _live(monkeypatch)
    archive.query(RA, DEC)
    _down(monkeypatch)
    m = archive.query(RA, DEC, retries=0)
    assert m["archive_status"] == "cached" and m["observations"][0]["obs_id"] != "OLD"


def test_the_api_observations_route_does_not_touch_tracked_manifests(dirs, monkeypatch):
    from hipparchus import api
    tracked, _ = dirs
    before = _tree(tracked)
    _live(monkeypatch)
    r = TestClient(api.app).get("/observations", params={"ra": RA, "dec": DEC})
    assert r.status_code == 200 and r.json()["archive_status"] == "live"
    assert _tree(tracked) == before


def test_the_default_runtime_directory_is_not_the_tracked_one_and_is_ignored_by_git():
    assert archive.RUNTIME_MANIFEST_DIR != archive.MANIFEST_DIR
    root = Path(__file__).resolve().parents[2]
    assert "data/runtime/" in (root / ".gitignore").read_text()


def test_an_unavailable_listing_still_has_every_field_the_frontend_reads(tmp_path, monkeypatch):
    # The page maps over `sources` and `per_detector`; a missing key used to crash the whole view when the archive was down.
    from hipparchus import api
    monkeypatch.setattr(archive, "MANIFEST_DIR", tmp_path / "none")
    monkeypatch.setattr(archive, "RUNTIME_MANIFEST_DIR", tmp_path / "none")
    monkeypatch.setattr(archive.time, "sleep", lambda s: None)
    _down(monkeypatch)
    r = TestClient(api.app).get("/observations", params={"ra": 10.0, "dec": 10.0})
    j = r.json()
    assert r.status_code == 200 and j["archive_status"] == "unavailable"
    assert j["sources"] == [] and j["per_detector"] == {} and j["observations"] == [] and j["errors"]


def test_offline_mode_never_opens_a_connection_and_uses_only_the_runtime_listing(dirs, monkeypatch):
    tracked, runtime = dirs
    monkeypatch.setattr(archive, "OFFLINE", True)
    def boom(*a, **k):
        raise AssertionError("network access attempted in offline mode")
    monkeypatch.setattr(archive.httpx, "get", boom)
    m = archive.query(RA, DEC)          # the tracked listing is NOT consulted in offline mode, and nothing is written
    assert m["archive_status"] == "unavailable" and m["sources"] == [] and m["offline_mode"] is True
    assert not runtime.exists()
