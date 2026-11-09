# PROVENANCE: copied verbatim (below this header) from backend/tests/test_m5_database_anchor.py of the Codex patch
# <local review workspace>/m5/m5-database-anchor.patch (patch sha256 de6e6d98eb41b46064319fbb99c42cb702fcb99ed8f78420b1af317b9ec96a95);
# sha256 of the original file: 8f4c4edfcfd03538df0844e188542c1d299fd9b1a8c1d618eff1c49e6c829548. Not written by this workspace's author; kept to cross-check the two implementations.
"""SQLite checkpoint integration using only temporary selftest jobs."""
import sqlite3

import pytest
from hipparchus import jobs
from hipparchus import jobs_checkpoint as jc


# Make a job store with one submitted job.
def make_store(tmp_path):
    store = jobs.JobStore(tmp_path / "jobs.sqlite", input_root=tmp_path)
    job, _ = store.submit("selftest", {})
    return store, job


@pytest.mark.parametrize("method", ["recover", "finish", "verify"])
def test_missing_checkpoint_files_refused_when_database_has_progress(tmp_path, method):
    store, job = make_store(tmp_path)
    cp = store.checkpoint(job.job_id)
    cp.append({"step": 1})
    cp.path.unlink()
    cp.anchor_path.unlink()
    with pytest.raises(jc.JobCheckpointDbAnchor, match="checkpoint file is missing"):
        getattr(cp, method)()


def test_new_job_can_finish_without_checkpoint(tmp_path):
    store, job = make_store(tmp_path)
    cp = store.checkpoint(job.job_id)
    assert cp.recover() == 0
    assert cp.finish() is None
    assert store.anchor_get(job.job_id) is None


def test_database_write_failure_keeps_previously_durable_rows(tmp_path, monkeypatch):
    store, job = make_store(tmp_path)
    cp = store.checkpoint(job.job_id)
    cp.append({"step": 1})

    # Stand-in for a database write that fails.
    def disk_error(*args):
        raise sqlite3.OperationalError("injected SQLite write failure")

    with monkeypatch.context() as patch:
        patch.setattr(store, "anchor_put", disk_error)
        with pytest.raises(jc.JobCheckpointError, match="database anchor write failed"):
            cp.append({"step": 2})
    assert cp.rows() == [{"step": 1}]
    assert store.anchor_get(job.job_id)["row_count"] == 1
    cp.append({"step": 2})
    assert cp.verify(final=True)["db_anchor_rows"] == 2


def test_result_and_anchor_share_transaction_even_at_same_head(tmp_path, monkeypatch):
    store, job = make_store(tmp_path)
    attempt = store.claim()
    cp = store.checkpoint(job.job_id, attempt.attempt_id)
    cp.append({"step": 1})
    update = cp.finish(defer_db=True)["db_update"]

    # Stand-in for a database write that fails.
    def disk_error(*args):
        raise sqlite3.OperationalError("injected SQLite write failure")

    with monkeypatch.context() as patch:
        patch.setattr(store, "_put_anchor", disk_error)
        with pytest.raises(sqlite3.OperationalError):
            store.set_result(job.job_id, attempt.attempt_id, {"complete": True}, update)
    assert not store.get(job.job_id).has_result
    store.set_result(job.job_id, attempt.attempt_id, {"complete": True}, update)
    assert store.finish_attempt(job.job_id, attempt.attempt_id, "ok", 0) == jobs.SUCCEEDED
    assert store.verify_checkpoint(job.job_id)["db_lag"] == 0


def test_v2_upgrade_preserves_jobs_and_requires_explicit_checkpoint_adoption(tmp_path):
    store, job = make_store(tmp_path)
    cp = jc.Checkpoint(store.checkpoint_path(job.job_id), job_id=job.job_id)
    cp.append({"step": 1})
    with sqlite3.connect(store.path) as conn:
        conn.execute("DROP TABLE checkpoint_anchor_events")
        conn.execute("DROP TABLE checkpoint_anchors")
        conn.execute("PRAGMA user_version=2")

    store = jobs.JobStore(store.path, input_root=tmp_path)
    assert store.get(job.job_id).job_type == "selftest"
    assert store.anchor_get(job.job_id) is None
    with pytest.raises(jc.JobCheckpointDbAnchor, match="no anchor"):
        store.checkpoint(job.job_id).recover()
    jc.reanchor_db(cp.path, job_id=job.job_id, attempt_id=0,
                   db_anchor=store, operator="fixture", reason="verified synthetic checkpoint")
    assert store.checkpoint(job.job_id).rows() == [{"step": 1}]
    assert store.anchor_events(job.job_id)[0]["operator"] == "fixture"


def test_migration_refuses_a_live_runner_and_leaves_v2_intact(tmp_path):
    store, _ = make_store(tmp_path)
    with sqlite3.connect(store.path) as conn:
        conn.execute("DROP TABLE checkpoint_anchor_events")
        conn.execute("DROP TABLE checkpoint_anchors")
        conn.execute("PRAGMA user_version=2")
    with jobs._runner_ownership(store):
        with pytest.raises(RuntimeError, match="stop it before"):
            jobs.JobStore(store.path, input_root=tmp_path)
        with sqlite3.connect(store.path) as conn:
            assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
            assert conn.execute("SELECT count(*) FROM sqlite_master WHERE name='checkpoint_anchors'").fetchone()[0] == 0
    jobs.JobStore(store.path, input_root=tmp_path)
    with sqlite3.connect(store.path) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 3
