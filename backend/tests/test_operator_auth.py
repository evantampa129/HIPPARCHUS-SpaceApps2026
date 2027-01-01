"""Operator bearer-token wrapper for the job API (hipparchus/operator_auth.py). In-process ASGI tests with a stub application; no network."""

import hashlib
import hmac
import logging
import os

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import operator_auth as O

TOKEN = "t0ken-" + "A1b2C3d4" * 5
HDR = {"Authorization": f"Bearer {TOKEN}"}


# Small app with the job routes and a few others, used behind the operator auth.
def stub():
    app = FastAPI()
    for p in ("/api/jobs", "/api/jobs/{x}", "/api/jobs/{x}/cancel", "/api/evidence", "/api/health", "/api/jobsx", "/api/job"):
        app.add_api_route(p, lambda: {"ok": True}, methods=["GET", "POST"])
    return app


# Test client for the stub app wrapped in the operator auth.
def client(throttle=None, **kw):
    return TestClient(O.OperatorAuth(stub(), TOKEN, throttle=throttle, **kw), raise_server_exceptions=False)


# Write a token file with the given content and permissions.
def tokenfile(tmp_path, content=TOKEN + "\n", mode=0o600, name="tok"):
    p = tmp_path / name; p.write_text(content); p.chmod(mode); return p


# -- the token file ------------------------------------------------------------------------------------------------------------------------------
def test_token_file_must_be_0600_regular_and_owned(tmp_path):
    assert O.load_token(tokenfile(tmp_path)) == TOKEN                         # trailing newline ignored
    assert O.load_token(tokenfile(tmp_path, mode=0o400, name="ro")) == TOKEN
    for mode in (0o644, 0o640, 0o604, 0o660, 0o666, 0o700 | 0o010):
        with pytest.raises(O.OperatorAuthError, match="group or others"):
            O.load_token(tokenfile(tmp_path, mode=mode, name=f"m{mode}"))
    with pytest.raises(O.OperatorAuthError, match="cannot be opened"):
        O.load_token(tmp_path / "missing")
    with pytest.raises(O.OperatorAuthError):
        O.load_token(tmp_path)                                                # a directory
    link = tmp_path / "link"; link.symlink_to(tokenfile(tmp_path, name="real"))
    with pytest.raises(O.OperatorAuthError):
        O.load_token(link)                                                    # symlinks refused (O_NOFOLLOW)


@pytest.mark.parametrize("content", ["", "\n", "short", "x" * 31, "x" * 257, "has space " + "x" * 40, "tab\t" + "x" * 40, "é" * 40, "x" * 20 + "\n" + "y" * 20])
def test_unusable_tokens_are_refused_without_echoing_them(tmp_path, content):
    with pytest.raises(O.OperatorAuthError) as e:
        O.load_token(tokenfile(tmp_path, content=content))
    assert content.strip() == "" or content.strip()[:8] not in str(e.value)


def test_from_env_refuses_to_start_on_a_bad_file(tmp_path):
    with pytest.raises(O.OperatorAuthError):
        O.OperatorAuth.from_env(stub(), {"HIPPARCHUS_OPERATOR_TOKEN_FILE": str(tokenfile(tmp_path, mode=0o644))})
    a = O.OperatorAuth.from_env(stub(), {"HIPPARCHUS_OPERATOR_TOKEN_FILE": str(tokenfile(tmp_path))})
    assert a.hops == 0                                                        # no implicit trust of X-Forwarded-For
    assert O.OperatorAuth.from_env(stub(), {"HIPPARCHUS_OPERATOR_TOKEN_FILE": str(tokenfile(tmp_path)), "HIPPARCHUS_TRUSTED_PROXY_HOPS": "2"}).hops == 2


# -- requests -------------------------------------------------------------------------------------------------------------------------------------
def test_job_routes_need_the_token_and_other_routes_do_not():
    c = client()
    assert c.get("/api/jobs/abc", headers=HDR).status_code == 200
    assert c.post("/api/jobs", headers=HDR).status_code == 200
    assert c.get("/api/evidence").status_code == 200 and c.get("/api/health").status_code == 200       # unauthenticated GET /api/evidence still works
    assert c.get("/api/jobsx").status_code == 200 and c.get("/api/job").status_code == 200              # look-alike prefixes are not job routes
    for path in ("/api/jobs", "/api/jobs/abc", "/api/jobs/abc/cancel", "/api/jobs/", "//api//jobs", "/api/jobs//abc"):
        assert c.get(path).status_code in (401, 429) or c.get(path).status_code == 404, path
    assert c.post("/api/jobs").status_code in (401, 429)


