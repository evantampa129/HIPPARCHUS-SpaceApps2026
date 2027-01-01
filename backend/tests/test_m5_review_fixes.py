"""Offline M5 review regressions using temporary SQLite and synthetic jobs."""

import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import api_jobs, jobs, jobs_registry, manifest
from hipparchus.api_jobs import JobService, JobsSettings
from hipparchus.checkpoint import (
    COMPLETED_AND_VALIDATED,
    CheckpointError,
    CheckpointIncompatible,
    RunCheckpoint,
)
from m5_snapshot_util import publish


# Build a job service with the given allow-list and settings.
def make(tmp_path, allow=("selftest",), **kw):
    s = JobsSettings(db_path=tmp_path / "jobs.db", input_root=tmp_path / "inputs", allow=frozenset(allow),
                     modules=("hipparchus.jobs_registry",), **kw)
    svc = JobService(s)
    app = FastAPI()
    app.include_router(api_jobs.build_router(svc))
    return svc, TestClient(app)


# ---------- H1: the in-process runner has no time window that kills children ----------

def test_h1_loop_runs_without_a_window(tmp_path):
    svc, _ = make(tmp_path, run_in_process=True)
    seen = {}

    # Stand-in runner that records how it was started.
    class FakeRunner:
        stale_after_s = 30.0

        def run(self, until_idle=True, max_seconds=None):
            seen.update(until_idle=until_idle, max_seconds=max_seconds)
            return {}

    svc._runner = FakeRunner()
    svc._loop()                      # nothing is pending, so one pass and the loop ends
    assert seen == {"until_idle": True, "max_seconds": None}


# ---------- H2: orphans, recovery, cancellation ----------

# Put a job in the queue without the checks a normal submission does.
def _queue_raw(svc, name, params):
    job, created = svc.store.submit(name, params, [], 1, None)
    assert created
    return job.job_id


def test_h2_startup_blocks_queued_jobs_of_a_type_that_is_not_enabled(tmp_path):
    svc, _ = make(tmp_path, allow=("selftest",), run_in_process=False)
    # A job of a type outside the allowlist, put in the database by hand (older policy, or direct SQL).
    jid = _queue_raw(svc, "selftest", {"value": "x"})
    svc.s.allow = frozenset()        # the operator later disables everything
    out = svc.startup_recovery()
    assert out["cancelled_disabled"] == []
    assert svc.run_pending()["policy_blocked"]
    j = svc.store.get(jid)
    assert (j.state, j.attempts) == (jobs.QUEUED, 0)


def test_h2_startup_recovery_starts_the_runner_for_orphaned_queued_work(tmp_path):
    svc, _ = make(tmp_path, run_in_process=True)
    _queue_raw(svc, "selftest", {"value": "orphan"})
    started = []
    svc.ensure_runner = lambda: started.append(1)       # the lifecycle is tested separately; here only the decision
    out = svc.startup_recovery()
    assert out["runner"] is True and started == [1]


def test_h2_read_only_mode_never_recovers_or_starts_anything(tmp_path):
    # ADAPTED: the read-only service needs a published snapshot (its own directory), not the live file.
    jobs.JobStore(tmp_path / "live" / "jobs.db").submit("selftest", {"value": "x"})
    publish(tmp_path / "live" / "jobs.db", tmp_path / "pub")
    svc, _ = make(tmp_path / "pub", run_in_process=True, read_only=True)
    assert svc.startup_recovery() == {"cancelled_disabled": [], "recovered": [], "runner": False}


def test_h2_idempotent_resubmission_of_a_queued_job_restarts_the_runner(tmp_path):
    svc, c = make(tmp_path, run_in_process=True)
    calls = []
    svc.ensure_runner = lambda: calls.append(1)
    first = c.post("/api/jobs", json={"name": "selftest", "params": {"value": "q"}}).json()
    again = c.post("/api/jobs", json={"name": "selftest", "params": {"value": "q"}}).json()
    assert first["created"] is True and again["created"] is False and again["state"] == "QUEUED"
    assert len(calls) == 2           # was 1: the resubmission started nothing


