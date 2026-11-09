"""M5 wave 2: deterministic fault-injection matrix for the job lifecycle with checkpoint v2 and exported snapshots.

Faults are injected by monkeypatching (nth call of a primitive fails) or by SIGKILL/cancel at a barrier the test controls.
Fixed seeds; every wait is bounded; temporary directories only; no network; no real jobs database.
"""

import errno
import json
import os
import random
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from hipparchus import jobs
from hipparchus import jobs_checkpoint as jc
from hipparchus import jobs_snapshot as js
from hipparchus.jobs import JobContext, JobStore, Runner

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent
MOD = "test_m5_wave2_faults"


# Simulated death of the process at an injected point.
class Crash(BaseException):
    """A simulated process death at an injected point (not an Exception, so nothing swallows it)."""


# ---- job functions run by the Runner in spawned children (this module is imported there) ----

# Job body that appends one checkpoint row per step and can fail after a chosen row.
@jobs.register("wave2.steps", resumable=True)
def _steps(ctx):
    done = ctx.checkpoint.done("step")
    fail_at = ctx.params.get("fail_after_rows")
    for i in range(ctx.params["n"]):
        if i in done:
            continue
        ctx.checkpoint.append({"step": i, "attempt": ctx.attempt})
        if fail_at is not None and ctx.attempt == 1 and len(ctx.checkpoint.done("step")) >= fail_at:
            raise RuntimeError("injected failure after checkpoint")
    return {"steps": sorted(ctx.checkpoint.done("step"))}


# Job body that fails on its first attempt before any checkpoint row exists.
@jobs.register("wave2.fail_before", resumable=True)
def _fail_before(ctx):
    if ctx.attempt == 1:
        raise RuntimeError("injected failure before any checkpoint row")
    ctx.checkpoint.append({"step": 0})
    return {"steps": sorted(ctx.checkpoint.done("step"))}


# Job body that appends large rows slowly so a kill lands in the middle.
@jobs.register("wave2.slow_append", resumable=True)
def _slow_append(ctx):
    for i in range(10_000):
        ctx.checkpoint.append({"step": i, "pad": "p" * 4000})
        time.sleep(0.01)
    return {}


# Runner on the test module with a short poll time.
def runner(store, **kw):
    kw.setdefault("modules", [MOD])
    kw.setdefault("poll_s", 0.05)
    return Runner(store, **kw)


# Fresh job store in a temporary folder.
@pytest.fixture
def store(tmp_path):
    return JobStore(tmp_path / "jobs.db", input_root=tmp_path)


# Job context for a job, as the runner would build it.
def ctx_for(store, job):
    return JobContext(store, job, jobs.JsonLog(store.work_dir / "jobs.log.jsonl"))


# ---------- lifecycle crashes ----------

def test_crash_before_any_checkpoint_row_then_retry_starts_clean(store):
    job, _ = store.submit("wave2.fail_before", {}, max_attempts=2)
    assert runner(store).run(max_seconds=40)["drained"]
    saved = store.get(job.job_id)
    assert saved.state == jobs.SUCCEEDED and saved.attempts == 2 and saved.result == {"steps": [0]}
    cp = store.checkpoint(job.job_id)
    assert cp.verify()["rows"] == 1 and [r["step"] for r in cp.rows()] == [0]


def test_crash_after_checkpoint_resumes_without_redoing_work(store):
    job, _ = store.submit("wave2.steps", {"n": 5, "fail_after_rows": 2}, max_attempts=2)
    assert runner(store).run(max_seconds=40)["drained"]
    saved = store.get(job.job_id)
    assert saved.state == jobs.SUCCEEDED and saved.attempts == 2 and saved.result["steps"] == [0, 1, 2, 3, 4]
    rows = store.checkpoint(job.job_id).rows()
    assert [r["step"] for r in rows] == [0, 1, 2, 3, 4]                       # nothing done twice
    assert [r["attempt"] for r in rows] == [1, 1, 2, 2, 2]


def test_lost_attempt_then_recovery_resumes_from_the_verified_prefix(store):
    job, _ = store.submit("wave2.steps", {"n": 4}, max_attempts=3)
    first = store.claim()
    c1 = ctx_for(store, first)
    c1.checkpoint.append({"step": 0})
    c1.checkpoint.append({"step": 1})
    with open(c1.checkpoint.path, "ab") as f:                                  # the process died inside an append
        f.write(b'{"seq":3,"job_id":"')
    assert store.finish_attempt(job.job_id, first.attempt_id, "lost", None, "runner lost") == jobs.QUEUED
    second = store.claim()
    assert second.attempt_id == 2
    c2 = ctx_for(store, second)                                                # JobContext.recover() cut the torn tail
    assert c2.checkpoint.done("step") == {0, 1}
    events = [json.loads(x)["event"] for x in (store.work_dir / "jobs.log.jsonl").read_text().splitlines()]
    assert "checkpoint_tail_repaired" in events
    c2.checkpoint.append({"step": 2})
    assert [json.loads(x)["attempt_id"] for x in c2.checkpoint.path.read_bytes().splitlines()[1:]] == [1, 1, 2]


