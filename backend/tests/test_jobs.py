"""Job store and bounded runner. Real child processes (spawn), real signals, real exit codes.

The job callables live in this file; the runner imports it by name (`test_jobs`), exactly as an operator
would pass `--module`. Everything is offline and uses a tmp directory.
"""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from hipparchus import jobs
from hipparchus.jobs import (
    CANCELLED,
    FAILED,
    QUEUED,
    RUNNING,
    SUCCEEDED,
    JobStore,
    Runner,
)

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent


# ---------- job callables (registered by name; the only way to run code) ----------

# Job that returns its parameter and the attempt number.
@jobs.register("test.ok", resumable=True)
def _ok(ctx):
    return {"echo": ctx.params.get("v"), "attempt": ctx.attempt}


# Job that ends the process with the given exit code.
@jobs.register("test.exit")
def _exit(ctx):
    sys.exit(ctx.params["code"])


# Job that kills the process at once.
@jobs.register("test.hard_crash", resumable=True)
def _hard_crash(ctx):
    os._exit(ctx.params.get("code", 3))        # no cleanup, no exception: a segfault-like death


# Job that fails with a message holding a home path and a token, to test redaction.
@jobs.register("test.raise")
def _raise(ctx):
    raise RuntimeError(f"boom from {Path.home()}/x token=abc123secret")


# Job that sleeps for the given number of seconds.
@jobs.register("test.sleep")
def _sleep(ctx):
    time.sleep(ctx.params["s"])
    return "slept"


@jobs.register("test.span")
def _span(ctx):
    """Records its own start and end in a shared file, so the test can measure real overlap."""
    t0 = time.time()
    time.sleep(ctx.params["s"])
    with open(ctx.params["log"], "a") as f:
        f.write(json.dumps([t0, time.time()]) + "\n")
    return "ok"


@jobs.register("test.items", resumable=True)
def _items(ctx):
    """Checkpointed loop: each item is done exactly once across crashes."""
    done = ctx.checkpoint.done("item")
    for i in range(ctx.params["n"]):
        if i in done:
            continue
        time.sleep(ctx.params["delay"])
        ctx.checkpoint.append({"item": i, "pid": os.getpid(), "attempt": ctx.attempt})
        if i == 0 and (gate := ctx.params.get("gate")):
            deadline = time.monotonic() + 12
            while not Path(gate).exists():
                if time.monotonic() >= deadline:
                    raise RuntimeError("test gate was not released")
                time.sleep(0.02)
    return {"sum": sum(r["item"] for r in ctx.checkpoint.rows())}


# Job that allocates the given number of bytes, to test the memory limit.
@jobs.register("test.alloc")
def _alloc(ctx):
    return len(bytearray(ctx.params["bytes"]))


# Job that returns nothing.
@jobs.register("test.nothing")
def _nothing(ctx):
    return None


# A job store in a temporary folder.
@pytest.fixture
def store(tmp_path):
    return JobStore(tmp_path / "jobs.db", input_root=tmp_path)


# A job runner on the test jobs with a fast polling interval.
def _runner(store, **kw):
    kw.setdefault("modules", ["test_jobs"])
    kw.setdefault("poll_s", 0.05)
    return Runner(store, **kw)


# ---------- keys and idempotent submission ----------

def test_key_is_deterministic(store, tmp_path):
    (tmp_path / "in.txt").write_text("data")
    a, created = store.submit("test.ok", {"a": 1, "b": [1, 2], "c": {"x": 1, "y": 2}}, ["in.txt"])
    b, created2 = store.submit("test.ok", {"c": {"y": 2, "x": 1}, "b": [1, 2], "a": 1}, [tmp_path / "in.txt"])
    assert created and not created2 and a.job_id == b.job_id and len(store.list()) == 1
    assert jobs.job_key("test.ok", {"a": 1}, []) == jobs.job_key("test.ok", {"a": 1}, [])
    assert store.submit("test.ok", {"a": 2}, ["in.txt"])[0].job_id != a.job_id        # parameter changes the key
    assert store.submit("test.exit", {"a": 1}, ["in.txt"])[0].job_id != a.job_id      # type changes the key
    (tmp_path / "in.txt").write_text("changed")
    assert store.submit("test.ok", {"a": 1, "b": [1, 2], "c": {"x": 1, "y": 2}}, ["in.txt"])[0].job_id != a.job_id  # data changes it


