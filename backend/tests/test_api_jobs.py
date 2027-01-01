"""HTTP job API (hipparchus/api_jobs.py). Offline, tmp SQLite, lightweight jobs only.

Jobs run in real spawned processes through the existing Runner; the test calls service.run_pending() the way
an operator's runner would, so no request ever executes anything by itself.
"""

import asyncio
import importlib
import json
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import api_jobs, jobs, jobs_registry
from hipparchus import manifest as mf
from hipparchus.api_jobs import JobService, JobsSettings
from hipparchus.guard import PublicGuard
from hipparchus.guard import Settings as GuardSettings
from m5_snapshot_util import publish


# A job that records its own interval, to measure real overlap (module is imported by name in the child).
def _v(p):
    if set(p) - {"s", "log", "i"}:
        raise ValueError("unknown parameter")


# Job that sleeps and logs its start and end times, to show whether two jobs overlapped.
@jobs.register("test_api.span")
def _span(ctx):
    t0 = time.time()
    time.sleep(ctx.params["s"])
    with open(ctx.params["log"], "a") as f:
        f.write(json.dumps([t0, time.time()]) + "\n")
    return "ok"


jobs_registry.declare_job("test_api.span", "EXPERIMENTAL", "test only", _v)


# Build a jobs app and test client on a temporary database.
def make(tmp_path, allow=("selftest",), **kw):
    s = JobsSettings(db_path=tmp_path / "jobs.db", input_root=tmp_path / "inputs", allow=frozenset(allow),
                     modules=("hipparchus.jobs_registry", "test_api_jobs"), **kw)
    svc = JobService(s)
    app = FastAPI()
    app.include_router(api_jobs.build_router(svc))
    return svc, TestClient(app)


# Jobs app and client for one test.
@pytest.fixture
def env(tmp_path):
    return make(tmp_path)


# POST a job to the jobs route.
def post(c, name="selftest", **body):
    return c.post("/api/jobs", json={"name": name, **body})


# ---------- submission, idempotency, transitions ----------

def test_submit_is_idempotent_and_runs_only_when_a_runner_runs(env):
    svc, c = env
    r = post(c, params={"value": "a"})
    assert r.status_code == 200
    b = r.json()
    assert b["created"] is True and b["state"] == "QUEUED" and len(b["job_id"]) == 64
    again = post(c, params={"value": "a"}).json()
    assert again["created"] is False and again["job_id"] == b["job_id"]
    other = post(c, params={"value": "b"}).json()
    assert other["job_id"] != b["job_id"]
    # Submission alone executes nothing: the job is still QUEUED and has no attempts.
    st = c.get(f"/api/jobs/{b['job_id']}").json()
    assert st["state"] == "QUEUED" and st["attempts"] == 0 and st["exit_status"] is None


def test_transitions_queued_running_succeeded_with_result_and_manifest(env):
    svc, c = env
    jid = post(c, params={"value": "ok", "steps": 3, "sleep_s": 1.5}).json()["job_id"]
    assert c.get(f"/api/jobs/{jid}/result").status_code == 409          # not finished yet
    assert c.get(f"/api/jobs/{jid}/manifest").status_code == 404
    import threading
    t = threading.Thread(target=svc.run_pending)
    t.start()
    seen = set()
    for _ in range(400):
        seen.add(c.get(f"/api/jobs/{jid}").json()["state"])
        if "SUCCEEDED" in seen:
            break
        time.sleep(0.05)
    t.join(60)
    assert "RUNNING" in seen
    st = c.get(f"/api/jobs/{jid}").json()
    assert st["state"] == "SUCCEEDED" and st["exit_status"] == 0 and st["progress"]["checkpoint_rows"] == 3
    # A succeeded job is never presented as validated.
    assert st["validated"] is False and st["is_discovery"] is False and st["scientific_status"] == "INFRASTRUCTURE_TEST"
    res = c.get(f"/api/jobs/{jid}/result").json()
    assert res["result"]["value"] == "ok" and res["validated"] is False
    man = c.get(f"/api/jobs/{jid}/manifest").json()["manifest"]
    assert man["schema"] == "hipparchus.manifest/1" and man["run"]["outcome"] == "ok"
    assert "/home" not in json.dumps(man) and str(Path.home()) not in json.dumps(man)


