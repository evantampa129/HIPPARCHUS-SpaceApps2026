"""SEC.10: a public server shows no job metadata to anonymous clients, whatever the route spelling, and never touches the network.

The mode is read when serve is imported, so each scenario runs in its own interpreter under the fail-closed network guard. A real jobs snapshot
with a recognisable job name sits on disk (NOT in the environment) so that any route that leaked it would be caught. Temporary files only."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from hipparchus import jobs
from m5_snapshot_util import publish

BACKEND = Path(__file__).resolve().parents[1]
# Script run in a child interpreter: calls many spellings of the jobs routes in public mode and prints what each returns.
SCRIPT = r'''
import json, os, re, sys, tempfile
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/tests"]
tmp = __import__("pathlib").Path(tempfile.mkdtemp(prefix="sec10-"))
os.environ.update(HIPPARCHUS_CACHE_DIR=str(tmp / "c"), HIPPARCHUS_RUNTIME_MANIFEST_DIR=str(tmp / "m"))
os.environ.update(json.loads(sys.argv[2]))
import network_guard as G
G.install()
from fastapi.testclient import TestClient
from hipparchus import serve
secrets = json.loads(sys.argv[3])

def templates(app, prefix=""):
    out = []
    for r in getattr(app, "routes", []):
        path = prefix + getattr(r, "path", "")
        inner = getattr(r, "app", None)
        if hasattr(r, "methods"):
            out.append((path, sorted(r.methods)))
        elif inner is not None and hasattr(inner, "routes"):
            out += templates(inner, path)
    return out

inner = serve.app
while not hasattr(inner, "routes"):
    inner = inner.app
tpl = templates(inner)
jid = secrets["job_id"]
c = TestClient(serve.app, raise_server_exceptions=False)
paths = set()
for path, methods in tpl:
    for fill in (jid, "x", "0" * 64, "..", "%2e%2e"):
        paths.add(re.sub(r"\{[^}]+\}", fill, path))
ODD = ["/api/jobs", "/api/jobs/", "/api/jobs//", f"/api/jobs/{jid}", f"/api/jobs/{jid}/", f"/api/jobs/{jid}/result", f"/api/jobs/{jid}/manifest",
       f"/api/jobs/{jid}/progress", f"/api/jobs/{jid}/cancel", f"/api/jobs/{jid.upper()}", "/api//jobs", "/api/./jobs", "/api/x/../jobs", "/api/%6aobs",
       "/api/jobs%2f", "/api/jobs%00", "/api/jobs;x=1", "/api/jobs?limit=1000&state=SUCCEEDED", "/API/JOBS", "/api/Jobs", "//api/jobs", "/jobs",
       "/api/jobs.json", "/api/jobs/..%2f..%2fhealth", f"/api/jobs/{jid}%00", "/api/jobs/%2e%2e/jobs", "/api/job", "/api/jobs/snapshot", "/api/jobs/policy",
       "/openapi.json", "/docs", "/redoc", "/api/openapi.json", "/api/docs"]
bad, seen, codes = [], 0, {}
for method in ("GET", "HEAD", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"):
    for p in sorted(paths | set(ODD)):
        try:
            r = c.request(method, p, headers={"x-forwarded-for": "198.51.100.%d" % (seen % 250 + 1)}, json={"name": secrets["name"]} if method in ("POST", "PUT", "PATCH") else None)
        except Exception as e:                       # a refused request (e.g. a bad path) is not a leak
            continue
        seen += 1
        codes[r.status_code] = codes.get(r.status_code, 0) + 1
        blob = r.text + json.dumps(dict(r.headers))
        # A 422 may echo the identifier the CLIENT sent in the path; that is its own input, not a disclosure, so we look for it only when it was not sent.
        if any(s in blob for k, s in secrets.items() if not (k == "job_id" and s.lower() in (p + json.dumps(dict(r.request.headers))).lower())):
            bad.append([method, p, r.status_code, "secret in response"])
        if p.lower().startswith("/api/jobs") and r.status_code == 200 and method != "OPTIONS":
            bad.append([method, p, r.status_code, "200 on a jobs path"])
print("RESULT" + json.dumps({"type": type(serve.app).__name__, "n_templates": len(tpl), "n_requests": seen, "bad": bad[:10], "codes": codes, "attempts": list(G.ATTEMPTS),
                             "jobs_templates": [t for t in tpl if "/jobs" in t[0]]}))
'''


# Environment for a child interpreter: the backend on the path and cache folders inside the temporary path.
def _env(tmp_path, extra):
    site = Path(__import__("fastapi").__file__).resolve().parents[1]
    return {"PATH": os.environ["PATH"], "HOME": "/tmp", "PYTHONPATH": f"{BACKEND}:{site}", "PYTHONDONTWRITEBYTECODE": "1",
            "HIPPARCHUS_CACHE_DIR": str(tmp_path / "c"), "HIPPARCHUS_RUNTIME_MANIFEST_DIR": str(tmp_path / "m"), **extra}


# Put a real jobs snapshot with a recognisable job name on disk and return its details.
@pytest.fixture
def planted(tmp_path):
    store = jobs.JobStore(tmp_path / "live" / "j.db")
    job, _created = store.submit("secretjobname_sec10", {"note": "operator-only parameter"})
    jid = job.job_id
    snap = publish(tmp_path / "live" / "j.db", tmp_path / "snap", "j.db")
    return {"job_id": jid, "name": "secretjobname_sec10", "param": "operator-only parameter"}, snap


@pytest.mark.parametrize("mode", [
    {"HIPPARCHUS_PUBLIC": "1", "HIPPARCHUS_TRUSTED_PROXY_HOPS": "0"},
    {"HIPPARCHUS_PUBLIC": "1", "HIPPARCHUS_TRUSTED_PROXY_HOPS": "0", "HIPPARCHUS_JOBS_PUBLIC_READONLY": "1", "HIPPARCHUS_JOBS_ALLOW": "secretjobname_sec10"},
], ids=["stored-only", "stored-only-with-readonly-switch-but-no-db"])
def test_public_routes_reveal_no_job_metadata_and_make_no_network_attempt(tmp_path, planted, mode):
    secrets, _snap = planted
    r = subprocess.run([sys.executable, "-S", "-c", SCRIPT, str(BACKEND), json.dumps(mode), json.dumps(secrets)], capture_output=True, text=True,
                       env=_env(tmp_path, {"HIPPARCHUS_RATE_OTHER": "1000000/60", "HIPPARCHUS_RATE_ANALYZE": "1000000/60", "HIPPARCHUS_RATE_SEARCH": "1000000/60"}), cwd=str(BACKEND), timeout=600)
    line = next((x for x in r.stdout.splitlines() if x.startswith("RESULT")), None)
    assert line, r.stdout[-500:] + r.stderr[-1500:]
    out = json.loads(line[6:])
    assert out["type"] == "PublicGuard" and out["n_templates"] >= 12 and out["n_requests"] > 300 and out["codes"].get("429", 0) == 0
    assert out["bad"] == [] and out["attempts"] == []
    assert out["jobs_templates"] == []                         # no route template of the jobs API exists on a public server


@pytest.mark.parametrize("extra", [{}, {"HIPPARCHUS_PUBLIC_LIVE": "1"}, {"HIPPARCHUS_PUBLIC_LIVE": "1", "HIPPARCHUS_LIVE_BUDGET": "1"}], ids=["stored-only", "live", "live-budget"])
@pytest.mark.parametrize("readonly", [False, True], ids=["db-only", "db-and-readonly-switch"])
def test_public_modes_refuse_a_jobs_database_with_a_clear_message(tmp_path, planted, extra, readonly):
    _secrets, snap = planted
    e = _env(tmp_path, {"HIPPARCHUS_PUBLIC": "1", "HIPPARCHUS_TRUSTED_PROXY_HOPS": "0", "HIPPARCHUS_JOBS_DB": str(snap), **extra})
    if readonly:
        e["HIPPARCHUS_JOBS_PUBLIC_READONLY"] = "1"
    r = subprocess.run([sys.executable, "-S", "-c", "import hipparchus.serve"], capture_output=True, text=True, env=e, cwd=str(BACKEND), timeout=120)
    assert r.returncode != 0 and "HIPPARCHUS_JOBS_DB is refused in public mode" in r.stderr and "expose job metadata" in r.stderr


def test_the_snapshot_stays_available_to_the_operator_on_a_non_public_server(tmp_path, planted):
    """The non-public path: the read-only snapshot is served only with the operator token."""
    secrets, snap = planted
    tok = tmp_path / "tok"
    tok.write_text("T" * 40)
    tok.chmod(0o600)
    script = r'''
import json, os, sys, tempfile
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/tests"]
import network_guard as G
G.install()
from fastapi.testclient import TestClient
from hipparchus import serve
c = TestClient(serve.app, raise_server_exceptions=False)
no = c.get("/api/jobs")
bad = c.get("/api/jobs", headers={"Authorization": "Bearer " + "x" * 40})
ok = c.get("/api/jobs", headers={"Authorization": "Bearer " + "T" * 40})
print("RESULT" + json.dumps({"no": no.status_code, "bad": bad.status_code, "ok": ok.status_code, "names": [j["name"] for j in ok.json().get("jobs", [])] if ok.status_code == 200 else None,
                             "attempts": G.ATTEMPTS}))
'''
    e = _env(tmp_path, {"HIPPARCHUS_JOBS_DB": str(snap), "HIPPARCHUS_JOBS_PUBLIC_READONLY": "1", "HIPPARCHUS_OPERATOR_TOKEN_FILE": str(tok)})
    r = subprocess.run([sys.executable, "-S", "-c", script, str(BACKEND)], capture_output=True, text=True, env=e, cwd=str(BACKEND), timeout=180)
    line = next((x for x in r.stdout.splitlines() if x.startswith("RESULT")), None)
    assert line, r.stdout[-500:] + r.stderr[-1500:]
    out = json.loads(line[6:])
    assert out["no"] == 401 and out["bad"] in (401, 403) and out["ok"] == 200 and out["names"] == [secrets["name"]] and out["attempts"] == []
