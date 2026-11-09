"""The name-resolution cache serves only good answers and never turns a failure into an empty result."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from hipparchus import resolve_cache as rc

# A good resolver answer, used as the reference reply.
GOOD = {"status": "ok", "simbad_name": "GD 71", "j2000": [88.115, 15.886], "pm_mas_yr": [76.0, -170.0],
        "ra": 88.1167, "dec": 15.8851, "resolver_url": "https://example.test/sesame?GD%2071"}


# A fake name resolver that returns the given answers in turn and records every call.
class Fetch:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, name):
        self.calls.append(name)
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(a, Exception):
            raise a
        return a


def test_key_is_deterministic_and_ignores_case_and_spacing():
    k = rc.cache_key("sesame", "GD 71")
    assert k == rc.cache_key("sesame", "  gd   71 ") == rc.cache_key("sesame", "Gd 71")
    assert k != rc.cache_key("sesame", "GD 72") and k != rc.cache_key("simbad", "GD 71")
    assert len(k) == 64 and int(k, 16) >= 0


def test_good_answer_is_fetched_once_and_returned_unchanged(tmp_path):
    f = Fetch(GOOD)
    first = rc.cached_resolve("GD 71", f, tmp_path)
    second = rc.cached_resolve(" gd 71", f, tmp_path)
    assert f.calls == ["GD 71"]                                   # the second call never reached the network
    assert first["_cache"]["state"] == "miss" and second["_cache"]["state"] == "hit"
    assert rc.scientific_part(second) == GOOD and rc.scientific_part(first) == GOOD  # identity and position preserved
    assert not [p for p in tmp_path.iterdir() if p.suffix == ".tmp" or p.name.startswith(".")]  # atomic write left no debris


@pytest.mark.parametrize("bad", [{"status": "not_resolved"}, {"status": "sesame_unreachable", "errors": ["timeout"]}])
def test_failures_are_recorded_but_never_served_and_are_asked_again(tmp_path, bad):
    f = Fetch(bad, GOOD)
    r1 = rc.cached_resolve("GD 71", f, tmp_path)
    assert r1["status"] == bad["status"] and r1["_cache"]["state"] == "miss"  # the failure is reported as it is
    key = rc.cache_key("sesame", "GD 71")
    assert (tmp_path / f"{key}.fail.json").exists() and not (tmp_path / f"{key}.json").exists()
    r2 = rc.cached_resolve("GD 71", f, tmp_path)                            # asked again, now it works
    assert f.calls == ["GD 71", "GD 71"] and r2["status"] == "ok" and r2["ra"] == GOOD["ra"]
    assert rc.cached_resolve("GD 71", f, tmp_path)["_cache"]["state"] == "hit"


def test_exception_from_fetch_propagates_and_stores_nothing(tmp_path):
    f = Fetch(RuntimeError("network down"))
    with pytest.raises(RuntimeError):
        rc.cached_resolve("GD 71", f, tmp_path)
    assert list(tmp_path.glob("*.json")) == []


def test_later_failure_does_not_overwrite_a_good_entry(tmp_path):
    rc.store(tmp_path, "sesame", "GD 71", GOOD)
    rc.store(tmp_path, "sesame", "GD 71", {"status": "sesame_unreachable", "errors": ["x"]})
    assert rc.load(tmp_path, "sesame", "GD 71") == GOOD


@pytest.mark.parametrize("damage", ["", "{", '{"schema": 1}', "[]", "null"])
def test_corrupt_or_incomplete_entries_are_misses_and_get_repaired(tmp_path, damage):
    key = rc.cache_key("sesame", "GD 71")
    (tmp_path / f"{key}.json").write_text(damage)
    assert rc.load(tmp_path, "sesame", "GD 71") is None
    f = Fetch(GOOD)
    assert rc.cached_resolve("GD 71", f, tmp_path)["_cache"]["state"] == "miss"
    assert rc.load(tmp_path, "sesame", "GD 71") == GOOD


def test_entry_for_another_key_or_state_is_not_served(tmp_path):
    key = rc.cache_key("sesame", "GD 71")
    other = rc.cache_key("sesame", "GD 72")
    entry = {"schema": 1, "key": other, "service": "sesame", "name": "GD 72", "fetched_utc": "2026-11-24T00:00:00+00:00",
             "state": "ok", "result": GOOD}
    (tmp_path / f"{key}.json").write_text(json.dumps(entry))        # a copied file under the wrong name
    assert rc.load(tmp_path, "sesame", "GD 71") is None
    entry.update(key=key, state="error")
    (tmp_path / f"{key}.json").write_text(json.dumps(entry))
    assert rc.load(tmp_path, "sesame", "GD 71") is None
    entry.update(state="ok", result={"status": "not_resolved"})
    (tmp_path / f"{key}.json").write_text(json.dumps(entry))
    assert rc.load(tmp_path, "sesame", "GD 71") is None


def test_stale_entries_expire_only_when_a_maximum_age_is_set(tmp_path):
    t0 = datetime(2026, 11, 1, tzinfo=UTC)
    rc.store(tmp_path, "sesame", "GD 71", GOOD, now=t0)
    later = t0 + timedelta(days=40)
    assert rc.load(tmp_path, "sesame", "GD 71", None, later) == GOOD
    assert rc.load(tmp_path, "sesame", "GD 71", 30, later) is None
    assert rc.load(tmp_path, "sesame", "GD 71", 60, later) == GOOD


# ---- object identity, provenance, invalid answers, unusable cache, concurrency -------------------

import multiprocessing as mp
import os
import threading
import time
from pathlib import Path

import httpx


@pytest.mark.parametrize("a,b", [
    ("GD 71", "GD71"), ("WD 1057+719", "WD 1057-719"), ("HD 1", "HD 10"), ("LTT 1020", "LTT 1021"),
    ("GJ 1", "GJ 1A"), ("Feige 34", "Feige 35"),
])
def test_normalisation_never_merges_distinct_objects(a, b):
    assert rc.cache_key("sesame", a) != rc.cache_key("sesame", b)


@pytest.mark.parametrize("a,b", [("GD 71", "gd  71"), ("  LTT 1020\t", "ltt 1020"), ("WD 1057+719", "wd 1057+719")])
def test_normalisation_merges_only_case_and_spacing(a, b):
    assert rc.cache_key("sesame", a) == rc.cache_key("sesame", b)


def test_provenance_is_recorded_on_miss_and_hit(tmp_path):
    t0 = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)
    f = Fetch(GOOD)
    miss = rc.cached_resolve("Gd 71", f, tmp_path, now=t0)
    hit = rc.cached_resolve("GD 71", f, tmp_path, now=t0 + timedelta(days=3))
    key = rc.cache_key("sesame", "GD 71")
    assert miss["_cache"] == {"service": "sesame", "key": key, "requested_name": "Gd 71", "state": "miss",
                              "stored_as": "ok", "fetched_utc": "2026-11-24T12:00:00+00:00"}
    assert hit["_cache"]["state"] == "hit" and hit["_cache"]["fetched_utc"] == "2026-11-24T12:00:00+00:00"
    assert hit["_cache"]["requested_name"] == "Gd 71"  # the name of the request that filled the entry
    stored = json.loads((tmp_path / f"{key}.json").read_text())
    assert stored["service"] == "sesame" and stored["state"] == "ok" and stored["result"] == GOOD
    assert hit["simbad_name"] == "GD 71" and hit["j2000"] == GOOD["j2000"]  # resolved identity is not invented


@pytest.mark.parametrize("answer", [
    {"status": "ok"}, {"status": "ok", "ra": 400.0, "dec": 0.0}, {"status": "ok", "ra": 10.0, "dec": 95.0},
    {"status": "ok", "ra": float("nan"), "dec": 1.0}, {"status": "ok", "ra": "10", "dec": 1.0},
    {"status": "ok", "ra": True, "dec": 1.0}, None, "text", [1, 2],
])
def test_an_ok_without_a_usable_position_or_a_non_dict_is_invalid_and_not_stored_as_good(tmp_path, answer):
    r = rc.cached_resolve("GD 71", Fetch(answer), tmp_path)
    assert r["status"] == "invalid_response" and r["_cache"]["state"] == "miss"
    assert rc.load(tmp_path, "sesame", "GD 71") is None
    assert not (tmp_path / f"{rc.cache_key('sesame', 'GD 71')}.json").exists()


@pytest.mark.parametrize("exc", [httpx.ReadTimeout("slow"), httpx.ConnectError("down"), ValueError("bad xml")])
def test_timeouts_and_parse_errors_propagate_and_leave_the_cache_clean(tmp_path, exc):
    with pytest.raises(type(exc)):
        rc.cached_resolve("GD 71", Fetch(exc), tmp_path)
    assert list(tmp_path.glob("*.json")) == []


def test_unwritable_cache_still_returns_the_correct_answer(tmp_path):
    blocked = tmp_path / "not_a_directory"
    blocked.write_text("a file where the cache directory should be")
    r = rc.cached_resolve("GD 71", Fetch(GOOD), blocked)
    assert rc.scientific_part(r) == GOOD and r["_cache"]["state"] == "miss"
    assert r["_cache"]["stored_as"].startswith("not_stored")


def test_cached_and_uncached_runs_give_identical_scientific_fields(tmp_path):
    names = ["GD 71", "Feige 34", "LTT 1020"]
    answers = {n: {**GOOD, "simbad_name": n, "ra": 10.0 + i, "dec": -5.0 + i} for i, n in enumerate(names)}
    fetch = lambda n: dict(answers[n])
    uncached = [fetch(n) for n in names]
    cold = [rc.scientific_part(rc.cached_resolve(n, fetch, tmp_path)) for n in names]
    warm = [rc.scientific_part(rc.cached_resolve(n, fetch, tmp_path)) for n in names]
    assert uncached == cold == warm


def test_threads_asking_for_one_name_make_one_network_call(tmp_path):
    calls = []

    def slow(name):
        calls.append(name)
        time.sleep(0.2)
        return dict(GOOD)

    out = []
    ts = [threading.Thread(target=lambda: out.append(rc.cached_resolve("GD 71", slow, tmp_path))) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(calls) == 1 and len(out) == 8
    assert sorted(o["_cache"]["state"] for o in out) == ["hit"] * 7 + ["miss"]
    assert all(rc.scientific_part(o) == GOOD for o in out)


# Child-process entry point: resolve one name through the cache with a slow fake resolver that logs the process id.
def _worker(args):
    cache_dir, log = args
    def slow(name):
        with open(log, "a") as fh:
            fh.write(f"{os.getpid()}\n")
        time.sleep(0.3)
        return dict(GOOD)
    return rc.cached_resolve("GD 71", slow, Path(cache_dir))["_cache"]["state"]


def test_processes_asking_for_one_name_make_one_network_call(tmp_path):
    if rc.fcntl is None:
        pytest.skip("file locks need a POSIX system")
    log = tmp_path / "calls.log"
    # spawn, not fork: the test process already runs threads, and forking a multithreaded process can deadlock
    with mp.get_context("spawn").Pool(4) as pool:
        states = pool.map(_worker, [(str(tmp_path / "c"), str(log))] * 4)
    assert len(log.read_text().split()) == 1
    assert sorted(states) == ["hit", "hit", "hit", "miss"]


def test_a_reader_never_sees_a_partial_entry_while_a_writer_rewrites_it(tmp_path):
    rc.store(tmp_path, "sesame", "GD 71", GOOD)
    stop, bad = threading.Event(), []

    def writer():
        i = 0
        while not stop.is_set():
            rc.store(tmp_path, "sesame", "GD 71", {**GOOD, "ra": 88.0 + (i % 5) * 0.001})
            i += 1

    allowed = {GOOD["ra"]} | {88.0 + k * 0.001 for k in range(5)}  # the first entry and every value the writer stores

    def reader():
        while not stop.is_set():
            r = rc.load(tmp_path, "sesame", "GD 71")
            if r is None or not any(abs(r["ra"] - a) < 1e-12 for a in allowed):
                bad.append(r)

    ts = [threading.Thread(target=writer)] + [threading.Thread(target=reader) for _ in range(3)]
    [t.start() for t in ts]
    time.sleep(1.0)
    stop.set()
    [t.join() for t in ts]
    assert bad == []
    assert not [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")]
