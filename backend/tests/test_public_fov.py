"""The field of view through the real public entry point (hipparchus.serve with HIPPARCHUS_PUBLIC=1), in its own interpreter under the fail-closed
network guard: stored-only answers a non-default field as unavailable with 0 outbound attempts and 0 files written; the guard still refuses unknown
parameters; with the bounded-live budget a non-default field of a preset is charged as an analysis while the stored one stays free.
Run through the subprocess runner (ORCH_NO_S=1 python3 p3/scripts/orchestrate.py <ws> 1 backend/tests/test_public_fov.py --out <dir>) or plain pytest with the venv interpreter."""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
# Script run in a child interpreter: asks the app for fields of view under the network guard and prints the outcome as JSON.
HARNESS = r'''
import json, os, sys, tempfile
from pathlib import Path
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/tests"]
tmp = Path(tempfile.mkdtemp(prefix="public-fov-"))
os.environ["HIPPARCHUS_CACHE_DIR"] = str(tmp / "cache"); os.environ["HIPPARCHUS_RUNTIME_MANIFEST_DIR"] = str(tmp / "runtime")
os.environ["HIPPARCHUS_LIVE_BUDGET_FILE"] = str(tmp / "budget.json")
(tmp / "cache").mkdir(); (tmp / "cache" / "seed.fits").write_bytes(b"0" * 2_000_000); (tmp / "cache" / "seed.json").write_text("{}")
import network_guard as G
G.install()
from fastapi.testclient import TestClient
from hipparchus import archive, serve
c = TestClient(serve.app, headers={"x-forwarded-for": "1.2.3.4"})
def get(path, **params):
    r = c.get(path, params=params); return r.status_code, (r.json() if r.headers.get("content-type", "").startswith("application/json") else {})
P = dict(ra=76.956, dec=30.401, detector="SPHEREx-D1", limit=2)
out = {"offline": archive.OFFLINE}
s, a = get("/api/analyze", **P); out["default"] = [s, a.get("n_epochs"), a.get("fov_arcmin")]
s, a = get("/api/analyze", **P, fov_arcmin="3"); out["explicit_default"] = [s, a.get("n_epochs"), a.get("fov_arcmin")]
n0 = len(G.ATTEMPTS)
s, a = get("/api/analyze", **P, fov_arcmin="6"); out["fov6"] = [s, a.get("detail", "")]
out["fov6_attempts"] = len(G.ATTEMPTS) - n0
s, o = get("/api/observations", ra=76.956, dec=30.401); base = o
s, o = get("/api/observations", ra=76.956, dec=30.401, fov_arcmin="8"); blk = o.pop("fov", None)
out["obs"] = [s, o == base, blk and [blk["fov_arcmin"], blk["cutouts_available"]]]
out["unknown"] = [get("/api/analyze", **P, size="0.1")[0], get("/api/analyze", **P, fov="6")[0], get("/api/observations", ra=76.956, dec=30.401, fov="6")[0]]
out["bad"] = [get("/api/analyze", **P, fov_arcmin=v)[1].get("detail", "") for v in ("1", "abc", "6.05")]
out["attempts_total"] = len(G.ATTEMPTS)
out["seed_kept"] = (tmp / "cache" / "seed.fits").exists()
out["files_written"] = sorted(str(p.relative_to(tmp)) for p in tmp.rglob("*") if p.is_file() and not p.name.startswith("seed."))
if (tmp / "budget.json").exists(): out["budget"] = json.loads((tmp / "budget.json").read_text())
print("RESULT" + json.dumps(out))
'''


# Run the harness in a fresh interpreter with the given environment and return its JSON result.
def scenario(**env) -> dict:
    site = next((Path(sys.prefix) / "lib").glob("python3.*/site-packages"))
    e = {"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "/tmp"), "PYTHONPATH": f"{BACKEND}:{site}", "PYTHONDONTWRITEBYTECODE": "1", **env}
    r = subprocess.run([sys.executable, "-S", "-c", HARNESS, str(BACKEND)], capture_output=True, text=True, env=e, timeout=240, cwd=str(BACKEND))
    line = next((l for l in r.stdout.splitlines() if l.startswith("RESULT")), None)
    assert line, r.stdout[-800:] + r.stderr[-1500:]
    return json.loads(line[6:])


def test_stored_only_server_answers_a_non_default_field_as_unavailable_without_any_outbound_attempt():
    r = scenario(HIPPARCHUS_PUBLIC="1")
    assert r["offline"] is True
    assert r["default"] == [200, 0, None] and r["explicit_default"] == [200, 0, None]            # the stored request: unchanged (no stored cutout in this run, so 0 epochs)
    status, detail = r["fov6"]
    assert status == 503 and "6 arcmin needs a live archive request" in detail and "This public server is stored-only" in detail and "nothing was downloaded" in detail
    assert r["fov6_attempts"] == 0 and r["attempts_total"] == 0, "a field of view made the server reach for the network"
    assert r["files_written"] == [] and r["seed_kept"] is True
    assert r["obs"] == [200, True, [8.0, False]], "the listing is the same for every field and says that cutouts of that size are not served here"


def test_the_public_guard_still_refuses_unknown_parameters_and_bad_fields():
    r = scenario(HIPPARCHUS_PUBLIC="1")
    assert r["unknown"] == [422, 422, 422]
    assert [d.split(" ")[0:3] for d in r["bad"]] == [["fov_arcmin", "1", "is"], ["fov_arcmin", "“abc”", "is"], ["fov_arcmin", "6.05", "must"]]


def test_with_the_live_budget_a_non_default_field_of_a_preset_is_charged_and_the_stored_one_is_free():
    r = scenario(HIPPARCHUS_PUBLIC="1", HIPPARCHUS_PUBLIC_LIVE="1", HIPPARCHUS_LIVE_BUDGET="1")
    assert r["offline"] is False
    # The default and the explicit-default requests are the stored analysis (free). The field of 6 arcmin is a live request: the guard charged it as ONE analysis,
    # it reached for the archive (every connection was refused by the fail-closed guard, so no cutout arrived and no byte was charged), and it answered with
    # the stored listing and one failed download per epoch, exactly as a non-preset position does when the archive is down.
    assert r["default"][0] == 200 and r["explicit_default"][0] == 200 and r["fov6"][0] == 200
    assert r["fov6_attempts"] > 0, "a non-default field of a preset is a live request: it reached for the archive (refused here)"
    assert r["budget"]["analyses"] == 1 and r["budget"]["searches"] == 0 and r["budget"]["bytes"] == 0
    assert r["obs"] == [200, True, [8.0, True]]