def test_h2_an_accepted_cancel_of_a_lost_running_job_is_honoured_not_requeued(tmp_path):
    svc, _ = make(tmp_path, run_in_process=False)
    jid = _queue_raw(svc, "selftest", {"value": "x"})
    job = svc.store.claim()                                       # RUNNING, attempt 1
    # Give it a spare attempt so the old code would have requeued it.
    with svc.store._tx() as c:
        c.execute("UPDATE jobs SET max_attempts=3 WHERE job_id=?", (jid,))
    assert svc.store.cancel(jid) is True                          # accepted while RUNNING
    state = svc.store.finish_attempt(jid, job.attempts, "lost", None, "runner lost")
    assert state == jobs.CANCELLED                                # used to be QUEUED and run again
    assert svc.store.get(jid).state == jobs.CANCELLED


def test_h2_a_stale_running_job_with_a_cancel_request_is_finalised_by_recovery(tmp_path):
    clock = [1000.0]
    s = JobsSettings(db_path=tmp_path / "jobs.db", input_root=tmp_path / "inputs", allow=frozenset({"selftest"}),
                     modules=("hipparchus.jobs_registry",), clock=lambda: clock[0])
    svc = JobService(s)
    jid = _queue_raw(svc, "selftest", {"value": "x"})
    svc.store.claim()
    svc.store.heartbeat([jid])
    with svc.store._tx() as c:
        c.execute("UPDATE jobs SET max_attempts=3 WHERE job_id=?", (jid,))
    svc.store.cancel(jid)
    clock[0] += 3600                                              # the runner died an hour ago
    out = svc.startup_recovery()
    assert jid in out["recovered"]
    assert svc.store.get(jid).state == jobs.CANCELLED


def test_restart_revokes_allowed_type_in_startup_and_periodic_recovery(tmp_path):
    current = [1000.0]
    previous, _ = make(tmp_path, clock=lambda: current[0])
    previous.startup_recovery()
    stale = previous.store.submit("selftest", {"value": "stale"}, max_attempts=3)[0]
    assert previous.store.claim().job_id == stale.job_id
    current[0] += 31
    fresh = previous.store.submit("selftest", {"value": "fresh"}, max_attempts=3)[0]
    assert previous.store.claim().job_id == fresh.job_id

    restarted, _ = make(tmp_path, allow=(), clock=lambda: current[0])
    restarted.s.replace_policy = True
    assert restarted.startup_recovery()["recovered"] == [stale.job_id]
    assert restarted.store.get(fresh.job_id).state == jobs.RUNNING
    current[0] += 31
    # A separate operator runner has no API settings. The policy is still enforced by the database.
    cli = jobs.Runner(jobs.JobStore(previous.store.path, clock=lambda: current[0]), modules=("hipparchus.jobs_registry",))
    queued = cli.store.submit("selftest", {"value": "after revocation"})[0]
    assert cli.store.claim() is None
    assert cli.run(max_seconds=2)["policy_blocked"]
    assert cli.store.get(queued.job_id).state == jobs.QUEUED
    assert cli.store.attempt_log(queued.job_id) == []
    for job in (stale, fresh):
        row = restarted.store.get(job.job_id)
        assert (row.state, row.attempts, row.has_result) == (jobs.CANCELLED, 1, False)
        assert [r["outcome"] for r in restarted.store.attempt_log(job.job_id)] == ["disabled"]


def test_recovery_requires_catalogue_declaration_even_for_allowlisted_registered_type(tmp_path, monkeypatch):
    name = "phase1.undeclared"
    monkeypatch.setitem(jobs._REGISTRY, name, jobs_registry.selftest)
    current = [1000.0]
    svc, _ = make(tmp_path, allow=(name,), clock=lambda: current[0])
    job, _ = svc.store.submit(name, max_attempts=3)
    assert svc.store.claim().job_id == job.job_id
    current[0] += 31
    assert svc.startup_recovery()["recovered"] == [job.job_id]
    saved = svc.store.get(job.job_id)
    assert (saved.state, saved.attempts, saved.has_result) == (jobs.CANCELLED, 1, False)


