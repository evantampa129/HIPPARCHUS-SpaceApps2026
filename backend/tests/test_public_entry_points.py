"""Every public entry point obeys the same outbound policy, and the slow routes cannot be reached by another spelling of the URL.

Offline demonstration and stored-only public mode: ZERO outbound connection attempts on EVERY GET route (the application is called under a fail-closed
network guard). With the operator opt-in (public + HIPPARCHUS_PUBLIC_LIVE=1) only the four routes that reach IRSA or CDS attempt connections. Each scenario
runs in its own interpreter because the mode is read from the environment when the modules are imported. No real network is used."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

# Backend folder, put on the path of each child interpreter.
BACKEND = Path(__file__).resolve().parents[1]
# Script run in a child interpreter: lists every route of the app and calls each one under the network guard.
ENUM = r'''
import json, os, re, sys, tempfile
from pathlib import Path
backend = sys.argv[1]; live = len(sys.argv) > 2 and sys.argv[2] == "live"; offline = len(sys.argv) > 2 and sys.argv[2] == "offline"
sys.path[:0] = [backend, backend + "/tests"]
tmp = Path(tempfile.mkdtemp(prefix="routes-"))
os.environ.update(HIPPARCHUS_PUBLIC="0" if offline else "1", HIPPARCHUS_CACHE_DIR=str(tmp / "cache"), HIPPARCHUS_RUNTIME_MANIFEST_DIR=str(tmp / "runtime"))
if live: os.environ["HIPPARCHUS_PUBLIC_LIVE"] = "1"
if offline: os.environ["HIPPARCHUS_OFFLINE"] = "1"
import network_guard as G
G.install()
from fastapi.testclient import TestClient
from hipparchus import serve
SAMPLES = {"candidate_id": "hc-6f2e8ca680bf", "obs_id": "2026W38_1A_0673_1", "case": "rw_aur", "aid": "0000000000000000", "pid": "1", "ref": "2025W36_1A_0233_2",
           "target_id": "rw_aur", "kind": "diff"}
QUERY = {"/api/analyze": {"ra": 10.0, "dec": 10.0, "detector": "SPHEREx-D1", "limit": 2}, "/api/observations": {"ra": 10.0, "dec": 10.0},
         "/api/explore/resolve": {"name": "Zeta Test Star"}}   # RULE CHANGE (owner 2026-12-16): Betelgeuse is in the stored SIMBAD table and now answers without a connection; the route check needs a name that is not listed
c = TestClient(serve.app)
spec = c.get("/api/openapi.json").json() if c.get("/api/openapi.json").status_code == 200 else {"paths": {}}
paths = set(spec.get("paths", {}))
# the routers mounted next to the sub-application are not in its OpenAPI: add them from the main app's own list
main = c.get("/openapi.json")
if main.status_code == 200: paths |= {p for p in main.json().get("paths", {})}
rows = []
for tpl in sorted(paths):
    url = tpl if tpl.startswith("/api") else "/api" + tpl
    url = re.sub(r"\{(\w+)\}", lambda m: SAMPLES.get(m.group(1), "x"), url)
    url = url.replace("{case}.zip", "rw_aur.zip")
    before = len(G.ATTEMPTS)
    try:
        r = c.get(url, params=QUERY.get(tpl if tpl.startswith("/api") else "/api" + tpl))
        st = r.status_code
    except Exception as e:
        st = f"exception {type(e).__name__}"
    rows.append({"route": tpl, "status": st, "refused_connection_attempts": len(G.ATTEMPTS) - before})
bodies = {}
for p in ("/api/explore/hips", "/api/explore/resolve"):
    r = c.get(p, params=QUERY.get(p)); bodies[p] = [r.status_code, r.json() if r.headers.get("content-type", "").startswith("application/json") else None]
print("RESULT" + json.dumps({"mode": "offline" if offline else ("public+live" if live else "public (stored-only default)"), "bodies": bodies, "routes": rows, "total_attempts": len(G.ATTEMPTS),
                             "hosts": sorted({a.split(":", 1)[1] for a in G.ATTEMPTS})}))
'''
# Script run in a child interpreter: sends many spellings of the slow routes' URLs through the guard.
VARIANTS = r'''
import asyncio, json, os, sys, tempfile
from pathlib import Path
backend = sys.argv[1]; sys.path[:0] = [backend, backend + "/tests"]
tmp = Path(tempfile.mkdtemp(prefix="variants-"))
os.environ.update(HIPPARCHUS_PUBLIC="1", HIPPARCHUS_PUBLIC_LIVE="1", HIPPARCHUS_CACHE_DIR=str(tmp / "c"), HIPPARCHUS_RUNTIME_MANIFEST_DIR=str(tmp / "m"))
import network_guard as G
G.install()
from hipparchus import serve

async def call(path: str, query: bytes, raw: str | None = None):
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "path": path, "raw_path": (raw or path).encode(), "query_string": query,
             "headers": [(b"host", b"x")], "client": ("203.0.113.9", 1234), "server": ("x", 80), "scheme": "http", "root_path": ""}
    out = {"status": None, "body": b""}
    done = False
    async def receive():
        nonlocal done
        if done: await asyncio.sleep(3600)
        done = True; return {"type": "http.request", "body": b"", "more_body": False}
    async def send(m):
        if m["type"] == "http.response.start": out["status"] = m["status"]
        elif m["type"] == "http.response.body": out["body"] += m.get("body", b"")
    await serve.app(scope, receive, send)
    return out["status"], out["body"][:2000]

VARIANTS = ["/api/analyze", "/api/analyze/", "//api/analyze", "/api//analyze", "/api/./analyze", "/API/analyze", "/api/analyze/.", "/api/analyze%20", "/api/Analyze", "/api/analyze;x=1", "/api/analyze/index", "/api/observations/", "//api/observations", "/api//observations"]
rows = []
for v in VARIANTS:
    st, body = asyncio.run(call(v, b"ra=999&dec=0&detector=SPHEREx-D1" if "analyze" in v else b"ra=999&dec=0"))
    text = body.decode("latin-1")
    try: detail = json.loads(body.decode("latin-1") if len(body) < 200 else text).get("detail")
    except Exception: detail = None
    # PublicGuard answers with a STRING detail; FastAPI's own validation answers with a LIST of errors.
    who = "guard" if isinstance(detail, str) and st in (422, 429) else ("application (guard bypassed)" if isinstance(detail, list) else "not routed" if st in (404, 405) else f"other({st}: {text[:40]})")
    rows.append({"path": v, "status": st, "handled_by": who, "snippet": text[:90]})
print("RESULT" + json.dumps(rows))
'''
# The four routes that may reach IRSA or CDS when the operator opt-in is set.
LIVE_ROUTES = {"/analyze", "/observations", "/explore/hips", "/explore/resolve"}


# Run a script in a fresh interpreter (the mode is read at import) and return its JSON result.
def run(script: str, *args: str, timeout=240) -> dict:
    site = next((Path(sys.prefix) / "lib").glob("python3.*/site-packages"))
    env = {"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "/tmp"), "PYTHONPATH": f"{BACKEND}:{site}", "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([sys.executable, "-S", "-c", script, str(BACKEND), *args], capture_output=True, text=True, env=env, timeout=timeout, cwd=str(BACKEND))
    line = next((l for l in r.stdout.splitlines() if l.startswith("RESULT")), None)
    assert line, r.stdout[-600:] + r.stderr[-1500:]
    return json.loads(line[6:])


# One route enumeration shared by the stored-only tests.
@pytest.fixture(scope="module")
def stored_only():
    return run(ENUM)


def test_stored_only_mode_makes_no_outbound_attempt_on_any_route(stored_only):
    assert len(stored_only["routes"]) >= 20, "the enumeration must cover the whole application"
    offenders = [r for r in stored_only["routes"] if r["refused_connection_attempts"]]
    assert offenders == [] and stored_only["total_attempts"] == 0 and stored_only["hosts"] == []
    assert all(isinstance(r["status"], int) and r["status"] != 500 for r in stored_only["routes"]), "no route may crash"


def test_the_two_formerly_outbound_routes_answer_with_explicit_unavailable_states(stored_only):
    st, hips = stored_only["bodies"]["/api/explore/hips"]
    assert st == 200 and hips["spherex_available"] is False and hips["checked_at"] == "not probed" and hips["channels_um"]
    assert all(layer["status"]["ok"] is False and "disabled on this server" in layer["status"]["message"] for layer in hips["layers"])
    assert "not probed" in hips["channels_source"]
    st, res = stored_only["bodies"]["/api/explore/resolve"]
    assert st == 503 and "disabled on this server" in res["detail"] and "Enter the coordinates" in res["detail"]


def test_offline_demonstration_mode_makes_no_outbound_attempt_on_any_route():
    r = run(ENUM, "offline")
    assert r["total_attempts"] == 0 and [x for x in r["routes"] if x["refused_connection_attempts"]] == []


def test_the_operator_opt_in_attempts_connections_only_on_the_four_expected_routes():
    r = run(ENUM, "live")
    attempting = {x["route"] for x in r["routes"] if x["refused_connection_attempts"]}
    assert attempting == LIVE_ROUTES, attempting
    assert all(isinstance(x["status"], int) and x["status"] != 500 for x in r["routes"])


def test_no_other_spelling_of_the_slow_routes_bypasses_the_guard():
    rows = run(VARIANTS)
    by = {x["path"]: x["handled_by"] for x in rows}
    assert by["/api/analyze"] == "guard" and by["/api/analyze/"] == "guard" and by["/api/observations/"] == "guard"
    assert [p for p, who in by.items() if "bypassed" in who] == [], by


# ---- X-Forwarded-For trust (characterisation of the guard, no application involved) ----
import asyncio

from hipparchus.guard import PublicGuard, Settings


# Build a public guard around a dummy app that trusts the given number of proxy hops.
def _guard(hops: int):
    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
        await send({"type": "http.response.body", "body": b"{}"})
    s = Settings(); s.trusted_proxy_hops = hops
    return PublicGuard(app, s)


# Send one request through the guard with the given X-Forwarded-For value and return the status code.
async def _hit(g, xff: str | None, peer="198.51.100.7"):
    headers = [(b"x-forwarded-for", xff.encode())] if xff else []
    scope = {"type": "http", "method": "GET", "path": "/api/analyze", "query_string": b"ra=10&dec=10&detector=SPHEREx-D1&limit=2", "headers": headers, "client": (peer, 1)}
    out = {}
    async def receive(): return {"type": "http.request", "body": b"", "more_body": False}
    async def send(m):
        if m["type"] == "http.response.start": out["s"] = m["status"]
    await g(scope, receive, send)
    return out["s"]


def test_forwarded_for_header_defeats_the_per_client_limit_when_one_proxy_hop_is_trusted_but_there_is_no_proxy():
    """Characterisation: with trusted_proxy_hops=1 (the default) a client that talks to the server DIRECTLY chooses its own 'address'."""
    async def go():
        g = _guard(1)
        spoofed = [await _hit(g, f"10.0.0.{i}") for i in range(20)]
        honest = [await _hit(_guard(1), None) for _ in range(1)]
        g2 = _guard(1)
        same = [await _hit(g2, None) for _ in range(14)]
        return spoofed, same
    spoofed, same = asyncio.run(go())
    assert 429 not in spoofed, "each forged address got its own fresh quota (the per-IP limit is bypassed)"
    assert same.count(429) >= 1, "without the header the real peer is limited after 12 requests"


def test_with_zero_trusted_hops_the_header_is_ignored_and_the_limit_holds():
    async def go():
        g = _guard(0)
        return [await _hit(g, f"10.0.0.{i}") for i in range(20)]
    assert 429 in asyncio.run(go())


def test_behind_one_appending_proxy_the_rightmost_address_is_the_client_and_forged_left_entries_do_not_help():
    async def go():
        g = _guard(1)
        # a proxy appends the real client address on the right; the client forged the left part differently each time
        return [await _hit(g, f"203.0.113.{i}, 192.0.2.55") for i in range(20)]
    assert 429 in asyncio.run(go())


# ---- cache eviction cannot touch anything except top-level cutouts ----
from hipparchus.guard import prune_cache, prune_manifests


def test_cache_eviction_only_removes_top_level_cutouts_and_never_other_stored_data(tmp_path):
    cache = tmp_path / "cache"; (cache / "calibration").mkdir(parents=True); (cache / "sia").mkdir()
    keep = [cache / "calibration" / "wcs.fits", cache / "sia" / "q.xml", cache / "README.txt", cache / "notes.json"]
    for p in keep: p.write_bytes(b"x" * 500_000)
    for i in range(6):
        (cache / f"c{i}.fits").write_bytes(b"x" * 400_000); (cache / f"c{i}.json").write_text("{}")
    removed = prune_cache(cache, 1_000_000)
    assert removed >= 1 and all(p.exists() for p in keep)
    assert sum(p.stat().st_size for p in cache.glob("*.fits")) <= 800_000


def test_manifest_pruning_keeps_the_protected_preset_listings_and_other_files(tmp_path):
    for i in range(8): (tmp_path / f"obs_{i}.0000_+1.0000.json").write_text("{}")
    (tmp_path / "obs_76.9560_+30.4010.json").write_text("{}"); (tmp_path / "evidence.json").write_text("{}")
    prune_manifests(tmp_path, 3, {"obs_76.9560_+30.4010.json"})
    assert (tmp_path / "obs_76.9560_+30.4010.json").exists() and (tmp_path / "evidence.json").exists()
    assert len(list(tmp_path.glob("obs_[0-7]*.json"))) <= 3