def test_missing_header_is_401_wrong_token_is_403_with_generic_bodies():
    c = client(O.FailureThrottle(max_failures=100))
    r = c.get("/api/jobs")
    assert r.status_code == 401 and r.json() == {"detail": "Authentication required."} and r.headers["www-authenticate"] == "Bearer"
    r = c.get("/api/jobs", headers={"Authorization": "Bearer " + "z" * 40})
    assert r.status_code == 403 and r.json() == {"detail": "Forbidden."}
    assert "z" * 10 not in r.text and TOKEN not in r.text and r.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("value", ["", "Bearer", "Bearer ", f"Bearer  {TOKEN}", f"Bearer {TOKEN} extra", f"Basic {TOKEN}", f"Token {TOKEN}", TOKEN,
                                   f"Bearer\t{TOKEN}", "Bearer " + "A" * 600, "Bearer " + TOKEN[:-1], "Bearer " + TOKEN + "x", f"Bearer{TOKEN}"])
def test_malformed_and_wrong_authorization_values_are_rejected(value):
    c = client(O.FailureThrottle(max_failures=1000))
    r = c.get("/api/jobs", headers={"Authorization": value})
    assert r.status_code in (401, 403) and TOKEN not in r.text


def test_scheme_is_case_insensitive_but_the_token_is_exact():
    c = client()
    assert c.get("/api/jobs", headers={"Authorization": f"bearer {TOKEN}"}).status_code == 200
    assert c.get("/api/jobs", headers={"Authorization": f"BEARER {TOKEN}"}).status_code == 200
    assert c.get("/api/jobs", headers={"Authorization": f"Bearer {TOKEN.lower()}"}).status_code == 403


def test_empty_and_oversized_tokens_never_reach_the_comparison(monkeypatch):
    calls = []
    real = hmac.compare_digest
    monkeypatch.setattr(O.hmac, "compare_digest", lambda a, b: calls.append((len(a), len(b))) or real(a, b))
    c = client(O.FailureThrottle(max_failures=1000))
    assert c.get("/api/jobs", headers={"Authorization": "Bearer "}).status_code == 401
    assert c.get("/api/jobs", headers={"Authorization": "Bearer " + "A" * 100_000}).status_code == 401
    assert calls == []
    assert c.get("/api/jobs", headers={"Authorization": "Bearer " + "A" * 300}).status_code == 403
    assert calls == [(32, 32)], "digests of fixed length are compared whatever the length of the given token"


def test_the_comparison_is_constant_time_on_digests():
    src = open(O.__file__).read()
    assert "hmac.compare_digest(given, digest)" in src and "== digest" not in src and "== token" not in src and "== self._digest" not in src
    a = O.OperatorAuth(stub(), TOKEN)
    assert a._digest == hashlib.sha256(TOKEN.encode()).digest() and not hasattr(a, "token") and TOKEN not in repr(vars(a))


def test_duplicate_authorization_headers_are_rejected():
    c = client()
    r = c.get("/api/jobs", headers=[("Authorization", f"Bearer {TOKEN}"), ("Authorization", f"Bearer {TOKEN}")])
    assert r.status_code == 401


# -- throttling -----------------------------------------------------------------------------------------------------------------------------------
def test_failures_are_throttled_per_client_and_block_even_the_right_token_until_the_window_passes():
    now = [0.0]
    c = client(O.FailureThrottle(max_failures=3, window_s=60, clock=lambda: now[0]))
    for _ in range(3):
        assert c.get("/api/jobs", headers={"Authorization": "Bearer " + "q" * 40}).status_code == 403
    r = c.get("/api/jobs", headers=HDR)
    assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1 and r.json() == {"detail": "Too many failed attempts."}
    now[0] = 61
    assert c.get("/api/jobs", headers=HDR).status_code == 200


def test_successes_do_not_count_and_clients_are_independent():
    now = [0.0]
    c = client(O.FailureThrottle(max_failures=2, window_s=60, clock=lambda: now[0]), trusted_proxy_hops=1)
    for _ in range(10):
        assert c.get("/api/jobs", headers=HDR).status_code == 200
    bad = {"Authorization": "Bearer " + "q" * 40}
    for _ in range(2):
        c.get("/api/jobs", headers={**bad, "X-Forwarded-For": "9.9.9.9"})
    assert c.get("/api/jobs", headers={**HDR, "X-Forwarded-For": "9.9.9.9"}).status_code == 429
    assert c.get("/api/jobs", headers={**HDR, "X-Forwarded-For": "8.8.8.8"}).status_code == 200


def test_forwarded_for_is_ignored_unless_declared():
    c = client(O.FailureThrottle(max_failures=2, window_s=60))                  # hops = 0
    bad = {"Authorization": "Bearer " + "q" * 40}
    for i in range(2):
        c.get("/api/jobs", headers={**bad, "X-Forwarded-For": f"1.1.1.{i}"})
    assert c.get("/api/jobs", headers={**HDR, "X-Forwarded-For": "7.7.7.7"}).status_code == 429       # forging did not give a fresh quota


