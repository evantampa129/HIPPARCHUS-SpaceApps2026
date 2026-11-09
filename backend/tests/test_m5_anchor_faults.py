"""M5 database anchor: fault-injection matrix, concurrency, torn writes and property-style mutation tests.

Crashes are real process deaths (os._exit at an injected point, or SIGKILL at a barrier the test controls); disk-full and
write errors are injected by monkeypatching the write primitive. Every wait is a pipe/flock barrier with a bounded timeout:
no test relies on a sleep for correctness. Seeds are fixed. Temporary directories only; no network.
"""

import ast
import errno
import fcntl
import json
import multiprocessing
import os
import random
import select
import signal
import sqlite3
import subprocess
import sys

import pytest
from hipparchus import jobs
from hipparchus import jobs_checkpoint as jc
from m5_anchor_util import (
    BACKEND,
    child_env,
    cp_of,
    db_exec,
    db_rows,
    fill,
    new_job,
    new_store,
    put_raw_anchor,
    restore,
    run_child,
    set_mode,
    snap,
)

MODES = ["unkeyed", "hmac"]
TOTAL = 5


# Run each test in every anchor mode; returns the store, a new job and the mode.
@pytest.fixture(params=MODES)
def env(request, tmp_path, monkeypatch):
    set_mode(tmp_path, monkeypatch, request.param)
    store = new_store(tmp_path)
    return store, new_job(store), request.param


# Number of rows currently in the checkpoint file.
def file_rows(cp):
    return len(cp._scan(cp.path.read_bytes(), tolerate_torn=True).rows)


# Row count recorded in the checkpoint's file anchor.
def anchor_rows(cp):
    return json.loads(cp.anchor_path.read_bytes())["row_count"]


# ---------- crash matrix: real process death at each point of one append ----------

CHILD = r'''
import json, os, sys
from hipparchus import jobs, jobs_checkpoint as jc
db, job, point, at, total = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
store = jobs.JobStore(db)
cp = store.checkpoint(job, 1)
def die():
    os._exit(77)
if point == "before_file_append":
    real, calls = jc._write_all, []
    def w(fd, data):
        if b'"prev_digest"' in data:
            calls.append(1)
            if len(calls) == at: die()
        return real(fd, data)
    jc._write_all = w
elif point == "after_file_append_before_db":
    real = store.anchor_put
    def p(job_id, attempt_id, rec, prev):
        if rec["row_count"] == at: die()
        return real(job_id, attempt_id, rec, prev)
    store.anchor_put = p
elif point == "db_tx_uncommitted":
    real = jobs.JobStore._put_anchor
    def p(c, job_id, attempt_id, rec, prev):
        real(c, job_id, attempt_id, rec, prev)
        if rec["row_count"] == at: die()
    jobs.JobStore._put_anchor = staticmethod(p)
elif point == "after_db_before_file_anchor":
    real = jc.atomic_write_bytes
    def a(path, data, mode=0o644):
        if str(path).endswith(".anchor") and json.loads(data)["row_count"] == at: die()
        return real(path, data, mode)
    jc.atomic_write_bytes = a
if point == "resume":
    cp.recover()
done = cp.done("item")
for i in range(total):
    if i not in done:
        cp.append({"item": i})
if point == "resume":
    cp.finish()
os._exit(0)
'''

# point -> (file rows, database rows, file-anchor rows) left behind when row number `at` is the one being appended
POINTS = {
    "before_file_append": lambda at: (at - 1, at - 1, at - 1),
    "after_file_append_before_db": lambda at: (at, at - 1, at - 1),
    "db_tx_uncommitted": lambda at: (at, at - 1, at - 1),
    "after_db_before_file_anchor": lambda at: (at, at, at - 1),
}


@pytest.mark.parametrize("at", [1, 2, 4])
@pytest.mark.parametrize("point", sorted(POINTS))
def test_crash_matrix_leaves_a_legal_state_and_the_job_resumes_to_agreement(env, point, at):
    store, job, mode = env
    r = run_child(CHILD, store.path, job.job_id, point, at, TOTAL)
    assert r.returncode == 77, (r.returncode, r.stderr[-800:])
    cp = store.checkpoint(job.job_id, 1)
    f, d, a = POINTS[point](at)
    assert (file_rows(cp), anchor_rows(cp)) == (f, a)
    assert (db_rows(store).get(job.job_id) or {"row_count": 0})["row_count"] == d
    assert cp.done("item") == set(range(f))                          # legal: verifies, and shows exactly the durable rows
    assert cp.recover() == 0 and cp.db_lag == f - d
    r = run_child(CHILD, store.path, job.job_id, "resume", 0, TOTAL)
    assert r.returncode == 0, r.stderr[-800:]
    again = store.checkpoint(job.job_id, 1)
    assert sorted(x["item"] for x in again.rows()) == list(range(TOTAL))        # each item exactly once
    assert again.verify(final=True)["db_lag"] == 0 and db_rows(store)[job.job_id]["row_count"] == TOTAL
    assert anchor_rows(again) == TOTAL


