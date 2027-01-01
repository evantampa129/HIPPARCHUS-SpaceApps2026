"""Deterministic regression test for the unintended IRSA download of the M5/M6 integration rehearsal.

Cause: a public-mode probe called GET /api/analyze without HIPPARCHUS_OFFLINE=1; that route performs archive work from a GET. These tests
show (1) offline mode never even attempts a connection, (2) when a connection IS attempted, the guard refuses it and the application fails
closed (unavailable answer, no cache or manifest file written), (3) the guard itself blocks everything except loopback. No real network is used."""

import socket

import network_guard as G
import pytest
from fastapi.testclient import TestClient
from hipparchus import api, archive, cutouts, serve


# Install the network guard with a temporary cache and clear its record of attempts.
@pytest.fixture
def guarded(tmp_path, monkeypatch):
    G.ATTEMPTS.clear()
    G.install()
    monkeypatch.setattr(cutouts, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(archive, "RUNTIME_MANIFEST_DIR", tmp_path / "runtime")
    monkeypatch.setattr(archive, "MANIFEST_DIR", tmp_path / "tracked")
    monkeypatch.setattr(archive.time, "sleep", lambda s: None)
    api._RESULTS.clear()
    yield tmp_path
    G.uninstall()
    G.ATTEMPTS.clear()


# Sorted list of the files under a folder.
def _files(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())


def test_guard_allows_loopback_and_blocks_everything_else():
    G.install()
    try:
        G.ATTEMPTS.clear()
        for host in ("irsa.ipac.caltech.edu", "93.184.216.34", "example.com", "2606:2800:220:1:248:1893:25c8:1946"):
            with pytest.raises(G.NetworkBlocked):
                socket.getaddrinfo(host, 443)
            with pytest.raises(G.NetworkBlocked):
                socket.create_connection((host, 443), timeout=1)
        assert len(G.ATTEMPTS) == 8
        assert G.is_loopback("127.0.0.1") and G.is_loopback("::1") and G.is_loopback("localhost")
        srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1)
        cli = socket.create_connection(srv.getsockname(), timeout=2)          # loopback still works
        cli.close(); srv.close()
    finally:
        G.uninstall()
        G.ATTEMPTS.clear()


def test_offline_mode_makes_zero_connection_attempts_and_writes_nothing(guarded, monkeypatch):
    monkeypatch.setattr(archive, "OFFLINE", True)
    monkeypatch.setattr(cutouts, "OFFLINE", True)
    c = TestClient(serve.app)
    assert c.get("/api/observations", params={"ra": 10.0, "dec": 10.0}).json()["archive_status"] == "unavailable"
    assert c.get("/api/analyze", params={"ra": 10.0, "dec": 10.0, "detector": "SPHEREx-D1"}).status_code == 503
    assert G.ATTEMPTS == []
    assert _files(guarded) == []


def test_the_original_incident_condition_now_fails_closed(guarded, monkeypatch):
    """Same request as the incident (public guard, analyze, no offline switch) but with the guard installed: the attempt is refused."""
    monkeypatch.setattr(archive, "OFFLINE", False)
    monkeypatch.setattr(cutouts, "OFFLINE", False)
    from hipparchus.guard import PublicGuard
    app = PublicGuard(serve.app)
    c = TestClient(app)
    r = c.get("/api/analyze", params={"ra": 76.956, "dec": 30.401, "detector": "SPHEREx-D1", "limit": 2})
    assert G.ATTEMPTS, "the application did try to reach the archive (that is the route's normal behaviour)"
    assert all(a.startswith(("getaddrinfo:", "connect:", "create_connection:")) for a in G.ATTEMPTS)
    assert r.status_code in (502, 503, 504)                       # unavailable, never a 200 with data
    assert _files(guarded) == [], "a refused attempt must leave no cutout, manifest or cache file behind"


def test_a_refused_cutout_download_leaves_no_partial_file(guarded, monkeypatch):
    monkeypatch.setattr(cutouts, "OFFLINE", False)
    with pytest.raises(Exception):
        cutouts.fetch("https://irsa.ipac.caltech.edu/ibe/data/spherex/x.fits", 76.956, 30.401, retries=0)
    assert G.ATTEMPTS
    assert not any(p.suffix in (".fits", ".part", ".tmp") for p in (guarded / "cache").rglob("*")) if (guarded / "cache").exists() else True
