"""M5 MEDIUM 5: exported, verified, immutable public jobs snapshots. Offline; temporary directories only.

In every test the server side creates or modifies no file: directory listings and bytes are compared before/after.
"""

import hashlib
import json
import os
import sqlite3
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import api_jobs, jobs
from hipparchus import jobs_snapshot as js

OFF = "job database is unavailable"


# Create a live job database of the given schema with one submitted job.
def live_db(tmp_path, name="live.db", schema=3):
    path = tmp_path / "live" / name
    store = jobs.JobStore(path)
    store.submit("selftest", {"value": "x"})
    store.submit("selftest", {"value": "y"})
    if schema <= 2:                                    # a v2 database: drop the v3 anchor tables and reset the version
        with sqlite3.connect(path) as c:
            c.executescript("DROP TABLE checkpoint_anchors; DROP TABLE checkpoint_anchor_events; PRAGMA user_version=2;")
    if schema == 1:                                    # a v1 database: drop v2 additions and reset the version
        with sqlite3.connect(path) as c:
            c.executescript("DROP TABLE execution_policy_history; PRAGMA user_version=1;")
    return path


# Export a live database as a published snapshot and return its path.
def publish(tmp_path, **kw):
    src = live_db(tmp_path, **kw)
    js.export_snapshot(src, tmp_path / "pub", name="jobs.db")
    return tmp_path / "pub" / "jobs.db"


# Map of file name to bytes, mode and inode for every file in a folder.
def tree(d):
    return {p.name: (p.read_bytes(), p.stat().st_mode, p.stat().st_ino) for p in Path(d).iterdir()}


# Serve a snapshot read-only through a small app and return a test client.
def mount(db, **env):
    e = {"HIPPARCHUS_JOBS_DB": str(db), "HIPPARCHUS_JOBS_PUBLIC_READONLY": "1", **env}
    app = FastAPI()
    app.include_router(api_jobs.router_from_env(e))

    # Health route of the small test app.
    @app.get("/api/health")
    def health():
        return {"ok": True}
    return TestClient(app)


# Overwrite a read-only file with new bytes and make it read-only again.
def rewrite(path, data):
    path.chmod(0o644)
    path.write_bytes(data)
    path.chmod(0o444)


# Error code that verification of the snapshot gives.
def code_of(db):
    with pytest.raises(js.SnapshotVerificationError) as e:
        js.verify_snapshot(db)
    return e.value.code


# ---------- export ----------

def test_export_publishes_a_valid_read_only_pair_without_sidecars(tmp_path):
    db = publish(tmp_path)
    man = json.loads(js.manifest_path(db).read_text())
    assert db.stat().st_mode & 0o777 == 0o444 and js.manifest_path(db).stat().st_mode & 0o222 == 0
    assert sorted(p.name for p in db.parent.iterdir()) == ["jobs.db", "jobs.db.snapshot.json"]
    assert man["format_version"] == 1 and man["schema_version"] == 3 and man["tables"]["jobs"] == 2
    assert man["db_sha256"] == hashlib.sha256(db.read_bytes()).hexdigest() and man["db_size"] == db.stat().st_size
    assert db.read_bytes()[18:20] == b"\x01\x01"             # rollback journal, not WAL
    ident = js.verify_snapshot(db)
    assert ident.schema_version == 3 and ident.tables["jobs"] == 2


def test_export_from_a_wal_source_and_cli_roundtrip(tmp_path, capsys):
    src = live_db(tmp_path)
    c = sqlite3.connect(src)
    assert c.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    c.close()
    assert jobs.main(["snapshot-export", str(src), str(tmp_path / "out")]) == 0
    assert json.loads(capsys.readouterr().out)["published"] is True
    out = tmp_path / "out" / "live.db"
    assert jobs.main(["snapshot-verify", str(out)]) == 0
    assert js.verify_snapshot(out).schema_version == 3
    assert jobs.main(["snapshot-export", str(src), str(tmp_path / "out")]) == 1          # exists: refuses
    assert jobs.main(["snapshot-export", str(src), str(tmp_path / "out"), "--replace"]) == 0
    assert jobs.main(["snapshot-verify", str(tmp_path / "nope.db")]) == 1


