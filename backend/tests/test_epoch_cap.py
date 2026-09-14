"""A capped analysis names its cap; an uncapped one keeps exactly the keys it always had."""
from hipparchus import pipeline


def _obs(n):
    return {"archive_status": "cached", "sources": [], "observations": [
        {"obs_id": f"E{i}", "detector": "SPHEREx-D1", "access_url": f"u{i}"} for i in range(n)]}


def _run(n, limit):
    def fail(*a, **k):
        raise RuntimeError("no cutout in this test")          # every epoch fails to load: only the bookkeeping is under test
    return pipeline.analyze(1.0, 2.0, "SPHEREx-D1", limit, query_archive=lambda ra, dec: _obs(n), fetch_cutout=fail)


def test_a_capped_analysis_reports_used_and_available():
    assert _run(56, 30)["epoch_cap"] == {"used": 30, "available": 56}


def test_an_uncapped_analysis_has_no_cap_key():
    assert "epoch_cap" not in _run(10, 30)
    assert "epoch_cap" not in _run(10, None)
    assert "epoch_cap" not in _run(30, 30)
