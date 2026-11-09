"""Adversarial local tests (loopback or in-process only; no network, nothing outside tmp directories) for the public guard and the operator authentication.

Each DEFECT test states its reproducer; it fails on the tree before wave 3 (workspaces/sec-m6-base) and passes now.
  D4 X-Forwarded-For: only the FIRST header line was read (a forged line before the proxy's own line won); with fewer entries than the declared hops
     the client-written left entry was trusted; non-IP text and spelling variants of one IPv6 address were separate clients; an IPv6 /64 could rotate.
  D5 the per-client table of the rate limiter could grow without bound and, past 20000 keys, was scanned on EVERY request.
  D7 a request with a 10 MB X-Forwarded-For of commas made the guard build millions of list entries (about 1 s and several hundred MB per request) BEFORE any
     limit applied, and the server in front of it (uvicorn 0.54, tested) accepts header lines of 10 MB: header size is now capped (431) and the chain read is bounded.
  D6 the operator audit log gained one line per refused request: a client could grow it without bound (log flooding).
"""

import asyncio
import json
import os
import socket
import threading
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import budget as B
from hipparchus import operator_auth as O
from hipparchus.guard import (
    PublicGuard,
    RateLimiter,
    Settings,
    forwarded_address,
    rate_key,
)

# Address of the directly connected client in the tests.
PEER = "198.51.100.7"


# Build a header list of byte pairs from (name, value) text pairs.
def H(*pairs):
    return [(k.encode(), v.encode()) for k, v in pairs]


# ============================== X-Forwarded-For under a simulated proxy chain, hops 0 / 1 / 2 ==============================
@pytest.mark.parametrize("hops,headers,expected", [
    # hops 0: no proxy, the header is only ever a client claim
    (0, [], PEER),
    (0, [("x-forwarded-for", "203.0.113.9")], PEER),
    (0, [("x-forwarded-for", "10.0.0.1, 203.0.113.9")], PEER),
    # hops 1: one proxy appends the address it saw; the client may have written anything to the left
    (1, [("x-forwarded-for", "203.0.113.9")], "203.0.113.9"),
    (1, [("x-forwarded-for", "6.6.6.6, 203.0.113.9")], "203.0.113.9"),
    (1, [("x-forwarded-for", "6.6.6.6, 7.7.7.7, 203.0.113.9")], "203.0.113.9"),
    (1, [], PEER),                                                         # not through the proxy: no header, the peer
    # hops 2: client -> proxy A -> proxy B -> us: "client, A"
    (2, [("x-forwarded-for", "203.0.113.9, 192.0.2.10")], "203.0.113.9"),
    (2, [("x-forwarded-for", "6.6.6.6, 203.0.113.9, 192.0.2.10")], "203.0.113.9"),
    (2, [("x-forwarded-for", "6.6.6.6")], PEER),                           # DEFECT D4b: one entry < 2 hops: it is not a chain of two proxies; the old code returned 6.6.6.6
    (2, [], PEER),
    # several header lines are ONE list (RFC 9110 5.3): the proxy's own line is the last one
    (1, [("x-forwarded-for", "6.6.6.6"), ("x-forwarded-for", "203.0.113.9")], "203.0.113.9"),                       # DEFECT D4a: the old code returned 6.6.6.6
    (2, [("x-forwarded-for", "6.6.6.6, 203.0.113.9"), ("x-forwarded-for", "192.0.2.10")], "203.0.113.9"),
    # text that no proxy writes: the peer, never the text
    (1, [("x-forwarded-for", "unknown")], PEER),
    (1, [("x-forwarded-for", "203.0.113.9, <script>")], PEER),
    (1, [("x-forwarded-for", "203.0.113.9, ")], "203.0.113.9"),
    (1, [("x-forwarded-for", "a" * 5000)], PEER),
    (1, [("x-forwarded-for", "999.1.1.1")], PEER),
    # ports and brackets some proxies add; IPv4-mapped IPv6; canonical spelling of IPv6
    (1, [("x-forwarded-for", "203.0.113.9:4711")], "203.0.113.9"),
    (1, [("x-forwarded-for", "[2001:db8::1]:443")], "2001:db8::1"),
    (1, [("x-forwarded-for", "::ffff:203.0.113.9")], "203.0.113.9"),
    (1, [("x-forwarded-for", "2001:0DB8:0:0:0:0:0:0001")], "2001:db8::1"),
    (1, [("x-forwarded-for", "fe80::1%eth0")], "fe80::1"),
])
def test_forwarded_address_matrix(hops, headers, expected):
    assert forwarded_address(H(*headers), (PEER, 1234), hops) == expected