@pytest.mark.parametrize("max_attempts, result", [(1, None), (3, {"actual": 7})])
def test_restart_reconciles_persisted_result_without_running_again(tmp_path, max_attempts, result):
    svc, client = make(tmp_path)
    jid = client.post("/api/jobs", json={"name": "selftest", "max_attempts": max_attempts}).json()["job_id"]
    assert svc.store.claim().job_id == jid
    svc.store.checkpoint(jid).append({"step": 0})
    svc.store.set_result(jid, 1, result)

    restarted, client = make(tmp_path, allow=())
    assert restarted.startup_recovery()["recovered"] == [jid]
    assert restarted.run_pending()["drained"]
    row = restarted.store.get(jid)
    assert (row.state, row.attempts, row.has_result, row.exit_status) == (jobs.SUCCEEDED, 1, True, None)
    assert not restarted.store.retry(jid)
    assert restarted.store.checkpoint(jid).rows() == [{"step": 0}]
    assert [r["outcome"] for r in restarted.store.attempt_log(jid)] == ["result_persisted"]
    response = client.get(f"/api/jobs/{jid}/result")
    assert response.status_code == 200
    assert response.json()["result"] == result and response.json()["validated"] is False
    payload = client.get(f"/api/jobs/{jid}/manifest").json()["manifest"]
    assert payload["run"]["exit_status"] is None
    assert payload["run"]["state"] == jobs.SUCCEEDED
    assert payload["run"]["reconciled_after_restart"] is True


def test_recovery_keeps_an_existing_manifest_byte_for_byte(tmp_path):
    svc, _ = make(tmp_path)
    job, _ = svc.store.submit("selftest")
    assert svc.store.claim().job_id == job.job_id
    svc.store.set_result(job.job_id, 1, {"value": "persisted"})
    manifest = svc.store.work_dir / "manifests" / f"{job.job_id}.json"
    manifest.parent.mkdir(parents=True)
    original = b'{"existing":"provenance"}\n'
    manifest.write_bytes(original)
    assert svc.startup_recovery()["recovered"] == [job.job_id]
    assert svc.store.get(job.job_id).state == jobs.SUCCEEDED
    assert manifest.read_bytes() == original


@pytest.mark.parametrize("invalid", ['{"partial":', "NaN", "1e999"])
def test_restart_retains_corrupt_result_without_retry_or_publication(tmp_path, invalid):
    svc, client = make(tmp_path)
    jid = client.post("/api/jobs", json={"name": "selftest", "max_attempts": 3}).json()["job_id"]
    assert svc.store.claim().job_id == jid
    with svc.store._tx() as conn:
        conn.execute("UPDATE jobs SET result_json=? WHERE job_id=?", (invalid, jid))

    assert svc.startup_recovery()["recovered"] == [jid]
    row = svc.store.get(jid, with_result=False)
    assert (row.state, row.attempts, row.has_result) == (jobs.FAILED, 1, True)
    assert svc.store.attempt_log(jid)[0]["outcome"] == "result_corrupt"
    assert not svc.store.retry(jid)
    assert client.get(f"/api/jobs/{jid}/result").status_code == 409
    with svc.store._read() as conn:
        assert conn.execute("SELECT result_json FROM jobs WHERE job_id=?", (jid,)).fetchone()[0] == invalid


def test_stale_web_policy_neither_cancels_shared_work_nor_accepts_revoked_jobs(tmp_path):
    stale, _ = make(tmp_path, allow=())
    stale.startup_recovery()
    current, http = make(tmp_path)
    current.s.replace_policy = True
    current.startup_recovery()

    response = http.post("/api/jobs", json={"name": "selftest"})
    assert response.status_code == 200
    job_id = response.json()["job_id"]
    assert stale.run_pending(max_seconds=1)["policy_mismatch"]
    assert (current.store.get(job_id).state, current.store.get(job_id).attempts) == (jobs.QUEUED, 0)
    assert current.run_pending(max_seconds=5)["succeeded"] == 1

    stale.s.replace_policy = True
    stale.startup_recovery()
    assert http.get("/api/jobs").json()["policy"]["allowed_job_names"] == []
    assert http.post("/api/jobs", json={"name": "selftest", "params": {"value": "revoked"}}).status_code == 403
    assert len(current.store.list()) == 1
    assert current.store.get(job_id).state == jobs.SUCCEEDED


def test_submit_rechecks_shared_policy_in_its_write_transaction(tmp_path, monkeypatch):
    svc, http = make(tmp_path)
    svc.startup_recovery()
    input_entries = manifest.input_entries

    # Revoke the allow-list while the input is being prepared.
    def revoke_during_preparation(*args, **kwargs):
        svc.store.set_execution_allowlist((), replace=True)
        return input_entries(*args, **kwargs)

    monkeypatch.setattr(manifest, "input_entries", revoke_during_preparation)
    assert http.post("/api/jobs", json={"name": "selftest"}).status_code == 403
    assert svc.store.list() == []


