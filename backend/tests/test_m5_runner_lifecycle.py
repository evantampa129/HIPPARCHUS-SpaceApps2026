"""A REAL web-runner lifecycle test: a job longer than the old 60 s window must finish under the in-process runner.

Slow (about 70 s of wall time, almost no CPU), so it only runs when HIPPARCHUS_SLOW_TESTS=1:
    HIPPARCHUS_SLOW_TESTS=1 .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_m5_runner_lifecycle.py

It uses the real code path of the web process: submit over HTTP -> ensure_runner() -> the runner thread ->
Runner.run -> a spawned child. Before the H1 correction the runner stopped every child at the 60 s window and the
job ended FAILED ("stale heartbeat: the runner was lost"). The job type is registered here for the test only;
nothing scientific is involved.
"""

import os
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import api_jobs, jobs, jobs_registry
from hipparchus.api_jobs import JobService, JobsSettings

pytestmark = pytest.mark.skipif(os.environ.get("HIPPARCHUS_SLOW_TESTS") != "1",
                                reason="slow lifecycle test: set HIPPARCHUS_SLOW_TESTS=1")


# Accept only the parameter "s".
def _validate(p):
    if set(p) - {"s"}:
        raise ValueError("unknown parameter")


# Job body that sleeps for the requested seconds.
@jobs.register("test_lifecycle.sleep")
def _sleep(ctx):
    time.sleep(float(ctx.params["s"]))
    return {"slept": ctx.params["s"]}


jobs_registry.declare_job("test_lifecycle.sleep", "INFRASTRUCTURE_TEST", "lifecycle test only", _validate)


# Poll the job until it reaches the wanted state or the time runs out.
def _wait(c, jid, until, timeout):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        st = c.get(f"/api/jobs/{jid}").json()
        if st["state"] in until:
            return st
        time.sleep(1.0)
    return c.get(f"/api/jobs/{jid}").json()


def test_a_job_longer_than_the_old_60s_window_succeeds_in_one_attempt(tmp_path):
    s = JobsSettings(db_path=tmp_path / "jobs.db", input_root=tmp_path / "inputs",
                     allow=frozenset({"test_lifecycle.sleep"}), run_in_process=True, default_timeout_s=200.0,
                     modules=("hipparchus.jobs_registry", "test_m5_runner_lifecycle"))
    svc = JobService(s)
    app = FastAPI()
    app.include_router(api_jobs.build_router(svc))
    c = TestClient(app)
    r = c.post("/api/jobs", json={"name": "test_lifecycle.sleep", "params": {"s": 68}, "timeout_s": 150, "max_attempts": 1})
    assert r.status_code == 200, r.text
    jid = r.json()["job_id"]
    t0 = time.monotonic()
    st = _wait(c, jid, {"SUCCEEDED", "FAILED", "CANCELLED"}, timeout=140)
    elapsed = time.monotonic() - t0
    assert st["state"] == "SUCCEEDED", st
    assert st["attempts"] == 1 and st["exit_status"] == 0
    assert elapsed > 62                                    # it really outlived the old window
    assert c.get(f"/api/jobs/{jid}/result").json()["result"] == {"slept": 68}
    assert st["validated"] is False and st["is_discovery"] is False   # a finished job is not a validated result
