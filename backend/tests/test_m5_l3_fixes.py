"""Level-3 review fixes for the M5 job engine (M5 stays IMPLEMENTED_EXPERIMENTAL; this is engineering, not a scientific claim).

One test group per fix: cancel acknowledgement, 415, file modes, scrubbing, manifest outbox, store integrity, column
limiting, the extension-module path, two runners, and input identity. Offline, tmp_path only; protected names appear only as
dummy file names inside tmp_path and are never read for content.
"""

import inspect
import json
import logging
import os
import stat
import sys
import threading
import time

sys.path.insert(0, __import__("os").path.dirname(__file__))
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import api_jobs, jobs, jobs_checkpoint
from hipparchus import manifest as mf
from hipparchus.api_jobs import JobService, JobsSettings
from hipparchus.jobs import JobStore, Runner
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from protected_helper import NAMES

PROP = settings(derandomize=True, database=None, deadline=None, max_examples=60,
                suppress_health_check=[HealthCheck.function_scoped_fixture])


# Job body that sleeps for the requested seconds.
@jobs.register("l3.sleep")
def _sleep(ctx):
    time.sleep(ctx.params["s"])
    return "slept"


# Job body that returns its parameter.
@jobs.register("l3.ok")
def _ok(ctx):
    return {"v": ctx.params.get("v")}


# Build a job service with the given allow-list and settings.
def make(tmp_path, allow=("selftest",), **kw):
    s = JobsSettings(db_path=tmp_path / "jobs.db", input_root=tmp_path / "inputs", allow=frozenset(allow),
                     modules=("hipparchus.jobs_registry", "test_m5_l3_fixes"), **kw)
    svc = JobService(s)
    app = FastAPI()
    app.include_router(api_jobs.build_router(svc))
    return svc, TestClient(app)


# POST a job submission and return the response.
def post(c, name="selftest", **body):
    return c.post("/api/jobs", json={"name": name, **body})


# Write a job row straight into the database, the way an attacker or a careless operator would.
def insert_job(store, job_id, state, *, result="1", attempts=0, job_type="selftest"):
    """A row written straight into the database, the way an attacker or a careless operator would."""
    import sqlite3
    con = sqlite3.connect(store.path)
    con.execute("INSERT INTO jobs(job_id,job_type,params_json,inputs_json,state,attempts,max_attempts,created_at,updated_at,"
                "result_json) VALUES(?,?,?,?,?,?,?,?,?,?)", (job_id, job_type, "{}", "[]", state, attempts, 1, 1.0, 1.0, result))
    con.commit()
    con.close()


# ---------- 1. cancel acknowledgement ----------

def test_cancel_is_not_acknowledged_when_the_result_is_already_stored(tmp_path):
    store = JobStore(tmp_path / "j.db", tmp_path)
    job, _ = store.submit("l3.ok", {"v": 1})
    claimed = store.claim()
    store.set_result(claimed.job_id, claimed.attempt_id, {"v": 1})          # the callable finished, the runner has not reaped it
    assert store.get(job.job_id).state == jobs.RUNNING
    assert store.cancel(job.job_id) is False
    assert store.get(job.job_id, with_result=False).cancel_requested is False   # and nothing was flagged


def test_cancel_route_tells_the_truth_when_the_result_exists(tmp_path):
    svc, c = make(tmp_path)
    jid = post(c, params={"value": "a"}).json()["job_id"]
    job = svc.store.claim()
    svc.store.set_result(jid, job.attempt_id, {"value": "a"})
    body = c.post(f"/api/jobs/{jid}/cancel").json()
    # No runner owns the orphan, so the route settles THIS job from its stored result and reports the real state.
    assert body["cancel_accepted"] is False and body["state"] == "SUCCEEDED"
    assert c.get(f"/api/jobs/{jid}/result").json()["result"]["value"] == "a"
    assert c.get(f"/api/jobs/{jid}").json()["cancel_requested"] is False


def test_cancel_of_a_running_job_without_a_result_is_still_accepted(tmp_path):
    store = JobStore(tmp_path / "j.db", tmp_path)
    job, _ = store.submit("l3.ok", {"v": 2})
    store.claim()
    assert store.cancel(job.job_id) is True


# ---------- 2. 415 ----------

@pytest.mark.parametrize("ctype", ["text/plain", "application/x-www-form-urlencoded", "application/xml",
                                   "application/json; charset=latin-1", "text/json", "application/jsonx"])
def test_unsupported_content_type_is_415_before_the_body_is_parsed(tmp_path, ctype):
    svc, c = make(tmp_path)
    r = c.post("/api/jobs", content=b'{"name":"selftest"}', headers={"content-type": ctype})
    assert r.status_code == 415
    assert svc.store.list() == []


def test_missing_content_type_with_a_body_is_415_and_json_still_works(tmp_path):
    svc, c = make(tmp_path)
    assert c.post("/api/jobs", content=b'{"name":"selftest"}').status_code == 415
    for ok in ("application/json", "Application/JSON; charset=utf-8", 'application/json;charset="UTF-8"'):
        assert c.post("/api/jobs", content=b'{"name":"selftest","params":{"value":"x"}}',
                      headers={"content-type": ok}).status_code == 200


