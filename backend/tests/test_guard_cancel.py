"""Round A7, item 1: the public guard lets a visitor stop their own live run (POST /api/cancel/<id>) and nothing else that writes."""
import asyncio

from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus.guard import PublicGuard, Settings


# A guarded stand-in app with a cancel route and an analyze route; also returns the list of cancelled ids.
def _app():
    inner = FastAPI()
    seen = []

    @inner.post("/api/cancel/{pid}")
    async def cancel(pid: str):
        seen.append(pid)
        return {"status": "cancelled"}

    @inner.get("/api/analyze")
    async def analyze():
        await asyncio.sleep(0)
        return {"ok": True}

    return PublicGuard(inner, Settings()), seen


def test_post_cancel_reaches_the_app_and_other_posts_stay_refused():
    g, seen = _app()
    c = TestClient(g)
    r = c.post("/api/cancel/0123456789abcdef")
    assert r.status_code == 200 and r.json() == {"status": "cancelled"} and seen == ["0123456789abcdef"]
    for path in ("/api/analyze", "/api/cancel/not-hex", "/api/cancel/abc", "/api/cancel/0123456789abcdef/x", "/api/cancel"):
        assert c.post(path).status_code == 405, path
    assert len(seen) == 1


def test_cancel_is_rate_limited_like_a_light_route():
    g, _ = _app()
    g.limiter.rates["other"] = (2, 60)
    c = TestClient(g)
    assert c.post("/api/cancel/0123456789abcdef").status_code == 200
    assert c.post("/api/cancel/0123456789abcdef").status_code == 200
    assert c.post("/api/cancel/0123456789abcdef").status_code == 429
