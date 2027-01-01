"""Deterministic regressions for the M5 reliability corrections."""

import json
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from hipparchus import api_jobs, jobs, jobs_registry
from m5_snapshot_util import publish


# Build a job service with the given allow-list and settings.
def service(root, allowed, **settings):
    return api_jobs.JobService(api_jobs.JobsSettings(root / "jobs.db", root / "inputs", frozenset(allowed), **settings))


@pytest.mark.parametrize("first", [(), ("selftest",)], ids=["strict-first", "broad-first"])
def test_policy_conflict_in_both_directions_and_third_instance(tmp_path, first):
    other = () if first else ("selftest",)
    owner, conflicting, joining = (service(tmp_path, allowed) for allowed in (first, other, first))
    assert owner.startup_recovery()["policy_version"] == 1
    queued, _ = owner.store.submit("selftest")
    with pytest.raises(jobs.PolicyConflict, match="stored version 1"):
        conflicting.startup_recovery()
    assert joining.startup_recovery()["policy_version"] == 1
    assert owner.store.get(queued.job_id).state == jobs.QUEUED
    record, = owner.store.policy_history()
    assert (record["version"], record["allowed"], record["set_by_instance"]) == (1, list(first), owner.instance_id)
    assert record["set_at"] > 0


def test_simultaneous_conflicting_policy_initialisation(tmp_path):
    ready = Barrier(2)

    # Start one service on the shared database once the other side is ready.
    def start(allow):
        svc = service(tmp_path, allow)
        ready.wait(timeout=5)
        try:
            svc.startup_recovery()
        except jobs.PolicyConflict:
            return None
        return svc.instance_id

    with ThreadPoolExecutor(max_workers=2) as threads:
        owners = list(threads.map(start, [(), ("selftest",)]))
    history = service(tmp_path, ()).store.policy_history()
    assert [owner for owner in owners if owner] == [history[0]["set_by_instance"]]
    assert [row["version"] for row in history] == [1]


def test_schema_retries_transient_wal_switch_contention(tmp_path, monkeypatch):
    connect = sqlite3.connect
    switches = []

    # Connection that makes the first switch to WAL mode fail as contended.
    class ContendedConnection(sqlite3.Connection):
        def execute(self, sql, parameters=()):
            if sql == "PRAGMA journal_mode=WAL":
                switches.append(sql)
                if len(switches) == 1:
                    busy = sqlite3.OperationalError("database is locked")
                    busy.sqlite_errorcode = sqlite3.SQLITE_BUSY
                    raise busy
            return super().execute(sql, parameters)

    monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: connect(*a, factory=ContendedConnection, **kw))
    store = jobs.JobStore(tmp_path / "jobs.db")
    assert len(switches) == 2
    assert store.set_execution_allowlist(("selftest",))[0] == 1


def test_explicit_policy_replacement_versions_and_cancels_revoked_work(tmp_path):
    owner = service(tmp_path, ("selftest",), clock=lambda: 1000)
    owner.startup_recovery()
    queued, _ = owner.store.submit("selftest", allowed_types=frozenset({"selftest"}))
    env = {"HIPPARCHUS_JOBS_DB": str(owner.store.path), "HIPPARCHUS_JOBS_POLICY_REPLACE": "1"}
    replacement = api_jobs.JobService(api_jobs.JobsSettings.from_env(env))
    outcome = replacement.startup_recovery()
    assert outcome["policy_version"] == 2
    assert outcome["cancelled_disabled"] == [queued.job_id]
    cancelled = owner.store.get(queued.job_id)
    assert cancelled.state == jobs.CANCELLED and "version 2" in cancelled.error
    assert owner.run_pending()["policy_mismatch"]
    history = owner.store.policy_history()
    assert [(row["version"], row["allowed"], row["set_by_instance"]) for row in history] == [
        (1, ["selftest"], owner.instance_id), (2, [], replacement.instance_id)]
    assert history[0]["set_at"] == 1000 and history[1]["set_at"] > 1000
    assert replacement.startup_recovery()["policy_version"] == 2