def test_bodyless_posts_need_no_content_type(tmp_path):
    svc, c = make(tmp_path)
    jid = post(c, params={"value": "z"}).json()["job_id"]
    assert c.post(f"/api/jobs/{jid}/cancel").status_code == 200                # no body, no Content-Type
    assert c.post(f"/api/jobs/{jid}/cancel", content=b"x", headers={"content-type": "text/plain"}).status_code == 415


# ---------- 3. file modes ----------

# Permission bits of a file.
def modes(path):
    return stat.S_IMODE(os.stat(path).st_mode)


def test_new_database_log_and_sidecars_are_0600_whatever_the_umask(tmp_path):
    import sqlite3
    old = os.umask(0)                                                          # the loosest umask: only our explicit mode protects
    try:
        store = JobStore(tmp_path / "d" / "jobs.db", tmp_path)
        holder = sqlite3.connect(store.path)                                   # an open reader keeps the WAL sidecars on disk
        holder.execute("BEGIN")
        holder.execute("SELECT count(*) FROM jobs").fetchone()
        try:
            store.submit("l3.ok", {"v": 1})
            Runner(store, ["test_m5_l3_fixes"], max_workers=1).run(until_idle=True)  # writes the log, the manifest, the lock
            sidecars = [Path(str(store.path) + x) for x in ("-wal", "-shm")]
            assert all(x.exists() for x in sidecars)
            assert [modes(x) for x in sidecars] == [0o600, 0o600]
        finally:
            holder.close()
    finally:
        os.umask(old)
    assert modes(store.path) == 0o600
    assert modes(store.work_dir / "jobs.log.jsonl") == 0o600
    assert modes(Path(str(store.path) + ".runner.lock")) == 0o600
    for d in (store.work_dir, store.work_dir / "manifests"):
        assert modes(d) == 0o700, d


def test_new_checkpoint_anchor_and_lock_are_0600(tmp_path):
    old = os.umask(0)
    try:
        store = JobStore(tmp_path / "jobs.db", tmp_path)
        job, _ = store.submit("selftest", {"steps": 2})
        claimed = store.claim()
        cp = store.checkpoint(job.job_id, claimed.attempt_id)
        cp.append({"step": 0})
        cp.append({"step": 1})
    finally:
        os.umask(old)
    assert modes(cp.path) == 0o600 and modes(cp.anchor_path) == 0o600 and modes(cp.lock_path) == 0o600
    assert modes(cp.path.parent) == 0o700


def test_standalone_atomic_write_is_private_and_an_existing_file_keeps_its_mode(tmp_path):
    jobs_checkpoint.atomic_write_bytes(tmp_path / "a", b"x")
    assert modes(tmp_path / "a") == 0o600
    db = tmp_path / "old.db"
    JobStore(db, tmp_path).get("0" * 64)
    os.chmod(db, 0o640)
    JobStore(db, tmp_path)                                                     # reopening never changes an existing file
    assert modes(db) == 0o640


def test_snapshot_stays_0444(tmp_path):
    from m5_snapshot_util import publish
    src = tmp_path / "src.db"
    JobStore(src, tmp_path).submit("l3.ok", {"v": 1})
    out = publish(src, tmp_path / "pub")
    assert modes(out) == 0o444


# ---------- 4. scrubbing ----------

HOME = str(Path.home())


@pytest.mark.parametrize("text, gone", [
    ("PATH=/usr/bin:/opt/secretproject/bin:/srv/private/tools", ["secretproject", "private"]),
    ("see file:///srv/data/secret_run/x.fits now", ["secret_run", "/srv"]),
    ("FILE://fileserver/a/secretshare/b", ["secretshare", "fileserver"]),
    ("copied from D:\\projects\\secretlab\\a.dat", ["secretlab"]),
    ("opened C:/work/secretlab/b.dat", ["secretlab"]),
    ("lost \\\\fileserver\\secretshare\\a.txt end", ["secretshare", "fileserver"]),
    ("cwd /root and /root/work", ["/root"]),
    (f"home {HOME}/x/y", [HOME]),
])
def test_scrub_text_redacts_the_documented_path_forms(text, gone):
    out = mf.scrub_text(text)
    for g in gone:
        assert g not in out, out


def test_scrub_text_keeps_numbers_urls_and_ordinary_text():
    assert mf.scrub_text("n_tokens: 12 max_tokens=4096 token_count: 7.5") == "n_tokens: 12 max_tokens=4096 token_count: 7.5"
    for secret in ("tokens=4829175", "token: 99", "max_token=7", "size_token: 12"):
        assert mf.REDACTED in mf.scrub_text(secret), secret
    assert mf.scrub({"tokens": 4829175, "max_token": 7}) == {"tokens": mf.REDACTED, "max_token": mf.REDACTED}
    assert mf.scrub_text("token=abc12345") == "token=[REDACTED]"
    for keep in ("http://example.org/a/b:80", "12:30:/zz", "ratio 3:2", "the root cause", "/application/x"):
        assert mf.scrub_text(keep) == keep
    assert mf.scrub({"n_tokens": 12, "max_tokens": 1.5, "token": 12, "api_key": "k"}) == \
        {"n_tokens": 12, "max_tokens": 1.5, "token": mf.REDACTED, "api_key": mf.REDACTED}


