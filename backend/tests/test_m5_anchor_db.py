"""M5 database anchor (schema v3): semantics, disagreement matrix, migration, operator recovery, snapshots.

The anchor lives in the jobs database (`checkpoint_anchors`) next to the checkpoint file's own anchor file. Tests run in both
modes (unkeyed and HMAC) wherever the mode can matter. Offline; temporary directories only; no network; fixed seeds; no
sleeps for correctness. Tests named LIMIT_* document what the design does NOT detect.
"""

import json
import os
import re
import sqlite3
import threading
from pathlib import Path

import pytest
from hipparchus import jobs
from hipparchus import jobs_checkpoint as jc
from hipparchus import jobs_snapshot as js
from m5_anchor_util import (
    cli,
    cp_of,
    db_exec,
    db_rows,
    fill,
    key_file,
    new_job,
    new_store,
    put_raw_anchor,
    restore,
    run_child,
    set_mode,
    snap,
)

MODES = ["unkeyed", "hmac"]


# Run each test in every anchor mode; returns the store, a new job and the mode.
@pytest.fixture(params=MODES)
def env(request, tmp_path, monkeypatch):
    set_mode(tmp_path, monkeypatch, request.param)
    store = new_store(tmp_path)
    return store, new_job(store), request.param


# ---------- schema and what each event writes ----------

def test_fresh_database_is_schema_3_and_old_code_paths_see_the_new_tables(tmp_path):
    store = new_store(tmp_path)
    with sqlite3.connect(store.path) as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == jobs.SCHEMA_VERSION == 3
        names = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"checkpoint_anchors", "checkpoint_anchor_events"} <= names


def test_every_append_commits_the_database_anchor_after_the_row_is_durable(env):
    store, job, _ = env
    cp = fill(store, job, 4)
    row = db_rows(store)[job.job_id]
    v = cp.verify()
    assert (row["row_count"], row["head_digest"], row["every"]) == (4, v["head"], 1) and v["db_lag"] == 0
    assert v["db_anchor_rows"] == 4
    assert row["hash"] == ("hmac-sha256" if env[2] == "hmac" else "sha256") and (row["key_id"] is not None) == (env[2] == "hmac")


def test_the_first_append_creates_the_count_zero_row_before_the_first_data_row(env, monkeypatch):
    store, job, _ = env
    seen = []
    real = store.anchor_put

    # Records each anchor write (row count, first-write flag) before passing it on.
    def spy(job_id, attempt_id, rec, prev):
        seen.append((rec["row_count"], prev is None))
        return real(job_id, attempt_id, rec, prev)
    monkeypatch.setattr(store, "anchor_put", spy)
    fill(store, job, 2)
    assert seen == [(0, True), (1, False), (2, False)]


def test_db_every_n_bounds_the_legal_lag(env):
    store, job, _ = env
    cp = jc.Checkpoint(store.checkpoint_path(job.job_id), job_id=job.job_id, attempt_id=1, db_anchor=store, db_every=3)
    for i in range(7):
        cp.append({"item": i})
    row = db_rows(store)[job.job_id]
    assert row["row_count"] == 6 and row["every"] == 3
    again = store.checkpoint(job.job_id, 1)
    assert again.verify()["db_lag"] == 1 and again.done("item") == set(range(7))      # one row ahead, within `every`
    for i in range(7, 10):                                                           # the 9th and 10th rows stay legal
        cp.append({"item": i})
    assert store.checkpoint(job.job_id, 1).verify()["db_lag"] == 1
    put_raw_anchor(store, {**row, "row_count": 3, "head_digest": cp.verify()["head"]})   # wrong head for count 3 ...
    with pytest.raises(jc.JobCheckpointDbAnchor):
        store.checkpoint(job.job_id, 1).done("item")


# ---------- rollback of file and anchor file to an older genuine pair (the point of the database anchor) ----------

def test_replacing_file_and_anchor_with_an_older_genuine_pair_now_fails(env):
    store, job, _ = env
    cp = cp_of(store, job)
    pairs = {}
    for i in range(1, 7):
        cp.append({"item": i})
        pairs[i] = snap(cp)
    for k in range(1, 6):
        restore(cp, pairs[k])
        for call in (lambda c: c.done("item"), lambda c: c.rows(), lambda c: c.recover(), lambda c: c.verify(),
                     lambda c: c.append({"item": 99})):
            with pytest.raises(jc.JobCheckpointDbAnchor) as exc:
                call(store.checkpoint(job.job_id, 1))
            assert exc.value.kind == "behind"
    restore(cp, pairs[6])
    assert store.checkpoint(job.job_id, 1).done("item") == set(range(1, 7))            # the genuine latest pair still works