@pytest.mark.parametrize("legacy_allowlist", [None, '["selftest"]'])
def test_policy_schema_v1_migrates_without_replacement(tmp_path, legacy_allowlist):
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as conn:
        conn.executescript(jobs._SCHEMA + "PRAGMA user_version=1;")
        if legacy_allowlist:
            conn.execute("INSERT INTO execution_policy VALUES(1,?)", (legacy_allowlist,))
    old_bytes = path.read_bytes()
    # ADAPTED: a v1 snapshot is exported (backup API) and mounted read-only; the v1 source file stays untouched.
    published = publish(path, tmp_path / "pub", "legacy.db")
    published_bytes = published.read_bytes()
    snapshot = jobs.JobStore(published, read_only=True)
    assert snapshot.policy_version() == (1 if legacy_allowlist else None)
    assert published.read_bytes() == published_bytes
    assert path.read_bytes() == old_bytes
    store = jobs.JobStore(path)
    assert store.policy_version() == (1 if legacy_allowlist else None)
    if legacy_allowlist:
        assert store.policy_history() == [
            {"version": 1, "allowed": ["selftest"], "set_at": None, "set_by_instance": "legacy"}]
        with pytest.raises(jobs.PolicyConflict):
            store.set_execution_allowlist(())
    else:
        assert store.effective_policy(frozenset({"selftest"})) == {"selftest"}
        assert store.policy_history() == []
    with sqlite3.connect(path) as conn:
        assert conn.execute("PRAGMA user_version").fetchone() == (jobs.SCHEMA_VERSION,)


def test_cli_applies_and_reports_shared_policy(tmp_path):
    svc = service(tmp_path, ("selftest",))
    svc.startup_recovery()
    allowed, _ = svc.store.submit("selftest")
    blocked, _ = svc.store.submit("unknown")
    proc = subprocess.run([sys.executable, "-m", "hipparchus.jobs", "run", "--db", str(svc.store.path),
                           "--root", str(svc.s.input_root), "--module", "hipparchus.jobs_registry"],
                          capture_output=True, text=True, timeout=12)
    assert proc.returncode == 3, proc.stderr
    result = json.loads(proc.stdout)
    assert result["policy_version"] == result["policy_version_at_exit"] == 1
    assert result["policy_blocked"] and result["succeeded"] == 1
    assert svc.store.get(allowed.job_id).state == jobs.SUCCEEDED
    assert svc.store.get(blocked.job_id).state == jobs.QUEUED
    assert svc.store.attempt_log(blocked.job_id) == []


@pytest.mark.parametrize("budget", [1, 3])
@pytest.mark.parametrize("boundary", ["before-policy", "before-verification", "before-spawn"])
def test_pre_spawn_shutdown_refunds_and_restart_runs_once(tmp_path, monkeypatch, budget, boundary):
    from hipparchus import manifest

    svc = service(tmp_path, ("selftest",))
    svc.startup_recovery()
    item, _ = svc.store.submit("selftest", {"steps": 2}, max_attempts=budget)
    runner = svc.runner
    calls = []

    # Wrap a step so the process is stopped once the step named by `boundary` has run.
    def stop_after(name, original):
        def call(*args, **kwargs):
            calls.append(name)
            result = original(*args, **kwargs)
            if name == boundary:
                runner.stop_event.set()
            return result
        return call

    with monkeypatch.context() as patch:
        patch.setattr(svc.store, "claim", stop_after("before-policy", svc.store.claim))
        patch.setattr(svc.store, "can_execute", stop_after("before-verification", svc.store.can_execute))
        patch.setattr(runner._ctx, "Process", stop_after("before-spawn", runner._ctx.Process))
        patch.setattr(manifest, "verify_inputs", stop_after("verify", manifest.verify_inputs))
        assert runner.run()["requeued"] == 1

    expected_calls = ["before-policy", "before-verification", "verify", "before-spawn"]
    assert calls == expected_calls[:expected_calls.index(boundary) + 1]
    row = svc.store.get(item.job_id)
    assert (row.state, row.attempts, row.max_attempts, row.worker_pid, row.started_at) == (
        jobs.QUEUED, 0, budget, None, None)
    log = svc.store.attempt_log(item.job_id)
    assert [(r["attempt"], r["outcome"], r["exit_status"], r["started_at"]) for r in log] == [
        (1, "not_started", None, None)]
    assert not runner._manifest_path(item.job_id).exists()
    assert not (svc.store.work_dir / "checkpoints").exists()

    restarted = service(tmp_path, ("selftest",))
    restarted.startup_recovery()
    assert restarted.run_pending()["succeeded"] == 1
    row = restarted.store.get(item.job_id)
    assert (row.state, row.attempts, row.max_attempts, row.result["steps_done"]) == (jobs.SUCCEEDED, 1, budget, 2)
    assert [(r["attempt"], r["outcome"]) for r in restarted.store.attempt_log(item.job_id)] == [
        (1, "not_started"), (2, "ok")]
    assert restarted.run_pending()["succeeded"] == 0