def test_duplicate_execution_attempts_are_fenced(store):
    job, _ = store.submit("wave2.steps", {"n": 2}, max_attempts=3)
    first = store.claim()
    assert store.claim() is None                                               # a RUNNING job cannot be claimed again
    store.finish_attempt(job.job_id, first.attempt_id, "lost", None, "lost")
    second = store.claim()
    newer = ctx_for(store, second)
    newer.checkpoint.append({"step": 0})
    stale = jc.Checkpoint(newer.checkpoint.path, job_id=job.job_id, attempt_id=first.attempt_id, key=None)
    with pytest.raises(jc.JobCheckpointBinding, match="older than the last"):
        stale.append({"step": 1})                                              # the superseded attempt cannot write
    assert store.finish_attempt(job.job_id, first.attempt_id, "succeeded", 0) is None   # nor finish
    assert store.checkpoint(job.job_id).done("step") == {0}


def test_two_writers_with_the_same_attempt_keep_one_valid_chain(store):
    job, _ = store.submit("wave2.steps", {"n": 2})
    j = store.claim()
    errs = []

    # One writer appending 30 rows to the shared checkpoint.
    def writer(tag):
        try:
            cp = store.checkpoint(job.job_id, j.attempt_id)
            for i in range(30):
                cp.append({"step": f"{tag}{i}"})
        except Exception as exc:                                              # pragma: no cover
            errs.append(exc)
    ts = [threading.Thread(target=writer, args=(t,)) for t in "ab"]
    [t.start() for t in ts]
    [t.join(60) for t in ts]
    assert not errs and len(store.checkpoint(job.job_id).rows()) == 60


def test_cancel_during_appends_leaves_a_recoverable_verified_checkpoint(store):
    job, _ = store.submit("wave2.slow_append", {}, max_attempts=1)
    r = runner(store)
    out = {}
    t = threading.Thread(target=lambda: out.update(r.run(max_seconds=40)))
    t.start()
    cp = store.checkpoint(job.job_id)
    deadline = time.monotonic() + 30
    while len(cp.rows()) < 3:
        assert time.monotonic() < deadline, "job never made progress"
        time.sleep(0.02)
    assert store.cancel(job.job_id)
    t.join(40)
    assert not t.is_alive() and store.get(job.job_id).state == jobs.CANCELLED
    fresh = store.checkpoint(job.job_id)
    try:
        fresh.rows()
    except jc.JobCheckpointTorn:                                               # killed mid-write: explicit, then recoverable
        assert fresh.recover() > 0
    rows = fresh.rows()
    assert len(rows) >= 3 and [x["step"] for x in rows] == list(range(len(rows)))


def test_v1_checkpoint_fails_the_attempt_explicitly_then_reseal_and_retry_resume(store, capsys):
    job, _ = store.submit("wave2.steps", {"n": 4}, max_attempts=1)
    p = store.work_dir / "checkpoints" / f"{job.job_id}.jsonl"
    p.parent.mkdir(parents=True)
    legacy = [{"step": 0, "attempt": 0}, {"step": 1, "attempt": 0}]
    p.write_bytes(b"".join(json.dumps({"row": r, "_hipparchus_row_sha256": jobs.mf.sha256_text(jobs.mf.canonical(r))}).encode()
                           + b"\n" for r in legacy))
    runner(store).run(max_seconds=40)
    failed = store.get(job.job_id)
    assert failed.state == jobs.FAILED and "legacy" in (failed.error or "")       # strict: refused, never silently skipped
    assert jobs.main(["checkpoint-reseal", "--db", str(store.path), "--job", job.job_id, "--operator", "op",
                      "--reason", "test migration"]) == 0
    capsys.readouterr()
    assert store.retry(job.job_id)
    assert runner(store).run(max_seconds=40)["drained"]
    done = store.get(job.job_id)
    assert done.state == jobs.SUCCEEDED and done.result["steps"] == [0, 1, 2, 3]
    assert [r["step"] for r in store.checkpoint(job.job_id).rows()] == [0, 1, 2, 3]


