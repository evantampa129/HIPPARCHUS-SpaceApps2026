"""Bounded-live budget (hipparchus/budget.py + its wiring in guard.py and cutouts.py). No real network: a stub app stands in for the API and the
fail-closed network guard is installed for the tests that could otherwise reach a download."""

import json
import threading
from datetime import UTC, datetime
from pathlib import Path

import network_guard as G
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import budget as B
from hipparchus import cutouts
from hipparchus.guard import PublicGuard, Settings, prune_cache

PRESET = {"ra": 76.956, "dec": 30.401, "detector": "SPHEREx-D1"}
OTHER = {"ra": 10.0, "dec": 10.0, "detector": "SPHEREx-D1"}


# UTC timestamp for a calendar moment.
def ts(y, m, d, h=0, mi=0, s=0):
    return datetime(y, m, d, h, mi, s, tzinfo=UTC).timestamp()


# Make a live budget on a controllable clock; returns the budget and the clock cell.
def make(tmp_path, clock=None, **kw):
    now = [ts(2026, 11, 25, 12)]
    b = B.LiveBudget(tmp_path / "state" / "live_budget.json", clock=clock or (lambda: now[0]), **kw)
    return b, now


# Small app with an analyze route and an observations route, plus the list of calls it received.
def stub():
    inner = FastAPI(); seen = []

    @inner.get("/api/analyze")
    async def analyze(ra: float, dec: float, detector: str, limit: int | None = None):
        seen.append(("analyze", ra, dec, limit)); return {"ok": True}

    @inner.get("/api/observations")
    async def obs(ra: float, dec: float):
        seen.append(("search", ra, dec)); return {"ok": True}
    return inner, seen


# Wrap the stub app in the public guard with generous rate limits and return a test client.
def guarded(budget, **kw):
    inner, seen = stub()
    s = Settings(); s.rates = {"analyze": (1000, 60), "search": (1000, 60), "other": (1000, 60)}
    s.max_analyses = 50
    return TestClient(PublicGuard(inner, s, budget=budget, presets=[(PRESET["ra"], PRESET["dec"], PRESET["detector"])], **kw), headers={"x-forwarded-for": "1.2.3.4"}), seen


# -- accounting ---------------------------------------------------------------------------------------------------------------------------------
def test_reserve_counts_and_refuses_at_the_cap(tmp_path):
    b, _ = make(tmp_path, max_analyses=2)
    assert b.reserve("analyses").ok and b.reserve("analyses").ok
    d = b.reserve("analyses")
    assert not d.ok and "analysis budget" in d.message and d.retry_after > 0
    assert b.snapshot()["analyses"] == 2
    assert b.reserve("searches").ok                       # separate counter


def test_bytes_are_added_and_block_new_analyses_and_downloads(tmp_path):
    b, _ = make(tmp_path, max_bytes=1000)
    assert b.check_bytes().ok
    b.add_bytes(600); assert b.check_bytes().ok
    b.add_bytes(600)
    assert not b.check_bytes().ok and not b.reserve("analyses").ok
    assert b.snapshot()["bytes"] == 1200
    with pytest.raises(B.BudgetExhausted):
        B.DownloadGate(b).before_download()
    b.add_bytes(-5); b.add_bytes(0); assert b.snapshot()["bytes"] == 1200


def test_counters_reset_at_utc_midnight_with_an_injected_clock(tmp_path):
    b, now = make(tmp_path, max_analyses=1, max_bytes=10)
    now[0] = ts(2026, 11, 25, 23, 59, 50)
    assert b.reserve("analyses").ok and not b.reserve("analyses").ok
    assert b.seconds_to_reset() == 11                      # 10 s to midnight, +1 s margin
    b.add_bytes(10); assert not b.check_bytes().ok
    now[0] = ts(2026, 11, 26, 0, 0, 0)
    assert b.check_bytes().ok and b.reserve("analyses").ok
    snap = b.snapshot(); assert snap["day"] == "2026-11-26" and snap["analyses"] == 1 and snap["bytes"] == 0