def test_refunded_attempt_cannot_finish_or_write_result_for_new_claim(tmp_path):
    store = jobs.JobStore(tmp_path / "jobs.db")
    store.submit("selftest", max_attempts=1)
    first = store.claim()
    assert store.finish_attempt(first.job_id, first.attempt_id, "not_started", None) == jobs.QUEUED
    second = store.claim()
    assert first.attempts == second.attempts == 1
    assert not store.can_execute(first, None) and store.can_execute(second, None)
    store.set_result(first.job_id, first.attempt_id, {"superseded": True})
    assert not store.get(first.job_id).has_result
    assert store.finish_attempt(first.job_id, first.attempt_id, "failed", 1) is None
    assert store.get(second.job_id).state == jobs.RUNNING


# These fixture workers operate only on synthetic checkpoint rows and a local test gate.
@jobs.register("m5test.resumable")
@jobs.register("m5test.nonresumable")
def gated_worker(ctx):
    done = ctx.checkpoint.done("step")
    for i in range(3):
        if i in done:
            continue
        ctx.checkpoint.append({"step": i})
        if i == 0:
            deadline = time.monotonic() + 10
            while not Path(ctx.params["gate"]).exists():
                if time.monotonic() >= deadline:
                    raise TimeoutError("test gate was not released")
                time.sleep(0.01)
    return {"steps": sorted(ctx.checkpoint.done("step"))}

jobs_registry.declare_job("m5test.resumable", "INFRASTRUCTURE_TEST", "test fixture",
                          lambda params: None, resumable=True)
jobs_registry.declare_job("m5test.nonresumable", "INFRASTRUCTURE_TEST", "test fixture", lambda params: None)


# Test client for the service, optionally behind the public guard.
def client(svc, *, public=False):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from hipparchus.guard import PublicGuard

    app = FastAPI()
    app.include_router(api_jobs.build_router(svc))
    return TestClient(PublicGuard(app) if public else app)


