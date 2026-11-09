"""Stage checkpoint with compatibility refusal (hipparchus/checkpoint.py). Offline, tmp files only."""

import json
import os
from pathlib import Path

import pytest
from hipparchus.checkpoint import (
    COMPLETED_AND_VALIDATED,
    COMPLETED_WITH_NEGATIVE_RESULT,
    FAILED,
    INCOMPLETE,
    CheckpointCorrupt,
    CheckpointError,
    CheckpointFinished,
    CheckpointIncompatible,
    CheckpointLocked,
    CheckpointMismatch,
    RunCheckpoint,
    StageFailed,
    run_stages,
)


# Temporary workspace with a data file and a script file.
@pytest.fixture
def ws(tmp_path):
    (tmp_path / "data.txt").write_text("rows")
    (tmp_path / "script.py").write_text("# v1\n")
    return tmp_path


# Open a run checkpoint in the workspace with a standard config.
def open_cp(ws, run_id="r1", config=None, force_new=False, **kw):
    return RunCheckpoint(ws / "run.ckpt.json", run_id, config={"thr": 3.0, "seed": 7} if config is None else config,
                         inputs=[ws / "data.txt"], code_file=ws / "script.py", root=ws, force_new=force_new, **kw)


def test_atomic_write_survives_a_crash_between_temp_and_replace(ws, monkeypatch):
    cp = open_cp(ws)
    cp.record_stage("a", {"x": 1})
    cp.close()
    before = (ws / "run.ckpt.json").read_bytes()
    real = os.replace

    # Stand-in for os.replace that simulates a power cut.
    def crash(src, dst):
        raise OSError("power cut")
    monkeypatch.setattr(os, "replace", crash)
    cp2 = None
    with pytest.raises(OSError):
        cp2 = open_cp(ws)
        cp2.record_stage("b", {"x": 2})
    monkeypatch.setattr(os, "replace", real)
    if cp2:
        cp2.close()
    assert (ws / "run.ckpt.json").read_bytes() == before                  # the old document is whole
    # An orphaned partial temp file (hard crash, nothing cleaned up) is ignored by the next open.
    (ws / ".run.ckpt.json.zzzz.tmp").write_bytes(b'{"half": ')
    with open_cp(ws) as cp3:
        assert cp3.done_stages() == ["a"] and cp3.stage_result("a") == {"x": 1}


def test_resume_skips_completed_stages_and_returns_stored_results(ws):
    calls = []

    # Make a stage function that records its name and returns a value.
    def mk(name, value):
        def fn(prev):
            calls.append(name)
            return {"v": value, "prev": sorted(prev)}
        return fn
    stages = [("s1", mk("s1", 1)), ("s2", mk("s2", 2)), ("s3", mk("s3", 3.125))]
    with open_cp(ws) as cp:
        first = run_stages(stages, cp)
    assert calls == ["s1", "s2", "s3"] and first["s3"]["v"] == 3.125
    calls.clear()
    with open_cp(ws) as cp:
        again = run_stages(stages, cp)
    assert calls == [] and again == first                                    # deterministic recovery, nothing recomputed


def test_failure_is_recorded_and_the_next_run_resumes_at_the_failed_stage(ws):
    state = {"boom": True}

    # Stage that fails while the test says so, with a message that has a home path and a token in it.
    def s2(prev):
        if state["boom"]:
            raise RuntimeError(f"bad {Path.home()}/x token=abc123")
        return "ok"
    stages = [("s1", lambda p: "one"), ("s2", s2)]
    with open_cp(ws) as cp:
        with pytest.raises(StageFailed):
            run_stages(stages, cp)
        assert cp.status == FAILED and cp.done_stages() == ["s1"]
        assert str(Path.home()) not in cp.failures[0]["error"] and "abc123" not in cp.failures[0]["error"]
    state["boom"] = False
    with open_cp(ws) as cp:
        assert cp.status == INCOMPLETE                                       # a resume is an attempt in progress
        assert run_stages(stages, cp) == {"s1": "one", "s2": "ok"}