def test_failure_is_reported_with_real_status_and_sanitised_error(env):
    svc, c = env
    evil = f"boom at {Path.home()}/secret/x.py and /tmp/abc/def.txt token=abc123secret password: hunter2"
    jid = post(c, params={"fail": True, "error_text": evil}).json()["job_id"]
    svc.run_pending()
    st = c.get(f"/api/jobs/{jid}").json()
    assert st["state"] == "FAILED" and st["exit_status"] == 1 and st["has_result"] is False
    err = st["error"]
    for leak in (str(Path.home()), "/tmp/abc", "abc123secret", "hunter2", "x.py"):
        assert leak not in err
    assert c.get(f"/api/jobs/{jid}/result").status_code == 409
    assert c.get(f"/api/jobs/{jid}/manifest").json()["manifest"]["run"]["outcome"] == "failed"


def test_cancel_queued_then_terminal_conflict(env):
    svc, c = env
    jid = post(c, params={"sleep_s": 1}).json()["job_id"]
    r = c.post(f"/api/jobs/{jid}/cancel")
    assert r.status_code == 200 and r.json()["cancel_accepted"] is True and r.json()["state"] == "CANCELLED"
    assert c.post(f"/api/jobs/{jid}/cancel").status_code == 409
    assert c.post("/api/jobs/" + "0" * 64 + "/cancel").status_code == 404


def test_cancel_running_job_is_flagged_and_runner_stops_it(env):
    svc, c = env
    jid = post(c, params={"sleep_s": 5}).json()["job_id"]
    import threading
    t = threading.Thread(target=svc.run_pending)
    t.start()
    for _ in range(200):
        if c.get(f"/api/jobs/{jid}").json()["state"] == "RUNNING":
            break
        time.sleep(0.05)
    r = c.post(f"/api/jobs/{jid}/cancel").json()
    assert r["cancel_accepted"] is True
    t.join(60)
    assert c.get(f"/api/jobs/{jid}").json()["state"] == "CANCELLED"


# ---------- validation ----------

@pytest.mark.parametrize("body,code", [
    ({"name": "Bad Name"}, 422),
    ({"name": "x" * 80}, 422),
    ({"name": "selftest", "params": {"unknown": 1}}, 422),
    ({"name": "selftest", "params": {"sleep_s": 999}}, 422),
    ({"name": "selftest", "params": {"fail": "yes"}}, 422),
    ({"name": "selftest", "params": {"value": "x" * 5000}}, 422),
    ({"name": "selftest", "extra_field": 1}, 422),
    ({"name": "selftest", "inputs": ["../etc/passwd"]}, 422),
    ({"name": "selftest", "inputs": ["/etc/passwd"]}, 422),
    ({"name": "selftest", "inputs": ["a/../../b"]}, 422),
    ({"name": "selftest", "inputs": ["holdout_x.fits"]}, 422),
    ({"name": "selftest", "inputs": ["sub/PROTECTED_x"]}, 422),
    ({"name": "selftest", "inputs": ["missing.txt"]}, 404),
    ({"name": "selftest", "inputs": [f"f{i}" for i in range(9)]}, 422),
    ({"name": "selftest", "max_attempts": 50}, 422),
    ({"name": "selftest", "timeout_s": -1}, 422),
])
def test_invalid_submissions_are_rejected(env, body, code):
    _, c = env
    assert c.post("/api/jobs", json=body).status_code == code


def test_nan_params_and_malformed_ids(env):
    _, c = env
    r = c.post("/api/jobs", content=b'{"name":"selftest","params":{"value":NaN}}', headers={"content-type": "application/json"})
    assert r.status_code == 422
    for bad in ("short", "G" * 64, "..%2F..%2Fetc"):
        assert c.get(f"/api/jobs/{bad}").status_code in (404, 422)
    assert c.get("/api/jobs/" + "0" * 64).status_code == 404


def test_symlink_input_is_refused_and_declared_input_is_hashed(env, tmp_path):
    svc, c = env
    (svc.s.input_root / "d.txt").write_text("hello")
    (svc.s.input_root / "link.txt").symlink_to(tmp_path / "outside.txt")
    (tmp_path / "outside.txt").write_text("x")
    assert post(c, inputs=["link.txt"]).status_code == 404   # one answer for refused and missing (no existence oracle)
    ok = post(c, inputs=["d.txt"])
    assert ok.status_code == 200
    j = svc.store.get(ok.json()["job_id"])
    assert j.inputs[0]["path"] == "d.txt" and len(j.inputs[0]["sha256"]) == 64