def test_scrub_keeps_json_structure_and_numbers_exactly():
    doc = {"a": [1, 2.5, -3e-7, True, None, {"b": "x"}], "n_tokens": 12, "sha": "0" * 64, "k": "plain text"}
    assert mf.scrub(doc) == doc
    assert mf.canonical(mf.scrub(doc)) == mf.canonical(doc)


@PROP
@given(st.recursive(st.none() | st.booleans() | st.integers(-10**9, 10**9) | st.floats(allow_nan=False, allow_infinity=False)
                    | st.text(alphabet="abcdef ghijk0123456789-_.", max_size=12),
                    lambda c: st.lists(c, max_size=4) | st.dictionaries(st.sampled_from(["a", "b", "c d", "n_rows"]), c, max_size=4),
                    max_leaves=12))
def test_scrub_of_innocent_data_is_the_identity(doc):
    assert mf.scrub(doc) == doc


def test_absolute_paths_are_redacted_only_when_asked_and_path_lists_are_one_unit():
    assert mf.scrub_text("failed in /opt/a/b/c.py") == "failed in /opt/a/b/c.py"
    assert mf.scrub_text("failed in /opt/a/b/c.py", absolute_paths=True) == "failed in <path>"
    text = "PATH=/usr/bin:/opt/x/y:/data/z/w"
    assert "opt" not in api_jobs._safe_text(text) and "data" not in api_jobs._safe_text(text)
    assert api_jobs._safe_text("see https://example.org/a/b ok") == "see https://example.org/a/b ok"


# ---------- 5. manifest outbox ----------

# Finish a job while the manifest writer fails; `fail` says whether it fails.
def _finish_with_failing_writer(tmp_path, monkeypatch, store, fail):
    real = mf.write_manifest
    state = {"fail": fail}

    # Manifest writer that fails while the flag is set and works afterwards.
    def flaky(path, manifest):
        if state["fail"]:
            raise OSError("disk full (injected)")
        return real(path, manifest)
    monkeypatch.setattr(mf, "write_manifest", flaky)
    return state


def test_outbox_is_retried_inside_a_long_run_loop(tmp_path, monkeypatch):
    """The writer keeps failing until the long job is seen RUNNING, so the retry at the start of run() cannot be the one
    that succeeds: only the periodic retry inside the loop can write the manifest while the job runs."""
    store = JobStore(tmp_path / "j.db", tmp_path)
    first, _ = store.submit("l3.ok", {"v": 1})
    state = _finish_with_failing_writer(tmp_path, monkeypatch, store, fail=True)
    Runner(store, ["test_m5_l3_fixes"], max_workers=1).run(until_idle=True)
    manifest_path = store.work_dir / "manifests" / f"{first.job_id}.json"
    assert store.get(first.job_id, with_result=False).state == jobs.SUCCEEDED
    assert not manifest_path.exists() and first.job_id in store.manifest_alarms()   # still in the outbox
    long_job, _ = store.submit("l3.sleep", {"s": 6})
    runner = Runner(store, ["test_m5_l3_fixes"], max_workers=1, poll_s=0.05)
    runner.manifest_retry_s = 0.2
    t = threading.Thread(target=runner.run, kwargs={"until_idle": True})
    t.start()
    try:
        for _ in range(200):
            if store.get(long_job.job_id, with_result=False).state == jobs.RUNNING:
                break
            time.sleep(0.05)
        assert store.get(long_job.job_id, with_result=False).state == jobs.RUNNING
        time.sleep(0.6)                                   # several failed periodic retries while the job runs
        assert not manifest_path.exists()
        state["fail"] = False                             # the disk is fine again, the job is still running
        for _ in range(100):
            if manifest_path.exists():
                break
            time.sleep(0.05)
        assert manifest_path.exists(), "the outbox was not retried while the long job was running"
        assert store.get(long_job.job_id, with_result=False).state == jobs.RUNNING
    finally:
        store.cancel(long_job.job_id)
        t.join(60)
    assert first.job_id not in store.manifest_alarms()


