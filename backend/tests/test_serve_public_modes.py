"""serve.py start-up policy: public mode refuses the jobs DB and wraps the app in PublicGuard.

Each case runs in a fresh interpreter because serve.py decides at import time.
"""
import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


# Import the app in a fresh interpreter with the given environment and report the app type.
def _import_serve(extra_env):
    # We start from a clean environment so the host's flags cannot change the outcome.
    env = {k: v for k, v in os.environ.items() if not k.startswith("HIPPARCHUS_")}
    env.update(extra_env)
    env["PYTHONPATH"] = str(BACKEND)
    code = "import hipparchus.serve as s; print(type(s.app).__name__)"
    return subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=120)


def test_public_mode_refuses_jobs_db(tmp_path):
    r = _import_serve({"HIPPARCHUS_PUBLIC": "1", "HIPPARCHUS_JOBS_DB": str(tmp_path / "jobs.db")})
    assert r.returncode != 0
    assert "refused in public mode" in r.stderr


def test_public_mode_wraps_app_in_public_guard():
    r = _import_serve({"HIPPARCHUS_PUBLIC": "1"})
    assert r.returncode == 0, r.stderr[-500:]
    assert r.stdout.strip() == "PublicGuard"


def test_default_mode_is_plain_fastapi():
    r = _import_serve({})
    assert r.returncode == 0, r.stderr[-500:]
    assert r.stdout.strip() == "FastAPI"
