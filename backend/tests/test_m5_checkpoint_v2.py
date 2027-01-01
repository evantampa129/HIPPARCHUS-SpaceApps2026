"""M5 MEDIUM 4: checkpoint format v2 (hash chain, optional HMAC, anchor file, strict resume, explicit reseal).

Offline; temporary directories only; no network, no real jobs database. Tests marked LIMIT document what the design does
NOT detect, so the limits stay visible and cannot silently change.
"""

import errno
import json
import os
import random
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from hipparchus import jobs
from hipparchus import jobs_checkpoint as jc
from hipparchus import manifest as mf

JOB = "a" * 64
OTHER = "b" * 64
HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent


# Open a checkpoint with the default job and attempt.
def mk(path, job=JOB, attempt=1, key=None, **kw):
    return jc.Checkpoint(path, job_id=job, attempt_id=attempt, key=key, **kw)


# Create a checkpoint with `n` rows and return it.
def fill(path, n=5, **kw):
    cp = mk(path, **kw)
    for i in range(n):
        cp.append({"item": i, "name": f"row-{i}"})
    return cp


# Write an operator key file with the given bytes and permissions.
def keyfile(tmp_path, data=b"k" * 40, name="op.key", mode=0o600):
    p = tmp_path / name
    p.write_bytes(data)
    p.chmod(mode)
    return p


# Path of the checkpoint file inside a fresh folder.
@pytest.fixture
def cp_path(tmp_path):
    return tmp_path / "ck" / "job.jsonl"


# ---------- format ----------

def test_v2_layout_header_rows_and_anchor(cp_path):
    cp = fill(cp_path, 3)
    lines = [json.loads(x) for x in cp_path.read_bytes().splitlines()]
    assert lines[0]["type"] == "header" and lines[0]["format_version"] == 2 and lines[0]["hash"] == "sha256"
    assert lines[0]["job_id"] == JOB and lines[0]["attempt_id"] == 1 and lines[0]["key_id"] is None
    assert [x["seq"] for x in lines[1:]] == [1, 2, 3]
    assert lines[2]["prev_digest"] == lines[1]["digest"] and lines[1]["prev_digest"] == lines[0]["digest"]
    anchor = json.loads(cp.anchor_path.read_bytes())
    assert anchor["row_count"] == 3 and anchor["head_digest"] == lines[3]["digest"] and anchor["key_id"] is None
    assert cp.verify()["rows"] == 3 and cp.done("item") == {0, 1, 2} and cp.label == "v2-sha256"


def test_unknown_format_version_is_refused(cp_path):
    fill(cp_path, 2)
    lines = cp_path.read_bytes().splitlines()
    head = json.loads(lines[0])
    head["format_version"] = 3
    cp_path.write_bytes(mf.canonical(head).encode() + b"\n" + b"\n".join(lines[1:]) + b"\n")
    with pytest.raises(jc.JobCheckpointCorrupt, match="unsupported checkpoint format version"):
        mk(cp_path).rows()


def test_reading_and_constructing_creates_nothing(tmp_path):
    p = tmp_path / "nothing" / "c.jsonl"
    cp = mk(p)
    assert cp.rows() == [] and cp.done() == set() and cp.recover() == 0 and cp.finish() is None
    assert not (tmp_path / "nothing").exists()


# ---------- tamper / delete / reorder / truncate / rollback / cross-job ----------

def test_tampered_row_is_detected_and_bytes_are_kept(cp_path):
    cp = fill(cp_path)
    edited = cp_path.read_bytes().replace(b'"item":2', b'"item":9')
    cp_path.write_bytes(edited)
    with pytest.raises(jc.JobCheckpointCorrupt, match="corrupt committed job checkpoint row"):
        cp.rows()
    with pytest.raises(jc.JobCheckpointError):
        cp.done("item")                       # done() fails closed: no partial answer
    assert cp_path.read_bytes() == edited


