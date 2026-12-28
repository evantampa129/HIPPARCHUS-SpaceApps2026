"""Classroom mode stores counts only, shows no percentage under 10 answers and forgets after 24 hours. Written mostly by an AI coding assistant (Anthropic Claude)."""
import pytest
from fastapi.testclient import TestClient

from hipparchus import api, api_class
from hipparchus.guard import PublicGuard, Settings


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(api_class, "_clock", lambda: now[0])
    api_class._rooms.clear()
    yield now
    api_class._rooms.clear()


def _new(client):
    return client.post("/class").json()["code"]


def test_counts_appear_at_once_and_percentages_only_from_ten_answers():
    c = TestClient(api.app)
    code = _new(c)
    assert len(code) == 6 and set(code) <= set(api_class.ALPHABET)
    for _ in range(9):
        r = c.post(f"/class/{code}/answer", params={"q": "before", "choice": 1})
    assert r.json()["questions"]["before"] == {"n": 9, "counts": [0, 9, 0], "percent": None}
    r = c.post(f"/class/{code}/answer", params={"q": "before", "choice": 0})
    assert r.json()["questions"]["before"] == {"n": 10, "counts": [1, 9, 0], "percent": [10, 90, 0]}
    shown = c.get(f"/class/{code}")
    assert shown.json()["questions"]["case"] == {"n": 0, "counts": [0, 0, 0], "percent": None}
    assert shown.headers["cache-control"] == "no-store"


def test_only_counts_are_kept_whatever_else_is_sent():
    c = TestClient(api.app)
    code = _new(c)
    c.post(f"/class/{code}/answer", params={"q": "case", "choice": 2, "name": "Maria", "note": "free text"}, content=b'{"name": "Maria"}')
    assert set(api_class._rooms[code]) == {"made", "counts"}
    assert "Maria" not in repr(api_class._rooms) and "free text" not in repr(api_class._rooms)


@pytest.mark.parametrize("params", [{"q": "other", "choice": 0}, {"q": "before", "choice": 3}, {"q": "before", "choice": -1}, {"q": "before", "choice": "yes"}, {"q": "before"}])
def test_a_choice_outside_the_list_is_refused(params):
    c = TestClient(api.app)
    assert c.post(f"/class/{_new(c)}/answer", params=params).status_code == 422


def test_a_class_is_gone_after_24_hours(clean):
    c = TestClient(api.app)
    code = _new(c)
    clean[0] += api_class.LIFETIME_S - 1
    assert c.get(f"/class/{code}").status_code == 200
    clean[0] += 1
    r = c.get(f"/class/{code}")
    assert (r.status_code, r.json()["code"]) == (404, "no_such_class") and code not in api_class._rooms
    assert c.post(f"/class/{code}/answer", params={"q": "before", "choice": 0}).status_code == 404


def test_a_timer_deletes_a_class_nobody_asks_about(monkeypatch):
    timers = []

    class Timer:
        def __init__(self, seconds, fn):
            self.seconds, self.fn = seconds, fn
            timers.append(self)

        def start(self):
            pass

    monkeypatch.setattr(api_class.threading, "Timer", Timer)
    code = _new(TestClient(api.app))
    assert timers[0].seconds == 24 * 3600 and timers[0].daemon is True
    timers[0].fn()
    assert code not in api_class._rooms


def test_the_public_guard_lets_only_these_writes_through():
    seen = []

    async def inner(scope, receive, send):
        seen.append(scope["path"])
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"{}"})

    s = Settings()
    s.rates["class_new"] = (2, 3600)
    c = TestClient(PublicGuard(inner, settings=s))
    assert [c.post("/api/class").status_code for _ in range(3)] == [200, 200, 429]
    assert c.post("/api/class/ABC234/answer?q=case&choice=2").status_code == 200
    for path in ("/api/class/ABC234", "/api/class/ABC234/answer/x", "/api/class/abc234/answer", "/api/class/ABC1O4/answer", "/api/classes", "/api/class/"):
        assert c.post(path).status_code == 405, path
    for method in (c.put, c.delete, c.patch):
        assert method("/api/class").status_code == 405
    assert seen == ["/api/class", "/api/class", "/api/class/ABC234/answer"]