def test_throttle_table_forgets_idle_clients():
    now = [0.0]; t = O.FailureThrottle(max_failures=1, window_s=10, clock=lambda: now[0])
    for i in range(20001):
        t.fail(f"c{i}")
    now[0] = 100; t.fail("late")
    assert len(t.hits) < 100


# -- no leaks, no other scopes ---------------------------------------------------------------------------------------------------------------------
def test_the_token_and_the_header_never_reach_the_logs(caplog):
    c = client(O.FailureThrottle(max_failures=100))
    with caplog.at_level(logging.DEBUG):
        c.get("/api/jobs", headers={"Authorization": "Bearer SUPERSECRETGUESS" + "x" * 30})
        c.get("/api/jobs", headers=HDR)
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "SUPERSECRETGUESS" not in text and TOKEN not in text and "Bearer" not in text
    assert any("authentication failed" in r.getMessage() for r in caplog.records)


def test_websocket_to_a_job_route_is_closed_and_lifespan_passes_through():
    import asyncio
    sent = []
    # Inner app that records the scope types it receives.
    async def inner(scope, receive, send): sent.append(scope["type"])
    a = O.OperatorAuth(inner, TOKEN)
    async def go():
        async def send(m): sent.append(m["type"])
        await a({"type": "websocket", "path": "/api/jobs/x"}, None, send)
        await a({"type": "lifespan"}, None, send)
        await a({"type": "websocket", "path": "/api/other"}, None, send)
    asyncio.run(go())
    assert sent == ["websocket.close", "lifespan", "websocket"]


# -- serve.py mounting ----------------------------------------------------------------------------------------------------------------------------------
def _serve(tmp_path, **env):
    import subprocess
    import sys
    from pathlib import Path
    backend = Path(__file__).resolve().parents[1]
    site = Path(__import__("fastapi").__file__).resolve().parents[1]
    code = ("import sys; sys.path[:0]=[sys.argv[1]+'/tests']\nimport network_guard as G; G.install()\n"
            "from hipparchus import serve\nfrom fastapi.testclient import TestClient\nc = TestClient(serve.app)\n"
            "print('TYPE', type(serve.app).__name__)\nprint('EVID', c.get('/api/evidence').status_code)\nprint('HEALTH', c.get('/api/health').status_code)\n"
            "print('JOBS', c.get('/api/jobs').status_code, c.get('/api/jobs', headers={'Authorization': 'Bearer ' + sys.argv[2]}).status_code)")
    e = {"PATH": os.environ["PATH"], "HOME": "/tmp", "PYTHONPATH": f"{backend}:{site}", "PYTHONDONTWRITEBYTECODE": "1",
         "HIPPARCHUS_CACHE_DIR": str(tmp_path / "c"), "HIPPARCHUS_RUNTIME_MANIFEST_DIR": str(tmp_path / "m"), **env}
    return subprocess.run([sys.executable, "-S", "-c", code, str(backend), TOKEN], capture_output=True, text=True, env=e, cwd=str(backend), timeout=120)


def test_serve_mounts_the_wrapper_only_when_configured_and_never_in_public_mode(tmp_path):
    plain = _serve(tmp_path)
    assert "TYPE FastAPI" in plain.stdout and "EVID 200" in plain.stdout, plain.stdout + plain.stderr[-600:]
    tok = tokenfile(tmp_path)
    r = _serve(tmp_path, HIPPARCHUS_OPERATOR_TOKEN_FILE=str(tok))
    assert "TYPE OperatorAuth" in r.stdout and "EVID 200" in r.stdout and "HEALTH 200" in r.stdout, r.stdout + r.stderr[-600:]
    assert "JOBS 401 " in r.stdout                                       # no jobs DB here, so the authorised call is a 404 behind the wrapper
    assert "JOBS 401 404" in r.stdout
    pub = _serve(tmp_path, HIPPARCHUS_OPERATOR_TOKEN_FILE=str(tok), HIPPARCHUS_PUBLIC="1", HIPPARCHUS_TRUSTED_PROXY_HOPS="0")
    assert "TYPE PublicGuard" in pub.stdout and "OperatorAuth" not in pub.stdout          # stored-only public: the wrapper is never mounted
    assert "JOBS 404 404" in pub.stdout or "JOBS 405 405" in pub.stdout or "JOBS 4" in pub.stdout
    bad = _serve(tmp_path, HIPPARCHUS_OPERATOR_TOKEN_FILE=str(tokenfile(tmp_path, mode=0o644, name="bad")))
    assert bad.returncode != 0 and "OperatorAuthError" in bad.stderr and TOKEN not in bad.stderr + bad.stdout       # refuses to start