def test_deleted_middle_row_and_reordered_and_duplicated_rows(cp_path):
    fill(cp_path)
    good = cp_path.read_bytes().splitlines(keepends=True)
    for name, lines in {"delete": good[:3] + good[4:], "reorder": good[:2] + [good[3], good[2]] + good[4:],
                        "duplicate": good[:3] + [good[2]] + good[3:]}.items():
        cp_path.write_bytes(b"".join(lines))
        with pytest.raises(jc.JobCheckpointCorrupt):
            mk(cp_path).rows()


def test_truncation_at_a_row_boundary_is_detected_by_the_anchor(cp_path):
    fill(cp_path)
    good = cp_path.read_bytes().splitlines(keepends=True)
    cp_path.write_bytes(b"".join(good[:-1]))           # a perfectly valid chain, one row shorter
    with pytest.raises(jc.JobCheckpointAnchor, match="shorter than its anchor"):
        mk(cp_path).done("item")


def test_replacement_by_an_older_valid_file_is_detected(cp_path, tmp_path):
    cp = fill(cp_path, 2)
    old = cp_path.read_bytes()
    cp.append({"item": 2})
    cp.append({"item": 3})
    cp_path.write_bytes(old)                           # the older file is itself a valid chain
    with pytest.raises(jc.JobCheckpointAnchor):
        mk(cp_path).rows()


def test_LIMIT_replacing_both_file_and_anchor_with_an_older_pair_is_not_detected_unkeyed_or_keyed(cp_path, tmp_path):
    for key in (None, jc.load_key(keyfile(tmp_path), env={})):
        path = tmp_path / f"p{bool(key)}" / "c.jsonl"
        cp = fill(path, 2, key=key)
        old_file, old_anchor = path.read_bytes(), cp.anchor_path.read_bytes()
        cp.append({"item": 2})
        path.write_bytes(old_file)
        cp.anchor_path.write_bytes(old_anchor)
        assert mk(path, key=key).done("item") == {0, 1}   # LIMIT: an old, once-genuine pair is accepted (needs a counter)


def test_LIMIT_unkeyed_attacker_who_writes_both_files_forges_a_valid_checkpoint(cp_path):
    """Unkeyed mode is integrity against accidents, not authentication (documented in jobs_checkpoint.py)."""
    fill(cp_path, 3)
    forger = mk(cp_path.with_name("forged.jsonl"))
    for i in (0, 1, 2, 3, 4, 5):                       # work that never ran
        forger.append({"item": i})
    cp_path.write_bytes(forger.path.read_bytes())
    cp_path.with_name("job.jsonl.anchor").write_bytes(forger.anchor_path.read_bytes())
    assert mk(cp_path).done("item") == {0, 1, 2, 3, 4, 5}


def test_keyed_chain_refuses_the_same_forgery(tmp_path):
    key = jc.load_key(keyfile(tmp_path), env={})
    path = tmp_path / "k" / "job.jsonl"
    fill(path, 3, key=key)
    forged = mk(tmp_path / "k" / "forged.jsonl")               # attacker without the key can only write an unkeyed chain
    for i in range(6):
        forged.append({"item": i})
    path.write_bytes(forged.path.read_bytes())
    path.with_name("job.jsonl.anchor").write_bytes(forged.anchor_path.read_bytes())
    with pytest.raises(jc.JobCheckpointKeyError, match="not keyed"):
        mk(path, key=key).done("item")


def test_cross_job_reuse_is_refused(cp_path, tmp_path):
    fill(cp_path, 3)
    other = tmp_path / "ck" / "other.jsonl"
    other.write_bytes(cp_path.read_bytes())
    other.with_name("other.jsonl.anchor").write_bytes(cp_path.with_name("job.jsonl.anchor").read_bytes())
    with pytest.raises(jc.JobCheckpointBinding, match="another job"):
        mk(other, job=OTHER).done("item")