@pytest.mark.parametrize("change", ["config", "input", "code", "seed"])
def test_changed_config_input_or_code_is_refused(ws, change):
    with open_cp(ws) as cp:
        cp.record_stage("a", 1)
    kw = {}
    if change == "config":
        kw["config"] = {"thr": 3.5, "seed": 7}
    if change == "seed":
        kw["config"] = {"thr": 3.0, "seed": 8}
    if change == "input":
        (ws / "data.txt").write_text("rows changed")
    if change == "code":
        (ws / "script.py").write_text("# v2\n")
    with pytest.raises(CheckpointIncompatible) as e:
        open_cp(ws, **kw)
    expect = {"config": "config", "seed": "config", "input": "inputs", "code": "code"}[change]
    assert expect in e.value.differences
    # The refusal changed nothing: the old document is still resumable by the matching invocation.
    (ws / "data.txt").write_text("rows")
    (ws / "script.py").write_text("# v1\n")
    with open_cp(ws) as cp:
        assert cp.stage_result("a") == 1


def test_different_run_id_is_refused(ws):
    open_cp(ws, "r1").close()
    with pytest.raises(CheckpointMismatch):
        open_cp(ws, "r2")


def test_corrupt_checkpoint_is_detected_not_reused(ws):
    open_cp(ws).close()
    p = ws / "run.ckpt.json"
    p.write_text(p.read_text()[:40])                                          # truncated
    with pytest.raises(CheckpointCorrupt):
        open_cp(ws)
    doc = json.loads('{"schema": "hipparchus.checkpoint/1", "run_id": "r1", "status": "INCOMPLETE", "stages": {}, "checksum": "0"}')
    p.write_text(json.dumps(doc))                                             # well-formed but wrong checksum
    with pytest.raises(CheckpointCorrupt):
        open_cp(ws)
    # A tampered stage result is caught by the checksum as well.
    p.unlink()
    with open_cp(ws) as cp:
        cp.record_stage("a", {"x": 1})
    d = json.loads(p.read_text())
    d["stages"]["a"]["result"] = {"x": 999}
    p.write_text(json.dumps(d))
    with pytest.raises(CheckpointCorrupt):
        open_cp(ws)


def test_status_transitions_and_validation_is_never_inferred(ws):
    with open_cp(ws, expected_stages=["a", "b"]) as cp:
        assert cp.status == INCOMPLETE
        cp.record_stage("a", 1)
        with pytest.raises(CheckpointError, match="not recorded"):
            cp.finish()                                                       # cannot be complete with a stage missing
        assert cp.finish(complete=False) == INCOMPLETE
        cp.record_stage("b", 2)
        assert cp.finish() == COMPLETED_WITH_NEGATIVE_RESULT                  # the default completion
        with pytest.raises(CheckpointFinished):
            cp.record_stage("c", 3)
        with pytest.raises(CheckpointFinished):
            cp.finish(validated=True, approved_by="rev")
    with open_cp(ws, expected_stages=["a", "b"]) as cp:                       # reopening does not change the status
        assert cp.status == COMPLETED_WITH_NEGATIVE_RESULT and cp.validated_by is None


@pytest.mark.parametrize("bad", ["yes", 1, None])
def test_validated_requires_literal_true_and_a_reviewer(ws, bad):
    with open_cp(ws) as cp:
        cp.record_stage("a", 1)
        with pytest.raises(CheckpointError):
            cp.finish(validated=True)                                         # no reviewer
        with pytest.raises(CheckpointError):
            cp.finish(validated=True, approved_by="  ")
        if bad is not None:
            with pytest.raises(CheckpointError):
                cp.finish(validated=bad, approved_by="rev")                   # truthy is not True
        assert cp.status == INCOMPLETE


def test_explicit_validation_by_a_named_reviewer(ws):
    # The stage list is declared (it is part of the run identity) and every declared stage is recorded.
    with open_cp(ws, expected_stages=["a"]) as cp:
        cp.record_stage("a", 1)
        assert cp.finish(validated=True, approved_by="Reviewer A") == COMPLETED_AND_VALIDATED
    with open_cp(ws, expected_stages=["a"]) as cp:
        assert cp.validated_by == "Reviewer A"


def test_failed_stage_prevents_validation_even_if_result_was_already_recorded(ws):
    with open_cp(ws, expected_stages=["a"]) as cp:
        cp.record_stage("a", 1)
        cp.record_failure("a", "stage later failed")
        with pytest.raises(CheckpointError, match="recorded failures"):
            cp.finish(validated=True, approved_by="Reviewer A")


