"""Classroom mode stores counts only, shows no percentage under 10 answers and forgets after 24 hours. Written mostly by an AI coding assistant (Anthropic Claude)."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.applications import Starlette
from starlette.routing import Mount

from hipparchus import api, api_class
from hipparchus.guard import PublicGuard, Settings


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(api_class, "_clock", lambda: now[0])
    monkeypatch.setenv("HIPPARCHUS_CLASSROOM", "1")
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


# ---- off by default, and the limits ------------------------------------------------------------------

class _NoTimer:
    def __init__(self, *a):
        pass

    def start(self):
        pass


async def _ok(scope, receive, send):
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"{}"})


@pytest.mark.parametrize("value", [None, "", "0", "false", "off"])
def test_off_unless_turned_on(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("HIPPARCHUS_CLASSROOM")
    else:
        monkeypatch.setenv("HIPPARCHUS_CLASSROOM", value)
    client = TestClient(api.app)
    for r in (client.post("/class"), client.post("/class/ABC234/answer?q=before&choice=0"),
              client.post("/class/ABC234/answer?q=nothing&choice=9"), client.get("/class/ABC234")):
        assert (r.status_code, r.json()["code"]) == (404, "classroom_off")
    # behind the public guard, mounted as the server mounts it: the guard lets the request through and the API refuses it
    public = TestClient(PublicGuard(Starlette(routes=[Mount("/api", api.app)]), settings=Settings()))
    for path in ("/api/class", "/api/class/ABC234/answer?q=before&choice=0"):
        assert public.post(path).status_code == 404
    assert TestClient(api.app).get("/fov").json()["classroom"] is False and api_class._rooms == {}


def test_the_page_is_told_when_it_is_on():
    assert TestClient(api.app).get("/fov").json()["classroom"] is True


def test_at_most_500_classes_until_one_expires(clean, monkeypatch):
    monkeypatch.setattr(api_class.threading, "Timer", _NoTimer)
    c = TestClient(api.app)
    assert {c.post("/class").status_code for _ in range(api_class.MAX_ROOMS)} == {200}
    r = c.post("/class")
    assert (r.status_code, r.json()["code"]) == (503, "classes_full") and len(api_class._rooms) == api_class.MAX_ROOMS == 500
    clean[0] += api_class.LIFETIME_S
    assert c.post("/class").status_code == 200 and len(api_class._rooms) == 1


def test_at_most_200_votes_per_question():
    c = TestClient(api.app)
    code = _new(c)
    for _ in range(api_class.MAX_ANSWERS):
        assert c.post(f"/class/{code}/answer?q=before&choice=0").status_code == 200
    r = c.post(f"/class/{code}/answer?q=before&choice=1")
    assert (r.status_code, r.json()["code"]) == (409, "class_full")
    assert c.get(f"/class/{code}").json()["questions"]["before"]["counts"] == [200, 0, 0]
    assert c.post(f"/class/{code}/answer?q=after&choice=0").status_code == 200


def test_rate_is_per_address_and_no_address_is_kept():
    s = Settings()
    s.rates["class_new"] = (1, 3600)
    s.rates["other"] = (2, 60)
    guard = PublicGuard(_ok, settings=s)
    c = TestClient(guard)
    a, b = {"x-forwarded-for": "198.51.100.7"}, {"x-forwarded-for": "203.0.113.9"}
    assert [c.post("/api/class", headers=a).status_code for _ in range(2)] == [200, 429]
    assert c.post("/api/class", headers=b).status_code == 200
    vote = "/api/class/ABC234/answer?q=case&choice=0"
    assert [c.post(vote, headers=a).status_code for _ in range(3)] == [200, 200, 429]
    assert c.post(vote, headers=b).status_code == 200
    kept = repr(guard.limiter.hits) + repr(guard.active_by_client) + repr(api_class._rooms)
    assert "198.51.100.7" not in kept and "203.0.113.9" not in kept


def test_a_body_a_long_query_and_large_headers_are_refused():
    s = Settings()
    s.max_header_bytes = 2000
    c = TestClient(PublicGuard(_ok, settings=s))
    for path in ("/api/class", "/api/class/ABC234/answer?q=case&choice=0"):
        r = c.post(path, content=b"x" * 1_000_000)
        assert (r.status_code, r.json()["code"]) == (413, "body_not_accepted")
        assert c.post(path, content=iter([b"x"])).status_code == 413          # chunked
        assert c.post(path, headers={"x-pad": "x" * 3000}).status_code == 431
    assert c.post("/api/class?" + "a" * 300).status_code == 414


def test_a_restart_forgets_every_class(tmp_path):
    """A real server process is stopped and started again: the code is gone."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {**os.environ, "HIPPARCHUS_CLASSROOM": "1", "PYTHONPATH": str(Path(api.__file__).resolve().parents[1])}
    base = f"http://127.0.0.1:{port}"

    def server():
        p = subprocess.Popen([sys.executable, "-m", "uvicorn", "hipparchus.api:app", "--port", str(port), "--log-level", "warning"],
                             env=env, cwd=tmp_path, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(300):
            try:
                httpx.get(base + "/fov", timeout=2)
                return p
            except httpx.HTTPError:
                time.sleep(0.2)
        p.kill()
        raise AssertionError("the server did not start")

    p = server()
    try:
        code = httpx.post(base + "/class").json()["code"]
        assert httpx.get(f"{base}/class/{code}").status_code == 200
    finally:
        p.terminate()
        p.wait(30)
    p = server()
    try:
        r = httpx.get(f"{base}/class/{code}")
        assert (r.status_code, r.json()["code"]) == (404, "no_such_class")
    finally:
        p.terminate()
        p.wait(30)