def test_a_rollback_to_a_pair_inside_the_legal_lag_is_not_detected_LIMIT(env):
    store, job, _ = env
    cp = jc.Checkpoint(store.checkpoint_path(job.job_id), job_id=job.job_id, attempt_id=1, db_anchor=store, db_every=3)
    pairs = {}
    for i in range(1, 7):
        cp.append({"item": i})
        pairs[i] = snap(cp)
    restore(cp, pairs[6])
    cp.append({"item": 7})
    pairs[7] = snap(cp)
    restore(cp, pairs[6])                  # db count is 6: going back one row (to the anchored count) is indistinguishable
    assert store.checkpoint(job.job_id, 1).done("item") == set(range(1, 7))       # from a crash before the next commit
    restore(cp, pairs[5])                  # below the anchored count: detected
    with pytest.raises(jc.JobCheckpointDbAnchor):
        store.checkpoint(job.job_id, 1).done("item")


def test_LIMIT_standalone_checkpoint_without_a_database_accepts_the_old_pair(tmp_path):
    path = tmp_path / "ck" / "c.jsonl"
    cp = jc.Checkpoint(path, job_id="a" * 64, attempt_id=1, key=None)
    cp.append({"item": 0})
    old = snap(cp)
    cp.append({"item": 1})
    restore(cp, old)
    assert jc.Checkpoint(path, job_id="a" * 64, attempt_id=1, key=None).done("item") == {0}


def test_LIMIT_whole_host_restore_of_database_and_files_together_is_invisible(env, tmp_path):
    store, job, _ = env
    cp = fill(store, job, 2)
    old_pair, old_row = snap(cp), dict(db_rows(store)[job.job_id])
    fill(store, job, 2, start=2)
    restore(cp, old_pair)
    put_raw_anchor(store, old_row)                       # the attacker (or a backup restore) rewinds the database as well
    assert store.checkpoint(job.job_id, 1).done("item") == {0, 1}


def test_LIMIT_unkeyed_writer_of_file_anchor_and_database_forges_all_three(tmp_path, monkeypatch):
    set_mode(tmp_path, monkeypatch, "unkeyed")
    store = new_store(tmp_path)
    job = new_job(store)
    cp = fill(store, job, 3)
    forged = jc.Checkpoint(tmp_path / "forged.jsonl", job_id=job.job_id, attempt_id=1, key=None)
    for i in (7, 8, 9):
        forged.append({"item": i})
    cp.path.write_bytes(forged.path.read_bytes())
    cp.anchor_path.write_bytes(forged.anchor_path.read_bytes())
    v = forged.verify()
    forged_row = jc.Checkpoint(forged.path, job_id=job.job_id, attempt_id=1, key=None)._db_record(3, v["head"], 1)
    put_raw_anchor(store, forged_row)
    assert store.checkpoint(job.job_id, 1).done("item") == {7, 8, 9}


def test_hmac_key_stops_the_forgery_of_the_database_row(tmp_path, monkeypatch):
    set_mode(tmp_path, monkeypatch, "hmac")
    store = new_store(tmp_path)
    job = new_job(store)
    cp = fill(store, job, 3)
    good = dict(db_rows(store)[job.job_id])
    other = jc.Checkpoint(tmp_path / "x.jsonl", job_id=job.job_id, attempt_id=1, key=None)      # an unkeyed forger
    forged = other._db_record(3, good["head_digest"], 1)
    put_raw_anchor(store, forged)
    with pytest.raises(jc.JobCheckpointError):
        store.checkpoint(job.job_id, 1).done("item")
    put_raw_anchor(store, good)
    assert store.checkpoint(job.job_id, 1).done("item") == {0, 1, 2}


# ---------- file ahead of the database ----------

def test_file_one_row_ahead_is_legal_two_rows_ahead_is_refused(env):
    store, job, _ = env
    cp = cp_of(store, job)
    rows = {}
    for i in range(5):
        cp.append({"item": i})
        rows[i + 1] = dict(db_rows(store)[job.job_id])        # the genuine database row after each append
    put_raw_anchor(store, rows[4])                            # crash after the fsynced append, before the database commit
    c = store.checkpoint(job.job_id, 1)
    assert c.done("item") == set(range(5)) and c.recover() == 0 and c.db_lag == 1
    c.append({"item": 5})                                     # the next append heals the lag
    assert store.checkpoint(job.job_id, 1).verify()["db_lag"] == 0
    put_raw_anchor(store, rows[3])
    with pytest.raises(jc.JobCheckpointDbAnchor) as exc:
        store.checkpoint(job.job_id, 1).done("item")
    assert exc.value.kind == "ahead"


def test_the_lag_is_logged_when_a_job_resumes_with_the_file_ahead(env, tmp_path):
    store, job, _ = env
    fill(store, job, 3)
    old = dict(db_rows(store)[job.job_id])
    fill(store, job, 1, start=3)
    put_raw_anchor(store, {**old, "row_count": 3, "head_digest": old["head_digest"]})
    claimed = store.claim()
    log = jobs.JsonLog(store.work_dir / "jobs.log.jsonl")
    ctx = jobs.JobContext(store, claimed, log)
    assert ctx.checkpoint.db_lag == 1
    events = [json.loads(x)["event"] for x in (store.work_dir / "jobs.log.jsonl").read_text().splitlines()]
    assert "checkpoint_ahead_of_database_anchor" in events