def test_a_state_dated_in_the_future_is_not_reset(tmp_path):
    b, now = make(tmp_path, max_analyses=1)
    assert b.reserve("analyses").ok
    now[0] = ts(2026, 11, 24, 12)                          # clock stepped back: keep the counters
    assert not b.reserve("analyses").ok


def test_concurrent_reservations_never_exceed_the_cap(tmp_path):
    b, _ = make(tmp_path, max_analyses=25)
    ok = []
    # Reserve ten analyses from one thread and record each answer.
    def work():
        for _ in range(10):
            ok.append(b.reserve("analyses").ok)
    ts_ = [threading.Thread(target=work) for _ in range(8)]
    [t.start() for t in ts_]; [t.join() for t in ts_]
    assert sum(ok) == 25 and b.snapshot()["analyses"] == 25


def test_two_budget_objects_on_one_file_share_the_flock(tmp_path):
    a, _ = make(tmp_path, max_analyses=10)
    c, _ = make(tmp_path, max_analyses=10)
    res = []
    # Reserve ten analyses on one budget object and record each answer.
    def work(x):
        for _ in range(10): res.append(x.reserve("analyses").ok)
    t = [threading.Thread(target=work, args=(x,)) for x in (a, c)]
    [x.start() for x in t]; [x.join() for x in t]
    assert sum(res) == 10


# -- fail closed ---------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("content", ["", "not json", "[]", '{"version":1}', '{"version":2,"day":"2026-11-25","analyses":0,"searches":0,"bytes":0}',
                                     '{"version":1,"day":"2026-13-45","analyses":0,"searches":0,"bytes":0}',
                                     '{"version":1,"day":"2026-11-25","analyses":-1,"searches":0,"bytes":0}',
                                     '{"version":1,"day":"2026-11-25","analyses":true,"searches":0,"bytes":0}',
                                     '{"version":1,"day":"2026-11-25","analyses":"0","searches":0,"bytes":0}'])
def test_a_corrupt_state_file_refuses_live_access_and_is_never_overwritten(tmp_path, content):
    b, _ = make(tmp_path)
    b.path.parent.mkdir(parents=True); b.path.write_text(content)
    for d in (b.reserve("analyses"), b.reserve("searches"), b.check_bytes()):
        assert not d.ok and "unavailable" in d.message and d.retry_after > 0
    with pytest.raises(B.BudgetExhausted):
        B.DownloadGate(b).before_download()
    b.add_bytes(10)
    assert b.path.read_text() == content, "a corrupt file must be left for the operator, never replaced by a fresh budget"
    assert "/tmp" not in b.reserve("analyses").message and str(tmp_path) not in b.reserve("analyses").message


def test_an_unwritable_state_directory_refuses_live_access(tmp_path):
    blocker = tmp_path / "file"; blocker.write_text("x")
    b = B.LiveBudget(blocker / "sub" / "state.json")       # the parent is a file: mkdir/open fail
    assert not b.reserve("analyses").ok and not b.check_bytes().ok


def test_invalid_environment_limits_mean_zero_never_unlimited(tmp_path):
    env = {"HIPPARCHUS_LIVE_MAX_ANALYSES_PER_DAY": "lots", "HIPPARCHUS_LIVE_MAX_SEARCHES_PER_DAY": "-4", "HIPPARCHUS_LIVE_MAX_DOWNLOAD_MB_PER_DAY": " 2 ",
           "HIPPARCHUS_LIVE_ANALYSIS_LIMIT": "x"}
    b = B.LiveBudget.from_env(env, tmp_path)
    assert (b.max_analyses, b.max_searches, b.max_bytes, b.live_limit) == (0, 0, 2 * 1024**2, 2)
    assert not b.reserve("analyses").ok
    d = B.LiveBudget.from_env({}, tmp_path)
    assert (d.max_analyses, d.max_searches, d.max_bytes, d.live_limit, d.path.name) == (60, 100, 1024 * 1024**2, 8, "live_budget.json")
    assert B.LiveBudget.from_env({"HIPPARCHUS_LIVE_BUDGET_FILE": str(tmp_path / "x.json")}, tmp_path).path == tmp_path / "x.json"


