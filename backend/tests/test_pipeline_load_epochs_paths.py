"""Offline tests for pipeline.load_epochs: limit, per-file failure isolation and the offline field-of-view refusal."""
import pytest
from hipparchus import cutouts, pipeline


# Archive answer with `n` observations on one detector and one on another.
def _manifest(n):
    obs = [{"detector": "D1", "access_url": f"u{i}", "obs_id": f"o{i}"} for i in range(n)]
    obs.append({"detector": "D2", "access_url": "other", "obs_id": "x"})
    return {"observations": obs, "archive_status": "ok"}


def test_limit_and_failures_are_isolated(monkeypatch):
    # We make quality.load always fail, so every cutout lands in "failed" and no epoch survives.
    monkeypatch.setattr(pipeline.quality, "load", lambda *a, **k: (_ for _ in ()).throw(ValueError("bad file")))
    fetch = lambda url, ra, dec, size: {"path": "p", "url": url, "sha256": "h", "cached": True}
    out = pipeline.load_epochs(1.0, 2.0, "D1", limit=2, query_archive=lambda ra, dec: _manifest(5), fetch_cutout=fetch)
    assert out["epochs"] == [] and len(out["failed"]) == 2
    assert all(f["error"] == "bad file" and f["obs"]["detector"] == "D1" for f in out["failed"])


def test_offline_nondefault_size_without_cache_is_unavailable(monkeypatch):
    monkeypatch.setattr(cutouts, "OFFLINE", True)
    monkeypatch.setattr(cutouts, "is_cached", lambda *a, **k: False)
    with pytest.raises(cutouts.FovUnavailable):
        pipeline.load_epochs(1.0, 2.0, "D1", size=cutouts.DEFAULT_SIZE_DEG * 2 + 0.01, query_archive=lambda ra, dec: _manifest(2))