def test_body_size_cap(env):
    _, c = env
    big = json.dumps({"name": "selftest", "params": {"value": "x" * 20000}})
    assert c.post("/api/jobs", content=big, headers={"content-type": "application/json"}).status_code == 413
    chunked = c.post("/api/jobs", content=iter([b'{"name":"selftest"}']), headers={"content-type": "application/json"})
    assert chunked.status_code == 411


@pytest.mark.parametrize("payload", [
    b'{"name":"selftest","params":{"value":1e999}}',
    b'{"name":"selftest","max_attempts":1e999}',
    b'{"name":"selftest","timeout_s":1e999}',
    b'{"name":"selftest","name":"selftest"}',
    b'{"name":"selftest","params":{"value":"\\ud800"}}',
    b'{"name":"selftest","params":{"value":"\xff"}}',
    b"[" * 14000,
    b"[" * 50 + b"]" * 50,
])
def test_malformed_json_is_rejected_for_submit_and_cancel(env, payload):
    service, c = env
    jid = post(c).json()["job_id"]
    for path in ("/api/jobs", f"/api/jobs/{jid}/cancel"):
        response = c.post(path, content=payload, headers={"content-type": "application/json"})
        assert response.status_code == 422
    assert service.store.get(jid).state == jobs.QUEUED