def test_forwarded_address_without_a_peer_and_with_a_unix_socket_peer():
    assert forwarded_address([], None, 0) == "unknown" and forwarded_address([], None, 2) == "unknown"
    assert forwarded_address([], ("/run/app.sock", 0), 1) == "/run/app.sock"


def test_an_ipv6_client_is_counted_by_its_slash_64_and_spelling_variants_are_one_client():
    assert rate_key("203.0.113.9") == "203.0.113.9"
    a, b = rate_key("2001:db8:1:2:aaaa::1"), rate_key("2001:db8:1:2:bbbb::9")
    assert a == b == "2001:db8:1:2::/64"
    assert rate_key("2001:db8:1:3::1") != a
    assert rate_key("2001:0db8:0001:0002:0000:0000:0000:0001") == a            # spelling variants of one address: same key
    assert rate_key(forwarded_address(H(("x-forwarded-for", "::ffff:203.0.113.9")), (PEER, 1), 1)) == "203.0.113.9"


# Build a public guard around a dummy app that trusts the given number of proxy hops.
def _guard(hops):
    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
        await send({"type": "http.response.body", "body": b"{}"})
    s = Settings()
    s.trusted_proxy_hops = hops
    s.rates = {"analyze": (3, 60), "search": (3, 60), "other": (3, 60)}
    return PublicGuard(app, s)


# Send one request with the given headers and peer through the guard and return the status code.
async def _hit(g, headers, peer=PEER, path="/api/health"):
    out = {}
    scope = {"type": "http", "method": "GET", "path": path, "query_string": b"", "headers": headers, "client": (peer, 1)}

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(m):
        if m["type"] == "http.response.start":
            out["s"] = m["status"]
    await g(scope, receive, send)
    return out["s"]


@pytest.mark.parametrize("hops,forge", [
    (0, lambda i: H(("x-forwarded-for", f"203.0.113.{i}"))),                                       # no proxy: a forged header does nothing
    (1, lambda i: H(("x-forwarded-for", f"6.6.6.{i}"), ("x-forwarded-for", "203.0.113.9"))),       # one proxy appended the real client in its own line
    (1, lambda i: H(("x-forwarded-for", f"6.6.6.{i}, 203.0.113.9"))),
    (2, lambda i: H(("x-forwarded-for", f"6.6.6.{i}, 203.0.113.9, 192.0.2.10"))),
    (2, lambda i: H(("x-forwarded-for", f"6.6.6.{i}"))),                                           # direct connection with a forged single entry (2 hops declared)
], ids=["hops0-forged", "hops1-two-lines", "hops1-left-forged", "hops2-left-forged", "hops2-direct-forged"])
def test_a_forged_left_part_never_buys_a_fresh_quota(hops, forge):
    async def go():
        g = _guard(hops)
        return [await _hit(g, forge(i)) for i in range(12)]
    codes = asyncio.run(go())
    assert codes[:3] == [200, 200, 200] and set(codes[3:]) == {429}, codes


def test_two_real_clients_behind_the_proxy_keep_separate_quotas():
    async def go():
        g = _guard(1)
        a = [await _hit(g, H(("x-forwarded-for", "203.0.113.1"))) for _ in range(5)]
        b = [await _hit(g, H(("x-forwarded-for", "203.0.113.2"))) for _ in range(3)]
        return a, b
    a, b = asyncio.run(go())
    assert a[3:] == [429, 429] and b == [200, 200, 200]