def test_export_refuses_a_running_source_and_cleans_up(tmp_path):
    src = live_db(tmp_path)
    jobs.JobStore(src).claim()                                      # RUNNING: not quiesced
    with pytest.raises(js.SnapshotExportError, match="not quiesced"):
        js.export_snapshot(src, tmp_path / "pub")
    assert list((tmp_path / "pub").iterdir()) == []


def test_export_refuses_symlink_source_and_overwriting_the_source(tmp_path):
    src = live_db(tmp_path)
    link = tmp_path / "link.db"
    link.symlink_to(src)
    with pytest.raises(js.SnapshotExportError, match="regular file"):
        js.export_snapshot(link, tmp_path / "pub")
    with pytest.raises(js.SnapshotExportError, match="overwrite the source"):
        js.export_snapshot(src, src.parent, replace=True)


@pytest.mark.parametrize("where", ["backup", "manifest_write", "final_rename"])
def test_failed_export_leaves_no_temp_files_and_no_half_published_pair(tmp_path, monkeypatch, where):
    src = live_db(tmp_path)
    dest = tmp_path / "pub"
    if where == "backup":
        monkeypatch.setattr(js, "_table_counts", lambda c: (_ for _ in ()).throw(sqlite3.OperationalError("boom")))
    elif where == "manifest_write":
        monkeypatch.setattr(js.mf, "sha256_file", lambda p: (_ for _ in ()).throw(OSError("disk")))
    else:
        real = os.rename
        n = []

        # Rename that fails on the second call (the manifest, which is the commit point).
        def rename(a, b):
            n.append(b)
            if len(n) == 2:                                          # the manifest rename (commit point) fails
                raise OSError("crash")
            return real(a, b)
        monkeypatch.setattr(os, "rename", rename)
    with pytest.raises((sqlite3.Error, OSError)):
        js.export_snapshot(src, dest, name="jobs.db")
    assert list(dest.iterdir()) == []                                # no temp, no db without manifest
    monkeypatch.undo()
    js.export_snapshot(src, dest, name="jobs.db")                    # and a retry works
    assert js.verify_snapshot(dest / "jobs.db")


# ---------- verification failures ----------

def test_valid_snapshot_is_accepted_and_served_without_writing(tmp_path):
    db = publish(tmp_path)
    before = tree(db.parent)
    jid = jobs.JobStore(tmp_path / "live" / "live.db").list(with_result=False)[0].job_id
    (tmp_path / "pub").chmod(0o555)
    try:
        c = mount(db)
        assert c.get("/api/jobs").status_code == 200 and len(c.get("/api/jobs").json()["jobs"]) == 2
        assert c.get(f"/api/jobs/{jid}").status_code == 200
        assert c.post("/api/jobs", json={"name": "selftest"}).status_code == 405
    finally:
        (tmp_path / "pub").chmod(0o755)
    assert tree(db.parent) == before


@pytest.mark.parametrize("schema", [1, 2, 3])
def test_v1_v2_and_v3_schema_snapshots_are_served(tmp_path, schema):
    db = publish(tmp_path, schema=schema)
    assert js.verify_snapshot(db).schema_version == schema
    c = mount(db)
    assert c.get("/api/jobs").status_code == 200 and c.get("/api/jobs").json()["policy"]["read_only"] is True