def test_checkpoint_environment_and_auth_tag_are_verified(ws, monkeypatch):
    from hipparchus import checkpoint, manifest

    key = b"k" * 32
    with open_cp(ws, integrity_key=key) as cp:
        with pytest.raises(ValueError, match="finite"):
            cp.record_stage("a", {"x": float("nan")})
        assert cp.done_stages() == []
        cp.record_stage("a", {"recorded": 1})
    with pytest.raises(CheckpointCorrupt):
        open_cp(ws)
    with monkeypatch.context() as m:
        environment = manifest.environment()
        m.setattr(manifest, "environment", lambda: {**environment, "python": "changed"})
        with pytest.raises(CheckpointIncompatible, match="environment"):
            open_cp(ws, integrity_key=key)
    p = ws / "run.ckpt.json"
    doc = json.loads(p.read_text())
    doc["stages"]["a"]["result"] = {"recorded": 2}
    doc["checksum"] = checkpoint._checksum({k: v for k, v in doc.items() if k not in ("checksum", "auth_tag")})
    p.write_text(json.dumps(doc))
    with pytest.raises(CheckpointCorrupt):
        open_cp(ws, integrity_key=key)


def test_force_new_archives_the_old_checkpoint_and_reuses_nothing(ws):
    with open_cp(ws) as cp:
        cp.record_stage("a", {"old": True})
        cp.finish()
    old = (ws / "run.ckpt.json").read_bytes()
    (ws / "script.py").write_text("# v2\n")
    with open_cp(ws, force_new=True) as cp:
        assert cp.done_stages() == [] and cp.status == INCOMPLETE             # no stale stage result survives
        with pytest.raises(KeyError):
            cp.stage_result("a")
        assert cp.archived_to is not None and cp.archived_to.read_bytes() == old
        assert cp.archived_to.name.endswith(".archived.json")
    with open_cp(ws, force_new=True) as cp:                                   # a second archive does not overwrite the first
        assert len(list(ws.glob("run.ckpt.*.archived.json"))) == 2


def test_force_new_archives_a_corrupt_file_too(ws):
    open_cp(ws).close()
    (ws / "run.ckpt.json").write_text("{not json")
    with open_cp(ws, force_new=True) as cp:
        assert cp.archived_to.read_text() == "{not json" and cp.done_stages() == []


def test_second_writer_is_locked_out(ws):
    with open_cp(ws), pytest.raises(CheckpointLocked):
        open_cp(ws)
    open_cp(ws).close()                                                       # released on close


@pytest.mark.skipif(not hasattr(os, "fork"), reason="requires POSIX fork")
def test_forked_child_does_not_keep_checkpoint_lock(ws):
    read_fd, write_fd = os.pipe()
    cp = open_cp(ws)
    pid = os.fork()
    if pid == 0:
        os.close(write_fd)
        os.read(read_fd, 1)
        os._exit(0)
    os.close(read_fd)
    try:
        cp.close()
        with open_cp(ws) as reopened:
            reopened.record_stage("a", 1)
        assert os.waitpid(pid, os.WNOHANG) == (0, 0)
    finally:
        os.close(write_fd)
        os.waitpid(pid, 0)


def test_input_outside_root_and_bad_names_are_refused(ws, tmp_path_factory):
    outside = tmp_path_factory.mktemp("o") / "f.txt"
    outside.write_text("x")
    with pytest.raises(ValueError):
        RunCheckpoint(ws / "c.json", "r", config={}, inputs=[outside], code_file=ws / "script.py", root=ws)
    with pytest.raises(ValueError):
        open_cp(ws, "../bad")
    with open_cp(ws) as cp:
        with pytest.raises(ValueError):
            cp.record_stage("bad/stage", 1)
        cp.record_stage("a", 1)
        with pytest.raises(CheckpointError):
            cp.record_stage("a", 2)                                           # stages are written once
        with pytest.raises(TypeError):
            cp.record_stage("b", object())                                    # not JSON: refused, not stringified


def test_the_checkpoint_stores_no_absolute_path(ws):
    with open_cp(ws) as cp:
        cp.record_stage("a", 1)
    assert str(ws) not in (ws / "run.ckpt.json").read_text()