def test_rewriting_job_id_in_every_row_still_fails_the_digests(cp_path, tmp_path):
    fill(cp_path, 3)
    other = tmp_path / "ck" / "other.jsonl"
    other.write_bytes(cp_path.read_bytes().replace(JOB.encode(), OTHER.encode()))
    other.with_name("other.jsonl.anchor").write_bytes(cp_path.with_name("job.jsonl.anchor").read_bytes().replace(JOB.encode(), OTHER.encode()))
    with pytest.raises(jc.JobCheckpointError):
        mk(other, job=OTHER).done("item")


def test_header_mismatch_and_missing_file_or_anchor(cp_path):
    fill(cp_path, 2)
    anchor = cp_path.with_name("job.jsonl.anchor")
    saved = anchor.read_bytes()
    anchor.unlink()
    with pytest.raises(jc.JobCheckpointAnchor, match="anchor is missing"):
        mk(cp_path).rows()
    anchor.write_bytes(saved)
    head = json.loads(cp_path.read_bytes().splitlines()[0])
    head["hash"] = "hmac-sha256"
    lines = cp_path.read_bytes().splitlines(keepends=True)
    cp_path.write_bytes(mf.canonical(head).encode() + b"\n" + b"".join(lines[1:]))
    with pytest.raises(jc.JobCheckpointKeyError):
        mk(cp_path).rows()
    cp_path.write_bytes(b"".join(lines))
    cp_path.unlink()
    with pytest.raises(jc.JobCheckpointAnchor, match="file is missing"):
        mk(cp_path).done()


def test_wrong_attempt_rows_from_a_later_attempt_and_decreasing_attempts(cp_path):
    fill(cp_path, 2, attempt=2)
    with pytest.raises(jc.JobCheckpointBinding, match="later attempt"):
        mk(cp_path, attempt=1, bound_attempt=True).rows()
    assert mk(cp_path, attempt=1).rows()                         # an observer (not bound) may read
    with pytest.raises(jc.JobCheckpointBinding, match="older than the last"):
        mk(cp_path, attempt=1).append({"item": 9})


# ---------- keys ----------

def test_wrong_missing_and_downgraded_key_fail_closed(tmp_path):
    k1 = jc.load_key(keyfile(tmp_path, b"1" * 40, "a.key"), env={})
    k2 = jc.load_key(keyfile(tmp_path, b"2" * 40, "b.key"), env={})
    p = tmp_path / "k.jsonl"
    cp = fill(p, 3, key=k1)
    assert cp.label == "v2-hmac-sha256" and json.loads(p.read_bytes().splitlines()[0])["key_id"] == k1[1]
    assert mk(p, key=k1).done("item") == {0, 1, 2}
    with pytest.raises(jc.JobCheckpointKeyError):
        mk(p, key=k2).rows()                                   # wrong key (different id)
    wrong_same_id = (k2[0], k1[1])
    with pytest.raises(jc.JobCheckpointKeyError, match="wrong key"):
        mk(p, key=wrong_same_id).rows()
    with pytest.raises(jc.JobCheckpointKeyError, match="no key is configured"):
        mk(p, key=None).rows()
    with pytest.raises(jc.JobCheckpointKeyError):
        mk(p, key=None).append({"item": 7})
    assert mk(p, key=k1).done("item") == {0, 1, 2}