# ---------- other disagreements ----------

def test_same_count_different_content_is_refused(env):
    store, job, _ = env
    cp = fill(store, job, 3)
    twin = jc.Checkpoint(cp.path.parent / "twin.jsonl", job_id=job.job_id, attempt_id=1, key=cp._key)
    for i in (10, 11, 12):
        twin.append({"item": i})
    cp.path.write_bytes(twin.path.read_bytes())
    cp.anchor_path.write_bytes(twin.anchor_path.read_bytes())
    with pytest.raises(jc.JobCheckpointDbAnchor) as exc:
        store.checkpoint(job.job_id, 1).done("item")
    assert exc.value.kind == "differs"


def test_deleted_file_with_database_rows_is_refused_and_a_fresh_job_is_not(env):
    store, job, _ = env
    cp = fill(store, job, 2)
    cp.path.unlink()
    with pytest.raises(jc.JobCheckpointAnchor):
        store.checkpoint(job.job_id, 1).done("item")
    cp.anchor_path.unlink()                               # file AND file anchor gone: the database still says 2 rows
    with pytest.raises(jc.JobCheckpointDbAnchor) as exc:
        store.checkpoint(job.job_id, 1).done("item")
    assert exc.value.kind == "behind"
    with pytest.raises(jc.JobCheckpointDbAnchor):
        store.checkpoint(job.job_id, 1).append({"item": 5})   # appending never starts a silent new chain
    other = new_job(store, value="never used")
    assert store.checkpoint(other.job_id, 1).done("item") == set()


def test_a_crash_between_header_and_first_row_leaves_nothing_to_protect(env):
    store, job, _ = env
    cp = cp_of(store, job)
    with cp._lock(True, create=True):
        cp._state_for_append()                           # header, file anchor and the count-0 database row, no data row yet
    assert db_rows(store)[job.job_id]["row_count"] == 0
    assert store.checkpoint(job.job_id, 1).done("item") == set() and store.checkpoint(job.job_id, 1).recover() == 0
    db_exec(store, "DELETE FROM checkpoint_anchors")     # the crash happened before even the count-0 row was written
    assert store.checkpoint(job.job_id, 1).done("item") == set()
    store.checkpoint(job.job_id, 1).append({"item": 0})
    assert db_rows(store)[job.job_id]["row_count"] == 1


def test_database_row_missing_for_a_file_with_rows_is_refused(env):
    store, job, _ = env
    fill(store, job, 2)
    db_exec(store, "DELETE FROM checkpoint_anchors")
    with pytest.raises(jc.JobCheckpointDbAnchor) as exc:
        store.checkpoint(job.job_id, 1).done("item")
    assert exc.value.kind == "missing"
    with pytest.raises(jc.JobCheckpointDbAnchor):
        store.checkpoint(job.job_id, 1).append({"item": 2})


@pytest.mark.parametrize("column,value", [("row_count", 0), ("row_count", 99), ("head_digest", "0" * 64), ("hash", "sha256x"),
                                          ("key_id", "forged"), ("every", 50), ("attempt_id", 9), ("job_id", "c" * 64),
                                          ("written_at", "2001-01-01T00:00:00Z"), ("anchor_digest", "1" * 64)])
def test_every_column_of_the_database_row_is_covered_by_its_digest(env, column, value):
    store, job, _ = env
    fill(store, job, 3)
    db_exec(store, f"UPDATE checkpoint_anchors SET {column}=?", (value,))
    with pytest.raises(jc.JobCheckpointError):
        store.checkpoint(job.job_id, 1).done("item")


def test_wrong_missing_and_downgraded_key_with_a_database_anchor(tmp_path, monkeypatch):
    set_mode(tmp_path, monkeypatch, "hmac")
    store = new_store(tmp_path)
    job = new_job(store)
    fill(store, job, 2)
    monkeypatch.setenv(jc.KEY_FILE_ENV, str(key_file(tmp_path, b"z" * 40, "other.key")))
    with pytest.raises(jc.JobCheckpointKeyError):
        store.checkpoint(job.job_id, 1).done("item")
    monkeypatch.delenv(jc.KEY_FILE_ENV)
    with pytest.raises(jc.JobCheckpointKeyError):
        store.checkpoint(job.job_id, 1).done("item")


# ---------- set_result: the anchor moves in the same transaction as the result ----------

# Claim the queued job so it is in the RUNNING state.
def _running(store, job):
    claimed = store.claim()
    assert claimed.job_id == job.job_id and claimed.state == jobs.RUNNING
    return claimed