# -- guard integration ------------------------------------------------------------------------------------------------------------------------------
def test_exhaustion_answers_503_with_retry_after_and_a_clear_message(tmp_path):
    b, _ = make(tmp_path, max_analyses=1)
    c, seen = guarded(b)
    assert c.get("/api/analyze", params=OTHER).status_code == 200
    r = c.get("/api/analyze", params={**OTHER, "ra": 11.0})
    assert r.status_code == 503 and int(r.headers["retry-after"]) > 0
    assert "daily live analysis budget" in r.json()["detail"] and "00:00 UTC" in r.json()["detail"] and "stored targets remain available" in r.json()["detail"]
    assert len(seen) == 1, "the refused request must not reach the application"


def test_presets_are_not_charged_and_still_served_when_the_budget_is_exhausted(tmp_path):
    b, _ = make(tmp_path, max_analyses=0, max_searches=0, max_bytes=0)
    c, seen = guarded(b)
    for _ in range(3):
        assert c.get("/api/analyze", params=PRESET).status_code == 200
        assert c.get("/api/observations", params={"ra": PRESET["ra"], "dec": PRESET["dec"]}).status_code == 200
    assert b.snapshot()["analyses"] == 0 and b.snapshot()["searches"] == 0
    assert c.get("/api/analyze", params=OTHER).status_code == 503
    assert c.get("/api/observations", params={"ra": 10.0, "dec": 10.0}).status_code == 503
    # a preset position with another detector is NOT the stored target
    assert c.get("/api/analyze", params={**PRESET, "detector": "SPHEREx-D2"}).status_code == 503


def test_refused_requests_cost_nothing(tmp_path):
    b, _ = make(tmp_path, max_analyses=5)
    c, _ = guarded(b)
    assert c.get("/api/analyze", params={"ra": 10, "dec": 10, "detector": "bad"}).status_code == 422
    assert c.get("/api/analyze", params={**OTHER, "limit": 9}).status_code == 422
    assert b.snapshot()["analyses"] == 0


def test_live_epoch_cap_applies_to_non_presets_only(tmp_path):
    b, _ = make(tmp_path, live_limit=8, max_analyses=10)
    c, seen = guarded(b)
    assert c.get("/api/analyze", params=OTHER).status_code == 200 and seen[-1][3] == 8            # injected default is the live cap
    assert c.get("/api/analyze", params={**OTHER, "limit": 5}).status_code == 200 and seen[-1][3] == 5
    r = c.get("/api/analyze", params={**OTHER, "limit": 9})
    assert r.status_code == 422 and "between 2 and 8" in r.json()["detail"]
    assert c.get("/api/analyze", params=PRESET).status_code == 200 and seen[-1][3] == 60         # stored preset keeps the normal cap


def test_corrupt_state_refuses_live_requests_through_the_guard(tmp_path):
    b, _ = make(tmp_path)
    b.path.parent.mkdir(parents=True); b.path.write_text("{")
    c, seen = guarded(b)
    r = c.get("/api/analyze", params=OTHER)
    assert r.status_code == 503 and "unavailable" in r.json()["detail"] and not seen
    assert c.get("/api/analyze", params=PRESET).status_code == 200      # stored data stays available


def test_without_a_budget_the_guard_is_unchanged(tmp_path):
    c, seen = guarded(None)
    assert c.get("/api/analyze", params=OTHER).status_code == 200 and seen[-1][3] == 60