def test_key_file_rules(tmp_path, monkeypatch):
    assert jc.load_key(env={}) is None
    good = keyfile(tmp_path)
    key, key_id = jc.load_key(good, env={})
    assert len(key) == 40 and len(key_id) == 16
    monkeypatch.setenv(jc.KEY_FILE_ENV, str(good))
    assert jc.Checkpoint(tmp_path / "e.jsonl", job_id=JOB).key_id == key_id          # the environment is the default source
    with pytest.raises(jc.JobCheckpointKeyError, match="0600"):
        jc.load_key(keyfile(tmp_path, name="open.key", mode=0o644), env={})
    with pytest.raises(jc.JobCheckpointKeyError, match="at least|hold"):
        jc.load_key(keyfile(tmp_path, b"short", "short.key"), env={})
    link = tmp_path / "link.key"
    link.symlink_to(good)
    with pytest.raises(jc.JobCheckpointKeyError):
        jc.load_key(link, env={})
    with pytest.raises(jc.JobCheckpointKeyError, match="missing"):
        jc.load_key(tmp_path / "absent.key", env={})
    with pytest.raises(jc.JobCheckpointKeyError, match="repository"):   # refused before the file is even opened
        jc.load_key(Path(jc.__file__), env={})
    bad = keyfile(tmp_path, name="env.key", mode=0o666)
    monkeypatch.setenv(jc.KEY_FILE_ENV, str(bad))
    with pytest.raises(jc.JobCheckpointKeyError):            # a configured but unusable key never becomes "no key"
        jc.Checkpoint(tmp_path / "x.jsonl", job_id=JOB)


# ---------- legacy and reseal ----------

LEGACY = [{"item": 0}, {"item": 1, "extra": "x"}]


# Write an old-format checkpoint file, with or without per-row hashes.
def legacy_file(path, rows=LEGACY, hashed=True):
    out = []
    for r in rows:
        out.append({"row": r, "_hipparchus_row_sha256": mf.sha256_text(mf.canonical(r))} if hashed else r)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"".join(mf.canonical(x).encode() + b"\n" for x in out))


@pytest.mark.parametrize("hashed", [True, False])
def test_legacy_checkpoint_is_refused_in_strict_mode_and_readable_only_in_legacy_mode(cp_path, hashed):
    legacy_file(cp_path, hashed=hashed)
    before = cp_path.read_bytes()
    with pytest.raises(jc.JobCheckpointLegacy, match="legacy"):
        mk(cp_path).done("item")
    with pytest.raises(jc.JobCheckpointLegacy):
        mk(cp_path).append({"item": 2})
    leg = mk(cp_path, mode="legacy")
    assert leg.rows() == LEGACY and leg.done("item") == {0, 1} and leg.label == "legacy-unauthenticated" and leg.legacy
    with pytest.raises(jc.JobCheckpointLegacy, match="read-only"):
        leg.append({"item": 2})
    assert leg.recover() == 0
    assert cp_path.read_bytes() == before and not cp_path.with_name("job.jsonl.anchor").exists()


def test_legacy_mode_does_not_repair_a_torn_legacy_tail_and_rejects_a_corrupt_row(cp_path):
    legacy_file(cp_path)
    with open(cp_path, "ab") as f:
        f.write(b'{"item": 2, "tru')
    leg = mk(cp_path, mode="legacy")
    assert leg.done("item") == {0, 1}
    assert cp_path.read_bytes().endswith(b'"tru')
    legacy_file(cp_path)
    cp_path.write_bytes(cp_path.read_bytes().replace(b'"item":1', b'"item":7'))
    with pytest.raises(jc.JobCheckpointCorrupt):
        mk(cp_path, mode="legacy").rows()


def test_reseal_converts_records_the_old_sha_and_logs(cp_path, tmp_path):
    legacy_file(cp_path)
    old = cp_path.read_bytes()
    seen = []
    rec = jc.reseal_legacy(cp_path, job_id=JOB, attempt_id=3, operator="alice", reason="legacy run kept by decision",
                           key=None, log=lambda event, **f: seen.append((event, f)))
    import hashlib
    assert rec["sha256"] == hashlib.sha256(old).hexdigest() and rec["rows"] == 2 and rec["operator"] == "alice"
    archive = cp_path.with_name(f"job.jsonl.legacy.{rec['sha256'][:8]}")
    assert archive.read_bytes() == old                       # the original is kept byte for byte
    cp = mk(cp_path, attempt=3, bound_attempt=True)
    assert cp.rows() == LEGACY and cp.verify()["resealed_from"]["sha256"] == rec["sha256"]
    cp.append({"item": 2})
    assert mk(cp_path, attempt=3).done("item") == {0, 1, 2}
    entry = json.loads(cp_path.with_name("job.jsonl.reseal.log").read_text().splitlines()[-1])
    assert entry["event"] == "checkpoint_resealed" and entry["operator"] == "alice" and entry["old_file"] == archive.name
    assert seen and seen[0][0] == "checkpoint_resealed"
    with pytest.raises(jc.JobCheckpointError, match="already in format v2"):
        jc.reseal_legacy(cp_path, job_id=JOB, attempt_id=3, operator="alice", reason="again", key=None)