@pytest.mark.parametrize("budget", [1, 3])
@pytest.mark.parametrize("resumable", [True, False])
def test_shutdown_after_worker_progress_and_restart(tmp_path, budget, resumable):
    name = "m5test.resumable" if resumable else "m5test.nonresumable"
    modules = ("hipparchus.jobs_registry", __name__)
    svc = service(tmp_path, (name,), modules=modules)
    svc.startup_recovery()
    gate = tmp_path / "release"
    job, _ = svc.store.submit(name, {"gate": str(gate)}, max_attempts=budget)
    with ThreadPoolExecutor(max_workers=1) as worker:
        # RULE CHANGE: the wait for the new worker process is a guard against a hang, not a speed test. It was 8 s (start-up takes 1.5 s on an idle
        # machine) and failed when there were more busy processes than cores. Every check of what shutdown and restart do is unchanged.
        future = worker.submit(svc.runner.run, max_seconds=65)
        try:
            deadline = time.monotonic() + 60
            rows = svc.store.checkpoint(job.job_id)
            while rows.rows() != [{"step": 0}]:
                assert time.monotonic() < deadline
                time.sleep(0.02)
            assert svc.store.get(job.job_id).worker_pid is not None
        finally:
            svc.shutdown()
        summary = future.result(timeout=6)

    prior = svc.store.get(job.job_id)
    assert (prior.state, prior.attempts, prior.max_attempts, prior.has_result) == (
        jobs.QUEUED if resumable else jobs.FAILED, 0 if resumable else 1, budget, False)
    prior_attempt, = svc.store.attempt_log(job.job_id)
    assert prior_attempt["outcome"] == ("shutdown" if resumable else "interrupted")
    assert prior_attempt["started_at"] and prior_attempt["exit_status"] < 0
    assert "operator" in prior_attempt["error"]
    assert summary["requeued" if resumable else "failed"] == 1

    gate.touch()
    restarted = service(tmp_path, (name,), modules=modules)
    assert restarted.startup_recovery()["recovered"] == []
    http = client(restarted)
    base = f"/api/jobs/{job.job_id}"
    if not resumable:
        assert restarted.run_pending()["succeeded"] == 0
        assert rows.rows() == [{"step": 0}]
        assert http.get(base + "/manifest").json()["manifest"]["run"]["attempt_id"] == 1
        requeue = http.post(base + "/retry")
        assert requeue.status_code == 200 and requeue.json()["max_attempts"] == budget
        assert requeue.json()["state"] == jobs.QUEUED
        assert http.post(base + "/retry").status_code == 409
        assert http.get(base + "/manifest").status_code == 409
    else:
        assert http.get(base + "/manifest").status_code == 404
    assert restarted.run_pending()["succeeded"] == 1
    assert restarted.store.get(job.job_id).result == {"steps": [0, 1, 2]}
    assert rows.rows() == [{"step": i} for i in range(3)]
    assert [(r["attempt"], r["outcome"]) for r in restarted.store.attempt_log(job.job_id)] == [
        (1, "shutdown" if resumable else "interrupted"), (2, "ok")]
    assert http.get(base + "/manifest").json()["manifest"]["run"]["attempt_id"] == 2
    assert http.post(base + "/retry").status_code == 409


@pytest.mark.parametrize("budget", [1, 3])
def test_nonresumable_failure_and_runner_loss_require_operator(tmp_path, budget):
    from test_jobs import _runner

    now = [1000.0]
    store = jobs.JobStore(tmp_path / "jobs.db", clock=lambda: now[0])
    failed, _ = store.submit("test.raise", max_attempts=budget)
    assert _runner(store).run(max_seconds=8)["failed"] == 1
    assert [r["outcome"] for r in store.attempt_log(failed.job_id)] == ["failed"]
    assert store.get(failed.job_id).attempts == 1
    lost, _ = store.submit("test.raise", {"different": True}, max_attempts=budget)
    assert store.claim().job_id == lost.job_id
    now[0] += 31
    assert store.recover(30) == [(lost.job_id, jobs.FAILED)]
    assert [r["outcome"] for r in store.attempt_log(lost.job_id)] == ["interrupted"]
    assert store.get(lost.job_id).attempts == 1 and store.get(lost.job_id).max_attempts == budget


def test_retry_denied_read_only_and_when_policy_revoked(tmp_path):
    svc = service(tmp_path, ("selftest",))
    svc.startup_recovery()
    job, _ = svc.store.submit("selftest", {"fail": True}, max_attempts=1)
    assert svc.run_pending()["failed"] == 1
    url = f"/api/jobs/{job.job_id}/retry"
    # ADAPTED: the read-only service mounts a published snapshot in its own directory.
    publish(svc.store.path, tmp_path / "pub")
    read_only = service(tmp_path / "pub", ("selftest",), read_only=True)
    raw = svc.store.path.read_bytes()
    assert client(read_only).post(url).status_code == 404
    assert client(read_only, public=True).post(url).status_code == 405
    assert svc.store.path.read_bytes() == raw

    svc.store.set_execution_allowlist((), replace=True)
    assert client(svc).post(url).status_code == 403
    with pytest.raises(jobs.JobTypeDisabled):
        svc.store.retry(job.job_id)
    assert svc.store.get(job.job_id).state == jobs.FAILED