def test_set_result_commits_result_and_anchor_in_one_transaction(env):
    store, job, _ = env
    claimed = _running(store, job)
    cp = jc.Checkpoint(store.checkpoint_path(job.job_id), job_id=job.job_id, attempt_id=claimed.attempt_id, db_anchor=store,
                       db_every=5, bound_attempt=True)
    for i in range(7):
        cp.append({"item": i})
    assert db_rows(store)[job.job_id]["row_count"] == 5
    fin = cp.finish(defer_db=True)
    assert db_rows(store)[job.job_id]["row_count"] == 5 and fin["db_update"][0]["row_count"] == 7   # nothing committed yet
    store.set_result(job.job_id, claimed.attempt_id, {"ok": 1}, checkpoint_anchor=fin["db_update"])
    assert db_rows(store)[job.job_id]["row_count"] == 7 and store.get(job.job_id).result == {"ok": 1}
    assert store.checkpoint(job.job_id).verify(final=True)["db_lag"] == 0


def test_set_result_rolls_the_result_back_when_the_anchor_does_not_apply(env):
    store, job, _ = env
    claimed = _running(store, job)
    cp = jc.Checkpoint(store.checkpoint_path(job.job_id), job_id=job.job_id, attempt_id=claimed.attempt_id, db_anchor=store,
                       db_every=5, bound_attempt=True)
    for i in range(3):
        cp.append({"item": i})
    fin = cp.finish(defer_db=True)
    row = dict(db_rows(store)[job.job_id])
    db_exec(store, "UPDATE checkpoint_anchors SET head_digest=? ", ("f" * 64,))          # the row changed under the writer
    with pytest.raises(jc.JobCheckpointDbAnchor) as exc:
        store.set_result(job.job_id, claimed.attempt_id, {"ok": 1}, checkpoint_anchor=fin["db_update"])
    assert exc.value.kind == "changed" and store.get(job.job_id).has_result is False
    put_raw_anchor(store, row)


def test_a_superseded_attempt_writes_neither_result_nor_anchor(env):
    store, job, _ = env
    claimed = _running(store, job)
    cp = jc.Checkpoint(store.checkpoint_path(job.job_id), job_id=job.job_id, attempt_id=claimed.attempt_id, db_anchor=store,
                       db_every=5, bound_attempt=True)
    cp.append({"item": 0})
    fin = cp.finish(defer_db=True)
    before = dict(db_rows(store)[job.job_id])
    store.set_result(job.job_id, claimed.attempt_id + 5, {"late": True}, checkpoint_anchor=fin["db_update"])    # not the running attempt
    assert store.get(job.job_id).has_result is False and db_rows(store)[job.job_id] == before


def test_anchor_writes_from_an_older_attempt_are_refused(env):
    store, job, _ = env
    fill(store, job, 2, attempt=2)
    with pytest.raises(jc.JobCheckpointError):
        fill(store, job, 1, attempt=1, start=5)
    assert store.checkpoint(job.job_id, 2).done("item") == {0, 1}


def test_the_database_itself_refuses_an_older_attempt_even_when_the_file_would_not(env):
    store, job, _ = env
    fill(store, job, 2, attempt=3)
    row = db_rows(store)[job.job_id]
    rec = jc.Checkpoint(store.checkpoint_path(job.job_id), job_id=job.job_id, attempt_id=1, db_anchor=store)._db_record(
        3, row["head_digest"], 1)
    with pytest.raises(jc.JobCheckpointDbAnchor) as exc:
        store.anchor_put(job.job_id, 1, rec, row)
    assert exc.value.kind == "stale" and db_rows(store)[job.job_id] == row


def test_a_job_that_ended_must_match_the_database_exactly(env):
    store, job, _ = env
    r = jobs.Runner(store, ["hipparchus.jobs_registry"], poll_s=0.05)
    stored, _ = store.submit("selftest", {"steps": 3, "value": "final"}, max_attempts=1)
    assert r.run(max_seconds=60)["drained"] and store.get(stored.job_id).state == jobs.SUCCEEDED
    assert store.verify_checkpoint(stored.job_id)["db_lag"] == 0
    rows = db_rows(store)[stored.job_id]
    assert rows["row_count"] == 3
    # lag of one row: legal while a job runs, a disagreement once it has a stored result
    cp = store.checkpoint(stored.job_id)
    twin_rec = jc.Checkpoint(cp.path, job_id=stored.job_id, attempt_id=1)._db_record(
        2, jc.Checkpoint(cp.path, job_id=stored.job_id, attempt_id=1)._read_verified().digests[2], rows["attempt_id"])
    put_raw_anchor(store, twin_rec)
    assert store.checkpoint(stored.job_id).verify()["db_lag"] == 1
    with pytest.raises(jc.JobCheckpointDbAnchor) as exc:
        store.verify_checkpoint(stored.job_id)
    assert exc.value.kind == "ahead"


# ---------- runner integration ----------

