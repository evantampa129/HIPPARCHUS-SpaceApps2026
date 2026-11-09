"""Measured cost of the checkpoint database anchor (not a test; run it by hand, see the M5 anchor package).

  python m5_anchor_bench.py            -> a Markdown table on stdout (latency per append, fsync-class syscalls per append)

Latency: N appends of a small row into a fresh checkpoint, wall clock per append (median, mean, p95). Syscalls: the same run under
`strace -f -c` for fsync/fdatasync/rename, minus a run with zero appends (process start and migration), divided by N.
Configurations differ in who is anchored: nothing in the database (the v2 behaviour), the database after every row, after every
10th row, and the unkeyed/HMAC choice. Everything lives in a fresh temporary directory on the filesystem of $TMPDIR.
"""

import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent
N = int(os.environ.get("BENCH_N", "300"))

CHILD = r'''
import os, sys, time, json
from hipparchus import jobs, jobs_checkpoint as jc
tmp, config, mode, n = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
if mode == "hmac":
    os.environ[jc.KEY_FILE_ENV] = os.path.join(tmp, "op.key")
store = jobs.JobStore(os.path.join(tmp, "jobs.db"))
job, _ = store.submit("selftest", {"value": "bench"})
path = store.checkpoint_path(job.job_id)
if config == "v2-file-only":
    cp = jc.Checkpoint(path, job_id=job.job_id, attempt_id=1)
elif config == "db-every-1":
    cp = jc.Checkpoint(path, job_id=job.job_id, attempt_id=1, db_anchor=store, db_every=1)
elif config == "db-every-10":
    cp = jc.Checkpoint(path, job_id=job.job_id, attempt_id=1, db_anchor=store, db_every=10)
elif config == "db-every-10-file-anchor-10":
    cp = jc.Checkpoint(path, job_id=job.job_id, attempt_id=1, db_anchor=store, db_every=10, anchor_every=10)
else:
    raise SystemExit("unknown config")
lat = []
for i in range(n):
    t = time.perf_counter()
    cp.append({"item": i, "pad": "x" * 64})
    lat.append(time.perf_counter() - t)
cp.finish()
print(json.dumps(lat))
'''

CONFIGS = ["v2-file-only", "db-every-1", "db-every-10", "db-every-10-file-anchor-10"]


# Run one benchmark child process for a config and mode, optionally under strace.
def child(tmp, config, mode, n, strace=None):
    env = {**os.environ, "PYTHONPATH": str(BACKEND), "HIPPARCHUS_OFFLINE": "1"}
    cmd = [sys.executable, "-c", CHILD, tmp, config, mode, str(n)]
    if strace:
        cmd = ["strace", "-f", "-c", "-e", "trace=fsync,fdatasync,rename,renameat,renameat2", "-o", strace] + cmd
    r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=900)
    if r.returncode:
        raise SystemExit(r.stderr[-2000:])
    return r.stdout


# Read an strace summary file and count the sync and rename calls.
def syscalls(path):
    counts = {}
    for line in Path(path).read_text().splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[-1] in ("fsync", "fdatasync", "rename", "renameat", "renameat2"):
            counts[parts[-1]] = counts.get(parts[-1], 0) + int(parts[3])
    return counts


# Make a fresh temporary folder with an operator key file for one benchmark run.
def fresh():
    tmp = tempfile.mkdtemp(prefix="m5bench-", dir=os.environ.get("BENCH_DIR"))
    key = Path(tmp) / "op.key"
    key.write_bytes(b"k" * 40)
    key.chmod(0o600)
    return tmp


# Run every config in each mode and print the timing and syscall table.
def main():
    rows = []
    for mode in ("unkeyed", "hmac"):
        for config in CONFIGS:
            if mode == "hmac" and config not in ("v2-file-only", "db-every-1"):
                continue
            tmp = fresh()
            lat = json.loads(child(tmp, config, mode, N))
            shutil.rmtree(tmp)
            tmp0, tmp1 = fresh(), fresh()
            child(tmp0, config, mode, 0, strace=tmp0 + "/s.txt")
            child(tmp1, config, mode, N, strace=tmp1 + "/s.txt")
            base, loaded = syscalls(tmp0 + "/s.txt"), syscalls(tmp1 + "/s.txt")
            shutil.rmtree(tmp0)
            shutil.rmtree(tmp1)
            fs = sum(loaded.get(k, 0) - base.get(k, 0) for k in ("fsync", "fdatasync")) / N
            rn = sum(loaded.get(k, 0) - base.get(k, 0) for k in ("rename", "renameat", "renameat2")) / N
            lat_ms = sorted(x * 1000 for x in lat)
            rows.append((mode, config, fs, rn, statistics.median(lat_ms), statistics.fmean(lat_ms), lat_ms[int(0.95 * len(lat_ms))]))
    print(f"N = {N} appends per row; filesystem of {os.environ.get('BENCH_DIR') or tempfile.gettempdir()}; core pinned by the caller")
    print("| mode | configuration | fsync+fdatasync per row | renames per row | median ms | mean ms | p95 ms |")
    print("|---|---|---|---|---|---|---|")
    for m, c, fs, rn, med, mean, p95 in rows:
        print(f"| {m} | {c} | {fs:.2f} | {rn:.2f} | {med:.2f} | {mean:.2f} | {p95:.2f} |")


if __name__ == "__main__":
    main()