def test_corrupt_outbox_entry_raises_an_alarm_in_log_and_status(tmp_path, caplog):
    svc, c = make(tmp_path)
    jid = post(c, params={"value": "m"}).json()["job_id"]
    svc.run_pending()
    assert c.get(f"/api/jobs/{jid}").json()["manifest_alarm"] is None
    import sqlite3
    con = sqlite3.connect(svc.store.path)
    con.execute("DELETE FROM pending_job_manifests")
    con.execute("INSERT INTO pending_job_manifests(job_id, manifest_json) VALUES(?, ?)", (jid, "{ not json"))
    con.commit()
    con.close()
    status = c.get(f"/api/jobs/{jid}").json()
    assert status["manifest_alarm"] == "corrupt" and status["state"] == "SUCCEEDED"
    runner = svc.runner
    for _ in range(3):                                                          # repeated retries raise ONE alarm line
        runner._retry_manifests()
    lines = [json.loads(x) for x in (svc.store.work_dir / "jobs.log.jsonl").read_text().splitlines()]
    alarms = [x for x in lines if x["event"] == "manifest_alarm"]
    assert len(alarms) == 1 and alarms[0]["reason"] == "corrupt_pending_manifest" and alarms[0]["job_id"] == jid[:12]
    assert c.get("/api/jobs").json()["jobs"][0]["manifest_alarm"] == "corrupt"


def test_pending_outbox_entry_is_reported_as_pending(tmp_path, monkeypatch):
    svc, c = make(tmp_path)
    _finish_with_failing_writer(tmp_path, monkeypatch, svc.store, fail=True)
    jid = post(c, params={"value": "p"}).json()["job_id"]
    svc.run_pending()
    assert c.get(f"/api/jobs/{jid}").json()["manifest_alarm"] == "pending"
    assert c.get(f"/api/jobs/{jid}/manifest").status_code == 404


# ---------- 6. store integrity, listings, extension path, two runners ----------

def test_hand_inserted_succeeded_row_is_not_served_as_a_result(tmp_path):
    svc, c = make(tmp_path)
    fake = "ab" * 32
    insert_job(svc.store, fake, "SUCCEEDED", result='{"value":"forged"}', attempts=0)
    row = c.get(f"/api/jobs/{fake}").json()
    assert row["state"] == "SUCCEEDED" and row["attempts"] == 0 and row["validated"] is False
    r = c.get(f"/api/jobs/{fake}/result")
    assert r.status_code == 409 and "forged" not in r.text
    # attempts > 0 but no attempt-log row is just as foreign
    fake2 = "cd" * 32
    insert_job(svc.store, fake2, "SUCCEEDED", result='{"value":"forged"}', attempts=1)
    assert c.get(f"/api/jobs/{fake2}/result").status_code == 409
    # a job that really ran is served
    jid = post(c, params={"value": "real"}).json()["job_id"]
    svc.run_pending()
    assert c.get(f"/api/jobs/{jid}/result").json()["result"]["value"] == "real"


def test_manifest_without_a_recorded_digest_is_not_served(tmp_path):
    svc, c = make(tmp_path)
    jid = post(c, params={"value": "m"}).json()["job_id"]
    svc.run_pending()
    assert c.get(f"/api/jobs/{jid}/manifest").status_code == 200
    import sqlite3
    con = sqlite3.connect(svc.store.path)
    con.execute("DELETE FROM job_manifest_digests WHERE job_id=?", (jid,))
    con.commit()
    con.close()
    assert c.get(f"/api/jobs/{jid}/manifest").status_code == 409                # a hand-made manifest has no staged digest


def test_listings_and_attempt_log_name_their_columns(tmp_path):
    store = JobStore(tmp_path / "j.db", tmp_path)
    job, _ = store.submit("l3.ok", {"v": 1})
    Runner(store, ["test_m5_l3_fixes"], max_workers=1).run(until_idle=True)
    statements = []
    real = JobStore._connect

    # Open the database connection with a trace that records every SQL statement.
    def traced(self):
        con = real(self)
        con.set_trace_callback(statements.append)
        return con
    JobStore._connect = traced
    try:
        store.list(with_result=False)
        store.list()
        store.get(job.job_id)
        store.page(None, 10, 0)
        log = store.attempt_log(job.job_id)
    finally:
        JobStore._connect = real
    selects = [x for x in statements if x.lstrip().upper().startswith("SELECT")]
    assert selects and not [x for x in selects if "*" in x.replace("COUNT(*)", "")], selects
    assert set(log[0]) == {"job_id", "attempt", "started_at", "ended_at", "exit_status", "outcome", "error"}
    assert all(j.result is None and j.has_result for j in store.list(with_result=False))
    assert store.list()[0].result == {"v": 1}


def test_attempt_log_ignores_columns_it_does_not_know(tmp_path):
    import sqlite3
    store = JobStore(tmp_path / "j.db", tmp_path)
    job, _ = store.submit("l3.ok", {"v": 1})
    store.claim()
    con = sqlite3.connect(store.path)
    con.execute("ALTER TABLE attempts ADD COLUMN operator_note TEXT")
    con.commit()
    con.close()
    assert "operator_note" not in store.attempt_log(job.job_id)[0]


