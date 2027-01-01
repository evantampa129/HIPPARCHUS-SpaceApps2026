"""Loaded re-verification of the fork/lock fix in hipparchus/checkpoint.py (not a test; run it by hand under taskset).

  taskset -c 1 python m5_anchor_loaded_fork.py [ROUNDS] [BUSY]

Each round: open a RunCheckpoint (it holds a flock), fork a child that waits on a pipe, close the parent's checkpoint and re-open
it at once. A CheckpointLocked on the re-open means the child still held the inherited lock descriptor. BUSY competing busy loops
share the one core. Two variants run: the checkpoint module as it is (fixed) and a CONTROL built from the same source with the
after-fork parent handshake removed, i.e. the pre-fix design (child closes its copy only when it is first scheduled), so the
result shows the load is strong enough to find the defect.
"""

import importlib.util
import os
import re
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from hipparchus import checkpoint as fixed

ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 200
BUSY = int(sys.argv[2]) if len(sys.argv) > 2 else 3


def control_module():
    """The same module text with only the child-side close registered: the design before the pipe handshake."""
    src = Path(fixed.__file__).read_text()
    src, n = re.subn(r"os\.register_at_fork\(before=_before_fork, after_in_parent=_after_fork_parent, "
                     r"after_in_child=_close_inherited_locks\)", "os.register_at_fork(after_in_child=lambda: ([os.close(fd) for fd in list(_OPEN_LOCK_FDS)], _OPEN_LOCK_FDS.clear()))", src)
    assert n == 1
    spec = importlib.util.spec_from_loader("hipparchus_checkpoint_control", loader=None)
    mod = importlib.util.module_from_spec(spec)
    mod.__file__ = fixed.__file__
    exec(compile(src, "checkpoint_control.py", "exec"), mod.__dict__)
    return mod


# Run n fork rounds against the module and count how many children found the lock still held.
def rounds(mod, ws, n):
    locked = 0
    for _ in range(n):
        r, w = os.pipe()
        cp = mod.RunCheckpoint(ws / "run.ckpt.json", "r1", config={"a": 1}, inputs=[ws / "data.txt"], code_file=ws / "script.py", root=ws)
        pid = os.fork()
        if pid == 0:
            os.close(w)
            os.read(r, 1)
            os._exit(0)
        os.close(r)
        try:
            cp.close()
            try:
                with mod.RunCheckpoint(ws / "run.ckpt.json", "r1", config={"a": 1}, inputs=[ws / "data.txt"], code_file=ws / "script.py",
                                       root=ws) as again:
                    again.record_stage("a", 1)
            except mod.CheckpointLocked:
                locked += 1
        finally:
            os.close(w)
            os.waitpid(pid, 0)
        for f in ws.glob("run.ckpt*"):
            f.unlink()
    return locked


# Pin to one CPU, load it with busy processes, and compare the fixed module with the control.
def main():
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    busy = [subprocess.Popen([sys.executable, "-c", "while True: pass"], preexec_fn=lambda: (os.sched_setaffinity(0, {cpu}), os.nice(19)))   # as in test_m5_wave2_fork_lock.py
            for _ in range(BUSY)]
    try:
        for label, mod in (("control (pre-fix design)", control_module()), ("fixed (as shipped)", fixed)):
            with tempfile.TemporaryDirectory(prefix="m5fork-") as d:
                ws = Path(d)
                (ws / "data.txt").write_text("rows")
                (ws / "script.py").write_text("# v1\n")
                locked = rounds(mod, ws, ROUNDS)
            print(f"{label}: {locked} of {ROUNDS} rounds ended in CheckpointLocked with {BUSY} busy loops on cpu {cpu}", flush=True)
    finally:
        for p in busy:
            p.send_signal(signal.SIGKILL)
            p.wait(10)


if __name__ == "__main__":
    main()