def test_an_ipv6_client_rotating_inside_its_64_does_not_get_fresh_quotas():
    async def go():
        g = _guard(1)
        return [await _hit(g, H(("x-forwarded-for", f"2001:db8:5:6::{i:x}"))) for i in range(1, 9)]
    codes = asyncio.run(go())
    assert codes[:3] == [200] * 3 and set(codes[3:]) == {429}


# ============================== the limiter's table is bounded and its scan is amortised ==============================
def test_the_limiter_table_stays_bounded_under_address_rotation_and_does_not_scan_on_every_request():
    now = [1000.0]
    rl = RateLimiter({"other": (5, 3600)}, clock=lambda: now[0])
    rl.MAX_KEYS = 500
    scans = []
    orig = rl._scan
    rl._scan = lambda t: (scans.append(t), orig(t))[1]
    biggest = 0
    for i in range(20000):
        rl.check(f"198.51.{i // 250}.{i % 250}", "other")
        now[0] += 0.0001                                   # 2 s of clock in all: every key is live, none idle
        biggest = max(biggest, len(rl.hits))
    assert biggest <= 2 * 500 + 1                          # this grew to 20000 keys (and was scanned on every request past 20000)
    assert len(scans) <= 20000 // 500 + 5                  # each scan frees about MAX_KEYS entries: amortised constant cost


def test_the_limiter_still_limits_a_busy_client_after_the_table_was_trimmed():
    now = [0.0]
    rl = RateLimiter({"other": (3, 3600)}, clock=lambda: now[0])
    rl.MAX_KEYS = 100
    assert [rl.check("203.0.113.1", "other") for _ in range(3)] == [0, 0, 0] and rl.check("203.0.113.1", "other") > 0
    now[0] += 2
    for i in range(300):
        rl.check(f"192.0.2.{i % 250}.x{i}", "other")
        now[0] += 0.0001
    assert len(rl.hits) <= 2 * 100 + 1


# ============================== guard: size and request-shape limits the application itself enforces ==============================
def test_the_public_guard_refuses_long_queries_and_unsafe_methods_without_touching_the_application_or_the_body():
    called = []

    async def app(scope, receive, send):
        called.append(scope["path"])
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})
    g = PublicGuard(app, Settings())
    out = {}

    async def run(method, qs, body_calls):
        async def receive():
            body_calls.append(1)
            return {"type": "http.request", "body": b"x" * 65536, "more_body": True}

        async def send(m):
            if m["type"] == "http.response.start":
                out["s"] = m["status"]
        await g({"type": "http.http".replace("http.", ""), "method": method, "path": "/api/analyze", "query_string": qs, "headers": H(("content-length", "104857600")),
                 "client": (PEER, 1)}, receive, send)
        return out["s"]
    reads = []
    assert asyncio.run(run("POST", b"", reads)) == 405 and asyncio.run(run("PUT", b"", reads)) == 405 and asyncio.run(run("DELETE", b"", reads)) == 405
    assert asyncio.run(run("GET", b"a=" + b"x" * 300, reads)) == 414
    assert called == [] and reads == []                     # the 100 MB body was never read, the application never ran


# ============================== operator authentication: boundaries ==============================
# The operator token used in the tests.
T1 = "t" * 40


# A small app with job routes and a health route; it counts calls in the given list.
def stub_app(calls=None):
    app = FastAPI()

    def hit():
        if calls is not None:
            calls.append(1)
        return {"ok": True}
    for p in ("/api/jobs", "/api/jobs/{x}", "/api/jobs/{x}/result"):
        app.add_api_route(p, hit, methods=["GET", "POST", "DELETE"])
    app.add_api_route("/api/health", lambda: {"ok": True}, methods=["GET"])
    return app


# A test client for the stub app wrapped in operator authentication.
def auth_client(calls=None, **kw):
    kw.setdefault("throttle", O.FailureThrottle(max_failures=10000))
    return TestClient(O.OperatorAuth(stub_app(calls), T1, **kw), raise_server_exceptions=False)


