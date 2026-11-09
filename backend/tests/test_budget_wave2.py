"""Wave 2 of the bounded-live budget: reserve-before-download with reconciliation, cancellation and partial downloads, threads / workers / processes on one
state file (barrier driven, no sleeps for correctness), truncated and future-dated state, UTC midnight edges, and the explorer lookups (/explore/resolve,
/explore/hips) being budgeted. No real network: the fail-closed guard is installed wherever a connection could be attempted."""

import json
import multiprocessing
import threading
from datetime import UTC, datetime
from pathlib import Path

import httpx
import network_guard as G
import pytest
from fastapi.testclient import TestClient
from hipparchus import api_explore, cutouts
from hipparchus import budget as B

MIB = 1024**2


# UTC timestamp for a calendar moment, with microseconds.
def ts(y, m, d, h=0, mi=0, s=0, us=0):
    return datetime(y, m, d, h, mi, s, us, tzinfo=UTC).timestamp()


# Make a live budget on a controllable clock; returns the budget and the clock cell.
def make(tmp_path, now=None, **kw):
    now = now if now is not None else [ts(2026, 11, 25, 12)]
    return B.LiveBudget(tmp_path / "s" / "live_budget.json", clock=lambda: now[0], **kw), now


# Run fn(i) in n threads released together; returns their results and any errors.
def run_threads(n, fn):
    barrier = threading.Barrier(n); out = [None] * n; errors = []
    def work(i):
        try:
            barrier.wait(); out[i] = fn(i)
        except BaseException as e:  # noqa: BLE001
            errors.append(e)
    ts_ = [threading.Thread(target=work, args=(i,)) for i in range(n)]
    [t.start() for t in ts_]; [t.join() for t in ts_]
    assert not errors, errors
    return out


# -- byte reservation ---------------------------------------------------------------------------------------------------------------------------------
def test_reservations_never_exceed_the_cap_even_with_simultaneous_downloads(tmp_path):
    b, _ = make(tmp_path, max_bytes=100 * MIB)
    got = run_threads(16, lambda i: b.reserve_bytes(20 * MIB).ok)
    assert sum(got) == 5 and b.snapshot()["bytes"] == 100 * MIB          # 16 simultaneous downloads, 5 fit: the cap is a hard bound, not an estimate


def test_settle_returns_the_unused_part_and_never_goes_negative(tmp_path):
    b, _ = make(tmp_path, max_bytes=100 * MIB)
    d = b.reserve_bytes(20 * MIB); assert d.ok
    b.settle_bytes(d.day, 20 * MIB, 4 * MIB)
    assert b.snapshot()["bytes"] == 4 * MIB
    b.settle_bytes(d.day, 20 * MIB, 25 * MIB)                            # more than reserved: nothing to return, nothing charged extra
    assert b.snapshot()["bytes"] == 4 * MIB
    b.settle_bytes(d.day, 20 * MIB, 0); b.settle_bytes(d.day, 20 * MIB, 0)
    assert b.snapshot()["bytes"] == 0


def test_a_reservation_of_the_previous_day_does_not_refund_into_the_new_day(tmp_path):
    b, now = make(tmp_path, max_bytes=100 * MIB)
    now[0] = ts(2026, 11, 25, 23, 59, 59)
    d = b.reserve_bytes(20 * MIB)
    now[0] = ts(2026, 11, 26, 0, 0, 1)
    assert b.reserve_bytes(10 * MIB).ok
    b.settle_bytes(d.day, 20 * MIB, 0)                                   # belongs to yesterday: must not reduce today's 10 MiB
    snap = b.snapshot(); assert snap["day"] == "2026-11-26" and snap["bytes"] == 10 * MIB


# Replace the HTTP stream with fake chunks, optionally ending in an error.
def _fake_stream(monkeypatch, chunks, error=None):
    class Resp:
        request = type("R", (), {"url": "https://irsa.example.invalid/x"})()
        def raise_for_status(self): pass
        def iter_bytes(self):
            for c in chunks:
                yield c
            if error is not None:
                raise error
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(httpx, "stream", lambda *a, **k: Resp())


