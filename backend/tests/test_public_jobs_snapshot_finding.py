"""SEC.10 (resolved): the read-only jobs snapshot used to be mounted in public mode when the operator set HIPPARCHUS_JOBS_DB and
HIPPARCHUS_JOBS_PUBLIC_READONLY=1, and then ANY anonymous client could list operator job metadata. serve.py now refuses that at import.

Each scenario runs in its own interpreter (the mode is read when serve is imported) under the fail-closed network guard. Temporary files only."""

import json
import os
import subprocess
import sys
from pathlib import Path

from hipparchus import jobs
from m5_snapshot_util import publish

BACKEND = Path(__file__).resolve().parents[1]
# Script run in a child interpreter: imports the app in public mode and prints what the jobs routes return.
SCRIPT = r'''
import json, os, sys, tempfile
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/tests"]
tmp = Path = __import__("pathlib").Path(tempfile.mkdtemp(prefix="jobs-finding-"))
os.environ.update(HIPPARCHUS_CACHE_DIR=str(tmp / "c"), HIPPARCHUS_RUNTIME_MANIFEST_DIR=str(tmp / "m"))
os.environ.update(json.loads(sys.argv[2]))
import network_guard as G
G.install()
from fastapi.testclient import TestClient
from hipparchus import serve
c = TestClient(serve.app, raise_server_exceptions=False)
out = {"type": type(serve.app).__name__}
r = c.get("/api/jobs"); out["list"] = [r.status_code, r.json()]
jid = (r.json().get("jobs") or [{}])[0].get("job_id") if r.status_code == 200 else None
if jid:
    out["one"] = [c.get("/api/jobs/" + jid).status_code, c.get("/api/jobs/" + jid + "/result").status_code, c.get("/api/jobs/" + jid + "/manifest").status_code]
out["post"] = c.post("/api/jobs", json={"name": "selftest"}).status_code
out["attempts"] = len(G.ATTEMPTS)
print("RESULT" + json.dumps(out))
'''


# Run the script in a fresh interpreter with the given environment and return its JSON result.
def run(env):
    site = Path(__import__("fastapi").__file__).resolve().parents[1]
    e = {"PATH": os.environ["PATH"], "HOME": "/tmp", "PYTHONPATH": f"{BACKEND}:{site}", "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([sys.executable, "-S", "-c", SCRIPT, str(BACKEND), json.dumps(env)], capture_output=True, text=True, env=e, cwd=str(BACKEND), timeout=180)
    line = next((l for l in r.stdout.splitlines() if l.startswith("RESULT")), None)
    assert line, r.stdout[-600:] + r.stderr[-1500:]
    return json.loads(line[6:])


# Publish a read-only snapshot of a jobs database that holds one operator-only job.
def snapshot(tmp_path):
    store = jobs.JobStore(tmp_path / "live" / "j.db")
    store.submit("selftest", {"note": "operator-only parameter"})
    return publish(tmp_path / "live" / "j.db", tmp_path / "snap", "j.db")


def test_public_modes_refuse_the_jobs_snapshot_at_import(tmp_path):
    """SEC.10 decision: the anonymous snapshot (reproduced on the previous tree: GET /api/jobs 200 with ids, names, timings, errors, policy) is refused."""
    snap = snapshot(tmp_path)
    site = Path(__import__("fastapi").__file__).resolve().parents[1]
    for extra in ({}, {"HIPPARCHUS_PUBLIC_LIVE": "1"}):
        e = {"PATH": os.environ["PATH"], "HOME": "/tmp", "PYTHONPATH": f"{BACKEND}:{site}", "PYTHONDONTWRITEBYTECODE": "1", "HIPPARCHUS_PUBLIC": "1",
             "HIPPARCHUS_TRUSTED_PROXY_HOPS": "0", "HIPPARCHUS_JOBS_DB": str(snap), "HIPPARCHUS_JOBS_PUBLIC_READONLY": "1", "HIPPARCHUS_JOBS_ALLOW": "selftest",
             "HIPPARCHUS_CACHE_DIR": str(tmp_path / "c"), "HIPPARCHUS_RUNTIME_MANIFEST_DIR": str(tmp_path / "m"), **extra}
        r = subprocess.run([sys.executable, "-S", "-c", "import hipparchus.serve"], capture_output=True, text=True, env=e, cwd=str(BACKEND), timeout=120)
        assert r.returncode != 0 and "refused in public mode" in r.stderr and "expose job metadata" in r.stderr, extra


def test_without_the_read_only_switch_public_mode_refuses_the_jobs_database_at_import(tmp_path):
    snap = snapshot(tmp_path)
    site = Path(__import__("fastapi").__file__).resolve().parents[1]
    e = {"PATH": os.environ["PATH"], "HOME": "/tmp", "PYTHONPATH": f"{BACKEND}:{site}", "PYTHONDONTWRITEBYTECODE": "1", "HIPPARCHUS_PUBLIC": "1",
         "HIPPARCHUS_JOBS_DB": str(snap), "HIPPARCHUS_CACHE_DIR": str(tmp_path / "c"), "HIPPARCHUS_RUNTIME_MANIFEST_DIR": str(tmp_path / "m")}
    r = subprocess.run([sys.executable, "-S", "-c", "import hipparchus.serve"], capture_output=True, text=True, env=e, cwd=str(BACKEND), timeout=120)
    assert r.returncode != 0 and "refused in public mode" in r.stderr


def test_default_public_mode_does_not_mount_the_jobs_api_at_all(tmp_path):
    r = run({"HIPPARCHUS_PUBLIC": "1", "HIPPARCHUS_TRUSTED_PROXY_HOPS": "0"})
    assert r["list"][0] == 404 and r["post"] == 405