def test_extension_module_from_the_environment_is_importable_and_submittable(tmp_path, monkeypatch):
    moddir = tmp_path / "ext"
    moddir.mkdir()
    (moddir / "l3_ext_jobs.py").write_text(
        "from hipparchus import jobs, jobs_registry\n"
        "@jobs.register('l3ext.echo')\n"
        "def echo(ctx):\n    return {'echo': ctx.params.get('v')}\n"
        "jobs_registry.declare_job('l3ext.echo', 'EXPERIMENTAL', 'extension test', lambda p: None)\n")
    monkeypatch.syspath_prepend(str(moddir))
    env = {"HIPPARCHUS_JOBS_DB": str(tmp_path / "e.db"), "HIPPARCHUS_JOBS_ALLOW": "l3ext.echo",
           "HIPPARCHUS_JOBS_MODULES": "l3_ext_jobs", "HIPPARCHUS_JOBS_RUNNER": "0"}
    router = api_jobs.router_from_env(env)
    app = FastAPI()
    app.include_router(router)
    c = TestClient(app)
    try:
        r = c.post("/api/jobs", json={"name": "l3ext.echo", "params": {"v": 7}})
        assert r.status_code == 200, r.text                                     # not 403: the module was imported at mount
        assert c.get("/api/jobs").json()["policy"]["allowed_job_names"] == ["l3ext.echo"]
    finally:
        sys.modules.pop("l3_ext_jobs", None)
        jobs._REGISTRY.pop("l3ext.echo", None)
        api_jobs.jobs_registry.CATALOG.pop("l3ext.echo", None)


def test_two_runners_on_one_database_do_not_both_execute(tmp_path):
    """The flock ownership already guards this; we pin it here: the second runner reports busy and executes nothing."""
    store = JobStore(tmp_path / "j.db", tmp_path)
    job, _ = store.submit("l3.sleep", {"s": 1.5})
    first = Runner(store, ["test_m5_l3_fixes"], max_workers=1, poll_s=0.05)
    second = Runner(JobStore(tmp_path / "j.db", tmp_path), ["test_m5_l3_fixes"], max_workers=1, poll_s=0.05)
    t = threading.Thread(target=first.run)
    t.start()
    for _ in range(100):
        if store.get(job.job_id, with_result=False).state == jobs.RUNNING:
            break
        time.sleep(0.05)
    out = second.run(until_idle=True)
    t.join(60)
    assert out.get("busy") is True and out["succeeded"] == 0
    done = store.get(job.job_id)
    assert done.state == jobs.SUCCEEDED and done.attempts == 1 and len(store.attempt_log(job.job_id)) == 1


# ---------- 7. input identity ----------

# Create a file under the input root.
def put(svc, rel, text="data"):
    p = svc.s.input_root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return p


# Real spellings are derived from the local ignored names file; without it only the generic words are tested.
def _variants():
    out = []
    for n in NAMES:
        base = n.replace("_", "").replace("-", "")
        out += [n, base, base.upper(), "x" + n, "my" + n + ".dat", n + ".dat", base + "_x.dat"]
    return out


GENERIC_REFUSED = ["calibration-full.csv", "calibration_full.csv", "hold_out.dat", "PROTECTED_x.dat", "holdout.dat",
                   "myholdout.dat", "preholdout", "testholdout_x.csv", "dataholdout", "MyHoldOut.csv", "xholdout",
                   "calibration_fullset"]


@pytest.mark.parametrize("name", GENERIC_REFUSED + _variants())
def test_protected_looking_names_are_refused_lexically(tmp_path, name):
    svc, c = make(tmp_path)
    put(svc, "plain.dat")
    assert post(c, inputs=[name]).status_code == 422
    assert post(c, inputs=["plain.dat"]).status_code == 200


def test_hard_link_to_a_protected_named_file_is_refused_by_identity(tmp_path):
    svc, c = make(tmp_path)
    secret = put(svc, "PROTECTED_dummy.dat", "dummy bytes")
    os.link(secret, svc.s.input_root / "innocent.dat")
    assert os.stat(secret).st_nlink == 2
    assert post(c, inputs=["innocent.dat"]).status_code == 404
    assert svc.store.list() == []


def test_directory_symlink_cannot_launder_a_protected_name(tmp_path):
    svc, c = make(tmp_path)
    put(svc, "holdout_dir/x.dat")
    (svc.s.input_root / "plain").symlink_to(svc.s.input_root / "holdout_dir")
    assert post(c, inputs=["plain/x.dat"]).status_code == 404


def test_missing_and_refused_inputs_have_the_same_answer(tmp_path):
    svc, c = make(tmp_path)
    secret = put(svc, "PROTECTED_dummy.dat")
    os.link(secret, svc.s.input_root / "linked.dat")
    (svc.s.input_root / "ln.dat").symlink_to(secret)
    put(svc, "ok.dat")
    answers = {name: post(c, inputs=[name]) for name in ("missing.dat", "linked.dat", "ln.dat", "sub/none.dat")}
    assert {r.status_code for r in answers.values()} == {404}
    assert len({r.text for r in answers.values()}) == 1
    assert post(c, inputs=["ok.dat"]).status_code == 200