def test_reseal_refuses_bad_input(cp_path, tmp_path):
    with pytest.raises(jc.JobCheckpointError, match="no checkpoint"):
        jc.reseal_legacy(cp_path, job_id=JOB, attempt_id=1, operator="alice", reason="x", key=None)
    legacy_file(cp_path)
    with pytest.raises(ValueError):
        jc.reseal_legacy(cp_path, job_id=JOB, attempt_id=1, operator="", reason="x", key=None)
    with pytest.raises(ValueError):
        jc.reseal_legacy(cp_path, job_id=JOB, attempt_id=1, operator="alice", reason=" ", key=None)
    with open(cp_path, "ab") as f:
        f.write(b'{"item": 2')
    with pytest.raises(jc.JobCheckpointTorn):
        jc.reseal_legacy(cp_path, job_id=JOB, attempt_id=1, operator="alice", reason="x", key=None)


def test_reseal_cli_and_verify_cli(tmp_path, capsys):
    store = jobs.JobStore(tmp_path / "jobs.db", input_root=tmp_path)
    job, _ = store.submit("selftest", {})
    p = store.work_dir / "checkpoints" / f"{job.job_id}.jsonl"
    legacy_file(p)
    assert jobs.main(["checkpoint-verify", "--db", str(store.path), "--job", job.job_id]) == 1       # legacy, strict
    assert "JobCheckpointLegacy" in capsys.readouterr().out
    assert jobs.main(["checkpoint-reseal", "--db", str(store.path), "--job", job.job_id, "--operator", "op",
                      "--reason", "test"]) == 0
    capsys.readouterr()
    assert jobs.main(["checkpoint-verify", "--db", str(store.path), "--job", job.job_id]) == 0
    assert json.loads(capsys.readouterr().out)["rows"] == 2
    assert jobs.main(["checkpoint-verify", "--db", str(tmp_path / "none.db"), "--job", job.job_id]) == 1


# ---------- torn append, anchor crash, disk full ----------

def test_torn_line_raises_on_read_and_recover_cuts_only_the_tail(cp_path):
    cp = fill(cp_path, 3)
    good = cp_path.read_bytes()
    with open(cp_path, "ab") as f:
        f.write(b'{"seq":4,"job_id":"aaaa')
    with pytest.raises(jc.JobCheckpointTorn):
        mk(cp_path).rows()
    with pytest.raises(jc.JobCheckpointTorn):
        mk(cp_path).append({"item": 4})                       # an append never silently continues over a torn tail
    fresh = mk(cp_path)
    assert fresh.recover() > 0 and fresh.repaired_bytes > 0 and cp_path.read_bytes() == good
    fresh.append({"item": 3})
    assert mk(cp_path).done("item") == {0, 1, 2, 3} and cp.verify()["rows"] == 4


def test_recover_does_not_hide_other_damage(cp_path):
    fill(cp_path, 3)
    cp_path.write_bytes(cp_path.read_bytes().replace(b'"item":1', b'"item":8') + b'{"seq":4')
    with pytest.raises(jc.JobCheckpointCorrupt):
        mk(cp_path).recover()


