"""Synthetic-bundle checks of bundle.verify, http_fetch, cache_index and main
(network mode with a fake fetch, drift, unreachable, directory bundle)."""

import hashlib
import json
import urllib.error

import pytest
from hipparchus import bundle


# SHA-256 of some bytes.
def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# Write a small bundle folder with a manifest that lists one file by URL and hash.
def _make_dir_bundle(tmp_path, good: bytes, url="http://example.invalid/a.fits"):
    d = tmp_path / "b"
    d.mkdir()
    (d / "note.txt").write_bytes(b"hello")
    man = {
        "case": "synthetic",
        "files": {"note.txt": _sha(b"hello"), "gone.txt": _sha(b"x")},
        "archive_queries": [],
        "cutouts": [{"kind": "cutout", "url": url, "sha256": _sha(good)}],
        "external": [{"kind": "horizons", "url": "http://example.invalid/h"}],
        "source_files": [],
    }
    (d / "manifest.json").write_text(json.dumps(man))
    return d, url


def test_network_mode_match_drift_unreachable(tmp_path):
    good = b"data"
    d, url = _make_dir_bundle(tmp_path, good)
    r = bundle.verify(d, network=True, fetch=lambda u: good, root=None)
    assert r["items"][0]["status"] == "match"
    # a file listed in the manifest but absent is reported as missing, so the bundle is not OK
    assert {x["status"] for x in r["bundle_files"]} == {"match", "missing"}
    assert r["ok"] is False
    assert r["items"][1]["status"] == "no_checksum"

    r = bundle.verify(d, network=True, fetch=lambda u: b"changed", root=None)
    assert r["items"][0]["status"] == "DRIFT" and "reprocessed" in r["items"][0]["note"]

    # Fake download that always fails.
    def boom(u):
        raise OSError("dead link")
    r = bundle.verify(d, network=True, fetch=boom, root=None, limit=1)
    assert r["items"][0]["status"] == "unreachable" and "dead link" in r["items"][0]["error"]


def test_cache_mode_uses_sidecar_index(tmp_path):
    good = b"cached-bytes"
    d, url = _make_dir_bundle(tmp_path, good)
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "x.fits").write_bytes(good)
    (cache / "x.json").write_text(json.dumps({"url": url}))
    (cache / "bad.json").write_text("not json")
    assert bundle.cache_index(cache) == {url: cache / "x.fits"}
    r = bundle.verify(d, cache_dir=cache, root=None)
    assert r["items"][0]["status"] == "match"
    r = bundle.verify(d, cache_dir=tmp_path / "empty", root=None)
    assert r["items"][0]["status"] == "not_cached"


def test_http_fetch_retries_then_raises(monkeypatch):
    calls = []

    # Fake URL opener that counts the call and always fails.
    def fail(req, timeout=None):
        calls.append(1)
        raise urllib.error.URLError("503")
    monkeypatch.setattr(bundle.urllib.request, "urlopen", fail)
    monkeypatch.setattr(bundle.time, "sleep", lambda s: None)
    with pytest.raises(ConnectionError):
        bundle.http_fetch("http://example.invalid/x", tries=3)
    assert len(calls) == 3


def test_main_verify_prints_summary(tmp_path, capsys):
    d, _ = _make_dir_bundle(tmp_path, b"z")
    rc = bundle.main(["verify", str(d), "--cache", str(tmp_path / "nocache")])
    out = capsys.readouterr().out
    assert rc == 1 and "NOT OK" in out and "not_cached" in out
