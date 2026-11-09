"""Stored targets and results already computed do not count toward the live-analysis rate limit; live analyses do (10 an hour, 60 a day)."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import budget as B
from hipparchus import guard
from hipparchus.guard import PublicGuard, Settings

# A stored preset (RA, Dec, detector) that is never charged against the live limits.
PRESET = (76.956, 30.401, "SPHEREx-D1")


# Build a guarded test client around a dummy analyze route with the given hourly and daily limits.
def _client(tmp_path, per_hour=10, cached=lambda q: False, daily=60):
    inner = FastAPI()

    @inner.get("/api/analyze")
    async def analyze(ra: float, dec: float, detector: str, limit: int | None = None):
        return {"ok": True}

    s = Settings()
    s.rates = {"analyze": (per_hour, 3600), "search": (1000, 60), "other": (1000, 60)}
    s.max_analyses = 50
    b = B.LiveBudget(tmp_path / "b.json", max_analyses=daily)
    g = PublicGuard(inner, s, budget=b, presets=[PRESET])
    g._result_cached = staticmethod(cached)
    return TestClient(g, headers={"x-forwarded-for": "9.9.9.9"}), b


def test_the_default_limits_are_ten_an_hour_and_sixty_a_day():
    assert Settings().rates["analyze"] == (10, 3600)
    assert B.LiveBudget.from_env({}, __import__("pathlib").Path("/nonexistent-never-written")).max_analyses == 60


def test_stored_targets_never_hit_the_limit(tmp_path):
    c, b = _client(tmp_path, per_hour=2)
    for _ in range(8):
        assert c.get("/api/analyze", params={"ra": 76.956, "dec": 30.401, "detector": "SPHEREx-D1"}).status_code == 200
    assert b.snapshot()["analyses"] == 0


def test_a_result_already_computed_is_free_and_is_not_charged_to_the_day(tmp_path):
    c, b = _client(tmp_path, per_hour=2, cached=lambda q: True)
    for _ in range(6):
        assert c.get("/api/analyze", params={"ra": 10.0, "dec": 10.0, "detector": "SPHEREx-D1"}).status_code == 200
    assert b.snapshot()["analyses"] == 0


def test_live_analyses_are_limited_per_visitor_and_the_refusal_says_what_stays(tmp_path):
    c, b = _client(tmp_path, per_hour=3)
    for i in range(3):
        assert c.get("/api/analyze", params={"ra": 10.0 + i, "dec": 10.0, "detector": "SPHEREx-D1"}).status_code == 200
    r = c.get("/api/analyze", params={"ra": 20.0, "dec": 10.0, "detector": "SPHEREx-D1"})
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0
    assert "results already on screen are kept" in r.json()["detail"] and "Try again in" in r.json()["detail"]
    assert b.snapshot()["analyses"] == 3
    # a stored target is still answered while the live limit is used up
    assert c.get("/api/analyze", params={"ra": 76.956, "dec": 30.401, "detector": "SPHEREx-D1"}).status_code == 200


def test_another_visitor_is_not_blocked_by_the_first(tmp_path):
    c, _ = _client(tmp_path, per_hour=1)
    assert c.get("/api/analyze", params={"ra": 11.0, "dec": 10.0, "detector": "SPHEREx-D1"}).status_code == 200
    assert c.get("/api/analyze", params={"ra": 12.0, "dec": 10.0, "detector": "SPHEREx-D1"}).status_code == 429
    assert c.get("/api/analyze", params={"ra": 12.0, "dec": 10.0, "detector": "SPHEREx-D1"}, headers={"x-forwarded-for": "8.8.8.8"}).status_code == 200


def test_the_daily_allowance_still_stops_live_analyses(tmp_path):
    c, _ = _client(tmp_path, per_hour=100, daily=2)
    codes = [c.get("/api/analyze", params={"ra": 30.0 + i, "dec": 10.0, "detector": "SPHEREx-D1"}).status_code for i in range(3)]
    assert codes == [200, 200, 503]


def test_the_live_image_sets_the_same_numbers():
    from pathlib import Path
    d = (Path(__file__).resolve().parents[2] / "deploy" / "Dockerfile.live").read_text()
    assert "HIPPARCHUS_RATE_ANALYZE=10/3600" in d and "HIPPARCHUS_LIVE_MAX_ANALYSES_PER_DAY=60" in d
    assert guard.Settings().rates["analyze"][0] == 10


def test_result_is_cached_matches_the_exact_request_only(monkeypatch):
    import time

    from hipparchus import api
    monkeypatch.setattr(api, "_RESULTS", {"a": {"request": (10.0, 10.0, "SPHEREx-D1", 8, api.quality.DEFAULT_WAVELENGTH_SOURCE), "expires_at": time.monotonic() + 60}})
    assert api.result_is_cached("ra=10.0&dec=10.0&detector=SPHEREx-D1&limit=8")
    assert not api.result_is_cached("ra=10.0&dec=10.0&detector=SPHEREx-D1&limit=9")
    assert not api.result_is_cached("ra=11.0&dec=10.0&detector=SPHEREx-D1&limit=8")
    assert not api.result_is_cached("nonsense")
    monkeypatch.setattr(api, "_RESULTS", {"a": {"request": (10.0, 10.0, "SPHEREx-D1", 8, api.quality.DEFAULT_WAVELENGTH_SOURCE), "expires_at": time.monotonic() - 1}})
    assert not api.result_is_cached("ra=10.0&dec=10.0&detector=SPHEREx-D1&limit=8")