def test_a_rolled_back_pair_fails_the_attempt_instead_of_redoing_or_skipping(env):
    store, job, _ = env
    stored, _ = store.submit("selftest", {"steps": 5, "value": "rb"}, max_attempts=1)
    cp = store.checkpoint(stored.job_id, 1)
    pairs = {}
    for i in range(4):
        cp.append({"step": i})
        pairs[i] = snap(cp)
    restore(cp, pairs[1])                                          # an older once-genuine pair
    jobs.Runner(store, ["hipparchus.jobs_registry"], poll_s=0.05).run(max_seconds=60)
    saved = store.get(stored.job_id)
    assert saved.state == jobs.FAILED and not saved.has_result
    assert "database anchor" in (saved.error or "") and "records 4" in (saved.error or "")


def test_normal_run_leaves_file_and_database_in_agreement(env):
    store, job, _ = env
    stored, _ = store.submit("selftest", {"steps": 4, "value": "ok"}, max_attempts=1)
    assert jobs.Runner(store, ["hipparchus.jobs_registry"], poll_s=0.05).run(max_seconds=60)["drained"]
    v = store.verify_checkpoint(stored.job_id)
    assert v["rows"] == 4 and v["db_anchor_rows"] == 4 and v["db_lag"] == 0


# ---------- migration ----------

# Drop the newer tables and reset the schema version so the database looks like an older one.
def _downgrade(path, to):
    with sqlite3.connect(path) as c:
        c.executescript("DROP TABLE checkpoint_anchors; DROP TABLE checkpoint_anchor_events; PRAGMA user_version=2;")
        if to == 1:
            c.executescript("DROP TABLE execution_policy_history; PRAGMA user_version=1;")