@pytest.mark.parametrize("file_written", [False, True], ids=["write-failed", "interrupted-after-write"])
def test_restart_republishes_exact_manifest_without_reexecuting_job(tmp_path, monkeypatch, file_written):
    svc, _ = make(tmp_path)
    item, _ = svc.store.submit("selftest")
    claimed = svc.store.claim()
    svc.store.set_result(item.job_id, claimed.attempts, {"value": 3})
    write_manifest = manifest.write_manifest
    original = {}

    # Manifest write that fails once after the file is written.
    def fail_once(path, record):
        original.update(record)
        if file_written:
            write_manifest(path, record)
        raise OSError("synthetic publication failure")

    with monkeypatch.context() as transient:
        transient.setattr(manifest, "write_manifest", fail_once)
        assert svc.runner._end(claimed, "ok", 0, None) == jobs.SUCCEEDED

    path = svc.store.work_dir / "manifests" / f"{item.job_id}.json"
    previous_bytes = path.read_bytes() if file_written else None
    assert len(svc.store.pending_manifests()) == 1
    recovered, http = make(tmp_path)
    recovered.startup_recovery()
    assert http.get(f"/api/jobs/{item.job_id}/manifest").json()["manifest"] == original
    assert recovered.store.manifest_digest(item.job_id) == original["record_sha256"]
    if previous_bytes is not None:
        assert path.read_bytes() == previous_bytes
    assert recovered.store.pending_manifests() == []
    assert recovered.store.get(item.job_id).result == {"value": 3}
    assert recovered.store.get(item.job_id).attempts == 1


def test_shutdown_during_input_verification_prevents_spawn(tmp_path, monkeypatch):
    svc, _ = make(tmp_path, run_in_process=True)
    svc.startup_recovery(start_runner=False)
    item, _ = svc.store.submit("selftest", max_attempts=2)
    entered, release = threading.Event(), threading.Event()
    spawned = []
    verify_inputs = manifest.verify_inputs
    set_worker = svc.store.set_worker

    # Pause input preparation so the test can shut down in the middle of it.
    def pause_preparation(*args):
        entered.set()
        assert release.wait(5)
        return verify_inputs(*args)

    # Record the spawned worker's process id.
    def record_worker(job_id, pid):
        spawned.append(pid)
        set_worker(job_id, pid)

    monkeypatch.setattr(manifest, "verify_inputs", pause_preparation)
    monkeypatch.setattr(svc.store, "set_worker", record_worker)
    with ThreadPoolExecutor(max_workers=1) as pool:
        svc.ensure_runner()
        try:
            assert entered.wait(5)
            shutdown = pool.submit(svc.shutdown)
            assert svc._stopping.wait(3)
        finally:
            release.set()
        shutdown.result(timeout=5)

    assert spawned == []
    assert svc._thread is None
    row = svc.store.get(item.job_id)
    assert (row.state, row.attempts, row.worker_pid, row.has_result) == (jobs.QUEUED, 0, None, False)
    assert svc.store.attempt_log(item.job_id)[0]["outcome"] == "not_started"


@pytest.mark.parametrize("persisted", [False, True], ids=["orphan", "orphan-with-persisted-null"])
def test_cancel_finalizes_only_requested_orphan_without_starting_runner(tmp_path, persisted):
    svc, http = make(tmp_path)
    item, _ = svc.store.submit("selftest")
    assert svc.store.claim().job_id == item.job_id
    other, _ = svc.store.submit("selftest", {"value": "another orphan"})
    assert svc.store.claim().job_id == other.job_id
    if persisted:
        svc.store.set_result(item.job_id, 1, None)

    response = http.post(f"/api/jobs/{item.job_id}/cancel")
    assert response.status_code == 200
    expected = jobs.SUCCEEDED if persisted else jobs.CANCELLED
    # A job whose result is already stored ends SUCCEEDED whatever we do, so we do not acknowledge a cancel for it.
    assert response.json()["cancel_accepted"] is (not persisted) and response.json()["state"] == expected
    assert svc.store.get(item.job_id).has_result == persisted
    assert svc.store.get(other.job_id).state == jobs.RUNNING
    assert svc._thread is None
    report = http.get(f"/api/jobs/{item.job_id}/manifest")
    assert report.status_code == 200
    assert report.json()["manifest"]["run"]["exit_status"] is None