def test_a_download_is_charged_what_was_received_on_success(tmp_path, monkeypatch):
    b, _ = make(tmp_path, max_bytes=100 * MIB)
    monkeypatch.setattr(cutouts, "DOWNLOAD_GATE", B.DownloadGate(b))
    _fake_stream(monkeypatch, [b"SIMPLE" + b"0" * 2994])
    cutouts.fetch("https://irsa.example.invalid/a.fits", 1.0, 2.0, offline=False, cache_dir=tmp_path / "c")
    assert b.snapshot()["bytes"] == 3000


@pytest.mark.parametrize("error", [httpx.ReadTimeout("t"), httpx.RemoteProtocolError("p"), KeyboardInterrupt(), SystemExit(1), GeneratorExit()])
def test_cancellation_and_partial_downloads_charge_only_the_bytes_received(tmp_path, monkeypatch, error):
    b, _ = make(tmp_path, max_bytes=100 * MIB)
    monkeypatch.setattr(cutouts, "DOWNLOAD_GATE", B.DownloadGate(b))
    monkeypatch.setattr(cutouts.time, "sleep", lambda s: None)
    _fake_stream(monkeypatch, [b"SIMPLE" + b"0" * 994], error=error)       # 1000 bytes arrive, then the connection breaks or the task is cancelled
    with pytest.raises((RuntimeError, KeyboardInterrupt, SystemExit, GeneratorExit)):
        cutouts.fetch("https://irsa.example.invalid/a.fits", 1.0, 2.0, offline=False, cache_dir=tmp_path / "c", retries=0)
    assert b.snapshot()["bytes"] == 1000, "bytes that were never received must not be charged, bytes that were received must be"
    assert list((tmp_path / "c").glob("*.fits")) == []                      # a partial download is never published


def test_an_http_error_before_any_byte_charges_nothing_and_retries_reserve_again(tmp_path, monkeypatch):
    b, _ = make(tmp_path, max_bytes=100 * MIB)
    monkeypatch.setattr(cutouts, "DOWNLOAD_GATE", B.DownloadGate(b))
    monkeypatch.setattr(cutouts.time, "sleep", lambda s: None)
    calls = []
    class Resp:
        def __enter__(self): calls.append(b.snapshot()["bytes"]); return self       # what is reserved while the attempt runs
        def __exit__(self, *a): return False
        def raise_for_status(self): raise httpx.HTTPStatusError("502", request=None, response=None)
    monkeypatch.setattr(httpx, "stream", lambda *a, **k: Resp())
    with pytest.raises(RuntimeError, match="cutout download failed"):
        cutouts.fetch("https://irsa.example.invalid/a.fits", 1.0, 2.0, offline=False, cache_dir=tmp_path / "c", retries=2)
    assert calls == [cutouts.MAX_BYTES] * 3 and b.snapshot()["bytes"] == 0    # 3 attempts, each reserved the worst case, none left charged


def test_an_oversized_answer_is_charged_up_to_the_refusal_point(tmp_path, monkeypatch):
    b, _ = make(tmp_path, max_bytes=100 * MIB)
    monkeypatch.setattr(cutouts, "DOWNLOAD_GATE", B.DownloadGate(b))
    monkeypatch.setattr(cutouts, "MAX_BYTES", 2000)
    _fake_stream(monkeypatch, [b"SIMPLE" + b"0" * 994] * 5)
    with pytest.raises(RuntimeError):
        cutouts.fetch("https://irsa.example.invalid/a.fits", 1.0, 2.0, offline=False, cache_dir=tmp_path / "c", retries=0)
    assert b.snapshot()["bytes"] == 2000          # charged up to the reservation (== MAX_BYTES); the one chunk that tripped the limit is the only uncounted excess


def test_when_the_reservation_is_refused_no_connection_is_made(tmp_path, monkeypatch):
    G.install(); G.ATTEMPTS.clear()
    try:
        b, _ = make(tmp_path, max_bytes=10 * MIB)                                 # less than one worst-case reservation
        monkeypatch.setattr(cutouts, "DOWNLOAD_GATE", B.DownloadGate(b))
        with pytest.raises(B.BudgetExhausted):
            cutouts.fetch("https://irsa.example.invalid/a.fits", 1.0, 2.0, offline=False, cache_dir=tmp_path / "c")
        assert G.ATTEMPTS == [] and b.snapshot()["bytes"] == 0
    finally:
        G.uninstall()