@pytest.mark.parametrize("point", ["after_file_append_before_db", "after_db_before_file_anchor"])
def test_an_attacker_who_cuts_a_row_inside_the_window_looks_like_the_crash_and_loses_only_that_row(env, point):
    """Exposure window, pinned: cutting the in-flight row is indistinguishable from the crash; one row is re-executed.
    The same cut AFTER the window (database already at N) is detected."""
    store, job, _ = env
    assert run_child(CHILD, store.path, job.job_id, point, 3, TOTAL).returncode == 77
    cp = store.checkpoint(job.job_id, 1)
    lines = cp.path.read_bytes().splitlines(keepends=True)
    cp.path.write_bytes(b"".join(lines[:-1]))                          # drop row 3
    cp.anchor_path.write_bytes(cp.anchor_path.read_bytes())
    if point == "after_file_append_before_db":
        assert store.checkpoint(job.job_id, 1).done("item") == {0, 1}   # window: legal (db=2)
    else:
        with pytest.raises(jc.JobCheckpointError):                       # db=3 already: truncation is visible
            store.checkpoint(job.job_id, 1).done("item")


# ---------- SIGKILL at a barrier, with the writer holding the file lock inside the window ----------

HOLD = r'''
import os, sys
from hipparchus import jobs
db, job, ready_w, go_r = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
store = jobs.JobStore(db)
cp = store.checkpoint(job, 1)
for i in range(2):
    cp.append({"item": i})
real = store.anchor_put
def p(job_id, attempt_id, rec, prev):
    os.write(ready_w, b"R")          # the row is fsynced in the file, the database commit has not happened yet
    os.read(go_r, 1)                 # block until the parent decides
    return real(job_id, attempt_id, rec, prev)
store.anchor_put = p
cp.append({"item": 2})
os._exit(0)
'''