@pytest.mark.parametrize("delay", [0.05, 0.12, 0.2, 0.33])
def test_sigkill_during_appends_leaves_a_recoverable_prefix(tmp_path, delay):
    path = tmp_path / "kill.jsonl"
    code = ("import sys; from hipparchus import jobs_checkpoint as jc\n"
            f"cp = jc.Checkpoint({str(path)!r}, job_id={JOB!r}, attempt_id=1, key=None)\n"
            "i = 0\n"
            "while True:\n"
            "    cp.append({'item': i, 'pad': 'x' * 200000}); i += 1\n")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(HERE), str(BACKEND)])}
    proc = subprocess.Popen([sys.executable, "-c", code], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 20
        while not path.exists() or path.stat().st_size < 400_000:
            assert time.monotonic() < deadline and proc.poll() is None, "writer did not start"
            time.sleep(0.01)
        time.sleep(delay)
    finally:
        proc.send_signal(signal.SIGKILL)
        proc.wait(10)
    cp = mk(path)
    try:
        cp.rows()
    except jc.JobCheckpointTorn:
        assert cp.recover() > 0
    rows = cp.rows()
    assert rows and [r["item"] for r in rows] == list(range(len(rows)))
    cp.append({"item": len(rows), "pad": ""})
    assert len(mk(path).rows()) == len(rows) + 1


def test_crash_between_append_and_anchor_leaves_a_longer_file_that_still_verifies(cp_path, monkeypatch):
    cp = fill(cp_path, 2)
    real = jc.atomic_write_bytes

    # Anchor write that fails as if the process crashed before replacing it.
    def die(path, data, mode=0o644):
        raise OSError(errno.EIO, "simulated crash before the anchor was replaced")
    monkeypatch.setattr(jc, "atomic_write_bytes", die)
    with pytest.raises(OSError):
        cp.append({"item": 2})
    monkeypatch.setattr(jc, "atomic_write_bytes", real)
    fresh = mk(cp_path)
    assert fresh.done("item") == {0, 1, 2}                       # file longer than the anchor: allowed
    assert json.loads(fresh.anchor_path.read_bytes())["row_count"] == 2
    fresh.finish()
    assert json.loads(fresh.anchor_path.read_bytes())["row_count"] == 3


def test_anchor_is_replaced_atomically_never_half_written(cp_path, monkeypatch):
    cp = fill(cp_path, 1)
    before = cp.anchor_path.read_bytes()
    real_replace = os.replace

    # Rename that fails as if the process crashed before it.
    def boom(a, b):
        raise OSError(errno.EIO, "crash before rename")
    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        cp.append({"item": 1})
    monkeypatch.setattr(os, "replace", real_replace)
    assert cp.anchor_path.read_bytes() == before                  # the old anchor is intact
    assert not [p for p in cp_path.parent.iterdir() if ".tmp-" in p.name]   # temp file cleaned up


def test_disk_full_during_append_is_rolled_back_and_explicit(cp_path, monkeypatch):
    cp = fill(cp_path, 2)
    good = cp_path.read_bytes()
    real = os.write
    calls = []

    # Write that puts half a row on disk and then fails with "disk full".
    def short_write(fd, data):
        if not calls and fd != 1 and len(data) > 100:
            calls.append(1)
            real(fd, bytes(data[:40]))                           # half a row reaches the disk, then ENOSPC
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(fd, data)
    monkeypatch.setattr(os, "write", short_write)
    with pytest.raises(jc.JobCheckpointError, match="rolled back"):
        cp.append({"item": 2, "pad": "y" * 300})
    monkeypatch.setattr(os, "write", real)
    assert cp_path.read_bytes() == good and mk(cp_path).done("item") == {0, 1}
    cp.append({"item": 2})
    assert mk(cp_path).done("item") == {0, 1, 2}


def test_anchor_every_window_is_the_documented_limit(cp_path):
    cp = fill(cp_path, 4, anchor_every=3)
    assert json.loads(cp.anchor_path.read_bytes())["row_count"] == 3
    good = cp_path.read_bytes().splitlines(keepends=True)
    cp_path.write_bytes(b"".join(good[:3]))                       # header + 2 rows: below the anchor
    with pytest.raises(jc.JobCheckpointAnchor):
        mk(cp_path).rows()
    cp_path.write_bytes(b"".join(good[:4]))                       # LIMIT: cutting back to the anchored count is invisible
    assert len(mk(cp_path).rows()) == 3


# ---------- property-style randomized tamper ----------

# Return a tampered copy of the good lines, using one random kind of change.
def _mutations(good_lines, rng):
    n = len(good_lines)
    kind = rng.choice(["flip", "delete", "swap", "duplicate", "truncate_last", "drop_newline", "replace_line"])
    lines = list(good_lines)
    i = rng.randrange(1, n)                       # a row line (the header is covered by its own tests)
    if kind == "flip":
        b = bytearray(lines[i])
        j = rng.randrange(0, len(b) - 1)          # not the newline
        b[j] ^= 1 << rng.randrange(0, 7)          # keep it ASCII so the damage is structural, not an encoding accident
        lines[i] = bytes(b)
    elif kind == "delete":
        del lines[i]
    elif kind == "swap":
        k = rng.randrange(1, n)
        if k == i:
            k = 1 if i != 1 else 2
        lines[i], lines[k] = lines[k], lines[i]
    elif kind == "duplicate":
        lines.insert(i, lines[i])
    elif kind == "truncate_last":
        lines = lines[:-1]
    elif kind == "drop_newline":
        lines[-1] = lines[-1].rstrip(b"\n")
    else:
        lines[i] = lines[i].replace(b'"item":', b'"item":1', 1) if b'"item":' in lines[i] else lines[i][:-2] + b" \n"
    return kind, b"".join(lines)


def test_property_any_single_row_tamper_is_detected(cp_path):
    cp = fill(cp_path, 7)
    good = cp_path.read_bytes()
    good_lines = good.splitlines(keepends=True)
    rng = random.Random(20260426)
    detected = {}
    for _ in range(400):
        kind, mutated = _mutations(good_lines, rng)
        if mutated == good:
            continue
        cp_path.write_bytes(mutated)
        with pytest.raises(jc.JobCheckpointError):
            mk(cp_path).done("item")
        detected[kind] = detected.get(kind, 0) + 1
    cp_path.write_bytes(good)
    assert mk(cp_path).done("item") == set(range(7))
    assert len(detected) >= 6 and sum(detected.values()) >= 300      # the generator really exercised the kinds


def test_property_keyed_chain_detects_a_recomputed_unkeyed_chain_for_every_row_count(tmp_path):
    key = jc.load_key(keyfile(tmp_path), env={})
    for n in (1, 2, 5):
        p = tmp_path / f"n{n}.jsonl"
        fill(p, n, key=key)
        forged = fill(tmp_path / f"f{n}.jsonl", n)
        p.write_bytes(forged.path.read_bytes())
        p.with_name(p.name + ".anchor").write_bytes(forged.anchor_path.read_bytes())
        with pytest.raises(jc.JobCheckpointKeyError):
            mk(p, key=key).done("item")


# ---------- concurrent appenders ----------

def test_concurrent_threads_append_one_valid_chain(cp_path):
    errs = []

    # One writer thread appending 25 rows to the shared checkpoint.
    def worker(w):
        try:
            cp = mk(cp_path)
            for i in range(25):
                cp.append({"w": w, "i": i})
        except Exception as exc:  # pragma: no cover
            errs.append(exc)
    threads = [threading.Thread(target=worker, args=(w,)) for w in range(8)]
    [t.start() for t in threads]
    [t.join(60) for t in threads]
    assert not errs
    rows = mk(cp_path).rows()
    assert len(rows) == 200 and len({(r["w"], r["i"]) for r in rows}) == 200
    assert [json.loads(x)["seq"] for x in cp_path.read_bytes().splitlines()[1:]] == list(range(1, 201))


def test_concurrent_processes_append_one_valid_chain_and_readers_never_see_a_half_row(tmp_path):
    path = tmp_path / "proc.jsonl"
    code = ("import sys; from hipparchus import jobs_checkpoint as jc\n"
            f"cp = jc.Checkpoint({str(path)!r}, job_id={JOB!r}, attempt_id=1, key=None)\n"
            "w = int(sys.argv[1])\n"
            "for i in range(20): cp.append({'w': w, 'i': i, 'pad': 'z' * 20000})\n")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(HERE), str(BACKEND)])}
    procs = [subprocess.Popen([sys.executable, "-c", code, str(w)], env=env) for w in range(4)]
    seen = 0
    while any(p.poll() is None for p in procs):
        seen = max(seen, len(mk(path).rows()))                     # a locked read: never a torn row, never an exception
    assert all(p.wait(60) == 0 for p in procs)
    rows = mk(path).rows()
    assert len(rows) == 80 and len({(r["w"], r["i"]) for r in rows}) == 80 and seen <= 80
    for w in range(4):
        assert [r["i"] for r in rows if r["w"] == w] == list(range(20))