def test_a_process_that_dies_mid_download_leaves_at_most_one_reservation_charged(tmp_path):
    b, _ = make(tmp_path, max_bytes=100 * MIB)
    assert b.reserve_bytes(cutouts.MAX_BYTES).ok                                  # reserved, then the process is killed: no settle
    assert b.snapshot()["bytes"] == cutouts.MAX_BYTES                            # conservative: documented bound of 20 MiB per dead download
    assert b.reserve_bytes(10 * MIB).ok


# -- threads, workers and processes on one state file -------------------------------------------------------------------------------------------------
def test_many_workers_objects_on_one_file_share_the_budget(tmp_path):
    path = tmp_path / "s" / "live_budget.json"
    workers = [B.LiveBudget(path, max_analyses=40, clock=lambda: ts(2026, 11, 25, 12)) for _ in range(8)]
    got = run_threads(8, lambda i: sum(workers[i].reserve("analyses").ok for _ in range(10)))
    assert sum(got) == 40 and workers[0].snapshot()["analyses"] == 40


# Child process body: reserve from a shared budget file and put the count on the queue.
def _proc(path, kind, n, barrier, q):
    b = B.LiveBudget(Path(path), max_analyses=25, max_bytes=100 * MIB, clock=lambda: ts(2026, 11, 25, 12))
    barrier.wait()
    if kind == "analyses":
        q.put(sum(b.reserve("analyses").ok for _ in range(n)))
    else:
        q.put(sum(b.reserve_bytes(20 * MIB).ok for _ in range(n)))


@pytest.mark.parametrize("kind,expected", [("analyses", 25), ("bytes", 5)])
def test_separate_processes_share_one_state_file(tmp_path, kind, expected):
    ctx = multiprocessing.get_context("fork")
    barrier, q = ctx.Barrier(6), ctx.Queue()
    path = tmp_path / "s" / "live_budget.json"
    procs = [ctx.Process(target=_proc, args=(str(path), kind, 10, barrier, q)) for _ in range(6)]
    [p.start() for p in procs]
    totals = [q.get(timeout=60) for _ in procs]
    [p.join(timeout=60) for p in procs]
    assert all(p.exitcode == 0 for p in procs)
    assert sum(totals) == expected
    st = json.loads(path.read_text())
    assert st["analyses" if kind == "analyses" else "bytes"] == (25 if kind == "analyses" else 100 * MIB)


# -- state files -------------------------------------------------------------------------------------------------------------------------------------------
def test_a_truncated_state_file_fails_closed_at_every_cut_point(tmp_path):
    b, _ = make(tmp_path, max_analyses=5)
    assert b.reserve("analyses").ok
    good = b.path.read_text()
    for cut in range(len(good)):
        b.path.write_text(good[:cut])
        assert not b.reserve("analyses").ok and not b.check_bytes().ok and not b.reserve_bytes(1).ok, cut
        assert b.path.read_text() == good[:cut]
    b.path.write_text(good)
    assert b.reserve("analyses").ok                                            # the repaired file works again


def test_a_state_without_the_fetches_field_is_still_valid(tmp_path):
    b, _ = make(tmp_path, max_fetches=3)
    b.path.parent.mkdir(parents=True)
    b.path.write_text('{"version":1,"day":"2026-11-25","analyses":1,"searches":0,"bytes":0}')
    assert [b.reserve("fetches").ok for _ in range(4)] == [True, True, True, False]
    b.path.write_text('{"version":1,"day":"2026-11-25","analyses":1,"searches":0,"bytes":0,"fetches":-1}')
    assert not b.reserve("fetches").ok


def test_a_future_dated_state_keeps_its_counters_and_a_far_future_one_does_not_grant_budget(tmp_path):
    b, now = make(tmp_path, max_analyses=2)
    b.path.parent.mkdir(parents=True)
    b.path.write_text('{"version":1,"day":"2999-01-01","analyses":2,"searches":0,"bytes":0}')
    assert not b.reserve("analyses").ok                                         # a clock error cannot refill the budget by making the file look old
    b.path.write_text('{"version":1,"day":"2026-11-26","analyses":1,"searches":0,"bytes":0}')
    assert b.reserve("analyses").ok and not b.reserve("analyses").ok