# Start a child process that holds a writer inside the window between file row and database commit.
def _hold_child(store, job):
    ready_r, ready_w = os.pipe()
    go_r, go_w = os.pipe()
    proc = subprocess.Popen([sys.executable, "-c", HOLD, str(store.path), job.job_id, str(ready_w), str(go_r)], env=child_env(),
                            pass_fds=(ready_w, go_r), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    os.close(ready_w)
    os.close(go_r)
    got = select.select([ready_r], [], [], 60)[0]
    assert got and os.read(ready_r, 1) == b"R", proc.stderr.read()
    os.close(ready_r)
    return proc, go_w


def test_window_state_is_exactly_file_ahead_by_one_and_the_writer_excludes_everyone_else(env):
    store, job, _ = env
    proc, go_w = _hold_child(store, job)
    try:
        cp = store.checkpoint(job.job_id, 1)
        assert file_rows(cp) == 3 and db_rows(store)[job.job_id]["row_count"] == 2
        fd = os.open(cp.lock_path, os.O_RDWR)
        try:
            for how in (fcntl.LOCK_SH, fcntl.LOCK_EX):                   # readers and writers are both held off, barrier-proven
                with pytest.raises(BlockingIOError):
                    fcntl.flock(fd, how | fcntl.LOCK_NB)
        finally:
            os.close(fd)
        s = cp._scan(cp.path.read_bytes(), tolerate_torn=False)         # an unlocked look at the window state is still legal
        cp._check_anchor(s)
        cp._judge_db(s)
        assert s.db_lag == 1
        proc.send_signal(signal.SIGKILL)                                 # the writer dies inside the window
        proc.wait(30)
    finally:
        os.close(go_w)
        if proc.poll() is None:
            proc.kill()
            proc.wait(30)
    after = store.checkpoint(job.job_id, 1)
    assert after.done("item") == {0, 1, 2} and after.recover() == 0 and after.db_lag == 1
    after.append({"item": 3})
    assert after.verify()["db_lag"] == 0


def test_releasing_the_writer_closes_the_window(env):
    store, job, _ = env
    proc, go_w = _hold_child(store, job)
    os.write(go_w, b"G")
    assert proc.wait(60) == 0
    os.close(go_w)
    v = store.checkpoint(job.job_id, 1).verify(final=True)
    assert v["rows"] == 3 and v["db_lag"] == 0


# ---------- failures of the write primitives ----------

def test_disk_full_on_the_row_write_is_rolled_back_and_the_database_is_untouched(env, monkeypatch):
    store, job, _ = env
    cp = fill(store, job, 2)
    size, before = cp.path.stat().st_size, dict(db_rows(store)[job.job_id])
    real = jc._write_all

    # Write that fails with "disk full" for data rows.
    def full(fd, data):
        if b'"prev_digest"' in data:
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(fd, data)
    monkeypatch.setattr(jc, "_write_all", full)
    with pytest.raises(jc.JobCheckpointError, match="rolled back"):
        cp.append({"item": 2})
    monkeypatch.setattr(jc, "_write_all", real)
    assert cp.path.stat().st_size == size and db_rows(store)[job.job_id] == before
    cp.append({"item": 2})
    assert store.checkpoint(job.job_id, 1).verify()["rows"] == 3


def test_disk_full_on_the_database_write_removes_the_row_again(env, monkeypatch):
    store, job, _ = env
    cp = fill(store, job, 2)
    size, before = cp.path.stat().st_size, dict(db_rows(store)[job.job_id])
    real = jobs.JobStore._put_anchor

    # Database anchor write that fails with "disk full".
    def full(c, *a, **k):
        raise sqlite3.OperationalError("database or disk is full")
    monkeypatch.setattr(jobs.JobStore, "_put_anchor", staticmethod(full))
    with pytest.raises(jc.JobCheckpointError, match="database anchor write failed"):
        cp.append({"item": 2})
    monkeypatch.setattr(jobs.JobStore, "_put_anchor", staticmethod(real))
    assert cp.path.stat().st_size == size and db_rows(store)[job.job_id] == before
    assert store.checkpoint(job.job_id, 1).done("item") == {0, 1}
    cp.append({"item": 2})
    assert store.checkpoint(job.job_id, 1).verify(final=True)["rows"] == 3


def test_locked_database_during_the_anchor_write_removes_the_row_again(env, monkeypatch):
    store, job, _ = env
    cp = fill(store, job, 1)
    blocker = sqlite3.connect(store.path, isolation_level=None)
    blocker.execute("BEGIN IMMEDIATE")                                    # another process holds the SQLite write lock
    real = sqlite3.connect
    monkeypatch.setattr(sqlite3, "connect", lambda *a, **k: real(*a, **{**k, "timeout": 0.05}))
    try:
        with pytest.raises(jc.JobCheckpointError):
            cp.append({"item": 1})
    finally:
        monkeypatch.setattr(sqlite3, "connect", real)
        blocker.execute("ROLLBACK")
        blocker.close()
    assert store.checkpoint(job.job_id, 1).done("item") == {0}
    cp.append({"item": 1})
    assert store.checkpoint(job.job_id, 1).verify(final=True)["rows"] == 2


def test_failure_of_the_file_anchor_write_after_the_database_commit_is_legal(env, monkeypatch):
    store, job, _ = env
    cp = fill(store, job, 2)
    real = jc.atomic_write_bytes

    # Anchor file write that fails with "disk full".
    def die(path, data, mode=0o644):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(jc, "atomic_write_bytes", die)
    with pytest.raises(OSError):
        cp.append({"item": 2})
    monkeypatch.setattr(jc, "atomic_write_bytes", real)
    fresh = store.checkpoint(job.job_id, 1)
    assert fresh.done("item") == {0, 1, 2} and db_rows(store)[job.job_id]["row_count"] == 3 and anchor_rows(fresh) == 2
    fresh.append({"item": 3})
    assert anchor_rows(fresh) == 4


# ---------- torn writes ----------

def test_torn_tail_at_every_byte_offset_of_the_in_flight_row(env):
    store, job, _ = env
    cp = fill(store, job, 4)
    good = cp.path.read_bytes()
    fill(store, job, 1, start=4)
    line5 = cp.path.read_bytes()[len(good):]
    row5 = dict(db_rows(store)[job.job_id])
    for cut in range(len(line5)):                                     # every proper prefix of row 5, incl. all-but-newline
        cp.path.write_bytes(good + line5[:cut])
        put_raw_anchor(store, {**row5, **_rec_for(store, job, 4, good)})
        cp.anchor_path.write_bytes(_anchor_for(store, job, 4, good))
        c = store.checkpoint(job.job_id, 1)
        if cut == 0:
            assert c.done("item") == {0, 1, 2, 3}
            continue
        with pytest.raises(jc.JobCheckpointTorn):
            c.done("item")
        assert c.recover() == cut and cp.path.read_bytes() == good
        assert store.checkpoint(job.job_id, 1).done("item") == {0, 1, 2, 3}
    cp.path.write_bytes(good + line5)                                    # the complete row 5 with the database at 4: legal lag 1
    assert store.checkpoint(job.job_id, 1).done("item") == {0, 1, 2, 3, 4}


# Scan the given bytes with the job's checkpoint and return the probe with its result.
def _scan_of(store, job, data):
    probe = store.checkpoint(job.job_id, 1)
    return probe, probe._scan(data, tolerate_torn=True)


# Database record the anchor would hold for the first `n` rows of `data`.
def _rec_for(store, job, n, data):
    probe, s = _scan_of(store, job, data)
    return probe._db_record(n, s.digests[n], 1)


# File-anchor bytes for the first `n` rows of `data`.
def _anchor_for(store, job, n, data):
    probe, s = _scan_of(store, job, data)
    return probe._anchor_bytes(n, s.digests[n], 1)


def test_file_truncated_at_every_byte_offset_is_never_accepted_silently(env):
    store, job, _ = env
    cp = fill(store, job, 5)
    full = cp.path.read_bytes()
    for cut in range(len(full)):
        cp.path.write_bytes(full[:cut])
        c = store.checkpoint(job.job_id, 1)
        with pytest.raises(jc.JobCheckpointError):
            c.done("item")
        with pytest.raises(jc.JobCheckpointError):
            c.recover()
    cp.path.write_bytes(full)
    assert store.checkpoint(job.job_id, 1).done("item") == set(range(5))


# ---------- property-style mutation tests (fixed seeds) ----------

# Apply one random corruption (flip, delete, duplicate, swap, truncate, garbage and so on) to the file bytes.
def _mutate(rng, data, other):
    lines = data.splitlines(keepends=True)
    kind = rng.choice(["flip", "delete_line", "dup_line", "swap", "truncate", "garbage", "foreign", "empty_line"])
    if kind == "flip":
        i = rng.randrange(len(data))
        return data[:i] + bytes([data[i] ^ (1 << rng.randrange(8))]) + data[i + 1:]
    if kind == "delete_line":
        i = rng.randrange(len(lines))
        return b"".join(lines[:i] + lines[i + 1:])
    if kind == "dup_line":
        i = rng.randrange(len(lines))
        return b"".join(lines[:i + 1] + [lines[i]] + lines[i + 1:])
    if kind == "swap" and len(lines) > 2:
        i, j = rng.sample(range(1, len(lines)), 2)
        lines[i], lines[j] = lines[j], lines[i]
        return b"".join(lines)
    if kind == "truncate":
        return data[:rng.randrange(len(data))]
    if kind == "foreign":
        i = rng.randrange(1, len(lines))
        return b"".join(lines[:i] + [rng.choice(other.splitlines(keepends=True)[1:])] + lines[i + 1:])
    if kind == "empty_line":
        i = rng.randrange(len(lines))
        return b"".join(lines[:i] + [b"\n"] + lines[i:])
    return data + b'{"seq":99,"garbage":true}\n'


def test_property_random_mutations_never_change_the_accepted_rows_silently(env, tmp_path):
    store, job, _ = env
    cp = fill(store, job, 6)
    good, anchor = cp.path.read_bytes(), cp.anchor_path.read_bytes()
    other_job = new_job(store, value="other")
    other = fill(store, other_job, 6).path.read_bytes()
    rng = random.Random(20261126)
    detected = 0
    for _ in range(400):
        mutated = _mutate(rng, good, other)
        cp.path.write_bytes(mutated)
        try:
            rows = store.checkpoint(job.job_id, 1).rows()
        except jc.JobCheckpointError:
            detected += 1
            continue
        assert rows == [{"item": i} for i in range(6)] and mutated == good, "a mutation was accepted"
    cp.path.write_bytes(good)
    assert cp.anchor_path.read_bytes() == anchor and detected >= 380      # the rest were no-op mutations of the original


def test_property_every_database_row_mutation_is_rejected(env):
    store, job, _ = env
    fill(store, job, 4)
    good = dict(db_rows(store)[job.job_id])
    rng = random.Random(7)
    pool = {"row_count": [0, 1, 3, 5, -1, 2 ** 40], "head_digest": ["", "0" * 64, good["head_digest"].upper()],
            "hash": ["sha256", "hmac-sha256", "md5"], "key_id": [None, "x", "k" * 16], "every": [1, 2, 9],
            "attempt_id": [0, 1, 7], "written_at": ["", "2020-01-01T00:00:00Z"], "anchor_digest": ["", "0" * 64]}
    accepted = 0
    for _ in range(200):
        col = rng.choice(sorted(pool))
        val = rng.choice(pool[col])
        row = {**good, col: val}
        if row == good:
            continue
        if col in ("row_count", "every") and isinstance(val, int) and val < 0:
            continue                                                    # the CHECK constraint rejects it before it is stored
        put_raw_anchor(store, row)
        try:
            store.checkpoint(job.job_id, 1).done("item")
            accepted += 1
        except jc.JobCheckpointError:
            pass
    assert accepted == 0
    put_raw_anchor(store, good)
    assert store.checkpoint(job.job_id, 1).done("item") == set(range(4))


def test_property_any_mix_of_old_file_and_old_anchor_file_with_a_newer_database_is_rejected_unless_the_file_is_current(env):
    store, job, _ = env
    cp = cp_of(store, job)
    pairs = []
    for i in range(7):
        cp.append({"item": i})
        pairs.append(snap(cp))
    n = len(pairs)
    rng = random.Random(11)
    for _ in range(120):
        fi, ai = rng.randrange(n), rng.randrange(n)
        cp.path.write_bytes(pairs[fi][0])
        cp.anchor_path.write_bytes(pairs[ai][1])
        try:
            rows = store.checkpoint(job.job_id, 1).rows()
        except jc.JobCheckpointError:
            assert fi < n - 1 or ai > fi                              # anything but (current file, anchor not newer) fails
            continue
        assert fi == n - 1 and ai <= fi and len(rows) == n            # current file with an older file anchor: the legal lag
    restore(cp, pairs[-1])


# ---------- concurrency (barrier-driven) ----------

WRITER = r'''
import os, sys
from hipparchus import jobs
db, job, w, n, go_r = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
cp = jobs.JobStore(db).checkpoint(job, 1)
os.read(go_r, 1)                       # blocks until the parent closes its end: all writers start together
for i in range(n):
    cp.append({"w": w, "i": i})
'''


# Let the writer processes go and check that all of them exit cleanly.
def _release(procs, go_w):
    os.close(go_w)
    for p in procs:
        assert p.wait(180) == 0, p.stderr.read()


def test_several_writer_processes_on_one_job_end_with_file_and_database_in_agreement(env):
    store, job, _ = env
    go_r, go_w = os.pipe()
    procs = [subprocess.Popen([sys.executable, "-c", WRITER, str(store.path), job.job_id, str(w), "12", str(go_r)],
                              env=child_env(), pass_fds=(go_r,), stderr=subprocess.PIPE) for w in range(4)]
    os.close(go_r)
    reader = store.checkpoint(job.job_id, 1)
    seen = 0
    os.close(go_w)                                                      # release the barrier
    while any(p.poll() is None for p in procs):
        seen = max(seen, len(reader.rows()))                           # locked reads: never torn, never a disagreement
    assert all(p.wait(60) == 0 for p in procs), [p.stderr.read() for p in procs]
    v = store.checkpoint(job.job_id, 1).verify(final=True)
    assert v["rows"] == 48 and v["db_anchor_rows"] == 48 and v["db_lag"] == 0 and seen <= 48
    rows = store.checkpoint(job.job_id, 1).rows()
    for w in range(4):
        assert [r["i"] for r in rows if r["w"] == w] == list(range(12))


def test_writers_on_different_jobs_share_the_database_without_losing_an_anchor(env, tmp_path):
    store, _, _ = env
    jobs_ = [new_job(store, value=f"j{k}") for k in range(3)]
    go_r, go_w = os.pipe()
    procs = [subprocess.Popen([sys.executable, "-c", WRITER, str(store.path), j.job_id, str(k), "10", str(go_r)],
                              env=child_env(), pass_fds=(go_r,), stderr=subprocess.PIPE) for k, j in enumerate(jobs_)]
    os.close(go_r)
    _release(procs, go_w)
    for j in jobs_:
        assert store.checkpoint(j.job_id, 1).verify(final=True)["db_anchor_rows"] == 10


def test_a_second_writer_with_a_stale_view_cannot_move_the_database_backwards(env, tmp_path):
    store, job, _ = env
    a = fill(store, job, 2)
    stale_prev = db_rows(store)[job.job_id]
    fill(store, job, 2, start=2)
    rec = a._db_record(2, stale_prev["head_digest"], 1)
    with pytest.raises(jc.JobCheckpointDbAnchor) as exc:
        store.anchor_put(job.job_id, 1, rec, stale_prev)                # compare-and-swap: the row is no longer `prev`
    assert exc.value.kind == "changed"
    with pytest.raises(jc.JobCheckpointDbAnchor) as exc:
        store.anchor_put(job.job_id, 1, rec, db_rows(store)[job.job_id])  # right `prev`, but a smaller count
    assert exc.value.kind == "behind"
    assert db_rows(store)[job.job_id]["row_count"] == 4


SIGKILL_WRITER = r'''
import sys
from hipparchus import jobs
cp = jobs.JobStore(sys.argv[1]).checkpoint(sys.argv[2], 1)
i = 0
while True:
    cp.append({"item": i, "pad": "x" * 60000}); i += 1
'''


@pytest.mark.parametrize("extra", [0, 1, 3])
def test_sigkill_of_a_store_bound_writer_leaves_a_resumable_legal_state(env, extra):
    store, job, _ = env
    proc = subprocess.Popen([sys.executable, "-c", SIGKILL_WRITER, str(store.path), job.job_id], env=child_env(),
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    path = store.checkpoint_path(job.job_id)
    try:
        target = 150_000 * (2 + extra)
        while not path.exists() or path.stat().st_size < target:        # the barrier is progress of the writer, not time
            assert proc.poll() is None, "writer died early"
            select.select([], [], [], 0.002)
    finally:
        proc.send_signal(signal.SIGKILL)
        proc.wait(30)
    cp = store.checkpoint(job.job_id, 1)
    try:
        cp.rows()
    except jc.JobCheckpointTorn:
        assert cp.recover() > 0
    rows = cp.rows()
    d = db_rows(store)[job.job_id]["row_count"]
    assert rows and [r["item"] for r in rows] == list(range(len(rows))) and 0 <= len(rows) - d <= 1
    cp.append({"item": len(rows), "pad": ""})
    assert store.checkpoint(job.job_id, 1).verify()["db_lag"] == 0


# ---------- migration under crash ----------

MIGRATE = r'''
import os, sqlite3, sys
real = sqlite3.connect
class Killer(sqlite3.Connection):
    def execute(self, sql, *a):
        compact = " ".join(str(sql).split())
        if sys.argv[2] in compact:
            os._exit(77)
        return super().execute(sql, *a)
sqlite3.connect = lambda *a, **k: real(*a, **{**k, "factory": Killer})
from hipparchus import jobs
jobs.JobStore(sys.argv[1])
os._exit(0)
'''


@pytest.mark.parametrize("fault", ["CREATE TABLE checkpoint_anchors", "CREATE TABLE checkpoint_anchor_events",
                                   "PRAGMA user_version=3", "COMMIT"])
@pytest.mark.parametrize("start", [1, 2])
def test_crash_during_migration_leaves_the_old_schema_whole_and_the_next_open_finishes_it(tmp_path, fault, start):
    path = tmp_path / "m.db"
    if start == 1:
        with sqlite3.connect(path) as c:
            c.executescript(jobs._SCHEMA + "PRAGMA user_version=1;")
    else:
        new_store(tmp_path, "m.db")
        with sqlite3.connect(path) as c:
            c.executescript("DROP TABLE checkpoint_anchors; DROP TABLE checkpoint_anchor_events; PRAGMA user_version=2;")
    with sqlite3.connect(path) as c:
        c.execute("INSERT INTO jobs(job_id,job_type,params_json,inputs_json,state,attempts,max_attempts,created_at,updated_at,"
                  "heartbeat_at) VALUES(?,?,?,?,?,?,?,?,?,?)", ("4" * 64, "selftest", "{}", "[]", "RUNNING", 1, 3, 1.0, 1.0, 1.0))
        c.execute("INSERT INTO attempts(job_id,attempt,started_at) VALUES(?,?,?)", ("4" * 64, 1, 1.0))
    r = run_child(MIGRATE, path, fault)
    assert r.returncode == 77, (r.returncode, r.stderr[-600:])
    with sqlite3.connect(path) as c:
        names = {x[0] for x in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert c.execute("PRAGMA user_version").fetchone()[0] == start        # the transaction never committed
        assert not {"checkpoint_anchors", "checkpoint_anchor_events"} & names
    store = jobs.JobStore(path, input_root=tmp_path)                           # a clean retry completes the whole chain
    assert store.get("4" * 64, with_result=False).state == jobs.RUNNING
    with sqlite3.connect(path) as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == 3
        assert c.execute("SELECT COUNT(*) FROM execution_policy_history").fetchone()[0] == 0


def test_two_processes_opening_a_v2_database_at_once_migrate_it_once(tmp_path):
    new_store(tmp_path, "race.db")
    path = tmp_path / "race.db"
    with sqlite3.connect(path) as c:
        c.executescript("DROP TABLE checkpoint_anchors; DROP TABLE checkpoint_anchor_events; PRAGMA user_version=2;")
    code = ("import os, sys\nfrom hipparchus import jobs\nos.read(int(sys.argv[2]), 1)\njobs.JobStore(sys.argv[1])\n")
    go_r, go_w = os.pipe()
    procs = [subprocess.Popen([sys.executable, "-c", code, str(path), str(go_r)], env=child_env(), pass_fds=(go_r,),
                              stderr=subprocess.PIPE) for _ in range(4)]
    os.close(go_r)
    _release(procs, go_w)
    with sqlite3.connect(path) as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == 3


# ---------- task 3: the spawn-only assumption of jobs_checkpoint.py ----------

HIP = BACKEND / "hipparchus"
JOB_FILES = ["jobs.py", "jobs_checkpoint.py", "jobs_snapshot.py", "jobs_registry.py", "api_jobs.py"]


def test_PIN_the_runner_starts_children_by_spawn_only(tmp_path):
    store = new_store(tmp_path)
    assert jobs.Runner(store, [])._ctx.get_start_method() == "spawn"


@pytest.mark.parametrize("name", JOB_FILES)
def test_PIN_no_job_module_forks_or_registers_fork_hooks_except_the_documented_child_hook(name):
    tree = ast.parse((HIP / name).read_text())
    forks, hooks, contexts, bare_process = [], [], [], []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = node.func
            attr = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
            if attr in ("fork", "forkpty"):
                forks.append(node.lineno)
            if attr == "register_at_fork":
                hooks.append(node.lineno)
            if attr == "get_context":
                contexts.append([a.value for a in node.args if isinstance(a, ast.Constant)])
            if isinstance(fn, ast.Attribute) and fn.attr in ("Process", "Pool") and isinstance(fn.value, ast.Name) \
                    and fn.value.id == "multiprocessing":
                bare_process.append(node.lineno)
    assert not forks and not bare_process and all(c == ["spawn"] for c in contexts), (forks, bare_process, contexts)
    if name == "jobs_checkpoint.py":
        assert not hooks, "jobs_checkpoint.py relies on spawn: no fork-safety hook exists, so no fork may be introduced"
    elif name == "jobs.py":
        assert len(hooks) == 1          # only the spawned child's own descriptor hook in _child_main


def test_PIN_a_forked_child_would_keep_the_checkpoint_flock_so_forking_is_not_allowed(env):
    """Why spawn-only: a flock belongs to the open file description. Nothing in jobs_checkpoint.py closes it in a fork child
    (checkpoint.py has a pipe handshake for that, jobs_checkpoint.py deliberately has none), so a child forked while the lock
    is held keeps the lock after the parent released it. If this test fails, someone added a fork hook: update the pin."""
    store, job, _ = env
    cp = cp_of(store, job)
    r, w = os.pipe()
    with cp._lock(True, create=True):
        pid = os.fork()
        if pid == 0:                                     # child: stay alive without touching the lock
            os.close(w)
            os.read(r, 1)
            os._exit(0)
    os.close(r)
    try:
        fd = os.open(cp.lock_path, os.O_RDWR)
        try:
            with pytest.raises(BlockingIOError):         # the parent released it; the forked child still holds it
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            os.close(fd)
    finally:
        os.close(w)
        os.waitpid(pid, 0)
    fd = os.open(cp.lock_path, os.O_RDWR)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)  # the child ended: free again
    finally:
        os.close(fd)


def test_PIN_spawned_job_children_do_not_inherit_the_checkpoint_lock(env):
    """The supported path: spawn gives the child a fresh descriptor table, so a held lock never leaks into it."""
    store, job, _ = env
    cp = cp_of(store, job)
    ctx = multiprocessing.get_context("spawn")
    stop, started = ctx.Event(), ctx.Event()
    with cp._lock(True, create=True):
        proc = ctx.Process(target=_child_waits, args=(started, stop))
        proc.start()
        assert started.wait(60)
    try:
        fd = os.open(cp.lock_path, os.O_RDWR)                  # the parent released it and the live spawned child holds nothing
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            os.close(fd)
    finally:
        stop.set()
        proc.join(60)
    assert proc.exitcode == 0


# Child process body: signal that it started and wait to be stopped.
def _child_waits(started, stop):      # runs in the spawned child
    started.set()
    stop.wait(60)


# ---------- the anchor moves in the same transaction as the attempt's state change ----------

MOD = "test_m5_anchor_faults"


# Job body that appends items and dies after a row is in the file but before its database commit.
@jobs.register("anchor.lagging")
def _lagging(ctx):
    """Appends items; at `die_at` the process dies after the row is fsynced and before its database commit."""
    done = ctx.checkpoint.done("item")
    for i in range(ctx.params["n"]):
        if i in done:
            continue
        if i == ctx.params.get("die_at"):
            # Replacement anchor write that kills the process.
            def die(*a, **k):
                os._exit(9)
            ctx._store.anchor_put = die
        ctx.checkpoint.append({"item": i})
        if i == ctx.params.get("corrupt_after"):
            path = ctx.checkpoint.path
            path.write_bytes(path.read_bytes().replace(b'"item":1', b'"item":7'))
            raise RuntimeError("corrupted its own checkpoint")
    return {}


# Run the job runner until idle with the shared test module loaded.
def _run(store, **kw):
    return jobs.Runner(store, [MOD], poll_s=0.05, **kw).run(max_seconds=90)


def test_a_failed_attempt_closes_the_one_row_lag_in_the_same_transaction_as_its_state_change(env):
    store, _, _ = env
    job, _ = store.submit("anchor.lagging", {"n": 4, "die_at": 2, "value": "lag"}, max_attempts=1)
    _run(store)
    saved = store.get(job.job_id)
    assert saved.state == jobs.FAILED and store.attempt_log(job.job_id)[0]["exit_status"] == 9
    cp = store.checkpoint(job.job_id)
    assert file_rows(cp) == 3 and db_rows(store)[job.job_id]["row_count"] == 3        # the runner moved the anchor with the state
    assert cp.verify(final=True)["db_lag"] == 0
    lines = cp.path.read_bytes().splitlines(keepends=True)
    cp.path.write_bytes(b"".join(lines[:-1]))                     # cutting the last row is now visible, not a crash look-alike
    with pytest.raises(jc.JobCheckpointDbAnchor):
        store.checkpoint(job.job_id).done("item")


def test_a_checkpoint_that_does_not_verify_never_blocks_the_state_change(env):
    store, _, _ = env
    job, _ = store.submit("anchor.lagging", {"n": 4, "corrupt_after": 1, "value": "bad"}, max_attempts=1)
    _run(store)
    assert store.get(job.job_id).state == jobs.FAILED
    events = [json.loads(x) for x in (store.work_dir / "jobs.log.jsonl").read_text().splitlines()]
    assert any(e["event"] == "checkpoint_anchor_not_advanced" for e in events)
    with pytest.raises(jc.JobCheckpointError):
        store.checkpoint(job.job_id).done("item")


def test_an_anchor_conflict_at_attempt_end_is_reported_and_the_state_change_still_happens(env):
    store, job, _ = env
    claimed = store.claim()
    assert claimed.job_id == job.job_id and claimed.state == jobs.RUNNING
    cp = jc.Checkpoint(store.checkpoint_path(job.job_id), job_id=job.job_id, attempt_id=claimed.attempt_id, db_anchor=store,
                       db_every=5, bound_attempt=True)
    for i in range(3):
        cp.append({"item": i})
    update = cp.anchor_update()
    db_exec(store, "UPDATE checkpoint_anchors SET head_digest=?", ("e" * 64,))     # the row changed after the update was computed
    state, note = store.finish_attempt_anchored(job.job_id, claimed.attempt_id, "failed", 1, "x", update)
    assert state in (jobs.FAILED, jobs.QUEUED) and note == "changed"        # selftest is not resumable here: FAILED or requeued
    assert store.get(job.job_id, with_result=False).state == state


def test_files_gone_with_database_progress_is_refused_by_recover_finish_and_logged_at_attempt_end(env):
    store, _, _ = env
    job, _ = store.submit("anchor.lagging", {"n": 3, "value": "gone"}, max_attempts=1)
    cp = fill(store, job, 2)
    cp.path.unlink()
    cp.anchor_path.unlink()
    for call in (lambda c: c.recover(), lambda c: c.finish(), lambda c: c.finish(defer_db=True), lambda c: c.anchor_update()):
        with pytest.raises(jc.JobCheckpointDbAnchor) as exc:
            call(store.checkpoint(job.job_id, 1))
        assert exc.value.kind == "behind"


def test_result_and_anchor_share_the_transaction_even_at_an_unchanged_head(env, monkeypatch):
    store, job, _ = env
    claimed = store.claim()
    cp = jc.Checkpoint(store.checkpoint_path(job.job_id), job_id=job.job_id, attempt_id=claimed.attempt_id, db_anchor=store,
                       bound_attempt=True)
    cp.append({"item": 0})
    fin = cp.finish(defer_db=True)                              # database already at the head: nothing to move ...
    db_exec(store, "UPDATE checkpoint_anchors SET written_at=?", ("2001-01-01T00:00:00Z",))   # ... but the row changed under us
    with pytest.raises(jc.JobCheckpointError):                  # (digest now differs from prev: compare-and-swap fails the result too)
        store.set_result(job.job_id, claimed.attempt_id, {"x": 1}, checkpoint_anchor=fin["db_update"])
    assert store.get(job.job_id).has_result is False