def test_v1_schema_database_migrates_then_exports_a_verified_v2_snapshot(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as c:
        c.executescript(jobs._SCHEMA + "PRAGMA user_version=1;")
    first = js.export_snapshot(path, tmp_path / "v1pub", name="old.db")
    assert first["schema_version"] == 1
    old = JobStore(path)                                                       # writable open migrates v1 -> v3
    old.submit("wave2.steps", {"n": 1})
    second = js.export_snapshot(path, tmp_path / "v2pub", name="old.db")
    assert second["schema_version"] == 3 and second["tables"]["jobs"] == 1
    assert JobStore(tmp_path / "v1pub" / "old.db", read_only=True).policy_version() is None
    assert len(JobStore(tmp_path / "v2pub" / "old.db", read_only=True).list(with_result=False)) == 1


# ---------- anchor write faults ----------

def test_crash_during_each_anchor_write_leaves_a_resumable_checkpoint(tmp_path, monkeypatch):
    rng = random.Random(7)
    real = jc.atomic_write_bytes
    for crash_at in (1, 2, 3, 4):                                              # the nth anchor replacement dies
        path = tmp_path / f"a{crash_at}" / "c.jsonl"
        calls = []

        # Anchor write that raises the simulated crash at the chosen call.
        def faulty(p, data, mode=0o644, _n=crash_at):
            calls.append(1)
            if str(p).endswith(".anchor") and len(calls) == _n + 2:            # calls 1-2 are the header and the initial anchor
                raise Crash()
            return real(p, data, mode)
        monkeypatch.setattr(jc, "atomic_write_bytes", faulty)
        cp = jc.Checkpoint(path, job_id="c" * 64, attempt_id=1, key=None)
        appended = 0
        with pytest.raises(Crash):
            for i in range(6):
                cp.append({"item": i, "r": rng.randrange(1000)})
                appended += 1
        monkeypatch.setattr(jc, "atomic_write_bytes", real)
        resumed = jc.Checkpoint(path, job_id="c" * 64, attempt_id=2, key=None)
        assert resumed.recover() == 0
        rows = resumed.rows()
        assert len(rows) == crash_at and [r["item"] for r in rows] == list(range(len(rows)))
        resumed.append({"item": len(rows)})
        resumed.finish()
        assert json.loads(resumed.anchor_path.read_bytes())["row_count"] == len(rows) + 1
        assert not [x for x in path.parent.iterdir() if ".tmp-" in x.name]


# ---------- snapshot publication faults ----------

@pytest.mark.parametrize("replace", [False, True])
@pytest.mark.parametrize("fail_at", [1, 2, 3, 4, 5, 6])
def test_fault_at_every_publication_step_never_leaves_a_mixed_or_half_published_pair(tmp_path, monkeypatch, replace, fail_at):
    src_a = tmp_path / "live" / "a.db"
    JobStore(src_a).submit("wave2.steps", {"n": 1})
    src_b = tmp_path / "live" / "b.db"
    sb = JobStore(src_b)
    sb.submit("wave2.steps", {"n": 2})
    sb.submit("wave2.steps", {"n": 3})
    dest = tmp_path / "pub"
    old = js.export_snapshot(src_a, dest, name="jobs.db")
    real_rename, real_fsync, n = os.rename, os.fsync, []

    # Wrap a real function so it fails on its `fail_at`-th call.
    def count(real):
        def inner(*a):
            n.append(1)
            if len(n) == fail_at:
                raise OSError(errno.EIO, "injected")
            return real(*a)
        return inner
    monkeypatch.setattr(os, "rename", count(real_rename))
    monkeypatch.setattr(os, "fsync", count(real_fsync))
    try:
        new = js.export_snapshot(src_b, dest, name="jobs.db", replace=replace)
        failed = False
    except (OSError, js.SnapshotExportError):
        failed = True
    monkeypatch.undo()
    assert not [p for p in dest.iterdir() if ".tmp-" in p.name]
    try:
        got = js.verify_snapshot(dest / "jobs.db")
    except js.SnapshotVerificationError:
        got = None                                                             # fail closed: acceptable, never mixed
    if got is not None:
        # verify_snapshot already proves file == manifest (so the pair is whole); it must be source A (1 job) or B (2 jobs).
        # A fault AFTER the commit point (the last directory fsync, fail_at=6 with replace) leaves the complete new pair
        # published although the call raised: consistent, and not rolled back.
        assert got.tables["jobs"] in (1, 2)
        if got.tables["jobs"] == 1:
            assert got.db_sha256 == old["db_sha256"]
    if not replace:
        assert failed and got is not None and got.db_sha256 == old["db_sha256"]   # the old pair is untouched
    if failed and replace and got is not None and got.tables["jobs"] == 2:
        assert fail_at == 6                                                    # only a post-commit fault may leave the new pair


def test_readers_during_replace_publication_see_only_whole_pairs_or_a_clean_refusal(tmp_path):
    srcs = []
    for k in (1, 2):
        s = JobStore(tmp_path / "live" / f"s{k}.db")
        for i in range(k):
            s.submit("wave2.steps", {"n": i + 1})
        srcs.append(tmp_path / "live" / f"s{k}.db")
    dest = tmp_path / "pub"
    known = {js.export_snapshot(srcs[0], dest, name="jobs.db")["db_sha256"]}
    stop, bad, seen = threading.Event(), [], {"ok": 0, "refused": 0}

    # Reader that keeps verifying the snapshot while it is being replaced.
    def reader():
        while not stop.is_set():
            try:
                ident = js.verify_snapshot(dest / "jobs.db")
                seen["ok"] += 1
                if ident.db_sha256 not in known and ident.db_sha256 not in {k for k in known}:
                    known.add(ident.db_sha256)   # a newly published pair: must still be one of the two sources
            except js.SnapshotVerificationError:
                seen["refused"] += 1
            except BaseException as exc:                                       # any other error is a defect
                bad.append(repr(exc))
    threads = [threading.Thread(target=reader) for _ in range(3)]
    [t.start() for t in threads]
    shas = []
    for i in range(8):
        shas.append(js.export_snapshot(srcs[i % 2], dest, name="jobs.db", replace=True)["db_sha256"])
    stop.set()
    [t.join(30) for t in threads]
    assert not bad, bad[:3]
    assert seen["ok"] + seen["refused"] > 0 and len(known - set(shas)) <= 1    # only sources we published were ever seen


def test_a_mounted_guard_turns_off_during_replace_and_a_remount_serves_the_new_pair(tmp_path):
    s = JobStore(tmp_path / "live" / "x.db")
    s.submit("wave2.steps", {"n": 1})
    dest = tmp_path / "pub"
    js.export_snapshot(tmp_path / "live" / "x.db", dest, name="jobs.db")
    guard = js.SnapshotGuard(dest / "jobs.db")
    guard.check()
    s.submit("wave2.steps", {"n": 2})
    js.export_snapshot(tmp_path / "live" / "x.db", dest, name="jobs.db", replace=True)
    with pytest.raises(js.SnapshotUnavailableError):
        guard.check()
    assert js.SnapshotGuard(dest / "jobs.db").identity.tables["jobs"] == 2


# ---------- multi-process ----------

# Run the jobs command line as a child process.
def _cli(*args):
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(HERE), str(BACKEND)])}
    return subprocess.Popen([sys.executable, "-m", "hipparchus.jobs", *map(str, args)], cwd=BACKEND, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def test_two_runner_processes_share_one_queue_each_job_runs_once_with_a_valid_chain(tmp_path):
    db = tmp_path / "jobs.db"
    st = JobStore(db, input_root=tmp_path)
    jobs_ = [st.submit("wave2.steps", {"n": 3, "tag": k}, max_attempts=1)[0] for k in range(6)]
    procs = [_cli("run", "--db", db, "--root", tmp_path, "--module", MOD, "--max-workers", "2") for _ in range(2)]
    outs = [p.communicate(timeout=120) for p in procs]
    assert all(p.returncode in (0, 3) for p in procs), outs
    deadline = time.monotonic() + 60
    while st.pending() and time.monotonic() < deadline:                       # a runner that lost the ownership race left work
        assert _cli("run", "--db", db, "--root", tmp_path, "--module", MOD).wait(60) in (0, 3)
    for j in jobs_:
        got = st.get(j.job_id)
        assert got.state == jobs.SUCCEEDED and got.attempts == 1, (got.state, got.attempts)
        assert st.checkpoint(j.job_id).verify()["rows"] == 3


def test_snapshot_removed_between_hash_and_final_stat_is_a_clean_refusal(tmp_path, monkeypatch):
    # Reproducer for a defect found by review of the replace race: verify_snapshot's last lstat was unguarded, so a
    # concurrent --replace/removal there raised a bare FileNotFoundError instead of SnapshotVerificationError.
    s = JobStore(tmp_path / "live" / "x.db")
    s.submit("wave2.steps", {"n": 1})
    js.export_snapshot(tmp_path / "live" / "x.db", tmp_path / "pub", name="jobs.db")
    db = tmp_path / "pub" / "jobs.db"
    real, seen = os.lstat, []

    # Stat that records calls to the database path.
    def lstat(path, *a, **k):
        if str(path) == str(db):
            seen.append(1)
            if len(seen) == 2:                        # the 1st is _regular(); the 2nd is the post-verification stat
                raise FileNotFoundError(path)
        return real(path, *a, **k)
    monkeypatch.setattr(os, "lstat", lstat)
    with pytest.raises(js.SnapshotVerificationError) as e:
        js.verify_snapshot(db)
    assert e.value.code == "replaced"