def test_allowlisted_subdirectories_are_enforced_on_the_resolved_path(tmp_path):
    svc, c = make(tmp_path, input_subdirs=("allowed",))
    put(svc, "allowed/a.dat")
    put(svc, "elsewhere/b.dat")
    (svc.s.input_root / "allowed" / "out").symlink_to(svc.s.input_root / "elsewhere")        # a symlink out of the allowlist
    assert post(c, inputs=["allowed/a.dat"]).status_code == 200
    assert post(c, inputs=["elsewhere/b.dat"]).status_code == 404
    assert post(c, inputs=["allowed/out/b.dat"]).status_code == 404


def test_default_has_no_subdirectory_requirement_and_env_is_validated(tmp_path):
    assert JobsSettings.from_env({"HIPPARCHUS_JOBS_DB": str(tmp_path / "a.db")}).input_subdirs == ()
    ok = JobsSettings.from_env({"HIPPARCHUS_JOBS_DB": str(tmp_path / "a.db"), "HIPPARCHUS_JOBS_INPUT_SUBDIRS": "a, b/c"})
    assert ok.input_subdirs == ("a", "b/c")
    for bad in ("../x", "/abs", "a//b"):
        with pytest.raises(RuntimeError):
            JobsSettings.from_env({"HIPPARCHUS_JOBS_DB": str(tmp_path / "a.db"), "HIPPARCHUS_JOBS_INPUT_SUBDIRS": bad})


def test_store_submit_applies_the_policy_right_before_hashing(tmp_path):
    root = tmp_path / "in"
    root.mkdir()
    (root / "PROTECTED_d.dat").write_text("x")
    os.link(root / "PROTECTED_d.dat", root / "alias.dat")
    store = JobStore(tmp_path / "j.db", root)
    policy = jobs.InputPolicy(protected=api_jobs._PROTECTED)
    with pytest.raises(jobs.InputRefused) as exc:
        store.submit("l3.ok", {}, ["alias.dat"], input_policy=policy)
    assert exc.value.kind == "hard_link"
    assert store.list() == []
    job, created = store.submit("l3.ok", {}, ["alias.dat"])                    # the operator path stays unrestricted
    assert created


def test_post_routes_are_plain_sync_handlers(tmp_path):
    # FastAPI runs sync handlers in its thread pool; this only pins that no POST handler became a coroutine.
    svc, c = make(tmp_path)
    post_routes = [r for r in api_jobs.build_router(svc).routes if "POST" in getattr(r, "methods", ())]
    assert post_routes and not [r for r in post_routes if inspect.iscoroutinefunction(r.endpoint)]


def test_refusal_reason_goes_to_the_operator_log_without_the_path(tmp_path, caplog):
    svc, c = make(tmp_path)
    secret = put(svc, "PROTECTED_dummy.dat")
    os.link(secret, svc.s.input_root / "innocent.dat")
    with caplog.at_level(logging.INFO, logger="hipparchus.jobs"):
        post(c, inputs=["innocent.dat"])
    assert "hard_link" in caplog.text and "innocent" not in caplog.text


@pytest.mark.parametrize("name", ["threshold_output.csv", "household_out.csv", "img_9" + "348.fits", "img_9" + "3481.fits", "png9" + "3_48.png",
                                  "avgd.5000.csv", "bgd-5" + "0pct.csv", "sigd500.dat", "calibration-fullwell.fits"])
def test_ordinary_names_that_only_look_similar_are_accepted(tmp_path, name):
    svc, c = make(tmp_path)
    put(svc, name)
    assert post(c, inputs=[name]).status_code == 200


def test_unreadable_or_vanished_input_is_the_uniform_404_not_a_500(tmp_path, monkeypatch):
    svc, c = make(tmp_path)
    secret = put(svc, "locked.dat")
    if os.geteuid() == 0:
        pytest.skip("root can read a chmod 000 file, so the unreadable case cannot be built")
    os.chmod(secret, 0)
    try:
        r = post(c, inputs=["locked.dat"])
    finally:
        os.chmod(secret, 0o600)
    assert r.status_code == 404 and r.text == post(c, inputs=["nope.dat"]).text


def test_input_swapped_for_a_symlink_between_check_and_open_is_refused(tmp_path, monkeypatch):
    svc, c = make(tmp_path)
    ok = put(svc, "ok.dat")
    other = put(svc, "other.dat", "different")
    real_open = os.open
    swapped = []

    # Open that replaces the checked file by a symlink just before it is opened.
    def swap_then_open(path, flags, *a, **k):
        if Path(path) == ok.resolve() and not swapped:
            swapped.append(1)
            ok.unlink()
            ok.symlink_to(other)                                              # the name now points elsewhere
        return real_open(path, flags, *a, **k)
    monkeypatch.setattr(jobs.os, "open", swap_then_open)
    r = post(c, inputs=["ok.dat"])
    assert swapped and r.status_code == 404 and svc.store.list() == []


def test_input_removed_in_the_window_is_a_404(tmp_path, monkeypatch):
    svc, c = make(tmp_path)
    ok = put(svc, "ok.dat")
    real_open = os.open

    # Open that removes the checked file just before it is opened.
    def vanish_then_open(path, flags, *a, **k):
        if Path(path) == ok.resolve():
            ok.unlink()
        return real_open(path, flags, *a, **k)
    monkeypatch.setattr(jobs.os, "open", vanish_then_open)
    assert post(c, inputs=["ok.dat"]).status_code == 404


