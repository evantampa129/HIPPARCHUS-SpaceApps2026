"""Cache and filesystem hardening with temporary fixtures: symlink attacks, path traversal, partial writes, atomic publication, concurrent pruning
against preset protection, disk-usage caps. Subprocess kills are real (os._exit in the middle of an atomic write). No network."""

import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from hipparchus import archive, cache_io, cutouts, guard
from hipparchus.guard import prune_cache, prune_manifests

BACKEND = Path(__file__).resolve().parents[1]


# Write a dummy file of n bytes, optionally with an older modification time.
def fits(path: Path, n: int, *, age: float = 0.0):
    path.write_bytes(b"x" * n)
    if age:
        t = time.time() - age; os.utime(path, (t, t))


# Run fn(i) in n threads released together and fail if any raised.
def run_threads(n, fn):
    barrier = threading.Barrier(n); errors = []
    def work(i):
        try:
            barrier.wait(); fn(i)
        except BaseException as e:  # noqa: BLE001
            errors.append(e)
    ts = [threading.Thread(target=work, args=(i,)) for i in range(n)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert not errors, errors


# -- symlink attacks ---------------------------------------------------------------------------------------------------------------------------------
def test_pruning_ignores_symlinks_and_never_follows_them(tmp_path):
    outside = tmp_path / "outside.bin"; outside.write_bytes(b"x" * 5_000_000)
    outdir = tmp_path / "outdir"; outdir.mkdir(); (outdir / "inner.fits").write_bytes(b"x" * 1000)
    c = tmp_path / "cache"; c.mkdir()
    fits(c / "legit.fits", 100_000); (c / "legit.json").write_text("{}")
    (c / "link.fits").symlink_to(outside)                       # a planted link to a 5 MB file must not count as 5 MB of cache ...
    (c / "dir.fits").symlink_to(outdir, target_is_directory=True)
    (c / "dangling.fits").symlink_to(tmp_path / "nowhere")
    assert prune_cache(c, 1_000_000) == 0                       # ... so a small cache is not pruned because of it (before the fix the size of the target was added)
    assert (c / "legit.fits").exists() and outside.exists() and (outdir / "inner.fits").exists()
    assert prune_cache(c, 1, frozenset()) == 1                  # a real over-cap prune removes the real file, still leaves the targets alone
    assert outside.exists() and (outdir / "inner.fits").exists() and (c / "link.fits").is_symlink()


def test_atomic_write_replaces_a_planted_symlink_and_never_writes_through_it(tmp_path):
    victim = tmp_path / "victim.txt"; victim.write_text("precious")
    dest = tmp_path / "k.fits"; dest.symlink_to(victim)
    cache_io.atomic_write(dest, b"SIMPLE new data")
    assert victim.read_text() == "precious"
    assert not dest.is_symlink() and dest.read_bytes() == b"SIMPLE new data"


def test_a_cached_cutout_that_was_replaced_by_a_link_with_wrong_content_is_not_served(tmp_path):
    url = "https://irsa.example.invalid/c.fits"
    key = cutouts._key(url, 1.0, 2.0, cutouts.DEFAULT_SIZE_DEG)
    good = b"SIMPLE good"; (tmp_path / f"{key}.json").write_text(json.dumps({"url": url, "sha256": hashlib.sha256(good).hexdigest(), "bytes": len(good)}))
    other = tmp_path / "other"; other.write_bytes(b"SIMPLE evil")
    (tmp_path / f"{key}.fits").symlink_to(other)
    with pytest.raises(FileNotFoundError):                       # checksum mismatch -> treated as a miss; offline: refused, nothing is read as data
        cutouts.fetch(url, 1.0, 2.0, offline=True, cache_dir=tmp_path)


def test_runtime_listing_publication_does_not_follow_a_planted_symlink(tmp_path):
    victim = tmp_path / "victim.json"; victim.write_text("{}")
    d = tmp_path / "rt"; d.mkdir()
    p = archive._manifest_path(10.0, 20.0, d); p.symlink_to(victim)
    cache_io.atomic_write(p, b'{"observations": []}')
    assert victim.read_text() == "{}" and not p.is_symlink()


# -- path traversal -------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("ra,dec", [(0.0, 0.0), (359.9999, -90.0), (1e308, -1e308), (float("nan"), float("inf")), (-0.0, 12.5), (123456789.123456, 1e-12)])
def test_manifest_and_cutout_names_cannot_leave_their_directory(tmp_path, ra, dec):
    p = archive._manifest_path(ra, dec, tmp_path)
    assert p.parent == tmp_path and "/" not in p.name and ".." not in p.name
    key = cutouts._key("../../etc/passwd?x=../", ra, dec, 0.05)
    assert len(key) == 24 and key.isalnum()


TRAVERSAL = ["../../etc/passwd", "..%2f..%2fetc%2fpasswd", "%2e%2e/%2e%2e/etc/passwd", "....//....//etc/passwd", "/etc/passwd", "%00", "a%00.json",
             "..\\..\\windows\\win.ini", "x" * 5000, "%252e%252e%252fetc", "‥/etc/passwd"]
ROUTES = ["/api/report/{p}.html", "/api/reproduce/{p}.zip", "/api/robustness/{p}", "/api/evidence/candidates/{p}", "/api/evidence/exposures/{p}",
          "/api/candidates/{p}", "/api/candidates/{p}/cutouts", "/api/candidates/hc-6f2e8ca680bf/cutouts/{p}", "/api/analysis/{p}/evidence.json", "/api/analysis/{p}/report.tex.zip"]


def test_no_route_serves_files_outside_its_data_for_traversal_payloads():
    from fastapi.testclient import TestClient
    from hipparchus import serve
    c = TestClient(serve.app, raise_server_exceptions=False)
    offenders = []
    for route in ROUTES:
        for payload in TRAVERSAL:
            r = c.get(route.replace("{p}", payload))
            if r.status_code >= 500 or r.status_code == 200 or "root:" in r.text or "[fonts]" in r.text:
                offenders.append((route, payload[:30], r.status_code))
    assert offenders == []


# -- partial writes and atomic publication ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("damage", ["truncated_fits", "empty_fits", "truncated_meta", "empty_meta", "meta_not_dict", "meta_without_url", "missing_fits", "missing_meta"])
def test_damaged_cache_entries_are_misses_never_served(tmp_path, damage):
    url = "https://irsa.example.invalid/c.fits"
    key = cutouts._key(url, 1.0, 2.0, cutouts.DEFAULT_SIZE_DEG)
    data = b"SIMPLE" + b"0" * 5000
    meta = json.dumps({"url": url, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
    f, m = tmp_path / f"{key}.fits", tmp_path / f"{key}.json"
    f.write_bytes(data); m.write_text(meta)
    if damage == "truncated_fits": f.write_bytes(data[:2500])
    elif damage == "empty_fits": f.write_bytes(b"")
    elif damage == "truncated_meta": m.write_text(meta[:30])
    elif damage == "empty_meta": m.write_text("")
    elif damage == "meta_not_dict": m.write_text("[1, 2]")
    elif damage == "meta_without_url": m.write_text(json.dumps({"sha256": hashlib.sha256(data).hexdigest()}))
    elif damage == "missing_fits": f.unlink()
    elif damage == "missing_meta": m.unlink()
    with pytest.raises(FileNotFoundError):
        cutouts.fetch(url, 1.0, 2.0, offline=True, cache_dir=tmp_path)


def test_a_failed_atomic_write_publishes_nothing_and_leaves_no_temp_file(tmp_path, monkeypatch):
    dest = tmp_path / "k.fits"
    monkeypatch.setattr(os, "replace", lambda a, b: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        cache_io.atomic_write(dest, b"x" * 1000)
    assert list(tmp_path.iterdir()) == []


def test_a_killed_writer_publishes_nothing_and_its_temp_file_is_swept_only_when_old(tmp_path):
    code = ("import os,sys; sys.path[:0]=[sys.argv[1]]; import hipparchus.cache_io as C; os.replace=lambda a,b: os._exit(9); "
            "C.atomic_write(__import__('pathlib').Path(sys.argv[2]), b'x'*3000000)")
    site = Path(__import__("fastapi").__file__).resolve().parents[1]
    r = subprocess.run([sys.executable, "-S", "-c", code, str(BACKEND), str(tmp_path / "k.fits")], env={"PATH": os.environ["PATH"], "PYTHONPATH": f"{BACKEND}:{site}"})
    assert r.returncode == 9
    assert not (tmp_path / "k.fits").exists()                                  # the destination never held a partial file
    orphans = list(tmp_path.glob(".*.tmp")); assert len(orphans) == 1
    assert prune_cache(tmp_path, 10**9) == 0 and orphans[0].exists()           # young: it may be an in-progress write of another worker
    old = time.time() - 2 * guard.ORPHAN_TEMP_AGE_S; os.utime(orphans[0], (old, old))
    prune_cache(tmp_path, 10**9)
    assert list(tmp_path.glob(".*.tmp")) == []


def test_the_sweep_touches_only_temp_files_of_the_right_shape(tmp_path):
    old = time.time() - 10 * guard.ORPHAN_TEMP_AGE_S
    keep = [tmp_path / "notes.tmp", tmp_path / "a.fits", tmp_path / ".hidden", tmp_path / ".x.json"]
    for p in keep: p.write_text("x"); os.utime(p, (old, old))
    (tmp_path / ".k.fits.abc123.tmp").write_text("x"); os.utime(tmp_path / ".k.fits.abc123.tmp", (old, old))
    (tmp_path / ".sub.tmp").mkdir()                                            # a directory with such a name is never removed
    assert guard._sweep_orphan_temp_files(tmp_path) == 1
    assert all(p.exists() for p in keep) and (tmp_path / ".sub.tmp").is_dir()


def test_readers_never_observe_a_partial_file_while_it_is_atomically_replaced(tmp_path):
    dest = tmp_path / "k.fits"
    a, b = b"A" * 400_000, b"B" * 900_000
    cache_io.atomic_write(dest, a)
    stop = threading.Event(); bad = []
    # Keep rewriting one file with one of two whole contents.
    def writer(i):
        for n in range(150):
            cache_io.atomic_write(dest, a if n % 2 else b)
        stop.set()
    # Keep reading the file and record any content that is neither whole version.
    def reader(i):
        while not stop.is_set():
            data = dest.read_bytes()
            if data not in (a, b):
                bad.append(len(data))
    ts = [threading.Thread(target=reader, args=(i,)) for i in range(3)] + [threading.Thread(target=writer, args=(0,))]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert bad == [] and dest.read_bytes() in (a, b)
    assert [p.name for p in tmp_path.iterdir()] == ["k.fits"]                  # no temp file survives


def test_concurrent_fetches_of_one_cutout_publish_one_consistent_entry(tmp_path, monkeypatch):
    import httpx
    payload = b"SIMPLE" + b"1" * 20000; hits = []
    # Fake streaming response that counts how often the body is read.
    class Resp:
        request = type("R", (), {"url": "https://irsa.example.invalid/x"})()
        def raise_for_status(self): pass
        def iter_bytes(self): hits.append(1); yield payload
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(httpx, "stream", lambda *a, **k: Resp())
    results = []
    run_threads(8, lambda i: results.append(cutouts.fetch("https://irsa.example.invalid/c.fits", 1.0, 2.0, offline=False, cache_dir=tmp_path)))
    assert len(hits) == 1, "the per-key lock makes concurrent requests share one download"
    assert {r["sha256"] for r in results} == {hashlib.sha256(payload).hexdigest()} and sorted(r["cached"] for r in results).count(False) == 1
    assert sorted(p.suffix for p in tmp_path.iterdir()) == [".fits", ".json"]


# -- concurrent pruning vs preset protection ---------------------------------------------------------------------------------------------------------
def test_concurrent_pruners_never_delete_protected_cutouts_and_never_crash(tmp_path):
    c = tmp_path / "cache"; c.mkdir()
    protected = {f"p{i}.fits" for i in range(4)}
    for i in range(4): fits(c / f"p{i}.fits", 300_000, age=10_000 + i)         # the OLDEST files are the protected ones: LRU alone would take them first
    for i in range(30): fits(c / f"u{i}.fits", 100_000, age=100 + i); (c / f"u{i}.json").write_text("{}")
    removed = []
    # Prune the cache again and again while other threads add files.
    def work(i):
        for n in range(20):
            removed.append(prune_cache(c, 1_500_000, frozenset(protected)))
            fits(c / f"new{i}_{n}.fits", 100_000)                               # writers keep adding while pruners run
    run_threads(6, work)
    assert all((c / n).exists() for n in protected), "protected preset cutouts must survive any interleaving of pruners"
    prune_cache(c, 1_500_000, frozenset(protected))
    total = sum(p.stat().st_size for p in c.glob("*.fits"))
    assert total <= 1_500_000 and sum(removed) > 0


def test_pruners_survive_files_disappearing_under_them(tmp_path, monkeypatch):
    c = tmp_path / "cache"; c.mkdir(); m = tmp_path / "man"; m.mkdir()
    for i in range(5): fits(c / f"c{i}.fits", 400_000); (m / f"obs_{i}.json").write_text("{}")
    real = Path.glob
    # Path.glob stand-in that also lists a file that does not exist.
    def ghosts(self, pat):
        yield from real(self, pat); yield self / ("ghost.fits" if pat == "*.fits" else "obs_ghost.json")      # listed by glob, gone before stat (another worker)
    monkeypatch.setattr(Path, "glob", ghosts)
    assert prune_cache(c, 1_000_000) >= 1
    assert prune_manifests(m, 2, set()) >= 1                                   # before the fix: FileNotFoundError out of the stat in the sort key


def test_manifest_pruning_in_parallel_with_deleters_never_raises_and_keeps_protected(tmp_path):
    m = tmp_path / "man"; m.mkdir()
    prot = {"obs_76.9560_+30.4010.json"}; (m / next(iter(prot))).write_text("{}")
    for i in range(60): (m / f"obs_{i}.0000_+1.0000.json").write_text("{}")
    # Prune manifests while another thread deletes some of them.
    def work(i):
        for _ in range(10):
            prune_manifests(m, 5, prot)
            for f in list(m.glob("obs_1*.json"))[:3]: f.unlink(missing_ok=True)
    run_threads(6, work)
    assert (m / next(iter(prot))).exists()


# -- disk usage caps ----------------------------------------------------------------------------------------------------------------------------------------
def test_cap_is_enforced_down_to_eighty_percent_and_protected_files_count_towards_it(tmp_path):
    c = tmp_path / "cache"; c.mkdir()
    fits(c / "p.fits", 400_000, age=9999)
    for i in range(10): fits(c / f"u{i}.fits", 200_000, age=100 - i)
    prune_cache(c, 1_000_000, frozenset({"p.fits"}))
    left = sum(p.stat().st_size for p in c.glob("*.fits"))
    assert left <= 800_000 and (c / "p.fits").exists()                          # protected 400k + at most 2 unprotected files
    assert prune_cache(c, 1_000_000, frozenset({"p.fits"})) == 0                 # idempotent once under the cap


def test_protected_files_above_the_cap_are_kept_and_everything_else_goes(tmp_path):
    c = tmp_path / "cache"; c.mkdir()
    for i in range(3): fits(c / f"p{i}.fits", 600_000)
    for i in range(3): fits(c / f"u{i}.fits", 100_000)
    removed = prune_cache(c, 1_000_000, frozenset(f"p{i}.fits" for i in range(3)))
    assert removed == 3 and sorted(p.name for p in c.glob("*.fits")) == ["p0.fits", "p1.fits", "p2.fits"]


def test_only_top_level_cutouts_count_other_stored_data_is_never_pruned(tmp_path):
    c = tmp_path / "cache"; (c / "calibration").mkdir(parents=True); (c / "sia").mkdir()
    fits(c / "calibration" / "w.fits", 3_000_000); fits(c / "sia" / "q.fits", 3_000_000); fits(c / "README.txt", 100)
    fits(c / "c0.fits", 100_000)
    assert prune_cache(c, 1_000_000) == 0 and (c / "calibration" / "w.fits").exists() and (c / "sia" / "q.fits").exists()


def test_the_guard_prunes_after_a_slow_request_without_touching_protected_cutouts(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    inner = FastAPI()
    inner.add_api_route("/api/observations", lambda: {"ok": True}, methods=["GET"])
    c = tmp_path / "cache"; c.mkdir()
    fits(c / "p.fits", 700_000, age=9999)
    for i in range(6): fits(c / f"u{i}.fits", 300_000, age=100 - i)
    s = guard.Settings(); s.cache_max_bytes = 1_000_000
    client = TestClient(guard.PublicGuard(inner, s, cache_dir=c, protected_cutouts=lambda: frozenset({"p.fits"})))
    assert client.get("/api/observations", params={"ra": 1, "dec": 1}).status_code == 200
    assert (c / "p.fits").exists() and sum(p.stat().st_size for p in c.glob("*.fits")) <= 1_000_000