def test_key_is_stable_across_processes(store):
    code = "from hipparchus import jobs; print(jobs.job_key('test.ok', {'b': 1, 'a': [1.5, 'x']}, []))"
    out = [subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=BACKEND, check=True).stdout.strip() for _ in range(2)]
    assert out[0] == out[1] == jobs.job_key("test.ok", {"a": [1.5, "x"], "b": 1}, [])


def test_submit_validation(store):
    with pytest.raises(ValueError):
        store.submit("rm -rf /", {})
    with pytest.raises(ValueError):
        store.submit("test.ok", {}, max_attempts=0)
    with pytest.raises(FileNotFoundError):
        store.submit("test.ok", {}, ["missing.txt"])


# ---------- real exit status ----------

def test_success_records_exit_zero_result_and_manifest(store, tmp_path):
    (tmp_path / "in.txt").write_text("data")
    job, _ = store.submit("test.ok", {"v": 5}, ["in.txt"])
    s = _runner(store).run()
    got = store.get(job.job_id)
    assert s["drained"] and s["succeeded"] == 1
    assert (got.state, got.exit_status, got.attempts, got.result) == (SUCCEEDED, 0, 1, {"echo": 5, "attempt": 1})
    man = json.loads((store.work_dir / "manifests" / f"{job.job_id}.json").read_text())
    assert man["run"]["exit_status"] == 0 and man["run"]["state"] == SUCCEEDED
    assert man["inputs"][0]["path"] == "in.txt" and "test_jobs" in man["code"]["modules"]
    from hipparchus import manifest
    assert manifest.verify(man, tmp_path)["ok"]


@pytest.mark.parametrize("fn,params,expected", [("test.exit", {"code": 5}, 5), ("test.hard_crash", {"code": 3}, 3),
                                                  ("test.raise", {}, 1), ("test.exit", {"code": 0}, 0)])
def test_failure_records_the_real_exit_status(store, fn, params, expected):
    job, _ = store.submit(fn, params, max_attempts=1)
    _runner(store).run()
    got = store.get(job.job_id)
    assert got.state == FAILED and got.exit_status == expected and got.attempts == 1
    if fn == "test.exit" and expected == 0:
        assert "no result" in got.error          # exit 0 without a result is a failure, and the true 0 is kept


def test_none_result_is_a_success(store):
    job, _ = store.submit("test.nothing", {})
    _runner(store).run()
    got = store.get(job.job_id)
    assert got.state == SUCCEEDED and got.result is None and got.has_result


def test_error_text_is_scrubbed(store):
    job, _ = store.submit("test.raise", {}, max_attempts=1)
    _runner(store).run()
    err = store.get(job.job_id).error
    assert "RuntimeError" in err and str(Path.home()) not in err and "abc123secret" not in err


def test_retry_is_bounded_and_every_attempt_is_logged(store):
    job, _ = store.submit("test.hard_crash", {"code": 7}, max_attempts=3)
    s = _runner(store).run()
    got = store.get(job.job_id)
    assert got.state == FAILED and got.attempts == 3 and s["requeued"] == 2
    log = store.attempt_log(job.job_id)
    assert [(r["attempt"], r["exit_status"], r["outcome"]) for r in log] == [(1, 7, "failed"), (2, 7, "failed"), (3, 7, "failed")]
    assert store.retry(job.job_id) and store.get(job.job_id).state == QUEUED and store.get(job.job_id).attempts == 0


def test_unknown_type_never_runs(store):
    job, _ = store.submit("test.not_registered", {})
    _runner(store).run()
    got = store.get(job.job_id)
    assert got.state == FAILED and got.exit_status is None and "not registered" in got.error


def test_changed_input_is_refused_before_running(store, tmp_path):
    (tmp_path / "in.txt").write_text("v1")
    job, _ = store.submit("test.ok", {}, ["in.txt"])
    (tmp_path / "in.txt").write_text("v2")
    _runner(store).run()
    got = store.get(job.job_id)
    assert got.state == FAILED and "input changed" in got.error and got.exit_status is None and got.attempts == 1


# ---------- timeout, memory, cancel ----------