# -- cutouts: no network when exhausted, cached files are free -----------------------------------------------------------------------------------------
def test_exhausted_budget_blocks_the_download_before_any_connection_and_cache_hits_are_free(tmp_path, monkeypatch):
    import hashlib
    G.install(); G.ATTEMPTS.clear()
    try:
        b, _ = make(tmp_path, max_bytes=0)
        monkeypatch.setattr(cutouts, "DOWNLOAD_GATE", B.DownloadGate(b))
        url = "https://irsa.example.invalid/cut.fits"
        with pytest.raises(B.BudgetExhausted, match="daily live download budget"):
            cutouts.fetch(url, 10.0, 10.0, offline=False, cache_dir=tmp_path / "cache")
        assert G.ATTEMPTS == [], "no connection may be attempted when the budget is exhausted"
        # a verified cached cutout is served without consulting the budget
        d = tmp_path / "cache"; key = cutouts._key(url, 10.0, 10.0, cutouts.DEFAULT_SIZE_DEG)
        data = b"SIMPLE  = T"; (d / f"{key}.fits").write_bytes(data)
        (d / f"{key}.json").write_text(json.dumps({"url": url, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}))
        assert cutouts.fetch(url, 10.0, 10.0, offline=False, cache_dir=d)["cached"] is True
        assert G.ATTEMPTS == []
    finally:
        G.uninstall()


def test_a_real_download_is_charged_in_bytes(tmp_path, monkeypatch):
    import httpx

    # Fake streaming response that yields a tiny FITS-like body.
    class Resp:
        request = type("R", (), {"url": "https://irsa.example.invalid/x"})()
        def raise_for_status(self): pass
        def iter_bytes(self): yield b"SIMPLE" + b"0" * 994
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(httpx, "stream", lambda *a, **k: Resp())
    b, _ = make(tmp_path, max_bytes=100 * 1024**2)       # bytes are reserved at the worst case (20 MiB) and reconciled to what was received
    monkeypatch.setattr(cutouts, "DOWNLOAD_GATE", B.DownloadGate(b))
    m = cutouts.fetch("https://irsa.example.invalid/a.fits", 1.0, 2.0, offline=False, cache_dir=tmp_path / "c")
    assert m["cached"] is False and b.snapshot()["bytes"] == 1000
    cutouts.fetch("https://irsa.example.invalid/a.fits", 1.0, 2.0, offline=False, cache_dir=tmp_path / "c")     # cached now
    assert b.snapshot()["bytes"] == 1000


# -- preset cutouts survive the live-mode LRU pruning ---------------------------------------------------------------------------------------------------
def test_protected_preset_cutouts_are_never_pruned(tmp_path):
    cache = tmp_path / "cache"; cache.mkdir()
    for i in range(6):
        (cache / f"c{i}.fits").write_bytes(b"x" * 400_000); (cache / f"c{i}.json").write_text("{}")
    removed = prune_cache(cache, 1_000_000, frozenset({"c0.fits", "c1.fits"}))
    assert (cache / "c0.fits").exists() and (cache / "c1.fits").exists() and (cache / "c0.json").exists() and removed >= 1
    assert prune_cache(cache, 1, frozenset(p.name for p in cache.glob("*.fits"))) == 0      # everything protected: nothing deleted, no error


def test_preset_cutout_files_come_from_the_tracked_listings():
    from hipparchus import api
    names = cutouts.preset_cutout_files(api.TARGETS)
    assert len(names) > 100 and all(n.endswith(".fits") and len(n) == 29 for n in names)
    assert cutouts.preset_cutout_files([]) == frozenset()