def test_retry_rechecks_policy_in_transaction(tmp_path, monkeypatch):
    from hipparchus import manifest

    svc = service(tmp_path, ("selftest",))
    svc.startup_recovery()
    job, _ = svc.store.submit("selftest", {"fail": True}, max_attempts=1)
    assert svc.run_pending()["failed"] == 1
    verify = manifest.verify_inputs

    # Revoke the allow-list just before the check, so the policy changes inside the retry.
    def change_policy(*args):
        svc.store.set_execution_allowlist((), replace=True)
        return verify(*args)

    monkeypatch.setattr(manifest, "verify_inputs", change_policy)
    assert client(svc).post(f"/api/jobs/{job.job_id}/retry").status_code == 403
    assert svc.store.get(job.job_id).state == jobs.FAILED


def test_retry_checks_existing_input_rules_and_original_bytes(tmp_path, monkeypatch):
    svc = service(tmp_path, ("selftest",))
    svc.startup_recovery()
    plain = svc.s.input_root / "input.txt"
    plain.write_text("original")
    job, _ = svc.store.submit("selftest", {"fail": True}, [plain], max_attempts=1)
    assert svc.run_pending()["failed"] == 1
    http = client(svc)
    url = f"/api/jobs/{job.job_id}/retry"
    plain.write_text("changed")
    assert http.post(url).status_code == 409
    plain.unlink()
    outside = tmp_path / "outside.txt"
    outside.write_text("original")
    plain.symlink_to(outside)
    assert http.post(url).status_code == 404   # one answer for every refused or missing input (no existence oracle)

    plain.unlink()
    synthetic_denied = svc.s.input_root / "protected_synthetic"
    synthetic_denied.mkdir()
    (synthetic_denied / "input.txt").write_text("test bytes")
    alias = svc.s.input_root / "alias"
    alias.symlink_to(synthetic_denied, target_is_directory=True)
    blocked, _ = svc.store.submit("selftest", {"fail": True}, [alias / "input.txt"], max_attempts=1)
    claimed = svc.store.claim()
    assert claimed.job_id == blocked.job_id
    svc.store.finish_attempt(blocked.job_id, claimed.attempt_id, "failed", 1)
    monkeypatch.setattr(jobs.mf, "verify_inputs", lambda *a: pytest.fail("denied input must never be read"))
    assert http.post(f"/api/jobs/{blocked.job_id}/retry").status_code == 422
    assert http.post("/api/jobs", json={"name": "selftest", "inputs": ["alias/input.txt"]}).status_code == 404
    assert svc.store.get(job.job_id).state == jobs.FAILED


def test_retry_manifest_outbox_replaces_previous_attempt_after_restart(tmp_path, monkeypatch):
    svc = service(tmp_path, ("selftest",))
    svc.startup_recovery()
    job, _ = svc.store.submit("selftest", {"fail": True}, max_attempts=1)
    assert svc.run_pending()["failed"] == 1
    http = client(svc)
    base = f"/api/jobs/{job.job_id}"
    assert http.get(base + "/manifest").json()["manifest"]["run"]["attempt_id"] == 1
    assert http.post(base + "/retry").status_code == 200

    # Manifest write that fails to publish.
    def interrupted_write(*args):
        raise OSError("simulated publication failure")

    with monkeypatch.context() as patch:
        patch.setattr(jobs.mf, "write_manifest", interrupted_write)
        assert svc.run_pending()["failed"] == 1
    assert http.get(base + "/manifest").status_code == 409
    assert not svc.store.retry(job.job_id, expected_attempt_id=1)

    restarted = service(tmp_path, ("selftest",))
    restarted.startup_recovery()
    manifest = client(restarted).get(base + "/manifest").json()["manifest"]
    assert manifest["run"]["attempt_id"] == 2
    assert restarted.store.pending_manifests() == []
    assert len(restarted.store.attempt_log(job.job_id)) == 2