def test_timeout_kills_the_job_and_does_not_retry(store):
    job, _ = store.submit("test.sleep", {"s": 60}, max_attempts=3, timeout_s=1.0)
    t0 = time.time()
    _runner(store, term_grace_s=1.0).run()
    got = store.get(job.job_id)
    assert time.time() - t0 < 30
    assert got.state == FAILED and got.attempts == 1 and "TIMEOUT" in got.error
    assert got.exit_status in (-signal.SIGTERM, -signal.SIGKILL)


@pytest.mark.skipif(jobs.resource is None, reason="no resource module")
def test_memory_cap_stops_a_large_allocation(store):
    ok, _ = store.submit("test.alloc", {"bytes": 1024})
    big, _ = store.submit("test.alloc", {"bytes": 6 * 2**30}, max_attempts=1)
    _runner(store, memory_limit_bytes=3 * 2**30).run()
    assert store.get(ok.job_id).state == SUCCEEDED
    got = store.get(big.job_id)
    assert got.state == FAILED and got.exit_status != 0


def test_cancel_queued_and_running(store):
    q, _ = store.submit("test.sleep", {"s": 60, "x": 1})
    assert store.cancel(q.job_id) and store.get(q.job_id).state == CANCELLED
    assert not store.cancel(q.job_id)                       # terminal: unchanged
    r, _ = store.submit("test.sleep", {"s": 60, "x": 2})
    import threading
    runner = _runner(store, term_grace_s=1.0)
    t = threading.Thread(target=runner.run)
    t.start()
    deadline = time.time() + 30
    while store.get(r.job_id).state != RUNNING or store.get(r.job_id).worker_pid is None:
        assert time.time() < deadline
        time.sleep(0.05)
    assert store.cancel(r.job_id)
    t.join(30)
    got = store.get(r.job_id)
    assert not t.is_alive() and got.state == CANCELLED and got.exit_status in (-signal.SIGTERM, -signal.SIGKILL)
    assert got.attempts == 1


# ---------- concurrency cap ----------

@pytest.mark.parametrize("cap", [1, 2])
def test_concurrency_cap(store, tmp_path, cap):
    spans = tmp_path / "spans.jsonl"
    for i in range(5):
        store.submit("test.span", {"s": 0.6, "log": str(spans), "i": i})
    s = _runner(store, max_workers=cap).run()
    iv = [json.loads(l) for l in spans.read_text().splitlines()]
    assert s["succeeded"] == 5 and len(iv) == 5
    # We count, at the start of each interval, how many intervals contain that instant.
    peak = max(sum(1 for a, b in iv if a <= t0 < b) for t0, _ in iv)
    assert peak <= cap
    if cap == 2:
        assert peak == 2                       # and the cap is actually used, so the bound is not vacuous


# ---------- recovery ----------

def test_stale_heartbeat_requeues_then_fails_at_max_attempts(tmp_path):
    now = [1000.0]
    st = JobStore(tmp_path / "j.db", input_root=tmp_path, clock=lambda: now[0])
    job, _ = st.submit("test.ok", {}, max_attempts=2)
    assert st.claim().attempts == 1
    now[0] += 5
    assert st.recover(30) == []                              # heartbeat still fresh
    now[0] += 100
    assert st.recover(30) == [(job.job_id, QUEUED)]
    got = st.get(job.job_id)
    assert got.state == QUEUED and got.attempts == 1 and got.exit_status is None
    assert st.claim().attempts == 2
    now[0] += 100
    assert st.recover(30) == [(job.job_id, FAILED)]
    got = st.get(job.job_id)
    assert got.state == FAILED and got.exit_status is None and "stale" in got.error     # unknown, never 0
    assert st.finish_attempt(job.job_id, 1, "ok", 0) is None                             # a stale report cannot resurrect it


def test_persisted_result_cannot_be_claimed_or_erased_by_retry(store):
    job, _ = store.submit("test.ok")
    assert store.claim().attempts == 1
    store.set_result(job.job_id, 1, {"saved": 1})
    # Older versions could have left either of these states with the result intact.
    with store._tx() as c:
        c.execute("UPDATE jobs SET state='FAILED' WHERE job_id=?", (job.job_id,))
    assert not store.retry(job.job_id)
    with store._tx() as c:
        c.execute("UPDATE jobs SET state='QUEUED' WHERE job_id=?", (job.job_id,))
    assert store.claim() is None
    assert store.recover(30) == [(job.job_id, SUCCEEDED)]
    got = store.get(job.job_id)
    assert (got.attempts, got.result) == (1, {"saved": 1})