def test_hash_comes_from_the_checked_descriptor(tmp_path):
    svc, c = make(tmp_path)
    put(svc, "d.dat", "hello")
    jid = post(c, inputs=["d.dat"]).json()["job_id"]
    import hashlib
    assert svc.store.get(jid).inputs[0] == {"path": "d.dat", "sha256": hashlib.sha256(b"hello").hexdigest(), "size_bytes": 5}


def test_refusal_is_logged_at_warning(tmp_path, caplog):
    svc, c = make(tmp_path)
    with caplog.at_level(logging.WARNING, logger="hipparchus.jobs"):
        post(c, inputs=["missing.dat"])
    assert "missing" in caplog.text


# ---------- cancel: re-read before settling ----------

def test_cancel_settles_a_result_stored_while_the_request_was_in_flight(tmp_path, monkeypatch):
    svc, c = make(tmp_path)
    jid = post(c, params={"value": "w"}).json()["job_id"]
    claimed = svc.store.claim()                                                # RUNNING, no result yet when the route reads it
    real = svc.store.cancel

    # Store the job result while the cancel request is still in flight.
    def late_result(job_id):
        svc.store.set_result(job_id, claimed.attempt_id, {"value": "w"})      # the callable finishes right now
        return real(job_id)
    monkeypatch.setattr(svc.store, "cancel", late_result)
    body = c.post(f"/api/jobs/{jid}/cancel").json()
    assert body["cancel_accepted"] is False and body["state"] == "SUCCEEDED"


# ---------- outbox: status beyond the first page, conflicts, paging ----------

# Stage `n` pending manifest entries directly in the database.
def _stage_many(store, n):
    import sqlite3
    con = sqlite3.connect(store.path)
    ids = []
    for i in range(n):
        jid = f"{i:064x}"
        con.execute("INSERT INTO jobs(job_id,job_type,params_json,inputs_json,state,attempts,max_attempts,created_at,updated_at,"
                    "result_json) VALUES(?,?,?,?,?,?,?,?,?,?)", (jid, "l3.ok", "{}", "[]", "FAILED", 1, 1, 1.0, 1.0, None))
        con.execute("INSERT INTO job_manifest_digests(job_id,sha256) VALUES(?,?)", (jid, "0" * 64))
        con.execute("INSERT INTO pending_job_manifests(job_id,manifest_json) VALUES(?,?)", (jid, "{ broken"))
        ids.append(jid)
    con.commit()
    con.close()
    return ids


def test_status_of_a_job_beyond_the_first_fifty_outbox_entries_still_shows_its_alarm(tmp_path):
    svc, c = make(tmp_path)
    ids = _stage_many(svc.store, 60)
    last = ids[-1]
    assert c.get(f"/api/jobs/{last}").json()["manifest_alarm"] == "corrupt"
    runner = svc.runner
    runner._retry_manifests()                                                  # pages through all 60, one alarm line each
    lines = [json.loads(x) for x in (svc.store.work_dir / "jobs.log.jsonl").read_text().splitlines()]
    assert len([x for x in lines if x["event"] == "manifest_alarm"]) == 60


def test_a_manifest_conflict_is_reported_as_corrupt(tmp_path):
    svc, c = make(tmp_path)
    jid = post(c, params={"value": "m"}).json()["job_id"]
    svc.run_pending()
    path = svc.store.work_dir / "manifests" / f"{jid}.json"
    good = json.loads(path.read_text())
    import sqlite3
    con = sqlite3.connect(svc.store.path)
    con.execute("INSERT OR REPLACE INTO pending_job_manifests(job_id,manifest_json) VALUES(?,?)", (jid, mf.canonical(good)))
    con.commit()
    con.close()
    assert c.get(f"/api/jobs/{jid}").json()["manifest_alarm"] == "pending"      # the file IS the staged record: a retry clears it
    other = json.loads(json.dumps(good))
    other["parameters"] = {"different": 1}
    other["content_id"] = mf.content_id(other)
    other["record_sha256"] = mf.record_digest(other)
    con = sqlite3.connect(svc.store.path)
    con.execute("UPDATE job_manifest_digests SET sha256=? WHERE job_id=?", (other["record_sha256"], jid))
    con.execute("UPDATE pending_job_manifests SET manifest_json=? WHERE job_id=?", (mf.canonical(other), jid))
    con.commit()
    con.close()
    assert mf.parse_manifest(mf.canonical(other).encode())                      # intact in itself, but it conflicts with the file
    assert c.get(f"/api/jobs/{jid}").json()["manifest_alarm"] == "corrupt"
    svc.runner._retry_manifests()
    assert json.loads(path.read_text())["parameters"] == good["parameters"]    # the file was not overwritten


# ---------- manifests written before the wider scrub ----------

import re as _re