def test_asgi_body_is_bounded_and_has_a_total_read_deadline(env, monkeypatch):
    svc, c = env
    monkeypatch.setattr(api_jobs, "BODY_READ_TIMEOUT_S", 0.04)

    # Send one raw request to the app, delivering the body in the given chunks.
    async def send_request(headers, frames, delay=0.0):
        received, sent = [], []
        remaining = iter(frames)

        async def receive():
            received.append(1)
            chunk, more = next(remaining)
            if delay and len(received) > 1:
                await asyncio.sleep(delay)
            return {"type": "http.request", "body": chunk, "more_body": more}

        async def send(message):
            sent.append(message)

        await c.app({"type": "http", "method": "POST", "path": "/api/jobs", "root_path": "",
                     "query_string": b"", "scheme": "http", "http_version": "1.1",
                     "headers": [(b"content-type", b"application/json"), *headers]}, receive, send)
        return sent[0]["status"], len(received)

    oversized = [(b"x" * (api_jobs.MAX_BODY_BYTES // 2), True)] * 3
    assert asyncio.run(send_request([(b"content-length", b"10")], oversized)) == (413, 3)
    assert asyncio.run(send_request([], oversized)) == (413, 3)
    assert asyncio.run(send_request([(b"content-length", b"1"), (b"transfer-encoding", b"chunked")], [])) == (400, 0)
    assert asyncio.run(send_request([(b"content-length", b"15")], [(b"{}", False)])) == (400, 1)
    assert asyncio.run(send_request([], [(b"{", True), (b"}", False)], delay=0.5)) == (408, 2)
    assert svc.store.list() == []


def test_result_values_are_preserved_and_manifest_is_bound_to_store(env):
    svc, c = env
    jid = post(c).json()["job_id"]
    assert svc.store.claim().job_id == jid
    result = {"n_tokens": 12, "field": {"credential_score": 1.25, "path": "/home/example/out"}, "value": "λ"}
    svc.store.set_result(jid, 1, result)
    assert svc.store.finish_attempt(jid, 1, "ok", 0) == jobs.SUCCEEDED
    svc.runner._write_manifest(jid, jobs.SUCCEEDED)
    assert c.get(f"/api/jobs/{jid}/result").json()["result"] == result
    endpoint = f"/api/jobs/{jid}/manifest"
    manifest = c.get(endpoint).json()["manifest"]
    p = svc.store.work_dir / "manifests" / f"{jid}.json"
    manifest["run"]["started_utc"] = "forged"
    manifest["record_sha256"] = mf.record_digest(manifest)
    mf.write_manifest(p, manifest)
    assert c.get(endpoint).status_code == 409
    del manifest["record_sha256"]
    mf.write_manifest(p, manifest)
    assert c.get(endpoint).status_code == 409


def test_result_size_cap(tmp_path):
    svc, c = make(tmp_path)
    jid = post(c, params={"result_bytes": 400_000}).json()["job_id"]
    svc.run_pending()
    assert c.get(f"/api/jobs/{jid}").json()["state"] == "SUCCEEDED"
    assert c.get(f"/api/jobs/{jid}/result").status_code == 413


def test_list_is_bounded_and_filterable(env):
    svc, c = env
    for i in range(5):
        post(c, params={"value": str(i)})
    body = c.get("/api/jobs", params={"limit": 2}).json()
    assert len(body["jobs"]) == 2 and body["limit"] == 2
    assert c.get("/api/jobs", params={"limit": 101}).status_code == 422
    assert c.get("/api/jobs", params={"state": "NOPE"}).status_code == 422
    assert len(c.get("/api/jobs", params={"state": "QUEUED", "limit": 100}).json()["jobs"]) == 5
    assert c.get("/api/jobs", params={"state": "RUNNING"}).json()["jobs"] == []
    assert body["policy"]["allowed_job_names"] == ["selftest"] and body["policy"]["max_workers"] == 1


# ---------- allowlist and default-off ----------

def test_allowlist_is_enforced_and_default_is_empty(tmp_path):
    _, c = make(tmp_path, allow=())
    assert post(c).status_code == 403
    assert c.get("/api/jobs").json()["policy"]["allowed_job_names"] == []
    _, c2 = make(tmp_path / "b", allow=("selftest",))
    assert post(c2, name="test_api.span", params={}).status_code == 403            # declared but not allowed
    assert post(c2, name="m0_redesign_fit_only").status_code == 403                # never declared


def test_authorisation_gated_names_cannot_be_enabled_by_env(tmp_path):
    env = {"HIPPARCHUS_JOBS_DB": str(tmp_path / "e.db"),
           "HIPPARCHUS_JOBS_ALLOW": "m0_redesign_fit_only,benchmark_linking,injection_recovery"}
    r = api_jobs.router_from_env(env)
    app = FastAPI()
    app.include_router(r)
    c = TestClient(app)
    for n in ("m0_redesign_fit_only", "benchmark_linking", "injection_recovery"):
        assert post(c, name=n).status_code == 403
    assert c.get("/api/jobs").json()["policy"]["allowed_job_names"] == []


def test_router_absent_without_env_and_no_runner_by_default(tmp_path):
    assert api_jobs.router_from_env({}) is None
    s = JobsSettings.from_env({"HIPPARCHUS_JOBS_DB": str(tmp_path / "x.db")})
    assert s.allow == frozenset() and s.run_in_process is False and s.max_workers == 1
    assert s.input_root != Path(__file__).resolve().parents[2]            # not the repository


def test_worker_and_memory_limits_are_clamped(tmp_path):
    s = JobsSettings.from_env({"HIPPARCHUS_JOBS_DB": str(tmp_path / "x.db"), "HIPPARCHUS_JOBS_WORKERS": "99",
                               "HIPPARCHUS_JOBS_MEMORY_MB": "abc", "HIPPARCHUS_JOBS_TIMEOUT_S": "0"})
    assert s.max_workers == 4 and s.memory_limit_mb == 2048 and s.default_timeout_s == 1
    svc = JobService(s)
    assert svc.runner.max_workers == 4 and svc.runner.memory_limit_bytes == 2048 * 1024 * 1024


# ---------- public mode ----------

def test_public_mode_refuses_mount_unless_readonly_flag(tmp_path):
    base = {"HIPPARCHUS_JOBS_DB": str(tmp_path / "p.db"), "HIPPARCHUS_PUBLIC": "1", "HIPPARCHUS_JOBS_ALLOW": "selftest"}
    with pytest.raises(RuntimeError, match="refused in public mode"):
        api_jobs.router_from_env(base)
    # ADAPTED (snapshot strict by default): the public database must be a published, verified snapshot.
    jobs.JobStore(tmp_path / "live" / "p.db")
    snap = publish(tmp_path / "live" / "p.db", tmp_path / "snap", "p.db")
    r = api_jobs.router_from_env({**base, "HIPPARCHUS_JOBS_DB": str(snap), "HIPPARCHUS_JOBS_PUBLIC_READONLY": "1"})
    paths = {(m, rt.path) for rt in r.routes for m in rt.methods}
    assert not any(m == "POST" for m, _ in paths)                                  # write routes do not exist
    assert ("GET", "/api/jobs") in paths


def test_public_guard_rejects_submit_and_cancel_with_405(tmp_path):
    # ADAPTED (snapshot strict by default): mount a published snapshot, not a copy of a live file.
    jobs.JobStore(tmp_path / "live" / "p.db")
    snap = publish(tmp_path / "live" / "p.db", tmp_path / "snap", "p.db")
    env = {"HIPPARCHUS_JOBS_DB": str(snap), "HIPPARCHUS_PUBLIC": "1", "HIPPARCHUS_JOBS_ALLOW": "selftest",
           "HIPPARCHUS_JOBS_PUBLIC_READONLY": "1"}
    app = FastAPI()
    app.include_router(api_jobs.router_from_env(env))
    c = TestClient(PublicGuard(app, GuardSettings(), cache_dir=tmp_path / "cache", manifest_dir=tmp_path / "man"))
    assert c.get("/api/jobs").status_code == 200
    assert c.post("/api/jobs", json={"name": "selftest"}).status_code == 405
    assert c.post("/api/jobs/" + "0" * 64 + "/cancel").status_code == 405


def test_read_only_snapshot_mount_and_reads_do_not_write(tmp_path):
    # ADAPTED: the public database is a verified published snapshot (export), mounted from its own directory. A missing or
    # unverifiable snapshot no longer aborts the application: the jobs API is replaced by a 503 router (tests in
    # test_m5_snapshot.py cover every verification failure).
    snap_dir = tmp_path / "snap"
    db = snap_dir / "snapshot.db"
    env = {"HIPPARCHUS_JOBS_DB": str(db), "HIPPARCHUS_JOBS_PUBLIC_READONLY": "yes",
           "HIPPARCHUS_JOBS_RUNNER": "1", "HIPPARCHUS_JOBS_ALLOW": "selftest"}
    missing = FastAPI()
    missing.include_router(api_jobs.router_from_env(env))
    with TestClient(missing) as c:
        assert c.get("/api/jobs").status_code == 503 and c.get("/api/jobs/" + "0" * 64).status_code == 503
    assert not snap_dir.exists()                                   # the server created nothing
    live = tmp_path / "live" / "snapshot.db"
    writable = jobs.JobStore(live)
    job, _ = writable.submit("selftest")
    publish(live, snap_dir, "snapshot.db")
    before = {p.name: p.read_bytes() for p in snap_dir.iterdir()}
    snap_dir.chmod(0o555)
    try:
        a = FastAPI()
        a.include_router(api_jobs.router_from_env(env))
        with TestClient(a) as c:
            say = c.get(f"/api/jobs/{job.job_id}").json()
            assert say["state"] == "QUEUED" and say["progress"] is None
            assert c.get("/api/jobs").json()["policy"]["read_only"] is True
            assert c.get(f"/api/jobs/{job.job_id}/result").status_code == 403
            assert c.get(f"/api/jobs/{job.job_id}/manifest").status_code == 403
        assert {p.name: p.read_bytes() for p in snap_dir.iterdir()} == before
    finally:
        snap_dir.chmod(0o755)
    with pytest.raises(RuntimeError, match="refused in public mode"):
        api_jobs.router_from_env({"HIPPARCHUS_JOBS_DB": str(db), "HIPPARCHUS_PUBLIC": "true"})
    with pytest.raises(RuntimeError, match="invalid boolean setting"):
        api_jobs.router_from_env({**env, "HIPPARCHUS_JOBS_PUBLIC_READONLY": "mistyped"})
    Path(str(db) + "-wal").write_bytes(b"")                          # a sidecar next to the snapshot: not mounted
    b2 = FastAPI()
    b2.include_router(api_jobs.router_from_env(env))
    with TestClient(b2) as c:
        assert c.get("/api/jobs").status_code == 503


def test_serve_mounts_jobs_only_when_opted_in(tmp_path, monkeypatch):
    from hipparchus import serve
    for k in ("HIPPARCHUS_JOBS_DB", "HIPPARCHUS_PUBLIC", "HIPPARCHUS_JOBS_PUBLIC_READONLY"):
        monkeypatch.delenv(k, raising=False)
    try:
        importlib.reload(serve)
        assert TestClient(serve.app).get("/api/jobs").status_code == 404           # no behaviour change without the variable
        assert TestClient(serve.app).get("/api/health").status_code == 200
        monkeypatch.setenv("HIPPARCHUS_JOBS_DB", str(tmp_path / "s.db"))
        importlib.reload(serve)
        assert TestClient(serve.app).get("/api/jobs").status_code == 200
        monkeypatch.setenv("HIPPARCHUS_PUBLIC", "1")
        with pytest.raises(RuntimeError):
            importlib.reload(serve)
        # ADAPTED (decision SEC.10, option b): public mode no longer mounts the jobs API at all, not even a published read-only
        # snapshot, because the snapshot itself exposed job ids, names, timings and error text to anonymous clients.
        monkeypatch.setenv("HIPPARCHUS_JOBS_DB", str(publish(tmp_path / "s.db", tmp_path / "snap", "s.db")))
        monkeypatch.setenv("HIPPARCHUS_JOBS_PUBLIC_READONLY", "1")
        with pytest.raises(RuntimeError):
            importlib.reload(serve)
    finally:
        for k in ("HIPPARCHUS_JOBS_DB", "HIPPARCHUS_PUBLIC", "HIPPARCHUS_JOBS_PUBLIC_READONLY"):
            monkeypatch.delenv(k, raising=False)
        importlib.reload(serve)


# ---------- concurrency and recovery ----------

def test_lifespan_stops_child_and_restart_claims_retry(tmp_path):
    svc, c = make(tmp_path, run_in_process=True)
    with c:
        jid = post(c, params={"sleep_s": 4}, max_attempts=2).json()["job_id"]
        deadline = time.monotonic() + 8
        while svc.store.get(jid).worker_pid is None:
            assert time.monotonic() < deadline
            time.sleep(0.02)
        t0 = time.monotonic()
    assert time.monotonic() - t0 < 3
    assert svc._thread is None
    job = svc.store.get(jid)
    assert (job.state, job.attempts, job.worker_pid) == (jobs.QUEUED, 0, None)
    assert svc.store.attempt_log(jid)[0]["outcome"] == "shutdown"

    second, c2 = make(tmp_path)
    assert second.run_pending()["succeeded"] == 1
    done = c2.get(f"/api/jobs/{jid}").json()
    assert done["state"] == "SUCCEEDED" and done["attempts"] == 1


def test_default_concurrency_cap_is_one(tmp_path):
    svc, c = make(tmp_path)
    assert svc.s.max_workers == 1
    log = tmp_path / "spans.jsonl"
    for i in range(3):
        assert post(c, name="test_api.span", params={}).status_code == 403          # not allowed until the operator says so
    svc.s.allow = frozenset({"test_api.span"})
    for i in range(3):
        assert post(c, name="test_api.span", params={"s": 0.4, "log": str(log), "i": i}).status_code == 200
    svc.run_pending()
    iv = [json.loads(line) for line in log.read_text().splitlines()]
    assert len(iv) == 3
    peak = max(sum(1 for a, b in iv if a <= t0 < b) for t0, _ in iv)
    assert peak == 1


def test_stale_running_job_is_recovered_by_the_existing_mechanism(tmp_path):
    now = [1000.0]
    svc, c = make(tmp_path, clock=lambda: now[0])
    jid = post(c, params={"value": "again"}, max_attempts=2).json()["job_id"]
    assert svc.store.claim().job_id == jid                          # a runner claimed it and then died
    assert c.get(f"/api/jobs/{jid}").json()["state"] == "RUNNING"
    now[0] += 500
    recovered = svc.store.recover(30)
    assert recovered == [(jid, "QUEUED")]
    st = c.get(f"/api/jobs/{jid}").json()
    assert st["state"] == "QUEUED" and st["attempts"] == 1 and st["exit_status"] is None
    svc.run_pending()
    st = c.get(f"/api/jobs/{jid}").json()
    assert st["state"] == "SUCCEEDED" and st["attempts"] == 2