def test_guard_spares_preset_cutouts_after_a_slow_request(tmp_path):
    cache = tmp_path / "cache"; cache.mkdir()
    for i in range(4):
        (cache / f"c{i}.fits").write_bytes(b"x" * 400_000); (cache / f"c{i}.json").write_text("{}")
    inner, _ = stub(); s = Settings(); s.cache_max_bytes = 500_000
    c = TestClient(PublicGuard(inner, s, cache_dir=cache, protected_cutouts=lambda: frozenset({"c0.fits"})))
    assert c.get("/api/observations", params={"ra": 1, "dec": 1}).status_code == 200
    assert (cache / "c0.fits").exists() and sum(1 for _ in cache.glob("*.fits")) < 4
    # a failing lookup skips pruning instead of deleting
    (cache / "c9.fits").write_bytes(b"x" * 900_000)
    # Stand-in for the protected-cutout list that fails if it is called.
    def boom(): raise RuntimeError
    c2 = TestClient(PublicGuard(inner, s, cache_dir=cache, protected_cutouts=boom))
    before = sorted(p.name for p in cache.glob("*.fits"))
    assert c2.get("/api/observations", params={"ra": 1, "dec": 1}).status_code == 200
    assert sorted(p.name for p in cache.glob("*.fits")) == before


# -- archive listings of the stored targets ---------------------------------------------------------------------------------------------------------------
def test_listing_gate_sends_stored_targets_to_their_stored_listing_when_nothing_is_left(tmp_path, monkeypatch):
    from hipparchus import api, archive
    G.install(); G.ATTEMPTS.clear()
    try:
        presets = [(t["ra"], t["dec"], t["detector"]) for t in api.TARGETS]
        b, _ = make(tmp_path, max_analyses=0)
        gate = B.listing_gate(b, presets)
        assert gate(76.956, 30.401) is False and gate(10.0, 10.0) is True          # non-stored positions were charged at admission: they proceed
        monkeypatch.setattr(archive, "LISTING_GATE", gate)
        monkeypatch.setattr(archive, "RUNTIME_MANIFEST_DIR", tmp_path / "rt")
        m = archive.query(76.956, 30.401)
        assert m["archive_status"] == "cached" and len(m["observations"]) > 100 and "paused" in m["errors"][0]
        assert G.ATTEMPTS == [], "an exhausted budget must not touch the network, not even for a listing"
        ok, _ = make(tmp_path / "ok", max_analyses=5)
        assert B.listing_gate(ok, presets)(76.956, 30.401) is True
        bad, _ = make(tmp_path / "bad"); bad.path.parent.mkdir(parents=True); bad.path.write_text("garbage")
        assert B.listing_gate(bad, presets)(76.956, 30.401) is False                # corrupt state: stored only
    finally:
        G.uninstall()


E2E = r'''
import json, os, sys, tempfile
from pathlib import Path
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/tests"]
tmp = Path(tempfile.mkdtemp(prefix="budget-e2e-"))
os.environ.update(HIPPARCHUS_PUBLIC="1", HIPPARCHUS_PUBLIC_LIVE="1", HIPPARCHUS_LIVE_BUDGET="1", HIPPARCHUS_TRUSTED_PROXY_HOPS="0",
                  HIPPARCHUS_CACHE_DIR=str(tmp / "cache"), HIPPARCHUS_RUNTIME_MANIFEST_DIR=str(tmp / "runtime" / "manifests"))
os.environ.update(json.loads(sys.argv[2]))
if sys.argv[3] == "corrupt":
    (tmp / "runtime").mkdir(); (tmp / "runtime" / "live_budget.json").write_text("{corrupt")
import network_guard as G
G.install()
from fastapi.testclient import TestClient
from hipparchus import serve
c = TestClient(serve.app)
out = {"type": type(serve.app).__name__}
def get(path, **p):
    r = c.get(path, params=p); return [r.status_code, r.headers.get("retry-after"), r.json().get("detail", "") if r.headers.get("content-type", "").startswith("application/json") and isinstance(r.json(), dict) else ""]
out["other"] = get("/api/analyze", ra=10.0, dec=10.0, detector="SPHEREx-D1", limit=2); out["other_attempts"] = len(G.ATTEMPTS)
out["search_other"] = get("/api/observations", ra=10.0, dec=10.0); out["search_attempts"] = len(G.ATTEMPTS)
before = len(G.ATTEMPTS)
s = get("/api/analyze", ra=76.956, dec=30.401, detector="SPHEREx-D1", limit=2); a = c.get("/api/analyze", params=dict(ra=76.956, dec=30.401, detector="SPHEREx-D1", limit=2)).json()
out["preset"] = [s[0], a.get("archive_status"), len(a.get("failed_downloads", [])), [f.get("error", "")[:40] for f in a.get("failed_downloads", [])][:1]]
out["preset_attempts"] = len(G.ATTEMPTS) - before
state = tmp / "runtime" / "live_budget.json"
out["state"] = json.loads(state.read_text()) if state.exists() and sys.argv[3] != "corrupt" else None
out["leak"] = "/tmp/" in json.dumps(out["other"]) + json.dumps(out["preset"])
print("RESULT" + json.dumps(out))
'''