_OLD_HOME_GENERIC = _re.compile(r"(?:/home|/Users)/[^/\s\"'\\:]+|[A-Za-z]:\\Users\\[^\\\s\"']+")


# Scrub function as it was in the code before the path rules changed.
def _old_scrub_text(text):      # copied from the base code (manifest.scrub_text before the path rules)
    home = str(Path.home())
    if len(home) > 1:
        text = text.replace(home, "~")
    text = _OLD_HOME_GENERIC.sub("~", text)
    text = mf._URL_USERINFO.sub(f"{mf.REDACTED}@", text)
    text = mf._BEARER.sub(lambda m: f"{m.group(1)} {mf.REDACTED}", text)
    text = mf._ASSIGNED.sub(lambda m: f"{m.group(1)}{m.group(2)}{mf.REDACTED}", text)
    return mf._SECRET_VALUE.sub(mf.REDACTED, text)


# Old structure-walking scrub, kept to build manifests the old way.
def _old_scrub(x):              # copied from the base code (manifest.scrub)
    x = mf.jsonable(x)
    if isinstance(x, str):
        return _old_scrub_text(x)
    if isinstance(x, dict):
        return {_old_scrub_text(k): (mf.REDACTED if mf._SECRET_KEY.search(k) else _old_scrub(v)) for k, v in x.items()}
    if isinstance(x, list):
        return [_old_scrub(v) for v in x]
    return x


OLD_FORMS = {"count": {"n_tokens": 12}, "fileurl": {"a": "file:///srv/data/x.fits"}, "drive": {"a": "D:\\data\\x.dat"},
             "pathlist": {"a": "/usr/bin:/opt/p/q"}, "root": {"a": "/root/work"}, "unc": {"a": "\\\\host\\share\\f"}}


# Job body that always fails.
@jobs.register("l3.fail")
def _fail(ctx):
    raise RuntimeError("planned")


@pytest.mark.parametrize("form", sorted(OLD_FORMS))
def test_a_manifest_written_by_the_old_scrub_still_verifies(tmp_path, monkeypatch, form):
    params = OLD_FORMS[form]
    assert _old_scrub(params) != mf.scrub(params), "the form must differ between the two rule sets"
    svc, c = make(tmp_path)
    job, _ = svc.store.submit("l3.ok", params)
    with monkeypatch.context() as m:
        m.setattr(mf, "scrub", _old_scrub)                                     # the manifest is built by the OLD rules
        Runner(svc.store, ["test_m5_l3_fixes"], max_workers=1).run(until_idle=True)
    saved = json.loads((svc.store.work_dir / "manifests" / f"{job.job_id}.json").read_text())
    assert saved["parameters"] == _old_scrub(params)
    assert c.get(f"/api/jobs/{job.job_id}/manifest").status_code == 200       # not 409


def test_retry_replaces_an_old_scrub_manifest_without_a_conflict(tmp_path, monkeypatch):
    params = {"a": "file:///srv/data/x.fits", "n_tokens": 3}
    svc, c = make(tmp_path)
    job, _ = svc.store.submit("l3.fail", params, max_attempts=1)
    with monkeypatch.context() as m:
        m.setattr(mf, "scrub", _old_scrub)
        Runner(svc.store, ["test_m5_l3_fixes"], max_workers=1).run(until_idle=True)
    assert svc.store.retry(job.job_id)
    real = mf.write_manifest
    state = {"fail": True}

    # Manifest writer that fails while the flag is set and works afterwards.
    def flaky(path, manifest):
        if state["fail"]:
            raise OSError("disk full (injected)")
        return real(path, manifest)
    monkeypatch.setattr(mf, "write_manifest", flaky)
    runner = Runner(svc.store, ["test_m5_l3_fixes"], max_workers=1)
    runner.run(until_idle=True)                                                # attempt 2 ends, its manifest stays in the outbox
    assert svc.store.manifest_alarms([job.job_id]) == {job.job_id: "pending"}
    state["fail"] = False
    runner._retry_manifests()
    assert svc.store.manifest_alarms([job.job_id]) == {} and not runner._alarmed
    assert c.get(f"/api/jobs/{job.job_id}/manifest").status_code == 200


def test_a_database_error_in_the_periodic_outbox_retry_does_not_abort_the_loop(tmp_path, monkeypatch):
    import sqlite3
    store = JobStore(tmp_path / "j.db", tmp_path)
    job, _ = store.submit("l3.sleep", {"s": 1.5})
    runner = Runner(store, ["test_m5_l3_fixes"], max_workers=1, poll_s=0.05)
    runner.manifest_retry_s = 0.1
    calls = []

    # Page query that always reports a locked database.
    def locked(after, limit=50):
        calls.append(1)
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(store, "pending_manifest_page", locked)
    out = runner.run(until_idle=True)
    assert len(calls) >= 2 and out["succeeded"] == 1                          # retried again and again, the job still finished
    lines = [json.loads(x) for x in (store.work_dir / "jobs.log.jsonl").read_text().splitlines()]
    assert any(x["event"] == "manifest_retry_failed" for x in lines)