# Insert three jobs the way old code wrote them.
def _insert_jobs(path):
    """Three rows as old code wrote them: QUEUED, RUNNING with an open attempt (a runner that died) and SUCCEEDED."""
    with sqlite3.connect(path) as c:
        for jid, state, res in (("1" * 64, "QUEUED", None), ("2" * 64, "RUNNING", None), ("3" * 64, "SUCCEEDED", '{"v": 1}')):
            c.execute("INSERT INTO jobs(job_id,job_type,params_json,inputs_json,state,attempts,max_attempts,created_at,updated_at,"
                      "heartbeat_at,result_json) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                      (jid, "selftest", "{}", "[]", state, 0 if state == "QUEUED" else 1, 3, 1.0, 1.0, 1.0, res))
            if state != "QUEUED":
                c.execute("INSERT INTO attempts(job_id,attempt,started_at) VALUES(?,?,?)", (jid, 1, 1.0))


@pytest.mark.parametrize("start", [1, 2])
def test_migration_to_v3_keeps_rows_including_running_and_legacy_and_is_one_way(tmp_path, start):
    path = tmp_path / "old.db"
    if start == 1:                                                   # a genuine v1 file: only the original tables
        with sqlite3.connect(path) as c:
            c.executescript(jobs._SCHEMA + "PRAGMA user_version=1;")
    else:
        new_store(tmp_path, "old.db")
        _downgrade(path, 2)
    _insert_jobs(path)
    migrated = jobs.JobStore(path, input_root=tmp_path)
    jobs_by_id = {j.job_id: (j.state, j.attempts, j.attempt_id) for j in migrated.list(with_result=False)}
    assert jobs_by_id == {"1" * 64: ("QUEUED", 0, 0), "2" * 64: ("RUNNING", 1, 1), "3" * 64: ("SUCCEEDED", 1, 1)}
    with sqlite3.connect(path) as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == 3
        assert c.execute("SELECT COUNT(*) FROM checkpoint_anchors").fetchone()[0] == 0
    assert migrated.get("3" * 64).result == {"v": 1}
    recovered = dict(migrated.recover(stale_after_s=-1))                   # the stale RUNNING row recovers as before
    assert "2" * 64 in recovered and recovered["2" * 64] in (jobs.QUEUED, jobs.FAILED)
    jobs.JobStore(path, input_root=tmp_path)                               # reopening is idempotent, the version stays 3
    assert sqlite3.connect(path).execute("PRAGMA user_version").fetchone()[0] == 3


def test_v1_policy_rows_survive_the_v1_to_v3_chain(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as c:
        c.executescript(jobs._SCHEMA + "PRAGMA user_version=1;")
        c.execute("INSERT INTO execution_policy(id, allowed_json) VALUES(1, '[\"selftest\"]')")
    store = jobs.JobStore(path)
    assert store.policy_version() == 1 and [h["allowed"] for h in store.policy_history()] == [["selftest"]]
    assert sqlite3.connect(path).execute("PRAGMA user_version").fetchone()[0] == 3


def test_a_newer_schema_is_refused(tmp_path):
    store = new_store(tmp_path)
    db_exec(store, "PRAGMA user_version=4")
    with pytest.raises(RuntimeError, match="newer than this code"):
        jobs.JobStore(store.path)


def test_migration_is_refused_while_a_runner_owns_the_database(tmp_path):
    store = new_store(tmp_path)
    _downgrade(store.path, 2)
    with jobs._runner_ownership(store) as owner:
        assert owner is not None
        with pytest.raises(RuntimeError, match="runner owns"):
            jobs.JobStore(store.path, input_root=tmp_path)
    with sqlite3.connect(store.path) as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == 2         # nothing was changed
    jobs.JobStore(store.path, input_root=tmp_path)                          # released: the migration goes through


def test_old_code_refuses_a_v3_database_and_a_v3_snapshot(tmp_path):
    # The pristine base is the sibling workspace "<this workspace>-base" (acceptance layout) or HIPPARCHUS_M5_BASE_TREE.
    here = Path(__file__).resolve().parents[2]
    base = os.environ.get("HIPPARCHUS_M5_BASE_TREE") or str(here.parent / (here.name + "-base"))
    base_jobs = Path(base) / "backend" / "hipparchus" / "jobs.py"
    if base_jobs.is_file():
        found = re.search(r"^SCHEMA_VERSION = (\d+)", base_jobs.read_text(), re.MULTILINE)
        if found is None or int(found.group(1)) >= 3:
            pytest.skip("the base tree is already schema v3: it cannot play the old code")
    if not base_jobs.is_file():
        pytest.skip("needs a tree that still has the schema-v2 code: the sibling <workspace>-base or HIPPARCHUS_M5_BASE_TREE")
    store = new_store(tmp_path)
    store.submit("selftest", {"value": "x"})
    pub = tmp_path / "pub"
    js.export_snapshot(store.path, pub, name="jobs.db")
    code = ("import sys; from hipparchus import jobs\n"
            "try:\n    jobs.JobStore(sys.argv[1]); print('OPENED')\n"
            "except Exception as e: print(type(e).__name__, e)\n"
            "try:\n    jobs.JobStore(sys.argv[2], read_only=True); print('OPENED')\n"
            "except Exception as e: print(type(e).__name__, e)\n")
    r = run_child(code, store.path, pub / "jobs.db",
                  env={"PYTHONPATH": str(Path(base) / "backend"), "HIPPARCHUS_JOBS_SNAPSHOT_REHASH_S": "300"})
    lines = r.stdout.strip().splitlines()
    assert len(lines) == 2 and "OPENED" not in r.stdout, (r.stdout, r.stderr)
    assert "newer than this code" in lines[0]


# ---------- pre-v3 checkpoints: strict, then an explicit operator step ----------

# Write a checkpoint the way the previous schema did: file plus file anchor, no database row.
def _prev3_checkpoint(store, job, rows=3, attempt=1):
    """A checkpoint written by v2 code: file and file anchor, no database row."""
    cp = jc.Checkpoint(store.checkpoint_path(job.job_id), job_id=job.job_id, attempt_id=attempt, db_anchor=None)
    for i in range(rows):
        cp.append({"step": i})
    return cp


def test_an_existing_v2_checkpoint_without_a_database_row_is_refused_until_reanchored(env, capsys):
    store, _, _ = env
    stored, _ = store.submit("selftest", {"steps": 5, "value": "prev3"}, max_attempts=1)
    _prev3_checkpoint(store, stored)
    jobs.Runner(store, ["hipparchus.jobs_registry"], poll_s=0.05).run(max_seconds=60)
    failed = store.get(stored.job_id)
    assert failed.state == jobs.FAILED and "no anchor" in (failed.error or "")
    code, out = cli(capsys, "checkpoint-reanchor", "--db", str(store.path), "--job", stored.job_id, "--operator", "op",
                    "--reason", "pre-v3 checkpoint verified by hand")
    assert code == 0 and out["reanchored"] and out["old_db_rows"] is None and out["file_rows"] == 3
    assert store.retry(stored.job_id)
    assert jobs.Runner(store, ["hipparchus.jobs_registry"], poll_s=0.05).run(max_seconds=60)["drained"]
    done = store.get(stored.job_id)
    assert done.state == jobs.SUCCEEDED and done.result["steps_done"] == 5
    assert store.verify_checkpoint(stored.job_id)["rows"] == 5
    ev = store.anchor_events(stored.job_id)
    assert [e["action"] for e in ev] == ["adopt"] and ev[0]["operator"] == "op" and ev[0]["old_json"] is None
    log = (store.checkpoint_path(stored.job_id).with_suffix(".jsonl.anchor-recovery.log")).read_text()
    assert json.loads(log.splitlines()[0])["event"] == "checkpoint_db_anchor_adopted"


def test_reanchor_all_unanchored_and_verify_all(env, capsys):
    store, _, _ = env
    a, _ = store.submit("selftest", {"value": "A"})
    b, _ = store.submit("selftest", {"value": "B"})
    _prev3_checkpoint(store, a, 2)
    _prev3_checkpoint(store, b, 1)
    code, out = cli(capsys, "checkpoint-verify", "--db", str(store.path))
    assert code == 1 and out["failed"] == 2 and all(r["kind"] == "missing" for r in out["jobs"])
    code, out = cli(capsys, "checkpoint-reanchor", "--db", str(store.path), "--all-unanchored", "--operator", "op", "--reason", "upgrade")
    assert code == 0 and out["reanchored"] == 2
    code, out = cli(capsys, "checkpoint-verify", "--db", str(store.path))
    assert code == 0 and out["failed"] == 0 and {r["rows"] for r in out["jobs"]} == {1, 2}


def test_reanchor_over_an_existing_row_needs_an_explicit_decision_and_the_row_count_seen(env, capsys):
    store, job, _ = env
    cp = fill(store, job, 4)
    pair4 = snap(cp)
    fill(store, job, 2, start=4)
    restore(cp, pair4)                                              # rollback detected: file 4 rows, database 6
    base = ["--db", str(store.path), "--job", job.job_id, "--operator", "op", "--reason", "accept the restored backup"]
    code, out = cli(capsys, "checkpoint-verify", "--db", str(store.path), "--job", job.job_id)
    assert code == 1 and out["kind"] == "behind"
    assert cli(capsys, "checkpoint-reanchor", *base)[0] == 1                                    # no flag: refused
    assert cli(capsys, "checkpoint-reanchor", *base, "--replace-existing")[0] == 1              # no expected count: refused
    assert cli(capsys, "checkpoint-reanchor", *base, "--replace-existing", "--expect-db-rows", "5")[0] == 1   # wrong count
    assert store.anchor_events(job.job_id) == []
    code, out = cli(capsys, "checkpoint-reanchor", *base, "--replace-existing", "--expect-db-rows", "6")
    assert code == 0 and out["old_db_rows"] == 6 and out["file_rows"] == 4
    assert store.checkpoint(job.job_id, 1).done("item") == {0, 1, 2, 3}
    ev = store.anchor_events(job.job_id)
    assert [e["action"] for e in ev] == ["replace"] and json.loads(ev[0]["old_json"])["row_count"] == 6


def test_discard_sets_the_files_aside_forgets_the_row_and_the_job_starts_over(env, capsys):
    store, _, _ = env
    stored, _ = store.submit("selftest", {"steps": 3, "value": "disc"}, max_attempts=1)
    cp = fill(store, stored, 2, start=0)
    cp.path.write_bytes(b"")                                          # the file is lost, the database remembers 2 rows
    base = ["--db", str(store.path), "--job", stored.job_id, "--operator", "op", "--reason", "file lost, no backup"]
    assert cli(capsys, "checkpoint-discard", *base)[0] == 1                                     # needs the row count
    code, out = cli(capsys, "checkpoint-discard", *base, "--expect-db-rows", "2")
    assert code == 0 and out["old_db_rows"] == 2 and len(out["moved"]) == 2
    kept = sorted(p.name for p in cp.path.parent.iterdir())
    assert any(".discarded." in n for n in kept) and not cp.path.exists() and not cp.anchor_path.exists()
    assert db_rows(store) == {}
    assert store.get(stored.job_id).state == jobs.QUEUED
    assert jobs.Runner(store, ["hipparchus.jobs_registry"], poll_s=0.05).run(max_seconds=60)["drained"]
    assert store.get(stored.job_id).result["steps_done"] == 3
    assert [e["action"] for e in store.anchor_events(stored.job_id)] == ["discard"]


def test_operator_commands_are_refused_while_a_runner_owns_the_database(env, capsys):
    store, job, _ = env
    _prev3_checkpoint(store, job, 2)
    with jobs._runner_ownership(store) as owner:
        assert owner is not None
        code, out = cli(capsys, "checkpoint-reanchor", "--db", str(store.path), "--job", job.job_id, "--operator", "op", "--reason", "x")
        assert code == 1 and "runner owns" in out["error"]
        assert cli(capsys, "checkpoint-discard", "--db", str(store.path), "--job", job.job_id, "--operator", "op", "--reason", "x")[0] == 1
        assert cli(capsys, "checkpoint-verify", "--db", str(store.path), "--job", job.job_id)[1]["kind"] == "missing"   # read-only: allowed
    assert db_rows(store) == {}


def test_operator_arguments_are_validated(env, capsys):
    store, job, _ = env
    _prev3_checkpoint(store, job, 1)
    code, out = cli(capsys, "checkpoint-reanchor", "--db", str(store.path), "--job", job.job_id, "--operator", "bad name!", "--reason", "x")
    assert code == 1 and "operator" in out["error"]
    code, out = cli(capsys, "checkpoint-reanchor", "--db", str(store.path), "--job", job.job_id, "--operator", "op", "--reason", "  ")
    assert code == 1 and "reason" in out["error"]
    assert cli(capsys, "checkpoint-reanchor", "--db", str(store.path), "--job", "e" * 64, "--operator", "op", "--reason", "r")[0] == 4


def test_legacy_reseal_now_anchors_in_the_database_too(env, capsys):
    store, _, _ = env
    stored, _ = store.submit("selftest", {"steps": 3, "value": "legacy"}, max_attempts=1)
    p = store.checkpoint_path(stored.job_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    legacy = [{"step": 0}, {"step": 1}]
    p.write_bytes(b"".join(json.dumps({"row": r, "_hipparchus_row_sha256": jobs.mf.sha256_text(jobs.mf.canonical(r))}).encode()
                           + b"\n" for r in legacy))
    assert cli(capsys, "checkpoint-reseal", "--db", str(store.path), "--job", stored.job_id, "--operator", "op", "--reason", "legacy")[0] == 0
    assert db_rows(store)[stored.job_id]["row_count"] == 2
    assert [e["action"] for e in store.anchor_events(stored.job_id)] == ["reseal"]
    assert store.verify_checkpoint(stored.job_id)["db_lag"] == 0


# ---------- snapshots: manifest schema 3 and read-only mounts of v1, v2 and v3 ----------

# Create a live store of the given schema with one finished and one checkpointed job.
def _live(tmp_path, schema):
    store = new_store(tmp_path, f"live{schema}.db")
    store.submit("selftest", {"value": f"s{schema}"})
    j = store.submit("selftest", {"steps": 2, "value": "ck"})[0]
    fill(store, j, 2)
    if schema <= 2:
        _downgrade(store.path, schema)
    return store.path


@pytest.mark.parametrize("schema", [1, 2, 3])
def test_snapshots_of_every_schema_export_verify_and_mount_read_only(tmp_path, schema):
    src = _live(tmp_path, schema)
    body = js.export_snapshot(src, tmp_path / "pub", name="jobs.db")
    assert body["schema_version"] == schema and body["format_version"] == 1
    assert ("checkpoint_anchors" in body["tables"]) == (schema == 3)
    if schema == 3:
        assert body["tables"]["checkpoint_anchors"] == 1
    ident = js.verify_snapshot(tmp_path / "pub" / "jobs.db")
    assert ident.schema_version == schema
    ro = jobs.JobStore(tmp_path / "pub" / "jobs.db", read_only=True)
    assert len(ro.list(with_result=False)) == 2
    with pytest.raises(Exception):
        ro.checkpoint("a" * 64)
    with pytest.raises(Exception):
        ro.submit("selftest", {})


def test_v3_snapshot_carries_anchor_counts_and_rejects_a_wrong_schema_in_its_manifest(tmp_path):
    src = _live(tmp_path, 3)
    body = js.export_snapshot(src, tmp_path / "pub", name="jobs.db")
    assert body["tables"]["checkpoint_anchors"] == 1 and body["tables"]["checkpoint_anchor_events"] == 0
    man = js.manifest_path(tmp_path / "pub" / "jobs.db")
    forged = dict(json.loads(man.read_text()), schema_version=2)
    forged["manifest_sha256"] = js._body_digest(forged)
    man.chmod(0o644)
    man.write_text(json.dumps(forged))
    man.chmod(0o444)
    with pytest.raises(js.SnapshotVerificationError) as exc:
        js.verify_snapshot(tmp_path / "pub" / "jobs.db")
    assert exc.value.code == "schema"


def test_snapshot_export_cli_reports_schema_3(tmp_path, capsys):
    src = _live(tmp_path, 3)
    code, out = cli(capsys, "snapshot-export", str(src), str(tmp_path / "pub2"), "--name", "jobs.db")
    assert code == 0 and out["schema_version"] == 3
    code, out = cli(capsys, "snapshot-verify", str(tmp_path / "pub2" / "jobs.db"))
    assert code == 0 and out["schema_version"] == 3


# ---------- the status route and public API stay independent of the anchor ----------

def test_progress_helper_needs_no_database(tmp_path):
    cp = jc.Checkpoint(tmp_path / "c.jsonl", job_id="a" * 64, attempt_id=1, key=None)
    cp.append({"i": 1})
    assert jc.Checkpoint.count_rows(cp.path.read_bytes(), "a" * 64, key=None) == 1


def test_concurrent_threads_share_one_store_and_end_in_agreement(env):
    store, job, _ = env
    errors = []
    barrier = threading.Barrier(4)

    # One writer thread appending to the shared checkpoint.
    def work(w):
        try:
            cp = store.checkpoint(job.job_id, 1)
            barrier.wait(30)
            for i in range(10):
                cp.append({"w": w, "i": i})
        except BaseException as exc:      # noqa: BLE001
            errors.append(exc)
    threads = [threading.Thread(target=work, args=(w,)) for w in range(4)]
    [t.start() for t in threads]
    [t.join(120) for t in threads]
    assert not errors and not any(t.is_alive() for t in threads)
    v = store.checkpoint(job.job_id, 1).verify()
    assert v["rows"] == 40 and v["db_anchor_rows"] == 40 and v["db_lag"] == 0