# Damage a published snapshot in the way named by `how`.
def _bad(tmp_path, how):
    db = publish(tmp_path)
    man = js.manifest_path(db)
    data = db.read_bytes()
    if how == "flipped_byte":
        b = bytearray(data)
        b[-10] ^= 0xFF
        rewrite(db, bytes(b))
    elif how == "truncated":
        rewrite(db, data[:-4096])
    elif how == "wrong_digest":
        body = json.loads(man.read_text())
        body["db_sha256"] = "0" * 64
        body["manifest_sha256"] = js._body_digest(body)
        rewrite(man, json.dumps(body).encode())
    elif how == "missing_manifest":
        man.unlink()
    elif how == "edited_manifest":
        body = json.loads(man.read_text())
        body["tables"]["jobs"] = 99                          # edited without recomputing its own digest
        rewrite(man, json.dumps(body).encode())
    elif how == "garbage_manifest":
        rewrite(man, b"not json")
    elif how == "writable":
        db.chmod(0o644)
    elif how == "symlink":
        real = db.with_name("real.db")
        db.rename(real)
        db.symlink_to(real)
    elif how == "hardlink":
        os.link(db, db.with_name("other.db"))
    elif how == "sidecar":
        Path(str(db) + "-wal").write_bytes(b"")
    elif how == "live_copy":                                  # a plain copy of a live WAL-mode file, with the manifest of another
        live = live_db(tmp_path, "copy.db")
        db.chmod(0o644)
        db.write_bytes(live.read_bytes())
        db.chmod(0o444)
    return db


@pytest.mark.parametrize("how, code", [
    ("flipped_byte", "digest"), ("truncated", "size"), ("wrong_digest", "digest"), ("missing_manifest", "missing"),
    ("edited_manifest", "manifest_digest"), ("garbage_manifest", "manifest_malformed"), ("writable", "writable"),
    ("symlink", "symlink"), ("hardlink", "hardlink"), ("sidecar", "sidecar"), ("live_copy", "digest")])
def test_unverified_snapshots_are_refused_and_the_app_keeps_working(tmp_path, how, code):
    db = _bad(tmp_path, how)
    before = tree(db.parent)
    assert code_of(db) == code
    with pytest.raises((js.SnapshotUnavailableError, jobs.DatabaseReplacedError)):
        jobs.JobStore(db, read_only=True)
    c = mount(db)                                              # fail closed: 503 for every jobs route, the app lives on
    for url in ("/api/jobs", "/api/jobs/" + "0" * 64, "/api/jobs/" + "0" * 64 + "/result"):
        r = c.get(url)
        assert r.status_code == 503 and r.json() == {"detail": OFF}, url
        assert str(tmp_path) not in r.text and "digest" not in r.text.lower()
    assert c.post("/api/jobs", json={"name": "selftest"}).status_code == 405
    assert c.get("/api/health").json() == {"ok": True}
    assert tree(db.parent) == before


def test_missing_snapshot_creates_nothing(tmp_path):
    c = mount(tmp_path / "absent" / "jobs.db")
    assert c.get("/api/jobs").status_code == 503
    assert not (tmp_path / "absent").exists()


def test_a_live_wal_database_is_not_a_snapshot(tmp_path):
    live = live_db(tmp_path)
    assert code_of(live) in ("writable", "missing")            # no manifest, writable
    live.chmod(0o444)
    assert code_of(live) == "missing"


def test_schema_mismatch_and_quick_check_are_enforced(tmp_path):
    db = publish(tmp_path)
    man = js.manifest_path(db)
    body = json.loads(man.read_text())
    body["schema_version"] = 7
    body["manifest_sha256"] = js._body_digest(body)
    rewrite(man, json.dumps(body).encode())
    assert code_of(db) == "schema"
    body["schema_version"] = 1                                  # well-formed manifest, but the file says v3
    body["manifest_sha256"] = js._body_digest(body)
    rewrite(man, json.dumps(body).encode())
    assert code_of(db) == "schema"


def test_row_counts_must_match_the_manifest(tmp_path):
    db = publish(tmp_path)
    man = js.manifest_path(db)
    body = json.loads(man.read_text())
    body["tables"]["jobs"] = 5
    body["manifest_sha256"] = js._body_digest(body)
    rewrite(man, json.dumps(body).encode())
    assert code_of(db) == "row_counts"