@pytest.mark.parametrize("after_checkpoint", [False, True], ids=["after-claim", "after-checkpoint"])
def test_spawned_child_rechecks_database_policy_before_calling_job(store, tmp_path, monkeypatch, after_checkpoint):
    job, _ = store.submit("test.ok")
    store.set_execution_allowlist({"test.ok"})
    modules = ["test_jobs"]
    if after_checkpoint:
        # This module runs the revocation in the spawned worker, after it has opened its checkpoint.
        module = tmp_path / "phase1_revoke_in_child.py"
        module.write_text(
            "import multiprocessing\n"
            "from hipparchus import jobs\n"
            "if multiprocessing.parent_process() is not None:\n"
            "    original_context = jobs.JobContext\n"
            "    def revoke_after_context(*args):\n"
            "        context = original_context(*args)\n"
            "        context._store.set_execution_allowlist((), replace=True)\n"
            "        return context\n"
            "    jobs.JobContext = revoke_after_context\n"
        )
        monkeypatch.syspath_prepend(str(tmp_path))
        modules.append(module.stem)
    else:
        # Empty the execution allow-list right after the job was claimed, so only the check made at run time can stop it.
        def revoke_after_claim(*args):
            store.set_execution_allowlist((), replace=True)
            return []

        monkeypatch.setattr(jobs.mf, "verify_inputs", revoke_after_claim)
    assert _runner(store, modules=modules).run(max_seconds=5)["drained"]
    got = store.get(job.job_id)
    assert (got.state, got.attempts, got.has_result) == (CANCELLED, 1, False)


JID = "a" * 64


def test_checkpoint_repairs_a_torn_tail(tmp_path):
    # ADAPTED for format v2: the torn tail is now cut by an explicit recover() (not silently on open) and a plain read of a
    # torn file raises. The legacy-bytes variant of this test lives in test_m5_checkpoint_v2.py (legacy mode).
    p = tmp_path / "c.jsonl"
    cp = jobs.Checkpoint(p, job_id=JID, attempt_id=1, key=None)
    for i in range(3):
        cp.append({"item": i})
    with open(p, "ab") as f:
        f.write(b'{"seq":4,"job_id":"x","tru')
    with pytest.raises(jobs.JobCheckpointTorn):
        jobs.Checkpoint(p, job_id=JID, attempt_id=1, key=None).done("item")
    cp = jobs.Checkpoint(p, job_id=JID, attempt_id=1, key=None)
    assert cp.recover() > 0
    assert cp.done("item") == {0, 1, 2}
    cp.append({"item": 3})
    assert jobs.Checkpoint(p, job_id=JID, attempt_id=1, key=None).done("item") == {0, 1, 2, 3}
    assert cp.n_bad == 0


def test_checkpoint_rejects_corrupt_complete_row_but_keeps_bytes(tmp_path):
    path = tmp_path / "rows.jsonl"
    cp = jobs.Checkpoint(path, job_id=JID, attempt_id=1, key=None)
    with pytest.raises(ValueError, match="finite"):
        cp.append({"value": float("inf")})
    cp.append({"item": 1})
    edited = path.read_bytes().replace(b'"item":1', b'"item":2')
    path.write_bytes(edited)
    with pytest.raises(ValueError, match="corrupt committed"):
        cp.rows()
    assert path.read_bytes() == edited


# ---------- kill and resume ----------

# Start the jobs command line as a child process.
def _cli(*args, **kw):
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(HERE), str(BACKEND)])}
    return subprocess.Popen([sys.executable, "-m", "hipparchus.jobs", *map(str, args)], cwd=BACKEND, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kw)


# True while the process exists and is not a zombie.
def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    if sys.platform.startswith("linux"):
        # An orphan can remain as a zombie in the test sandbox. It cannot execute or hold a file lock.
        try:
            process_stat = Path(f"/proc/{pid}/stat").read_text()
        except FileNotFoundError:
            return False
        return process_stat.rsplit(")", 1)[-1].split()[0] != "Z"
    return True


