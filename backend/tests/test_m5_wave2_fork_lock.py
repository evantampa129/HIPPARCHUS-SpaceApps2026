"""Regression guard for the fork/lock race in hipparchus/checkpoint.py (see the comment above _before_fork there).

Before the fix a fork child that was not yet scheduled still held the inherited flock, so the parent's immediate re-open
failed with CheckpointLocked (9 of 200 under CPU load, 0 of 200 idle). This test reproduces the load: the test process and
two low-priority busy processes share one CPU. It is a statistical guard (about 94% chance to fail on the unfixed code in
60 rounds), plus a deterministic check that the parent really waits for the child's hook.
"""
import os
import signal
import subprocess
import sys

import pytest
from hipparchus import checkpoint as ck
from hipparchus.checkpoint import CheckpointLocked, RunCheckpoint

pytestmark = pytest.mark.skipif(not hasattr(os, "fork") or not hasattr(os, "sched_setaffinity"), reason="needs fork and affinity")


# Open the run checkpoint of the workspace.
def _open(ws):
    return RunCheckpoint(ws / "run.ckpt.json", "r1", config={"a": 1}, inputs=[ws / "data.txt"], code_file=ws / "script.py", root=ws)


# Workspace folder with one input file and one script file.
@pytest.fixture
def ws(tmp_path):
    (tmp_path / "data.txt").write_text("rows")
    (tmp_path / "script.py").write_text("# v1\n")
    return tmp_path


def test_fork_under_single_cpu_contention_never_leaves_the_lock_held(ws):
    cpu = min(os.sched_getaffinity(0))
    old = os.sched_getaffinity(0)
    busy = [subprocess.Popen([sys.executable, "-c", "while True: pass"],
                             preexec_fn=lambda: (os.sched_setaffinity(0, {cpu}), os.nice(19)))
            for _ in range(2)]
    os.sched_setaffinity(0, {cpu})
    locked = 0
    try:
        for _ in range(60):
            r, w = os.pipe()
            cp = _open(ws)
            pid = os.fork()
            if pid == 0:
                os.close(w)
                os.read(r, 1)
                os._exit(0)
            os.close(r)
            try:
                cp.close()
                try:
                    with _open(ws) as again:
                        again.record_stage("a", 1)
                except CheckpointLocked:
                    locked += 1
                    (ws / "run.ckpt.json.lock").exists()
            finally:
                os.close(w)
                os.waitpid(pid, 0)
            for f in ws.glob("run.ckpt*"):
                f.unlink()
    finally:
        os.sched_setaffinity(0, old)
        for p in busy:
            p.send_signal(signal.SIGKILL)
            p.wait(10)
    assert locked == 0


def test_parent_waits_for_the_child_hook_before_fork_returns(ws):
    """Deterministic: after fork() the child has already closed the inherited lock descriptor, whatever the scheduler does."""
    cp = _open(ws)
    fd = cp._lock_fd
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(w)
        os.read(r, 1)
        os._exit(0)
    os.close(r)
    try:
        listing = os.listdir(f"/proc/{pid}/fd")
        targets = []
        for n in listing:
            try:
                targets.append(os.readlink(f"/proc/{pid}/fd/{n}"))
            except OSError:
                pass
        assert not any(t.endswith("run.ckpt.json.lock") for t in targets), targets
        assert fd in ck._OPEN_LOCK_FDS                                           # the parent still owns its lock
    finally:
        os.close(w)
        os.waitpid(pid, 0)
        cp.close()