# ---------- while serving ----------

def test_sidecar_appearing_later_turns_the_api_off_and_stays_off(tmp_path):
    db = publish(tmp_path)
    c = mount(db)
    assert c.get("/api/jobs").status_code == 200
    Path(str(db) + "-journal").write_bytes(b"")
    assert c.get("/api/jobs").status_code == 503
    Path(str(db) + "-journal").unlink()
    assert c.get("/api/jobs").status_code == 503                # latched until restart
    assert c.get("/api/health").status_code == 200


def test_in_place_content_change_with_the_same_inode_is_detected_by_stat(tmp_path):
    db = publish(tmp_path)
    c = mount(db)
    assert c.get("/api/jobs").status_code == 200
    ino = db.stat().st_ino
    st = db.stat()
    data = bytearray(db.read_bytes())
    data[-5] ^= 1
    db.chmod(0o644)
    with open(db, "r+b") as f:                                  # same inode, same size
        f.write(bytes(data))
    db.chmod(0o444)
    os.utime(db, ns=(st.st_atime_ns, st.st_mtime_ns))           # even with the mtime put back, ctime moved
    assert db.stat().st_ino == ino and db.stat().st_size == st.st_size
    assert c.get("/api/jobs").status_code == 503


def test_timed_rehash_catches_a_change_the_stat_tuple_missed(tmp_path, monkeypatch):
    db = publish(tmp_path)
    now = [0.0]
    guard = js.SnapshotGuard(db, rehash_interval_s=60, clock=lambda: now[0])
    frozen = guard._stat_state()
    monkeypatch.setattr(guard, "_stat_state", lambda: frozen)   # an attacker who also restored every stat field
    data = bytearray(db.read_bytes())
    data[-5] ^= 1
    db.chmod(0o644)
    db.write_bytes(bytes(data))
    db.chmod(0o444)
    guard.check()                                               # before the timer: stat-only, passes (the documented window)
    now[0] = 61
    with pytest.raises(js.SnapshotUnavailableError) as e:
        guard.check()
    assert e.value.code == "digest" and guard.rehashes == 0
    with pytest.raises(js.SnapshotUnavailableError):
        guard.check()


def test_rehash_runs_on_the_timer_and_passes_for_an_intact_file(tmp_path):
    db = publish(tmp_path)
    now = [0.0]
    guard = js.SnapshotGuard(db, rehash_interval_s=10, clock=lambda: now[0])
    guard.check()
    now[0] = 11
    guard.check()
    assert guard.rehashes == 1 and guard.tripped is None


def test_replacing_the_published_file_changes_the_inode_and_turns_the_api_off(tmp_path):
    db = publish(tmp_path)
    c = mount(db)
    assert c.get("/api/jobs").status_code == 200
    js.export_snapshot(tmp_path / "live" / "live.db", tmp_path / "pub", name="jobs.db", replace=True)
    assert js.verify_snapshot(db)                               # the new pair is valid ...
    assert c.get("/api/jobs").status_code == 503                # ... but a running server must be restarted to adopt it
    assert c.get("/api/health").status_code == 200
    assert mount(db).get("/api/jobs").status_code == 200        # restart = remount


def test_manifest_edit_while_serving_turns_the_api_off(tmp_path):
    db = publish(tmp_path)
    c = mount(db)
    assert c.get("/api/jobs").status_code == 200
    man = js.manifest_path(db)
    rewrite(man, man.read_bytes())
    assert c.get("/api/jobs").status_code == 503


def test_serving_never_modifies_the_directory(tmp_path):
    db = publish(tmp_path)
    before = tree(db.parent)
    c = mount(db, HIPPARCHUS_JOBS_RUNNER="1", HIPPARCHUS_JOBS_ALLOW="selftest")
    for _ in range(3):
        c.get("/api/jobs")
    assert tree(db.parent) == before and sorted(os.listdir(db.parent)) == ["jobs.db", "jobs.db.snapshot.json"]