@pytest.mark.parametrize("kill_owner", [False, True], ids=["stalled-runner", "surviving-child"])
def test_second_runner_cannot_recover_while_first_attempt_owns_database(store, tmp_path, kill_owner):
    gate = tmp_path / "release-worker"
    job, _ = store.submit("test.items", {"n": 4, "delay": 0.2, "gate": str(gate)}, max_attempts=3)
    common = ["--db", store.path, "--root", tmp_path, "--module", "test_jobs", "--max-workers", "1"]
    checkpoint = store.checkpoint(job.job_id)
    owner = _cli("run", *common)
    worker = None
    try:
        deadline = time.monotonic() + 10
        while not checkpoint.rows():
            assert time.monotonic() < deadline, "first runner did not start the job"
            time.sleep(0.02)
        worker = store.get(job.job_id).worker_pid
        os.kill(worker, signal.SIGSTOP)
        if sys.platform.startswith("linux"):
            stat = Path(f"/proc/{worker}/stat")
            deadline = time.monotonic() + 2
            while stat.read_text().rsplit(")", 1)[-1].split()[0] != "T":
                assert time.monotonic() < deadline, "worker did not enter stopped state"
                time.sleep(0.01)
        if kill_owner:
            owner.kill()
            # Its stopped child still has the stdout/stderr descriptors, so wait on the runner PID only.
            owner.wait(timeout=5)
        else:
            owner.send_signal(signal.SIGSTOP)
        assert store.recover(0.01) == []
        alias = tmp_path / "alias.db"
        alias.symlink_to(store.path)
        contender = _cli("run", "--db", alias, *common[2:], "--stale-after", "0.01", "--max-seconds", "1")
        out, err = contender.communicate(timeout=5)
        assert contender.returncode == 3, err
        assert json.loads(out)["busy"] is True
        assert store.get(job.job_id).attempts == 1
        assert _alive(worker)
    finally:
        gate.touch()
        if worker is not None:
            try:
                os.kill(worker, signal.SIGCONT)
            except ProcessLookupError:
                pass
        if owner.poll() is None:
            owner.send_signal(signal.SIGCONT)
        owner.communicate(timeout=10)

    if kill_owner:
        resumed = _cli("run", *common, "--stale-after", "0.01")
        out, err = resumed.communicate(timeout=10)
        assert resumed.returncode == 0, err
        assert json.loads(out)["requeued"] == 1
    else:
        assert owner.returncode == 0
    assert store.get(job.job_id).attempts == (2 if kill_owner else 1)
    rows = checkpoint.rows()
    assert [row["item"] for row in rows] == list(range(4))


def test_database_replacement_keeps_lock_and_does_not_rebind_provenance(store, tmp_path):
    job, _ = store.submit("test.sleep", {"s": 5})
    common = ["--db", store.path, "--root", tmp_path, "--module", "test_jobs", "--max-workers", "1"]
    owner = _cli("run", *common)
    worker = None
    try:
        deadline = time.monotonic() + 8
        while worker is None:
            assert time.monotonic() < deadline, "first runner did not start a worker"
            worker = store.get(job.job_id, with_result=False).worker_pid
            time.sleep(0.02)
        owner.send_signal(signal.SIGSTOP)
        replacement = JobStore(tmp_path / "replacement.db", input_root=tmp_path)
        replacement.submit("test.sleep", {"s": 5})  # same identity for the work, a different database inode
        os.replace(replacement.path, store.path)
        contender = _cli("run", *common, "--stale-after", "0.01")
        out, err = contender.communicate(timeout=5)
        assert contender.returncode == 3, err
        assert json.loads(out)["busy"] is True
    finally:
        if owner.poll() is None:
            owner.send_signal(signal.SIGCONT)
        out, err = owner.communicate(timeout=8)

    assert owner.returncode == 1, err
    assert "replaced" in json.loads(out)["error"]
    assert not _alive(worker)
    reopened = JobStore(store.path, input_root=tmp_path)
    with pytest.raises(jobs.DatabaseReplacedError, match="identity changed"):
        _runner(reopened).run()
    assert reopened.get(job.job_id).attempts == 0
    assert reopened.get(job.job_id).state == QUEUED