# ---------- store and runner integration ----------

def test_store_checkpoint_is_bound_to_the_job_and_attempt(tmp_path):
    store = jobs.JobStore(tmp_path / "jobs.db", input_root=tmp_path)
    job, _ = store.submit("selftest", {})
    cp = store.checkpoint(job.job_id)
    cp.append({"step": 0})
    assert store.checkpoint(job.job_id).rows() == [{"step": 0}]
    other, _ = store.submit("selftest", {"value": "other"})
    shutil_target = store.work_dir / "checkpoints" / f"{other.job_id}.jsonl"
    shutil_target.write_bytes(cp.path.read_bytes())
    shutil_target.with_name(shutil_target.name + ".anchor").write_bytes(cp.anchor_path.read_bytes())
    with pytest.raises(jc.JobCheckpointBinding):
        store.checkpoint(other.job_id).done("step")
    assert jobs.Checkpoint is jc.Checkpoint


def test_a_job_resumes_only_from_a_verified_checkpoint(tmp_path):
    store = jobs.JobStore(tmp_path / "jobs.db", input_root=tmp_path)
    job, _ = store.submit("selftest", {"steps": 3}, max_attempts=2)
    r = jobs.Runner(store, ["hipparchus.jobs_registry"], poll_s=0.05)
    assert r.run(max_seconds=30)["drained"]
    saved = store.get(job.job_id)
    assert saved.state == jobs.SUCCEEDED and saved.result["steps_done"] == 3
    cp = store.checkpoint(job.job_id)
    assert cp.verify()["rows"] == 3
    assert json.loads(cp.anchor_path.read_bytes())["row_count"] == 3     # finish() anchored the head


def test_a_tampered_checkpoint_fails_the_attempt_instead_of_skipping_work(tmp_path):
    store = jobs.JobStore(tmp_path / "jobs.db", input_root=tmp_path)
    job, _ = store.submit("selftest", {"steps": 3}, max_attempts=1)
    cp = store.checkpoint(job.job_id)
    cp.append({"step": 0})
    cp.append({"step": 1})
    cp.path.write_bytes(cp.path.read_bytes().replace(b'"step":1', b'"step":2'))     # forged progress
    jobs.Runner(store, ["hipparchus.jobs_registry"], poll_s=0.05).run(max_seconds=30)
    saved = store.get(job.job_id)
    assert saved.state == jobs.FAILED and not saved.has_result
    assert "corrupt committed job checkpoint row" in (saved.error or "")


def test_progress_route_helper_counts_verified_rows_and_ignores_an_inflight_tail(cp_path):
    fill(cp_path, 3)
    data = cp_path.read_bytes() + b'{"seq":4,"jo'
    assert jc.Checkpoint.count_rows(data, JOB, key=None) == 3
    with pytest.raises(jc.JobCheckpointError):
        jc.Checkpoint.count_rows(data.replace(b'"item":1', b'"item":5'), JOB, key=None)