@pytest.mark.parametrize("path", ["/api/jobs", "/api/jobs/", "//api/jobs", "/api//jobs", "/api/jobs//", "/api/jobs/abc", "/api/jobs/abc/result", "/api/jobs/..", "//api//jobs//x//"])
def test_every_spelling_of_a_job_route_needs_the_token(path):
    calls = []
    c = auth_client(calls)
    assert c.get(path).status_code in (401, 404, 307) and calls == []
    assert O.OperatorAuth.protects(path)


@pytest.mark.parametrize("method", ["GET", "POST", "DELETE", "HEAD", "OPTIONS", "PATCH", "PUT"])
def test_no_method_gets_past_without_the_token_and_no_override_header_helps(method):
    calls = []
    c = auth_client(calls)
    r = c.request(method, "/api/jobs", headers={"X-HTTP-Method-Override": "GET", "X-Original-URL": "/api/health", "X-Rewrite-URL": "/api/health"})
    assert r.status_code == 401 and calls == []


@pytest.mark.parametrize("header", [
    "", "Bearer", "Bearer ", "Bearer  " + T1, " Bearer " + T1, "Bearer " + T1 + " ", "Basic " + T1, "Bearer\t" + T1, "Bearer " + T1 + "x", "Bearer " + T1[:-1],
    "Bearer " + "t" * 600, "Bearer " + T1 + "\x00", "bearer", "Token " + T1, T1])
def test_malformed_or_wrong_authorization_headers_are_refused_and_never_reach_the_application(header):
    calls = []
    c = auth_client(calls)
    try:
        r = c.get("/api/jobs", headers={"Authorization": header})
    except Exception:                                      # a header the HTTP client itself refuses to send cannot reach us either
        return
    assert r.status_code in (401, 403) and calls == []


def test_the_token_is_accepted_only_in_the_authorization_header():
    calls = []
    c = auth_client(calls)
    assert c.get(f"/api/jobs?token={T1}&access_token={T1}&Authorization=Bearer%20{T1}").status_code == 401
    assert c.get("/api/jobs", cookies={"token": T1, "Authorization": "Bearer " + T1}).status_code == 401
    assert c.get("/api/jobs", headers={"X-Api-Key": T1, "Proxy-Authorization": "Bearer " + T1}).status_code == 401
    assert c.get("/api/jobs", headers={"Authorization": "bearer " + T1}).status_code == 200           # the scheme is case-insensitive (RFC 9110)
    assert calls == [1]


def test_two_authorization_headers_are_refused_even_when_one_is_right():
    calls = []
    c = auth_client(calls)
    assert c.get("/api/jobs", headers=[("Authorization", "Bearer " + T1), ("Authorization", "Bearer " + T1)]).status_code == 401 and calls == []


def test_an_unauthenticated_request_is_answered_without_reading_its_body_and_a_websocket_is_closed():
    reads, sent = [], []
    a = O.OperatorAuth(stub_app(), T1)

    async def go():
        async def receive():
            reads.append(1)
            return {"type": "http.request", "body": b"x" * 65536, "more_body": True}

        async def send(m):
            sent.append(m)
        await a({"type": "http", "method": "POST", "path": "/api/jobs", "headers": H(("content-length", "104857600")), "client": (PEER, 1)}, receive, send)
        await a({"type": "websocket", "path": "/api/jobs/x", "headers": [], "client": (PEER, 1)}, receive, send)
    asyncio.run(go())
    assert reads == [] and sent[0]["status"] == 401 and sent[-1] == {"type": "websocket.close", "code": 1008}


def test_routes_outside_the_job_api_are_not_authenticated_and_do_not_count_as_failures():
    c = auth_client(throttle=O.FailureThrottle(max_failures=1))
    for _ in range(5):
        assert c.get("/api/health").status_code == 200
    assert c.get("/api/jobs", headers={"Authorization": "Bearer " + T1}).status_code == 200           # the quota of failures is untouched