def test_result_write_lost_before_commit_remains_retryable(tmp_path):
    now = [1000.0]
    store = JobStore(tmp_path / "jobs.db", clock=lambda: now[0])
    job, _ = store.submit("test.ok", {"v": "finished by retry"}, max_attempts=2)
    assert store.claim().attempts == 1
    code = (
        "import json, os, sqlite3, sys; "
        "conn = sqlite3.connect(sys.argv[1], isolation_level=None); "
        "conn.execute('BEGIN IMMEDIATE'); "
        "conn.execute('UPDATE jobs SET result_json=?', (json.dumps({'uncommitted': True}),)); "
        "os._exit(17)"
    )
    writer = subprocess.run([sys.executable, "-c", code, str(store.path)], timeout=5)
    assert writer.returncode == 17
    assert not store.get(job.job_id).has_result
    now[0] += 31
    summary = _runner(store).run(max_seconds=5)
    assert summary["requeued"] == 1 and summary["succeeded"] == 1
    assert store.get(job.job_id).result == {"echo": "finished by retry", "attempt": 2}


def test_kill_runner_mid_job_and_resume(tmp_path):
    db = tmp_path / "jobs.db"
    st = JobStore(db, input_root=tmp_path)
    job, _ = st.submit("test.items", {"n": 8, "delay": 0.5}, max_attempts=3)
    common = ["--db", db, "--root", tmp_path, "--module", "test_jobs", "--max-workers", "1", "--stale-after", "2"]

    first = _cli("run", *common)
    cp = st.checkpoint(job.job_id)
    deadline = time.time() + 60
    while len(cp.rows()) < 2:
        assert time.time() < deadline, "the job never made progress"
        time.sleep(0.1)
    worker = st.get(job.job_id).worker_pid
    first.send_signal(signal.SIGKILL)                       # the runner dies without any cleanup
    first.communicate(timeout=10)
    assert first.returncode == -signal.SIGKILL

    mid = st.get(job.job_id)
    done_before = len(cp.rows())
    assert mid.state == RUNNING and 2 <= done_before < 8    # interrupted for real, state left behind as RUNNING
    t_end = time.time() + 15
    while _alive(worker) and time.time() < t_end:           # the orphan must stop by itself, or it would race the resumed run
        time.sleep(0.1)
    assert not _alive(worker)

    second = _cli("run", *common)
    out, err = second.communicate(timeout=120)
    assert second.returncode == 0, err
    assert json.loads(out)["drained"] is True

    got = st.get(job.job_id)
    assert got.state == SUCCEEDED and got.exit_status == 0 and got.attempts == 2
    rows = cp.rows()
    assert sorted(r["item"] for r in rows) == list(range(8))        # every item exactly once: nothing redone, nothing lost
    assert {r["attempt"] for r in rows} == {1, 2}                   # and both attempts really contributed
    assert got.result == {"sum": sum(range(8))}
    log = st.attempt_log(job.job_id)
    assert [r["outcome"] for r in log] == ["lost", "ok"] and log[0]["exit_status"] is None and log[1]["exit_status"] == 0


# ---------- command line exit codes and logs ----------

def test_cli_exit_codes_and_scrubbed_log(tmp_path):
    db = tmp_path / "jobs.db"
    base = ["--db", db, "--root", tmp_path]
    secret = f"{Path.home()}/proj"
    p = _cli("submit", *base, "--type", "test.exit", "--params", json.dumps({"code": 4, "api_token": "tok-123456789012345678901234", "p": secret}), "--max-attempts", "1")
    out, _ = p.communicate(timeout=60)
    jid = json.loads(out)["job_id"]
    assert p.returncode == 0 and "api_token" not in out and secret not in out        # public view echoes no parameters
    r = _cli("run", *base, "--module", "test_jobs")
    r.communicate(timeout=120)
    assert r.returncode == 1                                                          # a job failed
    s = _cli("status", *base, "--job", jid)
    out, _ = s.communicate(timeout=60)
    assert s.returncode == 0 and json.loads(out)["exit_status"] == 4
    assert _cli("status", *base, "--job", "0" * 64).wait(timeout=60) == 4
    assert _cli("cancel", *base, "--job", jid).wait(timeout=60) == 1                  # already terminal
    log = (Path(str(db) + ".d") / "jobs.log.jsonl").read_text()
    lines = [json.loads(l) for l in log.splitlines()]                                  # every line is JSON
    assert any(l["event"] == "job_finished" and l["exit_status"] == 4 for l in lines)
    assert str(Path.home()) not in log and "tok-1234" not in log and "api_token" not in log