def test_utc_midnight_edges_with_the_injected_clock(tmp_path):
    b, now = make(tmp_path, max_analyses=1)
    now[0] = ts(2026, 12, 31, 23, 59, 59, 999999)
    assert b.reserve("analyses").ok and not b.reserve("analyses").ok and b.seconds_to_reset() == 1
    now[0] = ts(2027, 1, 1, 0, 0, 0, 0)                                          # the exact instant of midnight (year change)
    assert b.reserve("analyses").ok and b.snapshot()["day"] == "2027-01-01"
    now[0] = ts(2028, 2, 28, 23, 59, 59); b.reserve("analyses")
    now[0] = ts(2028, 2, 29, 0, 0, 0)                                            # leap day
    assert b.snapshot()["day"] == "2028-02-29" and b.reserve("analyses").ok
    now[0] = ts(2028, 3, 1, 0, 0, 0); assert b.snapshot()["day"] == "2028-03-01"


# -- explorer lookups (/explore/resolve, /explore/hips) are budgeted ------------------------------------------------------------------------------------
@pytest.fixture
def explore(tmp_path, monkeypatch):
    from hipparchus import api, archive
    monkeypatch.setattr(archive, "OFFLINE", False)
    api_explore._RESOLVE_CACHE._d.clear() if hasattr(api_explore._RESOLVE_CACHE, "_d") else None
    for c in (api_explore._RESOLVE_CACHE, api_explore._HIPS_CACHE):
        for attr in ("_d", "_data", "items", "_items", "store"):
            if isinstance(getattr(c, attr, None), dict):
                getattr(c, attr).clear()
    yield TestClient(api.app)
    monkeypatch.setattr(api_explore, "FETCH_GATE", None)


SESAME_OK = ('<Sesame><Target><name>X</name><Resolver name="S=Simbad"><jradeg>10.5</jradeg><jdedeg>-20.25</jdedeg></Resolver></Target></Sesame>')


def test_resolve_is_refused_with_503_when_the_fetch_budget_is_used_up_and_makes_no_connection(tmp_path, monkeypatch, explore):
    G.install(); G.ATTEMPTS.clear()
    try:
        b, _ = make(tmp_path, max_fetches=0)
        monkeypatch.setattr(api_explore, "FETCH_GATE", B.fetch_gate(b))
        r = explore.get("/explore/resolve", params={"name": "Zeta Test Star"})   # RULE CHANGE: Betelgeuse is in the stored table and now answers without a unit
        assert r.status_code == 503 and r.headers["retry-after"] == "3600" and "daily live name-resolution" in r.json()["detail"]
        assert G.ATTEMPTS == []
    finally:
        G.uninstall()


def test_hips_reports_every_layer_as_refused_when_the_fetch_budget_is_used_up(tmp_path, monkeypatch, explore):
    G.install(); G.ATTEMPTS.clear()
    try:
        b, _ = make(tmp_path, max_fetches=0)
        monkeypatch.setattr(api_explore, "FETCH_GATE", B.fetch_gate(b))
        r = explore.get("/explore/hips")
        assert r.status_code == 200 and r.json()["spherex_available"] is False
        assert all("daily live" in layer["status"]["message"] for layer in r.json()["layers"]) and G.ATTEMPTS == []
    finally:
        G.uninstall()


def test_one_unit_is_charged_per_real_outbound_get_and_cached_answers_are_free(tmp_path, monkeypatch, explore):
    b, _ = make(tmp_path, max_fetches=10)
    monkeypatch.setattr(api_explore, "FETCH_GATE", B.fetch_gate(b))
    calls = []
    # Stand-in name lookup that records the URL and returns a valid answer.
    def fake_get(url, **kw):
        calls.append(url)
        return httpx.Response(200, text=SESAME_OK, request=httpx.Request("GET", url))
    monkeypatch.setattr(api_explore.httpx, "get", fake_get)
    r1 = explore.get("/explore/resolve", params={"name": "Zeta Test"})
    r2 = explore.get("/explore/resolve", params={"name": "Zeta Test"})
    assert r1.status_code == 200 and r2.json()["cached"] is True
    assert len(calls) == 1 and b.snapshot()["fetches"] == 1


def test_corrupt_state_refuses_explorer_lookups(tmp_path, monkeypatch, explore):
    b, _ = make(tmp_path); b.path.parent.mkdir(parents=True); b.path.write_text("{")
    monkeypatch.setattr(api_explore, "FETCH_GATE", B.fetch_gate(b))
    r = explore.get("/explore/resolve", params={"name": "Zeta Test Star"})   # RULE CHANGE: a listed name (Betelgeuse) is answered from the table, not refused
    assert r.status_code == 503 and "unavailable" in r.json()["detail"]