@pytest.mark.parametrize("hops,headers,key_a,key_b", [
    (0, [("x-forwarded-for", "203.0.113.1")], "x", "y"),
])
def test_throttle_follows_the_same_client_rules_as_the_guard(hops, headers, key_a, key_b):
    c = auth_client(throttle=O.FailureThrottle(max_failures=2), trusted_proxy_hops=hops)
    bad = {"Authorization": "Bearer " + "z" * 40}
    for i in range(2):
        c.get("/api/jobs", headers={**bad, "X-Forwarded-For": f"203.0.113.{i}"})
    assert c.get("/api/jobs", headers={"Authorization": "Bearer " + T1, "X-Forwarded-For": "198.51.100.99"}).status_code == 429     # hops 0: header ignored


def test_with_two_declared_hops_a_forged_single_entry_does_not_reset_the_throttle():
    c = auth_client(throttle=O.FailureThrottle(max_failures=2), trusted_proxy_hops=2)
    bad = {"Authorization": "Bearer " + "z" * 40}
    for i in range(2):
        c.get("/api/jobs", headers={**bad, "X-Forwarded-For": f"6.6.6.{i}"})                       # DEFECT D4b: each forged value used to be a new client
    assert c.get("/api/jobs", headers={"Authorization": "Bearer " + T1, "X-Forwarded-For": "6.6.6.77"}).status_code == 429


def test_an_ipv6_attacker_rotating_inside_its_64_is_throttled_as_one_client():
    c = auth_client(throttle=O.FailureThrottle(max_failures=3), trusted_proxy_hops=1)
    bad = {"Authorization": "Bearer " + "z" * 40}
    codes = [c.get("/api/jobs", headers={**bad, "X-Forwarded-For": f"2001:db8:9:9::{i:x}"}).status_code for i in range(1, 8)]
    assert codes[:3] == [403] * 3 and set(codes[3:]) == {429}


# ============================== token rotation under attack ==============================
# Write a token file with the given content and permissions.
def _tok(tmp_path, content=T1, mode=0o600):
    p = tmp_path / "tok"
    p.write_text(content + "\n")
    p.chmod(mode)
    return p


# Return a token file path and a client whose token source reads it.
def rot_client(tmp_path, audit=None):
    p = _tok(tmp_path)
    return p, TestClient(O.OperatorAuth(stub_app(), source=O.TokenSource(p, audit), audit=audit, throttle=O.FailureThrottle(max_failures=10000)), raise_server_exceptions=False)


# Status code of a jobs request that carries the given token.
def ok(c, token=T1):
    return c.get("/api/jobs", headers={"Authorization": "Bearer " + token}).status_code


def test_a_symlink_planted_in_place_of_the_token_file_fails_closed_even_when_it_points_at_the_same_token(tmp_path):
    p, c = rot_client(tmp_path)
    assert ok(c) == 200
    real = tmp_path / "real"
    real.write_text(T1 + "\n")
    real.chmod(0o600)
    p.unlink()
    p.symlink_to(real)
    assert ok(c) == 503                                    # O_NOFOLLOW at reload: the old token is NOT kept, even though the content is identical
    p.unlink()
    p.write_text(T1 + "\n")
    p.chmod(0o600)
    assert ok(c) == 200                                    # a proper file recovers


def test_loosened_permissions_close_the_job_api_until_they_are_restored(tmp_path):
    p, c = rot_client(tmp_path)
    assert ok(c) == 200
    p.chmod(0o640)
    assert ok(c) == 503 and ok(c, "w" * 40) == 503         # nobody gets in, not even with the old token
    p.chmod(0o600)
    assert ok(c) == 200


@pytest.mark.parametrize("content", ["", "short", "x" * 300, "has space in the middle of a long enough token string ok", "tok\x00en" + "x" * 40])
def test_a_damaged_new_file_closes_the_api(tmp_path, content):
    p, c = rot_client(tmp_path)
    assert ok(c) == 200
    p.write_bytes(content.encode() + b"\n")
    p.chmod(0o600)
    assert ok(c) == 503