# Run the guarded app in a child process with the given environment and return what it reports.
def e2e(env, mode=""):
    import os
    import subprocess
    import sys
    backend = Path(__file__).resolve().parents[1]
    site = Path(__import__("fastapi").__file__).resolve().parents[1]
    e = {"PATH": os.environ["PATH"], "HOME": "/tmp", "PYTHONPATH": f"{backend}:{site}", "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([sys.executable, "-S", "-c", E2E, str(backend), json.dumps(env), mode], capture_output=True, text=True, env=e, cwd=str(backend), timeout=180)
    line = next((l for l in r.stdout.splitlines() if l.startswith("RESULT")), None)
    assert line, r.stdout[-600:] + r.stderr[-1500:]
    return json.loads(line[6:])


def test_end_to_end_exhausted_budget_makes_no_network_attempt_and_presets_stay_free():
    r = e2e({"HIPPARCHUS_LIVE_MAX_ANALYSES_PER_DAY": "0", "HIPPARCHUS_LIVE_MAX_SEARCHES_PER_DAY": "0"})
    assert r["type"] == "PublicGuard"
    assert r["other"][0] == 503 and int(r["other"][1]) > 0 and "daily live analysis budget" in r["other"][2] and r["other_attempts"] == 0
    assert r["search_other"][0] == 503 and r["search_attempts"] == 0
    assert r["preset"][0] == 200 and r["preset"][1] == "cached" and r["preset"][2] == 2, r["preset"]
    assert r["preset_attempts"] == 0, "a stored target must not touch the network when the budget is exhausted"
    assert (r["state"] is None or (r["state"]["analyses"], r["state"]["searches"]) == (0, 0)) and r["leak"] is False   # nothing was charged


def test_end_to_end_corrupt_state_fails_closed():
    r = e2e({}, "corrupt")
    assert r["other"][0] == 503 and "unavailable" in r["other"][2] and r["other_attempts"] == 0 and r["search_attempts"] == 0
    assert r["preset"][0] == 200 and r["preset_attempts"] == 0 and r["preset"][2] == 2


def test_end_to_end_with_allowance_the_live_path_is_attempted_and_charged():
    r = e2e({"HIPPARCHUS_LIVE_MAX_ANALYSES_PER_DAY": "3"})
    assert r["other"][0] == 503 and "IRSA archive could not be reached" in r["other"][2]       # the network guard refuses the (real) attempt
    assert r["other_attempts"] > 0 and r["state"]["analyses"] == 1


def test_download_gate_blocks_stored_targets_when_the_allowance_is_gone_but_not_charged_positions(tmp_path):
    b, _ = make(tmp_path, max_analyses=1)
    gate = B.DownloadGate(b, [(76.956, 30.401, "SPHEREx-D1")])
    gate.before_download(76.956, 30.401); gate.before_download(10.0, 10.0)
    assert b.reserve("analyses").ok                      # the last analysis is charged to a non-stored position ...
    gate.before_download(10.0, 10.0)                     # ... which may still download (bytes remain)
    with pytest.raises(B.BudgetExhausted, match="stored targets"):
        gate.before_download(76.956, 30.401)