# ---------- H3: reads take no write lock and do not load stored results ----------

def test_h3_a_read_does_not_wait_behind_a_writer(tmp_path):
    svc, c = make(tmp_path)
    jid = c.post("/api/jobs", json={"name": "selftest", "params": {"value": "r"}}).json()["job_id"]
    held = threading.Event()
    release = threading.Event()

    # Hold the write lock of the database until released.
    def writer():
        with svc.store._tx():          # BEGIN IMMEDIATE: holds the write lock
            held.set()
            release.wait(5)

    t = threading.Thread(target=writer)
    t.start()
    assert held.wait(5)
    try:
        t0 = time.monotonic()
        r = c.get(f"/api/jobs/{jid}")
        listing = c.get("/api/jobs")
        waited = time.monotonic() - t0
    finally:
        release.set()
        t.join()
    assert r.status_code == 200 and listing.status_code == 200
    assert waited < 1.0                # was: blocked until the writer committed (about the writer's hold time)


def test_h3_listing_and_status_do_not_load_stored_results(tmp_path, monkeypatch):
    svc, c = make(tmp_path)
    jid = c.post("/api/jobs", json={"name": "selftest", "params": {"result_bytes": 200_000}}).json()["job_id"]
    svc.run_pending(30)
    assert svc.store.get(jid).state == jobs.SUCCEEDED
    loads = []
    real = jobs.json.loads
    monkeypatch.setattr(jobs.json, "loads", lambda s, *a, **k: (loads.append(len(s)), real(s, *a, **k))[1])
    listing = c.get("/api/jobs").json()
    status = c.get(f"/api/jobs/{jid}").json()
    assert listing["jobs"][0]["has_result"] is True and status["has_result"] is True
    assert max(loads, default=0) < 100_000          # the 200 KB result was never parsed for a list or a status
    loads.clear()
    res = c.get(f"/api/jobs/{jid}/result")
    assert res.status_code in (200, 413)            # the result route does load it (and may refuse by size)


def test_h3_read_connection_cannot_write(tmp_path):
    svc, _ = make(tmp_path)
    with svc.store._read() as conn, pytest.raises(sqlite3.OperationalError):
        conn.execute("UPDATE jobs SET state='FAILED'")


# ---------- H4: COMPLETED_AND_VALIDATED is no longer cheap ----------

# Run checkpoint with a script file and the given stages.
def _cp(tmp_path, stages=("a",), **kw):
    code = tmp_path / "script.py"
    code.write_text("x = 1\n")
    return RunCheckpoint(tmp_path / "run.json", "run1", config={"k": 1}, code_file=code, root=tmp_path,
                         expected_stages=stages, **kw)


def test_h4_validation_needs_declared_stages(tmp_path):
    with _cp(tmp_path, stages=()) as cp:
        with pytest.raises(CheckpointError, match="expected_stages"):
            cp.finish(validated=True, approved_by="Reviewer A")


def test_h4_validation_refused_after_a_failed_stage(tmp_path):
    with _cp(tmp_path, stages=("a", "b")) as cp:
        cp.record_stage("a", {"ok": 1})
        cp.record_failure("b", "boom")
        with pytest.raises(CheckpointError):
            cp.finish(validated=True, approved_by="Reviewer A")      # b is missing and failed


def test_h4_approver_must_be_a_name(tmp_path):
    with _cp(tmp_path) as cp:
        cp.record_stage("a", 1)
        for bad in ("x", "  ", "12", "--"):
            with pytest.raises(CheckpointError):
                cp.finish(validated=True, approved_by=bad)
        assert cp.finish(validated=True, approved_by="Reviewer A") == COMPLETED_AND_VALIDATED


def test_h4_the_stage_list_is_part_of_the_run_identity(tmp_path):
    with _cp(tmp_path, stages=("a", "b")) as cp:
        cp.record_stage("a", 1)
    with pytest.raises(CheckpointIncompatible):
        _cp(tmp_path, stages=("a",))                  # a shorter list used to let the run complete