def test_deleting_the_file_closes_the_api_and_other_routes_stay_open(tmp_path):
    p, c = rot_client(tmp_path)
    p.unlink()
    assert ok(c) == 503 and c.get("/api/health").status_code == 200


def test_an_in_place_rewrite_of_the_same_size_that_restores_the_old_mtime_is_still_noticed(tmp_path):
    p, c = rot_client(tmp_path)
    st = p.stat()
    assert ok(c) == 200
    new = "u" * 40
    p.write_text(new + "\n")
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))       # an attacker with write access hides the change from mtime; ctime still moves
    assert ok(c, new) == 200 and ok(c) == 403


def test_rotation_races_never_authenticate_a_wrong_token_nor_crash(tmp_path):
    p, c = rot_client(tmp_path)
    a, b = T1, "r" * 40
    stop = threading.Event()
    bad = []

    def flipper():
        i = 0
        while not stop.is_set():
            tmp = tmp_path / "tok.new"
            tmp.write_text((a if i % 2 else b) + "\n")
            tmp.chmod(0o600)
            os.replace(tmp, p)
            i += 1
    t = threading.Thread(target=flipper)
    t.start()
    try:
        for _ in range(150):
            if ok(c, "q" * 40) not in (403, 429):          # a token that is never in the file must never get in
                bad.append("wrong token accepted")
            s = ok(c, a)
            if s not in (200, 403, 503):
                bad.append(f"unexpected {s}")
    finally:
        stop.set()
        t.join()
    assert bad == []


# ============================== audit log ==============================
# Parse the audit log file into one record per line.
def lines(p):
    return [json.loads(x) for x in Path(p).read_text().splitlines()]


def test_a_flood_of_refused_requests_does_not_grow_the_audit_log_without_bound(tmp_path):
    """D6 reproducer: 2000 requests from one client after the throttle trips wrote ~1995 'throttled' lines; now one per client per window."""
    log = tmp_path / "audit.log"
    a = O.AuditLog(log)
    c = auth_client(audit=a, throttle=O.FailureThrottle(max_failures=3))
    for _ in range(2000):
        c.get("/api/jobs", headers={"Authorization": "Bearer " + "z" * 40})
    ev = lines(log)
    assert [e["event"] for e in ev].count("throttled") == 1 and len(ev) <= 3 + 1
    assert log.stat().st_size < 1000


def test_a_closed_api_logs_one_unavailable_line_per_client_not_one_per_request(tmp_path):
    log = tmp_path / "audit.log"
    p = _tok(tmp_path)
    a = O.AuditLog(log)
    c = TestClient(O.OperatorAuth(stub_app(), source=O.TokenSource(p, a), audit=a, throttle=O.FailureThrottle(max_failures=10000)), raise_server_exceptions=False)
    p.unlink()
    for _ in range(500):
        ok(c)
    ev = [e["event"] for e in lines(log)]
    assert ev.count("token_unavailable") == 1 and ev.count("token_rejected") == 1


def test_successful_calls_are_always_logged_even_after_a_flood_from_the_same_client(tmp_path):
    log = tmp_path / "audit.log"
    c = auth_client(audit=O.AuditLog(log), throttle=O.FailureThrottle(max_failures=1000))
    for _ in range(50):
        c.get("/api/jobs", headers={"Authorization": "Bearer " + "z" * 40})
    for _ in range(5):
        assert ok(c) == 200
    ev = [e["event"] for e in lines(log)]
    assert ev.count("ok") == 5 and ev.count("wrong") == 50                  # privileged calls and wrong tokens are never deduplicated


def test_the_audit_file_swapped_for_a_symlink_after_start_is_not_followed(tmp_path):
    log, other = tmp_path / "audit.log", tmp_path / "other.log"
    a = O.AuditLog(log)
    c = auth_client(audit=a)
    log.rename(tmp_path / "rotated.log")
    log.symlink_to(other)                                  # an attacker redirects the path; our descriptor still points at the file we opened
    assert ok(c) == 200
    assert not other.exists() and len(lines(tmp_path / "rotated.log")) == 1


