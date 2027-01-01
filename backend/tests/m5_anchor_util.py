"""Test helpers for the M5 database-anchor tests (not a test module): stores, keyed/unkeyed modes, child processes."""

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from hipparchus import jobs
from hipparchus import jobs_checkpoint as jc

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent
CHILD_ENV = {**os.environ, "PYTHONPATH": os.pathsep.join([str(HERE), str(BACKEND)]), "HIPPARCHUS_OFFLINE": "1"}


# Write an operator key file readable only by its owner.
def key_file(tmp_path, data=b"k" * 40, name="op.key"):
    p = tmp_path / name
    p.write_bytes(data)
    p.chmod(0o600)
    return p


def set_mode(tmp_path, monkeypatch, mode):
    """mode is 'unkeyed' or 'hmac'; the key lives outside the repository, as load_key demands."""
    if mode == "hmac":
        monkeypatch.setenv(jc.KEY_FILE_ENV, str(key_file(tmp_path)))
    else:
        monkeypatch.delenv(jc.KEY_FILE_ENV, raising=False)


# Open a job store inside the test folder.
def new_store(tmp_path, name="jobs.db"):
    return jobs.JobStore(tmp_path / name, input_root=tmp_path)


# Submit one selftest job and return it.
def new_job(store, value="a", **params):
    job, _ = store.submit("selftest", {"value": value, **params}, max_attempts=3)
    return job


# Open the checkpoint of a job for one attempt.
def cp_of(store, job, attempt=1):
    return store.checkpoint(job.job_id, attempt)


# Append n numbered items to a checkpoint and return it.
def fill(store, job, n, attempt=1, start=0):
    cp = cp_of(store, job, attempt)
    for i in range(start, start + n):
        cp.append({"item": i})
    return cp


# Copy the bytes of a checkpoint file and its anchor file.
def snap(cp):
    return cp.path.read_bytes(), cp.anchor_path.read_bytes()


# Put saved checkpoint and anchor bytes back, to replay an older state.
def restore(cp, pair):
    cp.path.write_bytes(pair[0])
    cp.anchor_path.write_bytes(pair[1])


# Read every anchor row in the database, keyed by job id.
def db_rows(store):
    with sqlite3.connect(store.path) as c:
        c.row_factory = sqlite3.Row
        return {r["job_id"]: dict(r) for r in c.execute("SELECT * FROM checkpoint_anchors")}


# Run one SQL statement directly on the job database and commit it.
def db_exec(store, sql, args=()):
    c = sqlite3.connect(store.path)
    try:
        c.execute(sql, args)
        c.commit()
    finally:
        c.close()


def put_raw_anchor(store, row):
    """Write a (previously captured, genuine) database anchor row straight into SQLite, as a crash or an attacker would."""
    cols = list(jc.DB_ANCHOR_KEYS)
    db_exec(store, f"INSERT OR REPLACE INTO checkpoint_anchors({', '.join(cols)}) VALUES({','.join('?' for _ in cols)})",
            tuple(row[c] for c in cols))


def child_env(extra=None):
    """The child environment AT CALL TIME: the key file variable is set by monkeypatch after import."""
    keep = {k: os.environ[k] for k in (jc.KEY_FILE_ENV, jc.KEY_ID_ENV) if k in os.environ}
    return {k: v for k, v in CHILD_ENV.items() if k not in (jc.KEY_FILE_ENV, jc.KEY_ID_ENV)} | keep | (extra or {})


def run_child(code, *args, timeout=120, env=None):
    """Run python code in a child with the backend on the path; returns the CompletedProcess (never raises on exit codes)."""
    return subprocess.run([sys.executable, "-c", code, *map(str, args)], env=child_env(env),
                          capture_output=True, text=True, timeout=timeout)


def cli(capsys, *argv):
    """jobs.main(argv) -> (exit code, parsed JSON of the last stdout line)."""
    capsys.readouterr()
    code = jobs.main(list(argv))
    text = capsys.readouterr().out.strip().splitlines()
    return code, (json.loads(text[-1]) if text else None)
