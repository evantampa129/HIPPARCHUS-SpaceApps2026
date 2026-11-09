"""Public mode is stored-only by default: an anonymous request cannot make the server query IRSA or download a cutout.

The switch is applied when hipparchus.serve is imported, so each scenario runs in its own interpreter (-S, explicit PYTHONPATH) under the
fail-closed network guard. No real network is used; a refused attempt is counted."""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
# Script run in a child interpreter: imports the app in public mode and prints the archive modes, route answers and any outbound attempts.
HARNESS = r'''
import json, os, sys, tempfile
from pathlib import Path
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/tests"]
tmp = Path(tempfile.mkdtemp(prefix="stored-only-"))
os.environ["HIPPARCHUS_CACHE_DIR"] = str(tmp / "cache"); os.environ["HIPPARCHUS_RUNTIME_MANIFEST_DIR"] = str(tmp / "runtime")
os.environ["HIPPARCHUS_CACHE_MAX_MB"] = "1"                      # a cap far below the seeded file: any pruning would delete it
(tmp / "cache").mkdir(); (tmp / "cache" / "seed.fits").write_bytes(b"0" * 2_000_000); (tmp / "cache" / "seed.json").write_text("{}")
import network_guard as G
G.install()
from fastapi.testclient import TestClient
from hipparchus import archive, cutouts, serve
c = TestClient(serve.app)
out = {"offline": archive.OFFLINE, "cutouts_offline": cutouts.OFFLINE, "tracked": archive.TRACKED_LISTINGS_IN_OFFLINE}
def get(path, **params):
    r = c.get(path, params=params); return r.status_code, (r.json() if r.headers.get("content-type", "").startswith("application/json") else {})
s, o = get("/api/observations", ra=76.956, dec=30.401); out["obs_preset"] = [s, o.get("archive_status"), len(o.get("observations", [])), len(o.get("sources", []))]
s, o = get("/api/observations", ra=10.0, dec=10.0); out["obs_other"] = [s, o.get("archive_status"), o.get("sources"), bool(o.get("errors"))]
s, a = get("/api/analyze", ra=76.956, dec=30.401, detector="SPHEREx-D1", limit=2); out["analyze_preset"] = [s, a.get("n_epochs"), len(a.get("failed_downloads", [])), a.get("archive_status")]
s, a = get("/api/analyze", ra=10.0, dec=10.0, detector="SPHEREx-D1", limit=2); out["analyze_other"] = [s, a.get("detail", "")]
out["attempts"] = len(G.ATTEMPTS)
out["seed_kept"] = (tmp / "cache" / "seed.fits").exists()
out["files_written"] = sorted(str(p.relative_to(tmp)) for p in tmp.rglob("*") if p.is_file() and not p.name.startswith("seed."))
print("RESULT" + json.dumps(out))
'''


# Run the harness in a fresh interpreter with the given environment and return its JSON result.
def scenario(**env) -> dict:
    site = next((Path(sys.prefix) / "lib").glob("python3.*/site-packages"))
    e = {"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "/tmp"), "PYTHONPATH": f"{BACKEND}:{site}", "PYTHONDONTWRITEBYTECODE": "1", **env}
    r = subprocess.run([sys.executable, "-S", "-c", HARNESS, str(BACKEND)], capture_output=True, text=True, env=e, timeout=180, cwd=str(BACKEND))
    line = next((l for l in r.stdout.splitlines() if l.startswith("RESULT")), None)
    assert line, r.stdout[-800:] + r.stderr[-1500:]
    return json.loads(line[6:])


def test_public_mode_without_opt_in_is_stored_only():
    r = scenario(HIPPARCHUS_PUBLIC="1")
    assert (r["offline"], r["cutouts_offline"], r["tracked"]) == (True, True, True)
    assert r["attempts"] == 0, "an anonymous request tried to reach the network"
    assert r["files_written"] == [], "a stored-only request must not write a cache or manifest file"
    assert r["seed_kept"] is True, "stored cutouts must never be pruned in stored-only mode, even above the guard's cache cap"
    # the preset listing comes from the tracked, stored listing
    status, state, n_obs, n_src = r["obs_preset"]
    assert (status, state) == (200, "cached") and n_obs > 100 and n_src >= 1
    # the preset analysis answers, but no cutout is fetched: each epoch is reported as failed instead of downloaded
    assert r["analyze_preset"][0] == 200 and r["analyze_preset"][1] == 0 and r["analyze_preset"][2] == 2
    # any other position: explicit, stable unavailable states
    assert r["obs_other"][:2] == [200, "unavailable"] and r["obs_other"][2] == [] and r["obs_other"][3] is True
    assert r["analyze_other"][0] == 503 and "Live archive access is disabled on this public server" in r["analyze_other"][1]
    assert "/home/" not in json.dumps(r) and "/tmp/" not in json.dumps(r)


def test_the_operator_opt_in_restores_the_previous_behaviour():
    r = scenario(HIPPARCHUS_PUBLIC="1", HIPPARCHUS_PUBLIC_LIVE="1")
    assert (r["offline"], r["cutouts_offline"]) == (False, False)
    assert r["attempts"] > 0, "with the opt-in the server tries to reach the archive again (refused here by the guard)"
    assert r["analyze_other"][0] == 503 and "IRSA archive could not be reached" in r["analyze_other"][1]
    assert r["files_written"] == []       # the guard refused every attempt, so nothing could be written
    assert r["seed_kept"] is False        # characterization of the EXISTING behaviour: the guard's LRU pruning deletes cutouts above its cap


def test_reloading_serve_in_public_mode_does_not_change_the_archive_modes(monkeypatch):
    """The mode is derived from the environment at import of archive.py and is never mutated, so a test that reloads serve cannot leak it."""
    import importlib

    from hipparchus import archive, cutouts, serve
    before = (archive.OFFLINE, cutouts.OFFLINE, archive.PUBLIC_STORED_ONLY)
    monkeypatch.setenv("HIPPARCHUS_PUBLIC", "1")
    try:
        importlib.reload(serve)
        assert (archive.OFFLINE, cutouts.OFFLINE, archive.PUBLIC_STORED_ONLY) == before
    finally:
        monkeypatch.delenv("HIPPARCHUS_PUBLIC")
        importlib.reload(serve)


def test_without_public_mode_nothing_changes():
    r = scenario()
    assert (r["offline"], r["cutouts_offline"], r["tracked"]) == (False, False, False)


def test_the_offline_demonstration_keeps_its_own_listings_only():
    r = scenario(HIPPARCHUS_OFFLINE="1")
    assert (r["offline"], r["cutouts_offline"], r["tracked"]) == (True, True, False)
    assert r["attempts"] == 0
    assert r["obs_preset"][1] == "unavailable", "the demonstration must not fall back to the tracked listing"


def test_the_public_switch_does_not_touch_the_m5_files_or_the_guard_limits():
    assert "HIPPARCHUS_PUBLIC_LIVE" in (BACKEND / "hipparchus" / "archive.py").read_text()
    for f in ("jobs.py", "api_jobs.py", "jobs_registry.py", "checkpoint.py", "jobs_checkpoint.py", "jobs_snapshot.py"):
        assert "PUBLIC_LIVE" not in (BACKEND / "hipparchus" / f).read_text(), f
    assert "PUBLIC_LIVE" not in (BACKEND / "hipparchus" / "guard.py").read_text()