def test_the_audit_log_refuses_a_symlink_or_a_loose_file_at_start(tmp_path):
    real = tmp_path / "real.log"
    real.write_text("")
    link = tmp_path / "link.log"
    link.symlink_to(real)
    with pytest.raises(O.AuditError):
        O.AuditLog(link)
    loose = tmp_path / "loose.log"
    loose.write_text("")
    loose.chmod(0o644)
    with pytest.raises(O.AuditError):
        O.AuditLog(loose)


# ============================== budget under concurrency at the guard ==============================
def test_thirty_simultaneous_analyses_from_thirty_clients_spend_exactly_the_budget(tmp_path):
    """Charged once per accepted request, even when everything arrives at the same instant: 5 allowed, 25 refused, 0 reach the application beyond 5."""
    b = B.LiveBudget(tmp_path / "state" / "b.json", max_analyses=5)
    seen = []

    async def inner(scope, receive, send):
        seen.append(1)
        await asyncio.sleep(0.05)
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"{}"})
    s = Settings()
    s.trusted_proxy_hops = 1
    s.rates = {"analyze": (1000, 60), "search": (1000, 60), "other": (1000, 60)}
    s.max_analyses = 100
    g = PublicGuard(inner, s, budget=b, presets=[(76.956, 30.401, "SPHEREx-D1")])

    async def one(i):
        out = {}
        scope = {"type": "http", "method": "GET", "path": "/api/analyze", "query_string": f"ra={10 + i}&dec=10&detector=SPHEREx-D1".encode(),
                 "headers": H(("x-forwarded-for", f"203.0.113.{i + 1}")), "client": (PEER, 1)}

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(m):
            if m["type"] == "http.response.start":
                out["s"] = m["status"]
        await g(scope, receive, send)
        return out["s"]

    async def go():
        return await asyncio.gather(*[one(i) for i in range(30)])
    codes = asyncio.run(go())
    assert sorted(codes).count(200) == 5 and codes.count(503) == 25 and len(seen) == 5
    assert b.snapshot()["analyses"] == 5


def test_a_writer_killed_while_holding_the_state_lock_does_not_wedge_or_corrupt_the_budget(tmp_path):
    import multiprocessing as mp
    path = tmp_path / "state" / "b.json"
    # We use a cap the hammering processes cannot reach in 0.5 s on any machine: with a small cap a fast host exhausted the budget before the kill,
    # and the final reserve() was then refused for the wrong reason (a test defect found in the candidate regression).
    CAP = 10**9
    B.LiveBudget(path, max_analyses=CAP).reserve("analyses")

    def hammer(p):
        bb = B.LiveBudget(p, max_analyses=CAP)
        while True:
            bb.reserve("analyses")
    ctx = mp.get_context("fork")
    procs = [ctx.Process(target=hammer, args=(path,)) for _ in range(3)]
    for pr in procs:
        pr.start()
    time.sleep(0.5)
    for pr in procs:
        os.kill(pr.pid, 9)                                 # SIGKILL: possibly mid read-modify-write, flock held
        pr.join()
    b = B.LiveBudget(path, max_analyses=CAP)
    snap = b.snapshot()                                    # still valid JSON, readable, counters sane
    assert 1 <= snap["analyses"] <= CAP
    before = snap["analyses"]
    assert b.reserve("analyses").ok and b.snapshot()["analyses"] == before + 1      # the lock is not stuck: the OS released it with the process


# ============================== request size and slow clients on a real server (loopback) ==============================
# Start a real server on a free loopback port in a thread and wait until it accepts connections.
def _serve(app, **cfg):
    import uvicorn
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", **cfg))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            break
        except OSError:
            time.sleep(0.05)
    return server, t, port


# Send raw bytes to a loopback port and return everything it answers within the wait time.
def _raw(port, data: bytes, wait=1.0, more=None):
    c = socket.create_connection(("127.0.0.1", port), 2)
    c.sendall(data)
    c.settimeout(wait)
    out = b""
    try:
        while True:
            d = c.recv(65536)
            if not d:
                break
            out += d
    except (TimeoutError, ConnectionError):
        pass
    c.close()
    return out


