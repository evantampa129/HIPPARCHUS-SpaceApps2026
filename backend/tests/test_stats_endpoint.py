"""/stats gives aggregate counters only: no client, query, target or header is stored (owner rule, 2026-12-14)."""
import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

from hipparchus.guard import AggregateStats, PublicGuard


# A test client for a guarded app with two trivial routes.
def make():
    app = FastAPI()

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/targets")
    def targets():
        return []

    return TestClient(PublicGuard(app))


def test_counts_by_group_and_status_class_only():
    c = make()
    c.get("/health"); c.get("/health"); c.get("/nothing")
    c.post("/health")
    r = c.get("/stats")
    assert r.status_code == 200
    day, = r.json()["days"].values()
    assert day == {"other_2xx": 2, "other_4xx": 2}


def test_nothing_identifying_is_stored_or_returned():
    c = make()
    secret_headers = {"X-Forwarded-For": "203.0.113.77", "User-Agent": "secret-agent-007", "Referer": "https://example.org/private"}
    c.get("/health?target=Barnard%27s+Star&ra=269.45", headers=secret_headers)
    text = c.get("/stats").text
    for needle in ("203.0.113.77", "secret-agent-007", "private", "Barnard", "269.45", "ra="):
        assert needle not in text, needle
    guard = c.app
    stored = json.dumps(guard.stats.days) + json.dumps(guard.stats.report())
    assert "203.0.113" not in stored and "Barnard" not in stored
    assert set(vars(guard.stats)) == {"_now", "started", "days"}


def test_old_days_are_dropped_and_keys_are_only_group_and_class():
    import datetime as dt
    t = [dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)]
    s = AggregateStats(now=lambda: t[0])
    for i in range(40):
        t[0] = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc) + dt.timedelta(days=i)
        s.record("analyze", 200)
    assert len(s.days) == AggregateStats.KEEP_DAYS
    assert all(set(v) == {"analyze_2xx"} for v in s.days.values())