def test_without_a_gate_the_explorer_is_unchanged(monkeypatch, explore):
    assert api_explore.FETCH_GATE is None
    monkeypatch.setattr(api_explore.httpx, "get", lambda url, **kw: httpx.Response(200, text=SESAME_OK, request=httpx.Request("GET", url)))
    assert explore.get("/explore/resolve", params={"name": "Eta Test"}).status_code == 200


def test_fetches_limit_from_the_environment(tmp_path):
    assert B.LiveBudget.from_env({"HIPPARCHUS_LIVE_MAX_EXPLORE_FETCHES_PER_DAY": "7"}, tmp_path).max_fetches == 7
    assert B.LiveBudget.from_env({"HIPPARCHUS_LIVE_MAX_EXPLORE_FETCHES_PER_DAY": "x"}, tmp_path).max_fetches == 0
    assert B.LiveBudget.from_env({}, tmp_path).max_fetches == 2000


E2E_EXPLORE = r'''
import json, os, sys, tempfile
from pathlib import Path
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/tests"]
tmp = Path(tempfile.mkdtemp(prefix="budget-explore-"))
os.environ.update(HIPPARCHUS_PUBLIC="1", HIPPARCHUS_PUBLIC_LIVE="1", HIPPARCHUS_LIVE_BUDGET="1", HIPPARCHUS_TRUSTED_PROXY_HOPS="0",
                  HIPPARCHUS_CACHE_DIR=str(tmp / "cache"), HIPPARCHUS_RUNTIME_MANIFEST_DIR=str(tmp / "runtime" / "manifests"))
os.environ.update(json.loads(sys.argv[2]))
NAME = os.environ.pop("TEST_NAME", "Zeta Test Star")
import network_guard as G
G.install()
from fastapi.testclient import TestClient
from hipparchus import serve
c = TestClient(serve.app)
r = c.get("/api/explore/resolve", params={"name": NAME}); a1 = len(G.ATTEMPTS)
h = c.get("/api/explore/hips"); a2 = len(G.ATTEMPTS)
st = tmp / "runtime" / "live_budget.json"
print("RESULT" + json.dumps({"resolve": [r.status_code, r.json().get("detail", "")], "resolve_attempts": a1, "hips": [h.status_code, [l["status"]["message"] for l in h.json()["layers"]]],
                             "hips_attempts": a2 - a1, "state": json.loads(st.read_text()) if st.exists() else None}))
'''


# Run the explore routes in a child process with the given environment and return what it reports.
def e2e_explore(env):
    import os
    import subprocess
    import sys
    backend = Path(__file__).resolve().parents[1]
    site = Path(__import__("fastapi").__file__).resolve().parents[1]
    e = {"PATH": os.environ["PATH"], "HOME": "/tmp", "PYTHONPATH": f"{backend}:{site}", "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([sys.executable, "-S", "-c", E2E_EXPLORE, str(backend), json.dumps(env)], capture_output=True, text=True, env=e, cwd=str(backend), timeout=180)
    line = next((l for l in r.stdout.splitlines() if l.startswith("RESULT")), None)
    assert line, r.stdout[-600:] + r.stderr[-1500:]
    return json.loads(line[6:])


def test_end_to_end_explorer_lookups_are_refused_without_network_when_the_fetch_budget_is_zero():
    r = e2e_explore({"HIPPARCHUS_LIVE_MAX_EXPLORE_FETCHES_PER_DAY": "0"})
    assert r["resolve"][0] == 503 and "daily live name-resolution" in r["resolve"][1] and r["resolve_attempts"] == 0
    assert r["hips"][0] == 200 and all("daily live" in m for m in r["hips"][1]) and r["hips_attempts"] == 0


def test_end_to_end_explorer_lookups_are_charged_per_outbound_get():
    # RULE CHANGE: Betelgeuse is now in the stored SIMBAD table and would resolve from it when the network is refused, and there
    # are three Sesame mirrors, not two; an unlisted name keeps the original check (502 when every attempt is refused).
    r = e2e_explore({"HIPPARCHUS_LIVE_MAX_EXPLORE_FETCHES_PER_DAY": "100", "TEST_NAME": "Zeta Test Star"})
    assert r["resolve"][0] == 502 and r["resolve_attempts"] > 0                  # the network guard refused the real attempts
    assert r["state"]["fetches"] == 3 + 4                                        # three Sesame mirrors, four HiPS layers