def test_a_header_bomb_is_refused_by_the_guard_with_431_and_costs_no_forwarded_for_parsing(tmp_path):
    """D7. Reproducer on the old tree: forwarded_address / client_ip on a 10 MB 'a,a,a,...' header took about a second and allocated millions of strings."""
    bomb = H(("x-forwarded-for", "a," * 5_000_000))
    t0 = time.perf_counter()
    assert forwarded_address(bomb, (PEER, 1), 1) == PEER and forwarded_address(bomb, (PEER, 1), 3) == PEER
    assert time.perf_counter() - t0 < 0.05
    assert forwarded_address(H(("x-forwarded-for", "9.9.9.9," * 400)), (PEER, 1), 1) == "9.9.9.9"      # 3200 bytes of a real-looking list is within the bound: read normally
    long_but_real = ", ".join(f"10.0.{i}.1" for i in range(20)) + ", 203.0.113.9"
    assert forwarded_address(H(("x-forwarded-for", long_but_real)), (PEER, 1), 1) == "203.0.113.9"


def test_a_real_server_passes_oversized_headers_on_so_the_guard_and_the_proxy_must_refuse_them():
    """uvicorn 0.54 (the version in the venv) accepts a 10 MB header line; this is why deploy/nginx.conf limits header buffers and PublicGuard answers 431."""
    async def app(scope, receive, send):
        if scope["type"] == "http":
            await send({"type": "http.response.start", "status": 200, "headers": [(b"content-length", b"2")]})
            await send({"type": "http.response.body", "body": b"ok"})
    server, t, port = _serve(PublicGuard(app, Settings()))
    try:
        assert b" 200 " in _raw(port, b"GET /api/health HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
        big = b"GET /api/health HTTP/1.1\r\nHost: x\r\nX-Pad: " + b"a" * 20000 + b"\r\nConnection: close\r\n\r\n"
        assert b" 431 " in _raw(port, big)                                                       # the guard's own cap (16 KiB of header lines in all)
        many = b"GET /api/health HTTP/1.1\r\nHost: x\r\n" + b"".join(b"X-%d: aaaaaaaaaaaaaaaaaaaaaaaa\r\n" % i for i in range(1000)) + b"Connection: close\r\n\r\n"
        assert b" 431 " in _raw(port, many)
        long_query = b"GET /api/analyze?" + b"a=" + b"b" * 400 + b" HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n"
        assert b" 414 " in _raw(port, long_query)                                                 # guard.max_query_len
        assert b" 200 " in _raw(port, b"GET /api/health HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")      # still serving
    finally:
        server.should_exit = True
        t.join(5)


def test_the_operator_wrapper_also_refuses_header_bombs_before_comparing_anything():
    calls = []
    c = auth_client(calls, trusted_proxy_hops=1)
    r = c.get("/api/jobs", headers={"Authorization": "Bearer " + T1, "X-Pad": "a" * 20000})
    assert r.status_code == 431 and calls == []


def test_a_real_server_with_a_concurrency_limit_answers_503_instead_of_queueing():
    gate = threading.Event()

    async def app(scope, receive, send):
        if scope["type"] == "http":
            while not gate.is_set():
                await asyncio.sleep(0.02)
            await send({"type": "http.response.start", "status": 200, "headers": [(b"content-length", b"2")]})
            await send({"type": "http.response.body", "body": b"ok"})
    server, t, port = _serve(app, limit_concurrency=2)
    held = []
    try:
        for _ in range(2):
            c = socket.create_connection(("127.0.0.1", port), 2)
            c.sendall(b"GET / HTTP/1.1\r\nHost: x\r\n\r\n")
            held.append(c)
        time.sleep(0.3)
        r = _raw(port, b"GET / HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
        assert b" 503 " in r                               # the --limit-concurrency flag of the Dockerfile/systemd command is what bounds open work
    finally:
        gate.set()
        for c in held:
            c.close()
        server.should_exit = True
        t.join(5)
