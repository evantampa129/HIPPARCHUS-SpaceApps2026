"""A persistent, resumable job store and a bounded runner for long scientific computations.

Pipeline stage: EXPLAIN (reproducible execution of long computations).
Inputs : a registered job name, JSON parameters, optional input paths.
Outputs: job rows in SQLite, JSONL checkpoints, a result record and a manifest.

Needs seen in this repository, each of which a component below answers:
  * the 660-exposure photometry run had to resume after an interruption  -> SQLite state, stale-heartbeat
    recovery, per-job checkpoint file (JSONL, one fsynced row at a time);
  * a half-written cache file must never be read as a result              -> checkpoint tail repair and
    cache_io.atomic_write for manifests;
  * scripts were run with inconsistent exit-code capture                  -> every attempt records the REAL exit
    status of its process (negative = killed by that signal; NULL only when no process ran or it was lost);
  * two workers had to share the machine with a running experiment       -> concurrency cap, wall-clock
    timeout, optional address-space cap per job;
  * a result needs a provenance record                                    -> manifest.py is written for every
    finished job.

Deliberate limits: jobs are Python callables registered by name (`@register`), never shell commands; the
submitter chooses a name and JSON parameters, the operator chooses which modules the runner imports. One host,
one SQLite file: there is no broker and no network service (see the M5 infrastructure notes).

File modes: every file this module creates for a writable store (the SQLite database and its -wal/-shm sidecars, which
SQLite creates with the mode of the database file, the structured log, the runner lock and, in jobs_checkpoint.py, the
checkpoints, their anchors, their locks and the recovery logs) is created with mode 0600 at the moment of creation
(os.open with an explicit mode, O_EXCL for the database), so no window exists in which another user could read it; the
process umask can only make it stricter. Files that already exist keep the mode they have: we never chmod an existing
file behind the operator's back. The directories we create (`<db>.d`, checkpoints, manifests) are 0700. Consequence for
two users: files are readable only by the user that created them, so the web service user and an operator who runs the CLI
(`python -m hipparchus.jobs run/status`) must be the same user, or share a group through a directory the operator prepares
and chmods themselves. A failed manifest write of an idle in-process web runner is retried when the runner next starts (a
new submission or a restart), not on a timer. The published public snapshot (jobs_snapshot.py) stays 0444, and manifests stay 0600.

Command line (real exit codes):  python -m hipparchus.jobs {submit,run,status,cancel} --db PATH ...
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import multiprocessing
import os
import re
import signal
import sqlite3
import stat
import sys
import threading
import time
from _thread import LockType
from collections.abc import Callable, Iterable
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from multiprocessing import reduction
from pathlib import Path
from typing import Any

from hipparchus import manifest as mf

try:
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

try:  # POSIX only; without it the memory cap is reported as unsupported, never silently ignored
    import resource
except ImportError:  # pragma: no cover
    resource = None

QUEUED, RUNNING, SUCCEEDED, FAILED, CANCELLED = "QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "CANCELLED"
STATES = (QUEUED, RUNNING, SUCCEEDED, FAILED, CANCELLED)
TERMINAL = (SUCCEEDED, FAILED, CANCELLED)
MAX_RESULT_BYTES = 1 << 20
PRIVATE_FILE_MODE = 0o600  # mode of every file created for a writable store (see the module docstring)
RETRY_MANIFEST_PENDING = ""  # A retry invalidates the previous file until the next terminal manifest.
_NAME = re.compile(r"^[a-z][a-z0-9_.]{0,63}$")
SCHEMA_VERSION = 3
READABLE_SCHEMAS = (1, 2, 3)   # a read-only public snapshot may still be v1 or v2; a writable store is migrated to v3

# ---------- registry ----------

_REGISTRY: dict[str, Callable[[JobContext], Any]] = {}
_RESUMABLE: set[str] = set()


# Records whether a job type can safely be replayed after a partial run.
def _set_resumable(name: str, resumable: bool) -> None:
    if resumable is True:
        _RESUMABLE.add(name)
    else:
        _RESUMABLE.discard(name)


def register(name: str, *, resumable: bool = False):
    """Register a callable. Declare resumability only if replay after partial execution is safe."""
    if not _NAME.match(name):
        raise ValueError(f"bad job type name {name!r}")

    # Adds the function to the registry under the given name and refuses a second owner of that name.
    def deco(fn):
        old = _REGISTRY.get(name)
        if old is not None and (old.__module__, old.__qualname__) != (fn.__module__, fn.__qualname__):
            raise ValueError(f"job type {name!r} is already registered by {old.__module__}.{old.__qualname__}")
        _REGISTRY[name] = fn
        _set_resumable(name, resumable)
        return fn
    return deco


# Names of the registered job types.
def registered() -> list[str]:
    return sorted(_REGISTRY)


# ---------- keys ----------

def job_key(job_type: str, params: dict[str, Any], inputs: Iterable[dict[str, Any]]) -> str:
    """sha256 of (type, parameters, input manifest). Same work -> same key, whatever the dict order or the
    path spelling. Parameters are hashed unscrubbed: scrubbing would merge jobs that differ only in a secret-
    looking field. Execution policy (attempts, timeout) is deliberately not part of the key."""
    ins = sorted(({"path": e["path"], "sha256": e["sha256"]} for e in inputs), key=lambda e: e["path"])
    return mf.sha256_text(mf.canonical({"type": job_type, "params": params, "inputs": ins}))


# ---------- structured log ----------

class JsonLog:
    """One JSON object per line. Every field passes through manifest.scrub, so no home path or token is written.
    Parameters are never logged, only the job id prefix and the type."""

    # Sends the log to a file, a stream or both.
    def __init__(self, path: Path | None = None, stream=None):
        self.path, self.stream = path, stream
        if path is not None:
            mf.mkdir_private(Path(path).parent)

    # Writes one scrubbed JSON line with the time and event name.
    def emit(self, event: str, **fields: Any) -> None:
        rec = {"ts": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ"), "event": event, **mf.scrub(fields)}
        line = json.dumps(rec, sort_keys=True, allow_nan=False) + "\n"
        try:
            if self.path is not None:  # one write() on an O_APPEND descriptor: lines of different processes do not mix
                fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, PRIVATE_FILE_MODE)
                try:
                    os.write(fd, line.encode())
                finally:
                    os.close(fd)
            if self.stream is not None:
                self.stream.write(line)
                self.stream.flush()
        except OSError:
            pass  # a log that cannot be written must not change a job's outcome


# ---------- checkpoint ----------
# The checkpoint (format v2: hash chain, optional HMAC, anchor file, strict-by-default resume, explicit reseal of legacy
# files) lives in jobs_checkpoint.py; the names stay available here as jobs.Checkpoint and friends.
from hipparchus import jobs_snapshot
from hipparchus.jobs_checkpoint import (  # noqa: F401
    Checkpoint,
    JobCheckpointAnchor,
    JobCheckpointBinding,
    JobCheckpointCorrupt,
    JobCheckpointDbAnchor,
    JobCheckpointError,
    JobCheckpointKeyError,
    JobCheckpointLegacy,
    JobCheckpointTorn,
    discard_checkpoint,
    load_key,
    reanchor_db,
    reseal_legacy,
)
from hipparchus.jobs_snapshot import SnapshotGuard, SnapshotUnavailableError

# ---------- store ----------

# One job as stored: its type, parameters, state, attempts and timestamps.
@dataclass(frozen=True)
class Job:
    job_id: str
    job_type: str
    params: dict[str, Any]
    inputs: list[dict[str, Any]]
    state: str
    attempts: int
    max_attempts: int
    timeout_s: float | None
    created_at: float
    started_at: float | None
    finished_at: float | None
    heartbeat_at: float | None
    worker_pid: int | None
    exit_status: int | None
    error: str | None
    result: Any
    has_result: bool
    cancel_requested: bool
    attempt_id: int  # Monotonic audit id, distinct from the retry budget.

    def public(self) -> dict[str, Any]:
        """Status view for people and APIs: no parameters, so nothing secret-looking is echoed."""
        return {"job_id": self.job_id, "job_type": self.job_type, "state": self.state, "attempts": self.attempts,
                "max_attempts": self.max_attempts, "exit_status": self.exit_status, "error": self.error,
                "cancel_requested": self.cancel_requested}


_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(
  job_id TEXT PRIMARY KEY, job_type TEXT NOT NULL, params_json TEXT NOT NULL, inputs_json TEXT NOT NULL,
  state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL, timeout_s REAL,
  created_at REAL NOT NULL, updated_at REAL NOT NULL, started_at REAL, finished_at REAL, heartbeat_at REAL,
  not_before REAL NOT NULL DEFAULT 0, worker_pid INTEGER, exit_status INTEGER, error TEXT, result_json TEXT,
  cancel_requested INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS jobs_state ON jobs(state, created_at);
CREATE TABLE IF NOT EXISTS attempts(
  job_id TEXT NOT NULL, attempt INTEGER NOT NULL, started_at REAL, ended_at REAL, exit_status INTEGER,
  outcome TEXT, error TEXT, PRIMARY KEY(job_id, attempt));
CREATE TABLE IF NOT EXISTS execution_policy(
  id INTEGER PRIMARY KEY CHECK(id=1), allowed_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS job_manifest_digests(
  job_id TEXT PRIMARY KEY, sha256 TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS pending_job_manifests(
  job_id TEXT PRIMARY KEY, manifest_json TEXT NOT NULL);
"""


# Schema v3 (one-way, like v1 -> v2: code that only knows v2 refuses a v3 file). The checkpoint anchor row is committed in
# its own transaction right after the checkpoint row is durable, and in the SAME transaction as the result when a job ends.
_SCHEMA_V3 = """
CREATE TABLE checkpoint_anchors(
  job_id TEXT PRIMARY KEY, row_count INTEGER NOT NULL CHECK(row_count >= 0), head_digest TEXT NOT NULL,
  hash TEXT NOT NULL, key_id TEXT, every INTEGER NOT NULL CHECK(every >= 1), attempt_id INTEGER NOT NULL,
  written_at TEXT NOT NULL, anchor_digest TEXT NOT NULL);
CREATE TABLE checkpoint_anchor_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL, at REAL NOT NULL, action TEXT NOT NULL,
  operator TEXT NOT NULL, reason TEXT NOT NULL, old_json TEXT, new_json TEXT);
"""
_ANCHOR_COLS = "job_id, row_count, head_digest, hash, key_id, every, attempt_id, written_at, anchor_digest"


# Raised when the stored execution policy and the local one disagree.
class PolicyConflict(RuntimeError):
    pass


# Raised when the job database file was replaced or removed while in use.
class DatabaseReplacedError(RuntimeError):
    pass


# Raised when a stored result is not valid JSON.
class CorruptResultError(ValueError):
    pass


# Raised when the job type is not enabled.
class JobTypeDisabled(ValueError):
    pass


# Parses a stored result as strict JSON.
def _decode_result(raw: str) -> Any:
    try:
        return mf.strict_json_loads(raw)
    except (ValueError, TypeError, RecursionError) as exc:
        raise CorruptResultError("stored job result is not valid finite JSON") from exc


class InputRefused(ValueError):
    """A declared input is refused by what the file IS (its resolved identity), not by what it is called. `kind` is for the
    operator log only: a client gets the same answer for a refused input and for a missing one."""

    # Sets the reason the input was refused.
    def __init__(self, kind: str):
        super().__init__("input refused")
        self.kind = kind


@dataclass(frozen=True)
class InputPolicy:
    """Identity checks for a declared input, applied to the RESOLVED file: a regular file (never a symbolic link at the
    end of the path), a single hard link (a second name for the same inode could hide a protected file under an innocent
    name), a canonical path inside the input root, outside any protected name (`protected`, matched on the canonical path,
    so a symlinked directory cannot launder a name), inside one of `subdirs` when given, and at most `max_bytes`."""
    protected: re.Pattern[str] | None = None
    subdirs: tuple[str, ...] = ()
    max_bytes: int | None = None

    def hash_entry(self, root: Path | str, rel: str) -> dict[str, Any]:
        """Open the resolved file ONCE with O_NOFOLLOW, check it through the descriptor (regular, one link, size) and hash
        from that descriptor, so a swap after check() cannot change what is hashed. Returns the manifest input entry."""
        root = Path(root)
        try:
            resolved = (root / rel).resolve(strict=True)
            canonical = resolved.relative_to(root.resolve()).as_posix()
            if self.protected is not None and self.protected.search(canonical):
                raise InputRefused("protected_name")
            if self.subdirs and not any(resolved.is_relative_to((root.resolve() / d).resolve()) for d in self.subdirs):
                raise InputRefused("outside_allowed_subdirectories")
            fd = os.open(resolved, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode):
                    raise InputRefused("not_a_regular_file")
                if info.st_nlink > 1:
                    raise InputRefused("hard_link")
                if self.max_bytes is not None and info.st_size > self.max_bytes:
                    raise InputRefused("too_large")
                digest = hashlib.sha256()
                while block := os.read(fd, 1 << 20):
                    digest.update(block)
            finally:
                os.close(fd)
            return {"path": canonical, "sha256": digest.hexdigest(), "size_bytes": info.st_size}
        except InputRefused:
            raise
        except FileNotFoundError:
            raise InputRefused("missing") from None
        except ValueError:
            raise InputRefused("outside_root") from None
        except (OSError, RuntimeError):
            raise InputRefused("unreadable_or_swapped") from None

    # Checks one input path under the root and raises InputRefused for a link, a missing or special file or one outside the root.
    def check(self, root: Path | str, rel: str) -> None:
        root = Path(root)
        f = root / rel
        try:
            if f.is_symlink():
                raise InputRefused("symlink")
            resolved = f.resolve(strict=True)
            canonical = resolved.relative_to(root.resolve()).as_posix()
            if self.protected is not None and self.protected.search(canonical):
                raise InputRefused("protected_name")
            info = resolved.stat()
            if not stat.S_ISREG(info.st_mode):
                raise InputRefused("not_a_regular_file")
            if info.st_nlink > 1:
                raise InputRefused("hard_link")
            if not os.access(resolved, os.R_OK):
                raise InputRefused("unreadable")
            if self.max_bytes is not None and info.st_size > self.max_bytes:
                raise InputRefused("too_large")
            if self.subdirs:
                base = root.resolve()
                if not any(resolved.is_relative_to((base / d).resolve()) for d in self.subdirs):
                    raise InputRefused("outside_allowed_subdirectories")
        except InputRefused:
            raise
        except FileNotFoundError:
            raise InputRefused("missing") from None
        except ValueError:
            raise InputRefused("outside_root") from None
        except (OSError, RuntimeError):
            raise InputRefused("unreadable") from None


def pending_manifest_problem(raw: str, digest: str) -> str | None:
    """Why a staged manifest record can never be written as it stands, or None when it is intact."""
    try:
        manifest = mf.parse_manifest(raw.encode("utf-8"))
        if manifest.get("record_sha256") != digest:
            return "the pending manifest does not match the recorded digest"
    except (ValueError, TypeError, KeyError, RecursionError, UnicodeError) as exc:
        return f"the pending manifest cannot be read ({type(exc).__name__})"
    return None


class JobStore:
    """SQLite store. One short connection per operation, WAL, BEGIN IMMEDIATE for every state change, so
    readers, submitters and the owning runner and its children can share the file."""

    # Opens the job database, sets its limits and checks the snapshot when it is read only.
    def __init__(self, path: Path | str, input_root: Path | str | None = None, clock: Callable[[], float] = time.time,
                 retry_delay_s: float = 0.0, *, read_only: bool = False,
                 snapshot_rehash_s: float = jobs_snapshot.DEFAULT_REHASH_S,
                 _identity: tuple[int, int] | None = None):
        self.path = Path(path).resolve()
        self.input_root = Path(input_root) if input_root else mf.REPO_ROOT
        self.clock, self.retry_delay_s = clock, retry_delay_s
        self.work_dir = Path(str(self.path) + ".d")  # checkpoints, manifests and the log live next to the database
        self.read_only = read_only
        if not read_only:
            self.path.parent.mkdir(parents=True, exist_ok=True)   # the operator's own directory: we do not change its mode
            self._create_private_database()
        self._identity = _identity if _identity is not None else self._file_identity()
        if read_only and self._identity is None:
            raise FileNotFoundError("read-only jobs require an existing offline SQLite snapshot")
        # Read-only (public) mode is STRICT: the file must be a published snapshot (manifest, digest, 0444, no sidecars,
        # one link, quick_check) and is re-checked while serving. There is deliberately no switch that skips this.
        self._guard: SnapshotGuard | None = SnapshotGuard(self.path, rehash_interval_s=snapshot_rehash_s) if read_only else None
        if self._guard is not None:
            self._identity = self._guard.identity.device_inode
        conn = self._connect()
        try:
            if read_only:
                if conn.execute("PRAGMA user_version").fetchone()[0] not in READABLE_SCHEMAS:
                    raise RuntimeError("read-only jobs snapshot has an incompatible schema")
                conn.execute("SELECT job_id FROM jobs LIMIT 0")
                return
            if self._identity is None:
                self._identity = self._file_identity()
            # Switching the journal can return SQLITE_BUSY immediately despite the connection timeout.
            deadline = time.monotonic() + 30
            while True:
                try:
                    conn.execute("PRAGMA journal_mode=WAL").fetchone()
                    break
                except sqlite3.OperationalError as exc:
                    if (exc.sqlite_errorcode not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
                            or time.monotonic() >= deadline):
                        raise
                    time.sleep(0.01)
            # We serialize migrations so simultaneous starts see one complete schema and policy history.
            conn.execute("BEGIN IMMEDIATE")
            ver = conn.execute("PRAGMA user_version").fetchone()[0]
            if ver > SCHEMA_VERSION:
                raise RuntimeError(f"job database schema {ver} is newer than this code ({SCHEMA_VERSION})")
            if ver < 3 and ver > 0:
                self._require_no_live_runner()
            if ver < 2:
                for statement in _SCHEMA.strip().rstrip(";").split(";"):
                    conn.execute(statement)
                conn.execute("ALTER TABLE execution_policy ADD COLUMN version INTEGER NOT NULL DEFAULT 1")
                conn.execute("ALTER TABLE execution_policy ADD COLUMN set_at REAL")
                conn.execute("ALTER TABLE execution_policy ADD COLUMN set_by_instance TEXT NOT NULL DEFAULT 'legacy'")
                conn.execute("CREATE TABLE execution_policy_history(version INTEGER PRIMARY KEY, allowed_json TEXT NOT NULL, "
                             "set_at REAL, set_by_instance TEXT NOT NULL)")
                conn.execute("INSERT INTO execution_policy_history SELECT version, allowed_json, set_at, set_by_instance "
                             "FROM execution_policy")
            if ver < 3:
                # One transaction for the whole v1 -> v3 chain: a crash leaves the old version or the new one, never a mix.
                # Existing checkpoints get no anchor here: that would silently bless files nobody verified (checkpoint-reanchor).
                for statement in _SCHEMA_V3.strip().rstrip(";").split(";"):
                    conn.execute(statement)
                conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            conn.execute("COMMIT")
        finally:
            conn.close()

    def _create_private_database(self) -> None:
        """We create the database file ourselves, mode 0600 and O_EXCL, so SQLite finds an existing empty file and keeps
        its mode (it would otherwise create it with 0644 minus umask, and the -wal/-shm sidecars copy the database's mode)."""
        try:
            os.close(os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), PRIVATE_FILE_MODE))
        except FileExistsError:
            pass

    def _require_no_live_runner(self) -> None:
        """The v2 -> v3 migration is one-way and a still-running v2 runner would go on writing checkpoint rows that have no
        anchor row: refuse while any runner holds the ownership lock (the lock is released again at once)."""
        if fcntl is None:  # pragma: no cover
            return
        try:
            fd = os.open(f"{self.path}.runner.lock", os.O_RDWR | os.O_NOFOLLOW)
        except FileNotFoundError:
            return
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise RuntimeError("a runner owns this job database; stop it before the one-way schema v3 migration") from None
        finally:
            os.close(fd)

    # Device and inode of the database file, or None if it is gone.
    def _file_identity(self) -> tuple[int, int] | None:
        try:
            info = self.path.stat()
        except FileNotFoundError:
            return None
        if info.st_nlink != 1:
            raise DatabaseReplacedError("hard-linked job databases are unsupported")
        return info.st_dev, info.st_ino

    # Raises if the database file is no longer the one that was opened.
    def _check_identity(self) -> None:
        if self._identity is not None and self._file_identity() != self._identity:
            raise DatabaseReplacedError("job database was replaced or removed; reopen the job service")

    # Opens a database connection after the identity checks.
    def _connect(self) -> sqlite3.Connection:
        self._check_identity()
        if self.read_only:
            # mode=ro alone can create WAL sidecars. Public jobs only reads a static snapshot.
            self._check_snapshot()
        target = self.path.as_uri() + "?mode=ro&immutable=1" if self.read_only else self.path
        c = sqlite3.connect(target, timeout=30, isolation_level=None, uri=self.read_only)
        try:
            self._check_identity()
            if self.read_only:
                self._check_snapshot()
        except BaseException:
            c.close()
            raise
        return c

    # Checks the read-only snapshot, which also stops the API on the first change.
    def _check_snapshot(self) -> None:
        if self._guard is not None:
            self._guard.check()      # also checks sidecars, and latches the API off on the first change
            return
        if any(Path(str(self.path) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
            raise SnapshotUnavailableError("read-only jobs require an offline SQLite snapshot without journal sidecars",
                                           "sidecar")

    def snapshot_check(self) -> None:
        """Raise SnapshotUnavailableError when the public snapshot changed (no-op for a writable store)."""
        if self.read_only:
            self._check_snapshot()

    # Runs a block as one write transaction, and refuses it on a read-only store.
    @contextmanager
    def _tx(self):
        if self.read_only:
            raise sqlite3.OperationalError("job store is read-only")
        c = self._connect()
        c.row_factory = sqlite3.Row
        try:
            c.execute("BEGIN IMMEDIATE")
            try:
                yield c
            except BaseException:
                c.execute("ROLLBACK")
                raise
            c.execute("COMMIT")
        finally:
            c.close()

    # -- reading
    @contextmanager
    def _read(self):
        """A read-only connection WITHOUT the write lock: WAL gives a consistent snapshot, so a read route never waits
        behind a writer and never blocks one (BEGIN IMMEDIATE, used by _tx, takes the write lock)."""
        c = self._connect()
        c.row_factory = sqlite3.Row
        try:
            c.execute("PRAGMA query_only=1")
            yield c
        finally:
            c.close()

    # Builds a Job from a database row, with its result if the row has one.
    def _job(self, r: sqlite3.Row) -> Job:
        keys = r.keys()
        if "result_json" in keys:
            res = _decode_result(r["result_json"]) if r["result_json"] is not None else None
            has_result = r["result_json"] is not None
        else:  # a column-limited query: the stored result is not loaded, only whether there is one
            res, has_result = None, bool(r["has_result"])
        return Job(r["job_id"], r["job_type"], json.loads(r["params_json"]), json.loads(r["inputs_json"]), r["state"],
                   r["attempts"], r["max_attempts"], r["timeout_s"], r["created_at"], r["started_at"], r["finished_at"],
                   r["heartbeat_at"], r["worker_pid"], r["exit_status"], r["error"], res, has_result,
                   bool(r["cancel_requested"]), r["attempt_id"])

    # We use the existing attempt log's indexed primary key as the sequence across refunds and retries.
    _ATTEMPT_ID = "COALESCE((SELECT MAX(attempt) FROM attempts WHERE attempts.job_id=jobs.job_id), 0)"
    _ALL_COLUMNS = ("job_id, job_type, params_json, inputs_json, state, attempts, max_attempts, timeout_s, created_at, "
                    "started_at, finished_at, heartbeat_at, worker_pid, exit_status, error, result_json, cancel_requested")
    _ATTEMPT_COLUMNS = "job_id, attempt, started_at, ended_at, exit_status, outcome, error"
    _NO_RESULT_COLUMNS = ("job_id, job_type, params_json, inputs_json, state, attempts, max_attempts, timeout_s, created_at, "
                          "started_at, finished_at, heartbeat_at, worker_pid, exit_status, error, cancel_requested, "
                          f"(result_json IS NOT NULL) AS has_result, {_ATTEMPT_ID} AS attempt_id")

    # Returns one job by id, or None.
    def get(self, job_id: str, with_result: bool = True) -> Job | None:
        cols = f"{self._ALL_COLUMNS}, {self._ATTEMPT_ID} AS attempt_id" if with_result else self._NO_RESULT_COLUMNS
        with self._read() as c:
            r = c.execute(f"SELECT {cols} FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        return self._job(r) if r else None

    def page(self, state: str | None, limit: int, offset: int) -> list[Job]:
        """A bounded page, newest first, WITHOUT loading any stored result (has_result only)."""
        sql = (f"SELECT {self._NO_RESULT_COLUMNS} FROM jobs" + (" WHERE state=?" if state else "")
               + " ORDER BY created_at DESC, job_id LIMIT ? OFFSET ?")
        with self._read() as c:
            rows = c.execute(sql, ((state,) if state else ()) + (limit, offset)).fetchall()
        return [self._job(r) for r in rows]

    # Returns all jobs, optionally of one state.
    def list(self, state: str | None = None, with_result: bool = True) -> list[Job]:
        cols = f"{self._ALL_COLUMNS}, {self._ATTEMPT_ID} AS attempt_id" if with_result else self._NO_RESULT_COLUMNS
        with self._read() as c:
            rows = c.execute(f"SELECT {cols} FROM jobs" + (" WHERE state=?" if state else "") + " ORDER BY created_at, job_id",
                             (state,) if state else ()).fetchall()
        return [self._job(r) for r in rows]

    # Attempt history of a job.
    def attempt_log(self, job_id: str) -> list[dict[str, Any]]:
        with self._read() as c:
            return [dict(r) for r in c.execute(
                f"SELECT {self._ATTEMPT_COLUMNS} FROM attempts WHERE job_id=? ORDER BY attempt", (job_id,))]

    # Stored digest of a job's manifest, or None.
    def manifest_digest(self, job_id: str) -> str | None:
        with self._read() as c:
            row = c.execute("SELECT sha256 FROM job_manifest_digests WHERE job_id=?", (job_id,)).fetchone()
        return row[0] if row else None

    # Stores a manifest for a job and queues its file to be written, if the job is still in the expected state.
    def stage_manifest(self, job: Job, manifest: dict[str, Any]) -> bool:
        with self._tx() as c:
            if c.execute(f"SELECT 1 FROM jobs WHERE job_id=? AND state=? AND {self._ATTEMPT_ID}=?",
                         (job.job_id, job.state, job.attempt_id)).fetchone() is None:
                return False
            c.execute("INSERT OR REPLACE INTO job_manifest_digests(job_id,sha256) VALUES(?,?)",
                      (job.job_id, manifest["record_sha256"]))
            c.execute("INSERT OR REPLACE INTO pending_job_manifests(job_id,manifest_json) VALUES(?,?)",
                      (job.job_id, mf.canonical(manifest)))
            return True

    # The first few manifests still waiting to be written to disk.
    def pending_manifests(self) -> list[tuple[str, str, str]]:
        return [row[1:] for row in self.pending_manifest_page(0, 50)]

    def pending_manifest_page(self, after_rowid: int, limit: int = 50) -> list[tuple[int, str, str, str]]:
        """Outbox entries of terminal jobs after `after_rowid` (rowid order): (rowid, job_id, manifest_json, digest)."""
        with self._read() as c:
            return [tuple(row) for row in c.execute(
                "SELECT p.rowid, p.job_id, p.manifest_json, d.sha256 FROM pending_job_manifests p "
                "JOIN job_manifest_digests d USING(job_id) JOIN jobs j USING(job_id) "
                "WHERE j.state IN ('SUCCEEDED','FAILED','CANCELLED') AND p.rowid>? ORDER BY p.rowid LIMIT ?",
                (after_rowid, limit))]

    def staged_manifest_state(self, job_id: str, manifest: dict[str, Any], digest: str) -> str:
        """How the staged record relates to the manifest file: "absent", "same" or "replace" (an intact manifest of an earlier
        attempt that an explicit retry supersedes). Raises ValueError/KeyError/TypeError when the file disagrees with the
        staged record in a way no retry can repair."""
        path = self.work_dir / "manifests" / f"{job_id}.json"
        if not path.exists():
            return "absent"
        with path.open("rb") as existing:
            saved = mf.parse_manifest(existing.read((1 << 20) + 1))
        if saved.get("record_sha256") == digest:
            return "same"
        old_run, new_run = saved["run"], manifest["run"]
        if old_run.get("attempt_id", old_run["attempts"]) >= new_run.get("attempt_id", 0):
            raise ValueError("existing manifest differs from the staged record")
        job = self.get(job_id, with_result=False)
        for key in ("job_type", "inputs"):
            if saved[key] != manifest[key]:
                raise ValueError("existing manifest differs from the staged record")
        # The parameters may have been scrubbed by an earlier version of the rules: both forms are the same job.
        if saved["parameters"] != manifest["parameters"] and not (job is not None and mf.parameters_match(saved["parameters"], job.params)):
            raise ValueError("existing manifest differs from the staged record")
        return "replace"

    def manifest_alarms(self, job_ids: Iterable[str] | None = None) -> dict[str, str]:
        """Terminal jobs whose manifest is still in the outbox: {job_id: "pending" | "corrupt"}. "corrupt" means no retry can
        write the staged record (it does not parse, does not match its digest, or conflicts with the file on disk): an
        operator must look. With `job_ids` only those jobs are looked at (no limit, so a status never depends on the queue
        length); otherwise the first 200 entries. Reads only; no table or column is added for this."""
        if job_ids is None:
            rows = [r[1:] for r in self.pending_manifest_page(0, 200)]
        else:
            ids = list(dict.fromkeys(job_ids))
            rows = []
            with self._read() as c:
                for i in range(0, len(ids), 100):
                    chunk = ids[i:i + 100]
                    rows += [tuple(r) for r in c.execute(
                        "SELECT p.job_id, p.manifest_json, d.sha256 FROM pending_job_manifests p "
                        "JOIN job_manifest_digests d USING(job_id) JOIN jobs j USING(job_id) "
                        f"WHERE j.state IN ('SUCCEEDED','FAILED','CANCELLED') AND p.job_id IN ({','.join('?' * len(chunk))})", chunk)]
        out = {}
        for job_id, raw, digest in rows:
            bad = pending_manifest_problem(raw, digest)
            if not bad:
                try:
                    self.staged_manifest_state(job_id, mf.parse_manifest(raw.encode("utf-8")), digest)
                except (ValueError, KeyError, TypeError):
                    bad = "conflict"
                except OSError:
                    pass
            out[job_id] = "corrupt" if bad else "pending"
        return out

    # Marks a manifest file as written.
    def manifest_written(self, job_id: str) -> None:
        with self._tx() as c:
            c.execute("DELETE FROM pending_job_manifests WHERE job_id=?", (job_id,))

    def set_execution_allowlist(self, allowed: Iterable[str], *, instance_id: str = "local-operator",
                                replace: bool = False) -> tuple[int, list[str]]:
        """Establish or join a shared policy. An explicit replacement also cancels revoked queued work."""
        allowed = frozenset(allowed)
        now = self.clock()
        cancelled = []
        with self._tx() as c:
            current = c.execute("SELECT allowed_json, version FROM execution_policy WHERE id=1").fetchone()
            if current is not None:
                if allowed == frozenset(json.loads(current["allowed_json"])):
                    return current["version"], cancelled
                if not replace:
                    raise PolicyConflict(f"execution policy conflicts with stored version {current['version']}; "
                                         "explicit operator replacement is required")
            version = current["version"] + 1 if current is not None else 1
            policy = (json.dumps(sorted(allowed)), version, now, instance_id)
            c.execute("INSERT INTO execution_policy(id,allowed_json,version,set_at,set_by_instance) VALUES(1,?,?,?,?) "
                      "ON CONFLICT(id) DO UPDATE SET allowed_json=excluded.allowed_json, version=excluded.version, "
                      "set_at=excluded.set_at, set_by_instance=excluded.set_by_instance", policy)
            c.execute("INSERT INTO execution_policy_history(allowed_json,version,set_at,set_by_instance) VALUES(?,?,?,?)",
                      policy)
            if current is not None:
                queued = c.execute("SELECT job_id, job_type FROM jobs WHERE state='QUEUED' AND result_json IS NULL")
                cancelled = [r["job_id"] for r in queued if r["job_type"] not in allowed]
                c.executemany("UPDATE jobs SET state='CANCELLED', finished_at=?, updated_at=?, error=? WHERE job_id=?",
                              ((now, now, f"cancelled by execution policy version {version}: job type not enabled", jid)
                               for jid in cancelled))
        return version, cancelled

    # Version of the stored execution policy, or None.
    def policy_version(self) -> int | None:
        with self._read() as c:
            if c.execute("PRAGMA user_version").fetchone()[0] == 1:
                return 1 if self._stored_policy(c) is not None else None
            row = c.execute("SELECT version FROM execution_policy WHERE id=1").fetchone()
        return row[0] if row is not None else None

    # History of changes to the stored execution policy.
    def policy_history(self) -> list[dict[str, Any]]:
        with self._read() as c:
            if c.execute("PRAGMA user_version").fetchone()[0] == 1:
                stored = self._stored_policy(c)
                return [] if stored is None else [
                    {"version": 1, "allowed": sorted(stored), "set_at": None, "set_by_instance": "legacy"}]
            return [{"version": row["version"], "allowed": json.loads(row["allowed_json"]),
                     "set_at": row["set_at"], "set_by_instance": row["set_by_instance"]}
                    for row in c.execute("SELECT * FROM execution_policy_history ORDER BY version")]

    # Allowed job names stored in the database, or None.
    @staticmethod
    def _stored_policy(c: sqlite3.Connection) -> frozenset[str] | None:
        row = c.execute("SELECT allowed_json FROM execution_policy WHERE id=1").fetchone()
        return frozenset(json.loads(row[0])) if row is not None else None

    # Allowed job names to use: the stored list when there is one, else the local one.
    def _allowed(self, c: sqlite3.Connection, local: frozenset[str] | None) -> frozenset[str] | None:
        stored = self._stored_policy(c)
        if stored is None:
            return local
        return stored if local is None else stored & local

    # Job names that may run: the local list limited by the stored policy.
    def effective_policy(self, local: frozenset[str]) -> frozenset[str]:
        with self._read() as c:
            allowed = self._allowed(c, local)
        assert allowed is not None
        return allowed

    # True if the stored policy equals the local one.
    def policy_matches(self, local: frozenset[str]) -> bool:
        with self._read() as c:
            stored = self._stored_policy(c)
        return stored is None or stored == local

    # True if the job is still claimable and its type is allowed, read from one snapshot.
    def can_execute(self, job: Job, allowed: frozenset[str] | None) -> bool:
        with self._read() as c:
            c.execute("BEGIN")  # the claim and policy must be checked against the same read snapshot
            allowed = self._allowed(c, allowed)
            return (allowed is None or job.job_type in allowed) and c.execute(
                f"SELECT 1 FROM jobs WHERE job_id=? AND job_type=? AND state='RUNNING' AND {self._ATTEMPT_ID}=? "
                "AND result_json IS NULL AND cancel_requested=0", (job.job_id, job.job_type, job.attempt_id)
            ).fetchone() is not None

    def pending(self) -> int:
        """QUEUED + RUNNING, whoever owns them."""
        with self._read() as c:
            return c.execute("SELECT COUNT(*) FROM jobs WHERE state IN ('QUEUED','RUNNING')").fetchone()[0]

    # True if a waiting job exists that this server may run.
    def has_eligible_pending(self, local: frozenset[str] | None) -> bool:
        with self._read() as c:
            c.execute("BEGIN")
            allowed = self._allowed(c, local)
            rows = c.execute("SELECT DISTINCT job_type FROM jobs WHERE state IN ('QUEUED','RUNNING')")
            return any(allowed is None or row[0] in allowed for row in rows)

    def checkpoint(self, job_id: str, attempt_id: int | None = None, *, mode: str = "strict") -> Checkpoint:
        """The job's checkpoint (format v2, strict by default). With an explicit attempt_id the object is bound to that
        attempt (rows from a later attempt are refused); without one the current attempt id is read from the database
        and no ceiling is applied (an observer). mode="legacy" lets a legacy file be READ, labelled unauthenticated."""
        if self.read_only:
            raise sqlite3.OperationalError("job store is read-only")
        if not re.fullmatch(r"[0-9a-f]{64}", job_id):
            raise ValueError("bad job id")
        bound = attempt_id is not None
        if attempt_id is None:
            with self._read() as c:
                row = c.execute(f"SELECT {self._ATTEMPT_ID} AS a FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            attempt_id = int(row["a"]) if row else 0
        return Checkpoint(self.work_dir / "checkpoints" / f"{job_id}.jsonl", job_id=job_id, attempt_id=attempt_id,
                          mode=mode, bound_attempt=bound, db_anchor=self)

    # Path of the checkpoint file of a job.
    def checkpoint_path(self, job_id: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{64}", job_id):
            raise ValueError("bad job id")
        return self.work_dir / "checkpoints" / f"{job_id}.jsonl"

    # -- database anchor of the checkpoint (see jobs_checkpoint.py)
    def anchor_get(self, job_id: str) -> dict[str, Any] | None:
        with self._read() as c:
            row = c.execute(f"SELECT {_ANCHOR_COLS} FROM checkpoint_anchors WHERE job_id=?", (job_id,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def _put_anchor(c: sqlite3.Connection, job_id: str, attempt_id: int, rec: dict[str, Any], prev: dict[str, Any] | None) -> None:
        """Compare-and-swap inside the caller's transaction: the row must still be what the writer verified, the count may
        only grow (a count of 0 may be replaced: nothing to protect), the attempt may not go backwards."""
        cur = c.execute(f"SELECT {_ANCHOR_COLS} FROM checkpoint_anchors WHERE job_id=?", (job_id,)).fetchone()
        if (dict(cur) if cur is not None else None) != prev:
            raise JobCheckpointDbAnchor("the database anchor changed while the checkpoint was being written", "changed")
        if cur is not None:
            if attempt_id < cur["attempt_id"]:
                raise JobCheckpointDbAnchor("this attempt is older than the database anchor", "stale")
            if rec["row_count"] < cur["row_count"] or (
                    rec["row_count"] == cur["row_count"] and rec["row_count"] and rec["head_digest"] != cur["head_digest"]):
                raise JobCheckpointDbAnchor("the database anchor may not go backwards or change at the same count", "behind")
        c.execute(f"INSERT OR REPLACE INTO checkpoint_anchors({_ANCHOR_COLS}) VALUES(?,?,?,?,?,?,?,?,?)",
                  tuple(rec[k] for k in _ANCHOR_COLS.split(", ")))

    # Stores the anchor record of a job's checkpoint.
    def anchor_put(self, job_id: str, attempt_id: int, rec: dict[str, Any], prev: dict[str, Any] | None) -> None:
        with self._tx() as c:
            self._put_anchor(c, job_id, attempt_id, rec, prev)

    # Logs a change of a checkpoint anchor with who did it and why.
    def _anchor_event(self, c: sqlite3.Connection, job_id: str, action: str, operator: str, reason: str,
                      old: dict[str, Any] | None, new: dict[str, Any] | None) -> None:
        c.execute("INSERT INTO checkpoint_anchor_events(job_id,at,action,operator,reason,old_json,new_json) VALUES(?,?,?,?,?,?,?)",
                  (job_id, self.clock(), action, operator, reason,
                   None if old is None else json.dumps(old, sort_keys=True), None if new is None else json.dumps(new, sort_keys=True)))

    def anchor_replace(self, job_id: str, rec: dict[str, Any], old: dict[str, Any] | None, action: str, operator: str,
                       reason: str) -> None:
        """Operator write (adopt, replace, reseal): any new row is allowed, but only over the row the operator looked at."""
        with self._tx() as c:
            cur = c.execute(f"SELECT {_ANCHOR_COLS} FROM checkpoint_anchors WHERE job_id=?", (job_id,)).fetchone()
            if (cur is None) != (old is None) or (cur is not None and dict(cur) != old):
                raise JobCheckpointDbAnchor("the database anchor changed since the operator looked at it", "changed")
            c.execute(f"INSERT OR REPLACE INTO checkpoint_anchors({_ANCHOR_COLS}) VALUES(?,?,?,?,?,?,?,?,?)",
                      tuple(rec[k] for k in _ANCHOR_COLS.split(", ")))
            self._anchor_event(c, job_id, action, operator, reason, old, rec)

    # Removes the anchor of a job's checkpoint on an operator's order and logs it.
    def anchor_clear(self, job_id: str, old: dict[str, Any] | None, operator: str, reason: str) -> None:
        with self._tx() as c:
            cur = c.execute(f"SELECT {_ANCHOR_COLS} FROM checkpoint_anchors WHERE job_id=?", (job_id,)).fetchone()
            if (cur is None) != (old is None) or (cur is not None and dict(cur) != old):
                raise JobCheckpointDbAnchor("the database anchor changed since the operator looked at it", "changed")
            c.execute("DELETE FROM checkpoint_anchors WHERE job_id=?", (job_id,))
            self._anchor_event(c, job_id, "discard", operator, reason, old, None)

    # Logged anchor changes, optionally of one job.
    def anchor_events(self, job_id: str | None = None) -> list[dict[str, Any]]:
        with self._read() as c:
            rows = c.execute("SELECT * FROM checkpoint_anchor_events" + (" WHERE job_id=?" if job_id else "") + " ORDER BY id",
                             (job_id,) if job_id else ()).fetchall()
        return [dict(r) for r in rows]

    def verify_checkpoint(self, job_id: str) -> dict[str, Any]:
        """Chain, file anchor and database anchor of one job. A job that ended with a stored result must match the database
        anchor exactly (no legal lag)."""
        job = self.get(job_id, with_result=False)
        if job is None:
            raise KeyError(job_id)
        return self.checkpoint(job_id).verify(final=job.state == SUCCEEDED and job.has_result)

    # -- submission
    def submit(self, job_type: str, params: dict[str, Any] | None = None, inputs: Iterable[Path | str] = (),
               max_attempts: int = 3, timeout_s: float | None = None, *,
               allowed_types: frozenset[str] | None = None, input_policy: InputPolicy | None = None) -> tuple[Job, bool]:
        """Idempotent: the key is job_key(type, params, input manifest). Returns (job, created). Submitting the
        same work again returns the existing job in whatever state it is; use retry() to run a FAILED one again.
        With an `input_policy` every input is checked by resolved identity (InputRefused) immediately before it is hashed;
        the operator CLI passes none, because an operator may deliberately link data into the root. The file is checked and
        hashed through one O_NOFOLLOW descriptor; only a swap of a parent directory between resolving and opening remains."""
        if not _NAME.match(job_type):
            raise ValueError(f"bad job type name {job_type!r}")
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        params = mf.jsonable(params or {})
        inputs = list(inputs)
        if input_policy is not None:
            entries = mf.input_entries([i for i in inputs if isinstance(i, dict)], self.input_root)   # recorded entries as they are
            for item in inputs:
                if isinstance(item, dict):
                    continue
                try:
                    rel = mf._relative(item, self.input_root)
                except ValueError:
                    raise InputRefused("outside_root") from None
                input_policy.check(self.input_root, rel)
                entries.append(input_policy.hash_entry(self.input_root, rel))   # one descriptor: checked and hashed together
            entries.sort(key=lambda e: e["path"])
        else:
            entries = mf.input_entries(inputs, self.input_root)
        jid = job_key(job_type, params, entries)
        now = self.clock()
        with self._tx() as c:
            if allowed_types is not None and job_type not in self._allowed(c, allowed_types):
                raise JobTypeDisabled("this job type is not enabled on this server")
            cur = c.execute("INSERT OR IGNORE INTO jobs(job_id,job_type,params_json,inputs_json,state,max_attempts,timeout_s,"
                            "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                            (jid, job_type, json.dumps(params, sort_keys=True), json.dumps(entries, sort_keys=True), QUEUED,
                             max_attempts, timeout_s, now, now))
            created = cur.rowcount == 1
        try:
            return self.get(jid), created
        except CorruptResultError:
            # Resubmission remains idempotent even if the existing result cannot be decoded.
            return self.get(jid, with_result=False), created

    def retry(self, job_id: str, *, allowed_types: frozenset[str] | None = None,
              failed_only: bool = False, expected_attempt_id: int | None = None) -> bool:
        """Explicitly retry eligible terminal work without a result, preserving checkpoint and audit history."""
        with self._tx() as c:
            row = c.execute(f"SELECT job_type, state, result_json IS NOT NULL AS has_result, "
                            f"{self._ATTEMPT_ID} AS attempt_id FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            if row is None:
                return False
            eligible = (FAILED,) if failed_only else (FAILED, CANCELLED)
            if (row["state"] not in eligible or row["has_result"]
                    or (expected_attempt_id is not None and row["attempt_id"] != expected_attempt_id)):
                return False
            allowed = self._allowed(c, allowed_types)
            if allowed is not None and row["job_type"] not in allowed:
                raise JobTypeDisabled("this job type is not enabled on this server")
            c.execute("UPDATE jobs SET state='QUEUED', attempts=0, error=NULL, cancel_requested=0, "
                      "started_at=NULL, finished_at=NULL, heartbeat_at=NULL, worker_pid=NULL, exit_status=NULL, "
                      "not_before=0, updated_at=? WHERE job_id=?", (self.clock(), job_id))
            c.execute("INSERT OR REPLACE INTO job_manifest_digests(job_id,sha256) VALUES(?,?)",
                      (job_id, RETRY_MANIFEST_PENDING))
            c.execute("DELETE FROM pending_job_manifests WHERE job_id=?", (job_id,))
            return True

    def cancel(self, job_id: str) -> bool:
        """QUEUED -> CANCELLED at once; RUNNING -> flagged, the runner stops the process. Terminal jobs are unchanged.
        A RUNNING job whose result is already stored will end SUCCEEDED whatever we do, so the answer is False and nothing
        is flagged: we never acknowledge a cancel that cannot take effect."""
        now = self.clock()
        with self._tx() as c:
            a = c.execute("UPDATE jobs SET state='CANCELLED', finished_at=?, updated_at=? WHERE job_id=? AND state='QUEUED'",
                          (now, now, job_id)).rowcount
            b = c.execute("UPDATE jobs SET cancel_requested=1, updated_at=? WHERE job_id=? AND state='RUNNING' "
                          "AND result_json IS NULL",
                          (now, job_id)).rowcount
        return bool(a or b)

    # -- execution side
    def claim(self, allowed: frozenset[str] | None = None) -> Job | None:
        """Oldest runnable QUEUED job -> RUNNING, attempt counter incremented, in one transaction."""
        now = self.clock()
        with self._tx() as c:
            allowed = self._allowed(c, allowed)
            sql = "SELECT job_id FROM jobs WHERE state='QUEUED' AND result_json IS NULL AND not_before<=?"
            args: tuple[Any, ...] = (now,)
            if allowed is not None:
                if not allowed:
                    return None
                sql += " AND job_type IN (" + ",".join("?" for _ in allowed) + ")"
                args += tuple(allowed)
            r = c.execute(sql + " ORDER BY created_at, job_id LIMIT 1", args).fetchone()
            if r is None:
                return None
            c.execute("UPDATE jobs SET state='RUNNING', attempts=attempts+1, started_at=?, heartbeat_at=?, updated_at=?, "
                      "worker_pid=NULL, error=NULL, cancel_requested=0 WHERE job_id=?",
                      (now, now, now, r["job_id"]))
            att = c.execute(f"SELECT {self._ATTEMPT_ID}+1 FROM jobs WHERE job_id=?", (r["job_id"],)).fetchone()[0]
            c.execute("INSERT INTO attempts(job_id,attempt,started_at) VALUES(?,?,?)", (r["job_id"], att, now))
        return self.get(r["job_id"])

    # Marks running jobs as alive now.
    def heartbeat(self, job_ids: Iterable[str]) -> None:
        now = self.clock()
        with self._tx() as c:
            for j in job_ids:
                c.execute("UPDATE jobs SET heartbeat_at=? WHERE job_id=? AND state='RUNNING'", (now, j))

    # Records the process id of the worker that runs a job.
    def set_worker(self, job_id: str, pid: int) -> None:
        with self._tx() as c:
            c.execute("UPDATE jobs SET worker_pid=? WHERE job_id=? AND state='RUNNING'", (pid, job_id))

    # Ids of running jobs that have a cancel request.
    def cancel_requested_ids(self) -> set[str]:
        with self._tx() as c:
            return {r[0] for r in c.execute("SELECT job_id FROM jobs WHERE state='RUNNING' AND cancel_requested=1")}

    def set_result(self, job_id: str, attempt: int, result: Any, checkpoint_anchor: tuple[dict[str, Any], dict[str, Any] | None] | None = None) -> None:
        """Store the result of the running attempt. With `checkpoint_anchor` = (new row, previous row) from
        Checkpoint.finish(defer_db=True) the database anchor moves to the checkpoint head in the SAME transaction; if the
        attempt is no longer the running one (the UPDATE matches nothing) the anchor is not written either."""
        blob = json.dumps(mf.jsonable(result, finite=True), sort_keys=True, allow_nan=False)
        _decode_result(blob)
        if len(blob) > MAX_RESULT_BYTES:
            raise ValueError("job result exceeds the size limit; write a file and return its path")
        with self._tx() as c:
            done = c.execute(f"UPDATE jobs SET result_json=? WHERE job_id=? AND state='RUNNING' AND {self._ATTEMPT_ID}=? "
                             "AND result_json IS NULL",
                             (blob, job_id, attempt)).rowcount
            if done and checkpoint_anchor is not None:
                rec, prev = checkpoint_anchor
                # Always written, even at an unchanged head: the compare-and-swap then proves the row is still the one the
                # writer verified, in the same transaction as the result.
                self._put_anchor(c, job_id, rec["attempt_id"], rec, prev)

    # Stores an error text for a running attempt.
    def set_error(self, job_id: str, attempt: int, error: str) -> None:
        with self._tx() as c:
            c.execute(f"UPDATE jobs SET error=? WHERE job_id=? AND state='RUNNING' AND {self._ATTEMPT_ID}=?",
                      (mf.scrub_text(error)[:500], job_id, attempt))

    # kind -> (final state when the attempt budget is exhausted or the kind never retries)
    _NO_RETRY = {"ok": SUCCEEDED, "cancelled": CANCELLED, "disabled": CANCELLED, "timeout": FAILED,
                 "input_changed": FAILED, "unknown_type": FAILED}

    # Ends an attempt: sets the final state or queues a retry, and records the outcome.
    def _finish(self, c: sqlite3.Connection, r: sqlite3.Row, kind: str, exit_status: int | None, error: str | None) -> str:
        now = self.clock()
        error = mf.scrub_text(error)[:500] if error else None
        refund = 0
        if r["has_result"]:
            # A stored result is written after the callable returns. Keep the observed exit status, including NULL.
            try:
                _decode_result(c.execute("SELECT result_json FROM jobs WHERE job_id=?", (r["job_id"],)).fetchone()[0])
            except CorruptResultError as exc:
                kind, state, not_before, error = "result_corrupt", FAILED, 0.0, str(exc)
            else:
                kind = kind if kind == "ok" else "result_persisted"
                state, not_before = SUCCEEDED, 0.0
        elif kind == "not_started":
            refund = 1
            state, not_before = (CANCELLED if r["cancel_requested"] else QUEUED), 0.0
        elif kind in self._NO_RETRY:
            state, not_before = self._NO_RETRY[kind], 0.0
        elif r["cancel_requested"]:  # an accepted cancel must survive a lost runner or a crash: no requeue
            state, not_before = CANCELLED, 0.0
        elif kind == "shutdown" and r["job_type"] in _RESUMABLE:
            refund = 1
            state, not_before = QUEUED, 0.0
        elif kind in ("interrupted", "shutdown", "lost") and r["job_type"] not in _RESUMABLE:
            kind, state, not_before = "interrupted", FAILED, 0.0
        elif r["job_type"] in _RESUMABLE and r["attempts"] < r["max_attempts"]:
            state, not_before = QUEUED, now + self.retry_delay_s * r["attempts"]
        else:
            state, not_before = FAILED, 0.0
        c.execute("UPDATE jobs SET state=?, exit_status=?, error=?, updated_at=?, finished_at=?, not_before=?, "
                  "worker_pid=NULL, attempts=attempts-?, started_at=CASE WHEN ? THEN NULL ELSE started_at END "
                  "WHERE job_id=?", (state, exit_status, None if refund and state == QUEUED else error, now,
                                     now if state in TERMINAL else None, not_before, refund, refund, r["job_id"]))
        c.execute("UPDATE attempts SET ended_at=?, exit_status=?, outcome=?, error=?, "
                  "started_at=CASE WHEN ? THEN NULL ELSE started_at END WHERE job_id=? AND attempt=? AND ended_at IS NULL",
                  (now, exit_status, kind, error, kind == "not_started", r["job_id"], r["attempt_id"]))
        return state

    def finish_attempt(self, job_id: str, attempt: int, kind: str, exit_status: int | None, error: str | None = None) -> str | None:
        """Record the end of one attempt. Guarded by (RUNNING, audit attempt id) so a late or duplicate report from a
        superseded attempt cannot overwrite a newer one. Returns the new state, or None if the guard refused."""
        return self.finish_attempt_anchored(job_id, attempt, kind, exit_status, error)[0]

    def finish_attempt_anchored(self, job_id: str, attempt: int, kind: str, exit_status: int | None, error: str | None = None,
                                checkpoint_anchor: tuple[dict[str, Any], dict[str, Any] | None] | None = None
                                ) -> tuple[str | None, str | None]:
        """finish_attempt plus the checkpoint anchor (Checkpoint.anchor_update()) committed in the SAME transaction as the
        state change. Returns (new state or None, note): note is the kind of a database-anchor conflict that kept the anchor
        from moving (the state change itself is never withheld; the next resume reports the disagreement)."""
        note = None
        with self._tx() as c:
            r = c.execute(f"SELECT {self._NO_RESULT_COLUMNS} FROM jobs WHERE job_id=? AND state='RUNNING' AND {self._ATTEMPT_ID}=?",
                          (job_id, attempt)).fetchone()
            if not r:
                return None, None
            state = self._finish(c, r, kind, exit_status, error)
            if checkpoint_anchor is not None:
                rec, prev = checkpoint_anchor
                try:
                    self._put_anchor(c, job_id, rec["attempt_id"], rec, prev)
                except JobCheckpointDbAnchor as exc:
                    note = exc.kind
            return state, note

    def recover(self, stale_after_s: float) -> list[tuple[str, str]]:
        """Reconcile orphaned jobs when there is no live runner or child."""
        with _runner_ownership(self) as owner_fd:
            return self._recover(stale_after_s) if owner_fd is not None else []

    # Ends a job whose cancel was requested but whose worker is gone.
    def _finish_orphan_cancel(self, job_id: str) -> str | None:
        # The caller owns the runner lock, so even a fresh heartbeat has no live cooperating worker.
        with self._tx() as c:
            row = c.execute(f"SELECT {self._NO_RESULT_COLUMNS} FROM jobs "
                            "WHERE job_id=? AND state='RUNNING' AND cancel_requested=1", (job_id,)).fetchone()
            return self._finish(c, row, "cancelled", None, "cancelled after runner loss") if row else None

    def _finish_orphan_result(self, job_id: str) -> str | None:
        """The same settlement `_recover` applies to a RUNNING row that already holds its result, for ONE job. The caller
        owns the runner lock, so no live worker is still writing."""
        with self._tx() as c:
            row = c.execute(f"SELECT {self._NO_RESULT_COLUMNS} FROM jobs "
                            "WHERE job_id=? AND state='RUNNING' AND result_json IS NOT NULL", (job_id,)).fetchone()
            return self._finish(c, row, "result_persisted", row["exit_status"], row["error"]) if row else None

    # Takes back running jobs whose worker stopped sending heartbeats.
    def _recover(self, stale_after_s: float, allowed: frozenset[str] | None = None,
                 active: Iterable[str] = ()) -> list[tuple[str, str]]:
        cutoff = self.clock() - stale_after_s
        out = []
        with self._tx() as c:
            stored = self._stored_policy(c)
            allowed = stored if stored is not None else allowed
            rows = c.execute(f"SELECT {self._NO_RESULT_COLUMNS} FROM jobs "
                             "WHERE (state='RUNNING' AND (heartbeat_at<? OR heartbeat_at IS NULL OR result_json IS NOT NULL)) "
                             "OR (state='QUEUED' AND result_json IS NOT NULL)", (cutoff,)).fetchall()
            for r in rows:
                if r["job_id"] in active:
                    continue
                if r["has_result"]:
                    state = self._finish(c, r, "result_persisted", r["exit_status"], r["error"])
                elif allowed is not None and r["job_type"] not in allowed:
                    state = self._finish(c, r, "disabled", None, "this job type is not enabled on this server")
                else:
                    state = self._finish(c, r, "lost", None, "stale heartbeat: the runner was lost")
                out.append((r["job_id"], state))
        return out


# ---------- context and child process ----------

@contextmanager
def _runner_ownership(store: JobStore):
    """Keep both ownership and artifact binding at a stable path. Never unlink the lock file."""
    if store.read_only:
        raise RuntimeError("a read-only job store cannot run or recover jobs")
    if fcntl is None:  # pragma: no cover
        raise RuntimeError("job execution requires POSIX flock support")
    fd = os.open(f"{store.path}.runner.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "r+b") as lock:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield None
            return
        store._check_identity()
        identity = ("%d:%d\n" % store._identity).encode("ascii")
        bound = lock.read(len(identity) + 1)
        if bound and bound != identity:
            raise DatabaseReplacedError("job database identity changed; use a separate database and provenance path")
        if not bound:
            lock.write(identity)
            lock.flush()
            os.fsync(fd)
        # Close the descriptor without LOCK_UN: a surviving child may still hold the same lock.
        yield fd


# Rebuilds the owner descriptor in the child process.
def _receive_owner_fd(duplicate):
    return duplicate.detach()


# Hands the runner-lock descriptor to a child process.
@dataclass(frozen=True)
class _ChildOwnership:
    fd: int

    # Duplicates the descriptor while the child is being started.
    def __reduce__(self):
        # DupFd runs during spawn serialization so the descriptor is passed at process launch.
        return _receive_owner_fd, (reduction.DupFd(self.fd),)


class JobContext:
    """What a job callable receives."""

    # Sets up the context a job function receives.
    def __init__(self, store: JobStore, job: Job, log: JsonLog):
        self._store, self.job, self._log = store, job, log
        self.job_id, self.job_type, self.params, self.attempt = job.job_id, job.job_type, job.params, job.attempts
        self.inputs = [store.input_root / e["path"] for e in job.inputs]
        self.checkpoint = store.checkpoint(job.job_id, job.attempt_id)
        # Resume: verify chain and anchor, and cut a torn last row (a crash during an append) explicitly and visibly.
        repaired = self.checkpoint.recover()
        if repaired:
            log.emit("checkpoint_tail_repaired", job_id=job.job_id[:12], job_type=job.job_type, attempt=job.attempt_id,
                     bytes=repaired)
        if self.checkpoint.db_lag:
            log.emit("checkpoint_ahead_of_database_anchor", job_id=job.job_id[:12], job_type=job.job_type,
                     attempt=job.attempt_id, rows=self.checkpoint.db_lag)

    def cancelled(self) -> bool:
        """Cooperative check; the runner also kills the process, so a job that never calls this is still stopped."""
        j = self._store.get(self.job_id, with_result=False)
        return bool(j and j.cancel_requested)

    # Writes a log line tagged with this job.
    def log(self, event: str, **fields: Any) -> None:
        self._log.emit(event, job_id=self.job_id[:12], job_type=self.job_type, attempt=self.attempt, **fields)


def _watch_parent(parent_pid: int) -> None:
    """If the runner is killed, its children must not keep writing a checkpoint that a resumed run is also writing."""
    # Checks every 0.2 seconds that the runner is still the parent and exits at once if not.
    def loop():
        while True:
            if os.getppid() != parent_pid:
                os._exit(137)
            time.sleep(0.2)
    threading.Thread(target=loop, daemon=True).start()


# Sets the memory limit for the worker process, if one is given and supported.
def _apply_limits(memory_bytes: int | None) -> None:
    if memory_bytes and resource is not None:
        _, hard = resource.getrlimit(resource.RLIMIT_AS)
        new = memory_bytes if hard == resource.RLIM_INFINITY else min(memory_bytes, hard)
        resource.setrlimit(resource.RLIMIT_AS, (new, hard))


def _child_main(db_path: str, input_root: str, job_id: str, attempt: int, modules: tuple[str, ...],
                memory_bytes: int | None, parent_pid: int, owner_fd: int, allowed: frozenset[str] | None,
                db_identity: tuple[int, int]) -> None:
    """Runs in a spawned process. Writes its result or its error to the database; its exit code is what the
    runner records. SystemExit is not intercepted, so sys.exit(5) in a job is exit status 5."""
    # The OS closes the ownership descriptor at exit. We keep it even if the parent dies while this child writes.
    os.set_inheritable(owner_fd, False)
    os.register_at_fork(after_in_child=lambda: os.close(owner_fd))
    _watch_parent(parent_pid)
    store = JobStore(db_path, input_root, _identity=db_identity)
    log = JsonLog(store.work_dir / "jobs.log.jsonl")
    try:
        for m in modules:
            importlib.import_module(m)
        _apply_limits(memory_bytes)
        job = store.get(job_id, with_result=False)
        if job is None or job.attempt_id != attempt or not store.can_execute(job, allowed) or os.getppid() != parent_pid:
            return
        fn = _REGISTRY.get(job.job_type)
        if fn is None:
            raise LookupError(f"job type {job.job_type!r} is not registered in this process")
        ctx = JobContext(store, job, log)
        # Opening the checkpoint can take time. We recheck authority at the call boundary.
        if store.can_execute(job, allowed) and os.getppid() == parent_pid:
            result = fn(ctx)
            # We verify the whole chain, move the file anchor to its head, and let set_result commit the database anchor in
            # the same transaction as the result.
            fin = ctx.checkpoint.finish(defer_db=True)
            store.set_result(job_id, attempt, result, checkpoint_anchor=fin.get("db_update") if fin else None)
    except SystemExit:
        raise
    except BaseException as e:  # includes MemoryError: we try to say so, then exit non-zero
        try:
            store.set_error(job_id, attempt, f"{type(e).__name__}: {e}")
        except BaseException:
            pass
        sys.exit(1)


# A running worker process with its job and its deadline.
@dataclass
class _Active:
    proc: Any
    job: Job
    deadline: float | None


# Plain-words description of an exit code.
def _describe_exit(code: int | None) -> str:
    if code is None:
        return "no exit status"
    if code < 0:
        try:
            return f"killed by signal {signal.Signals(-code).name}"
        except ValueError:
            return f"killed by signal {-code}"
    return f"exited with status {code}"


class Runner:
    """Runs queued jobs, each in its own spawned process, at most `max_workers` at a time."""

    # Sets the limits and timings of the runner.
    def __init__(self, store: JobStore, modules: Iterable[str] = (), max_workers: int = 2, default_timeout_s: float | None = None,
                 memory_limit_bytes: int | None = None, stale_after_s: float = 30.0, poll_s: float = 0.1,
                 term_grace_s: float = 2.0, log: JsonLog | None = None,
                 allowed_types: Callable[[], frozenset[str]] | None = None,
                 stop_event: threading.Event | None = None, spawn_lock: LockType | None = None,
                 manifest_retry_s: float = 30.0):
        if store.read_only:
            raise RuntimeError("a read-only job store cannot own a runner")
        if max_workers < 1:
            raise ValueError("max_workers must be at least 1")
        self.store, self.modules = store, tuple(modules)
        self.max_workers, self.default_timeout_s = max_workers, default_timeout_s
        self.memory_limit_bytes, self.stale_after_s = memory_limit_bytes, stale_after_s
        self.poll_s, self.term_grace_s = poll_s, term_grace_s
        self.manifest_retry_s = manifest_retry_s    # how often the manifest outbox is retried inside a long run loop
        self._alarmed: set[tuple[str, str]] = set()  # (job id, problem): one alarm line per problem, not one per retry
        self.allowed_types = allowed_types
        self.stop_event = stop_event or threading.Event()
        self.spawn_lock = spawn_lock or threading.Lock()
        self.log = log or JsonLog(store.work_dir / "jobs.log.jsonl")
        self.memory_limit_supported = resource is not None
        self._ctx = multiprocessing.get_context("spawn")  # fork is unsafe with threads and BLAS; spawn is portable
        for m in self.modules:
            importlib.import_module(m)  # the parent needs the registry too, to refuse unknown types and hash the code

    # -- helpers
    def _stop(self, proc) -> int | None:
        proc.terminate()
        proc.join(self.term_grace_s)
        if proc.is_alive():
            proc.kill()
            proc.join()
        return proc.exitcode

    # Ends a job that was claimed but never started.
    def _not_started(self, job: Job) -> str | None:
        return self._end(job, "not_started", None, "runner stopped before spawning a worker")

    # Starts the worker process of a claimed job.
    def _start(self, job: Job, owner_fd: int) -> _Active | str | None:
        if self.stop_event.is_set():
            return self._not_started(job)
        allowed = self.allowed_types() if self.allowed_types else None
        permitted = self.store.can_execute(job, allowed)
        if self.stop_event.is_set():
            return self._not_started(job)
        if not permitted:
            return self._end(job, "disabled", None, "execution no longer permitted for this attempt")
        if job.job_type not in _REGISTRY:
            return self._end(job, "unknown_type", None, f"job type {job.job_type!r} is not registered")
        # We refuse to run on data that changed since submission: the key promised those exact bytes.
        bad = [r for r in mf.verify_inputs(job.inputs, self.store.input_root) if r["status"] != "match"]
        if self.stop_event.is_set():
            return self._not_started(job)
        if bad:
            return self._end(job, "input_changed", None,
                             "input changed since submission: " + ", ".join(f"{r['path']} {r['status']}" for r in bad))
        proc = self._ctx.Process(target=_child_main, name=f"job-{job.job_id[:8]}", args=(
            str(self.store.path), str(self.store.input_root), job.job_id, job.attempt_id, self.modules,
            self.memory_limit_bytes, os.getpid(), _ChildOwnership(owner_fd), allowed, self.store._identity))
        with self.spawn_lock:
            starting = not self.stop_event.is_set()
            if starting:
                proc.start()
        if not starting:
            return self._not_started(job)
        try:
            self.store.set_worker(job.job_id, proc.pid)
        except BaseException:
            self._stop(proc)
            raise
        timeout = job.timeout_s if job.timeout_s is not None else self.default_timeout_s
        self.log.emit("job_started", job_id=job.job_id[:12], job_type=job.job_type, attempt=job.attempt_id, pid=proc.pid)
        return _Active(proc, job, time.monotonic() + timeout if timeout else None)

    # Ends an attempt and stores the head of its checkpoint in the same step.
    def _end(self, job: Job, kind: str, exit_status: int | None, error: str | None) -> str | None:
        # The attempt's process has ended, so nothing writes the checkpoint any more: its head goes into the database in the
        # same transaction as the state change. A checkpoint that does not verify must not block the state change.
        update = note = None
        try:
            update = self.store.checkpoint(job.job_id, job.attempt_id).anchor_update()
        except (JobCheckpointError, OSError) as exc:
            note = getattr(exc, "kind", None) or type(exc).__name__
        state, applied = self.store.finish_attempt_anchored(job.job_id, job.attempt_id, kind, exit_status, error, update)
        note = note or applied
        if note:
            self.log.emit("checkpoint_anchor_not_advanced", job_id=job.job_id[:12], job_type=job.job_type, attempt=job.attempt_id,
                          reason=note)
        self.log.emit("job_finished", job_id=job.job_id[:12], job_type=job.job_type, attempt=job.attempt_id, kind=kind,
                      state=state, exit_status=exit_status, error=error)
        if state in TERMINAL and (kind != "not_started" or state != CANCELLED):
            self._write_manifest(job.job_id, state)
        return state

    # Writes the manifest file of a finished job, or queues it for a retry.
    def _write_manifest(self, job_id: str, state: str, *, recovered: bool = False) -> None:
        try:
            job = self.store.get(job_id, with_result=False)
            if job.state != state:
                return
            fn = _REGISTRY.get(job.job_type)
            mods = {"hipparchus.jobs", "hipparchus.manifest"} | ({fn.__module__} if fn else set())
            man = mf.build_manifest(inputs=job.inputs, modules=mods, parameters=job.params, exit_status=job.exit_status,
                                    error=job.error or (None if state == SUCCEEDED else state), job_type=job.job_type,
                                    started_utc=_iso(job.started_at), finished_utc=_iso(job.finished_at), root=self.store.input_root)
            man["run"].update(state=state, attempts=job.attempts, attempt_id=job.attempt_id)
            if recovered:
                # Code and environment are observed during recovery; no original process exit code is inferred.
                man["run"]["reconciled_after_restart"] = True
            man["record_sha256"] = mf.record_digest(man)
            if not self.store.stage_manifest(job, man):
                return
            mf.mkdir_private(self._manifest_path(job_id).parent)
            mf.write_manifest(self._manifest_path(job_id), man)
            self.store.manifest_written(job_id)
        except Exception as e:  # provenance failing must be visible, but it must not change the job's recorded outcome
            self.log.emit("manifest_failed", job_id=job_id[:12], error=f"{type(e).__name__}: {e}")

    # Path of the manifest file of a job.
    def _manifest_path(self, job_id: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{64}", job_id):
            raise ValueError("bad manifest job id")
        return self.store.work_dir / "manifests" / f"{job_id}.json"

    # Retries every manifest that is still waiting to be written.
    def _retry_manifests(self) -> None:
        after = 0
        while True:
            page = self.store.pending_manifest_page(after, 50)   # paged by rowid: entries that never clear cannot starve the rest
            if not page:
                return
            for rowid, job_id, raw, digest in page:
                after = rowid
                self._retry_one(job_id, raw, digest)

    def _retry_manifests_safely(self) -> None:
        """A locked or replaced database must not abort a running loop (and with it every running job): we log and go on."""
        try:
            self._retry_manifests()
        except (sqlite3.OperationalError, DatabaseReplacedError) as exc:
            self.log.emit("manifest_retry_failed", error=f"{type(exc).__name__}: {exc}")

    # Retries one waiting manifest after checking it against its digest.
    def _retry_one(self, job_id: str, raw: str, digest: str) -> None:
        problem = pending_manifest_problem(raw, digest)
        if problem is not None:
            self._alarm(job_id, "corrupt_pending_manifest", problem)
            return
        try:
            manifest = mf.parse_manifest(raw.encode("utf-8"))
            path = self._manifest_path(job_id)
            state = self.store.staged_manifest_state(job_id, manifest, digest)
            if state != "same":
                mf.mkdir_private(path.parent)
                mf.write_manifest(path, manifest)
            self.store.manifest_written(job_id)
            self._alarmed = {a for a in self._alarmed if a[0] != job_id}
        except (ValueError, KeyError, TypeError) as e:   # the files disagree with the staged record: a person must look
            self._alarm(job_id, "manifest_conflict", f"{type(e).__name__}: {e}")
        except Exception as e:                           # typically a full disk or a permission: retried at the next interval
            self.log.emit("manifest_failed", job_id=job_id[:12], error=f"{type(e).__name__}: {e}")

    def _alarm(self, job_id: str, kind: str, problem: str) -> None:
        """A manifest that cannot be written however often we retry. The alarm goes to the log once per problem and stays
        visible in the job status (JobStore.manifest_alarms, shown by the HTTP layer) for as long as the entry exists."""
        if (job_id, kind) not in self._alarmed:
            self._alarmed.add((job_id, kind))
            self.log.emit("manifest_failed", job_id=job_id[:12], error=problem)   # the line existing log readers look for
            self.log.emit("manifest_alarm", job_id=job_id[:12], reason=kind, error=problem)

    # Collects a finished worker, or stops it on timeout or cancel.
    def _reap(self, a: _Active, cancel: bool) -> str | None:
        job, proc = a.job, a.proc
        if proc.is_alive():
            timed_out = a.deadline is not None and time.monotonic() > a.deadline
            if not (cancel or timed_out):
                return "running"
            code = self._stop(proc)
            return self._end(job, "cancelled" if cancel else "timeout", code,
                             "cancelled by request" if cancel else f"TIMEOUT: wall-clock limit exceeded; {_describe_exit(code)}")
        proc.join()
        code = proc.exitcode
        fresh = self.store.get(job.job_id, with_result=False)
        if code == 0 and fresh.has_result:
            return self._end(job, "ok", 0, None)
        allowed = self.allowed_types() if self.allowed_types else None
        if code == 0 and not self.store.can_execute(job, allowed):
            return self._end(job, "disabled", code, "execution no longer permitted for this attempt")
        # exit 0 without a result is still a failure; we keep the true status 0 and say why
        why = fresh.error or ("process exited with status 0 but stored no result" if code == 0 else _describe_exit(code))
        return self._end(job, "failed", code, why)

    # True if the manifest file of a job is missing or still waiting to be rewritten.
    def _needs_manifest(self, job_id: str) -> bool:
        return (not self._manifest_path(job_id).exists()
                or self.store.manifest_digest(job_id) == RETRY_MANIFEST_PENDING)

    # Takes back stale jobs and writes the manifests they are missing.
    def _reconcile(self, active: Iterable[str] = ()) -> list[tuple[str, str]]:
        allowed = self.allowed_types() if self.allowed_types else None
        recovered = self.store._recover(self.stale_after_s, allowed, active)
        for job_id, state in recovered:
            self.log.emit("job_recovered", job_id=job_id[:12], state=state)
            if state in TERMINAL and self._needs_manifest(job_id):
                self._write_manifest(job_id, state, recovered=True)
        return recovered

    # Recovers jobs left running by a runner that stopped.
    def recover_pending(self) -> list[tuple[str, str]]:
        with _runner_ownership(self.store) as owner_fd:
            if owner_fd is None:
                return []
            self._retry_manifests()
            return self._reconcile()

    # Ends a job whose cancel was requested but whose worker is gone.
    def finish_orphan_cancel(self, job_id: str) -> None:
        with _runner_ownership(self.store) as owner_fd:
            if owner_fd is None:
                return
            state = self.store._finish_orphan_cancel(job_id)
            if state in TERMINAL and self._needs_manifest(job_id):
                self._write_manifest(job_id, state, recovered=True)

    # Settles the result of a job whose runner stopped.
    def finish_orphan_result(self, job_id: str) -> None:
        with _runner_ownership(self.store) as owner_fd:
            if owner_fd is None:
                return
            state = self.store._finish_orphan_result(job_id)
            if state in TERMINAL and self._needs_manifest(job_id):
                self._write_manifest(job_id, state, recovered=True)

    # -- main loop
    def run(self, until_idle: bool = True, max_seconds: float | None = None) -> dict[str, Any]:
        """Returns counts of attempts ended in this call and whether the queue was drained."""
        summary = {"succeeded": 0, "failed": 0, "cancelled": 0, "requeued": 0, "drained": False}
        with _runner_ownership(self.store) as owner_fd:
            if owner_fd is None:
                self.log.emit("runner_busy")
                return {**summary, "busy": True}
            self._retry_manifests_safely()
            return self._run(owner_fd, summary, until_idle, max_seconds)

    # Main loop of the runner: claims jobs, starts workers and collects them until idle or out of time.
    def _run(self, owner_fd: int, summary: dict[str, Any], until_idle: bool, max_seconds: float | None) -> dict[str, Any]:
        t0 = time.monotonic()
        active: dict[str, _Active] = {}
        counts = {SUCCEEDED: "succeeded", CANCELLED: "cancelled", FAILED: "failed", QUEUED: "requeued"}
        beat_every = max(0.05, min(1.0, self.stale_after_s / 4))
        last_beat = 0.0
        window_ended = False
        last_manifest_retry = t0
        self.log.emit("runner_start", max_workers=self.max_workers, memory_limit_supported=self.memory_limit_supported,
                      stale_after_s=self.stale_after_s)
        try:
            while not self.stop_event.is_set():
                tick = time.monotonic()
                if tick - last_beat >= beat_every:
                    self.store.heartbeat(active)
                    for _, st in self._reconcile(active):
                        summary[counts[st]] += 1
                    last_beat = tick
                if self.manifest_retry_s and tick - last_manifest_retry >= self.manifest_retry_s:
                    self._retry_manifests_safely()   # run() retried once at the start; a long loop would otherwise never retry
                    last_manifest_retry = tick
                cancels = self.store.cancel_requested_ids() if active else set()
                for jid, a in list(active.items()):
                    st = self._reap(a, jid in cancels)
                    if st != "running":
                        del active[jid]
                        if st in counts:
                            summary[counts[st]] += 1
                allowed = self.allowed_types() if self.allowed_types else None
                matches = allowed is None or self.store.policy_matches(allowed)
                if not matches and not active:
                    summary["policy_mismatch"] = True
                    break
                while matches and len(active) < self.max_workers and not self.stop_event.is_set():
                    job = self.store.claim(allowed)
                    if job is None:
                        break
                    a = self._start(job, owner_fd)
                    if isinstance(a, _Active):
                        active[job.job_id] = a
                    elif a in counts:
                        summary[counts[a]] += 1
                if not active and until_idle:
                    if self.store.pending() == 0:
                        summary["drained"] = True
                        break
                    if not self.store.has_eligible_pending(allowed):
                        summary["policy_blocked"] = True
                        break
                if max_seconds is not None and time.monotonic() - t0 > max_seconds:
                    window_ended = True
                    break
                self.stop_event.wait(self.poll_s)
        finally:
            # We join every child before changing its state so another runner cannot replay live work.
            planned_stop = self.stop_event.is_set() or window_ended
            stopped = []
            for a in active.values():
                signalled = a.proc.is_alive()
                code = self._stop(a.proc) if signalled else a.proc.exitcode
                stopped.append((a, signalled, code))
            if planned_stop:
                for a, signalled, code in stopped:
                    if signalled and code in (-signal.SIGTERM, -signal.SIGKILL):
                        kind = "shutdown" if a.job.job_type in _RESUMABLE else "interrupted"
                        state = self._end(a.job, kind, code, "runner stopped by operator")
                    else:
                        state = self._reap(a, False)
                    if state in counts:
                        summary[counts[state]] += 1
        self.log.emit("runner_stop", **summary)
        return summary


# Formats a Unix time as an ISO UTC string, or None.
def _iso(t: float | None) -> str | None:
    return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if t else None


# ---------- command line ----------

_OPERATOR_COMMANDS = ("snapshot-export", "snapshot-verify", "checkpoint-reseal", "checkpoint-verify", "checkpoint-reanchor",
                      "checkpoint-discard")


# Prints a value as scrubbed JSON.
def _out(o) -> None:
    print(json.dumps(mf.scrub(o), sort_keys=True))


# Builds the argument parser of the operator commands.
def _operator_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m hipparchus.jobs")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("snapshot-export")
    p.add_argument("src")
    p.add_argument("dest_dir")
    p.add_argument("--name", default=None)
    p.add_argument("--replace", action="store_true", help="explicit rotation: changes the published identity")
    p = sub.add_parser("snapshot-verify")
    p.add_argument("db")
    for name in ("checkpoint-reseal", "checkpoint-verify", "checkpoint-reanchor", "checkpoint-discard"):
        p = sub.add_parser(name)
        p.add_argument("--db", required=True)
        p.add_argument("--job", required=name in ("checkpoint-reseal", "checkpoint-discard"))
        if name != "checkpoint-verify":
            p.add_argument("--operator", required=True)
            p.add_argument("--reason", required=True)
        if name in ("checkpoint-reanchor", "checkpoint-discard"):
            p.add_argument("--expect-db-rows", type=int, default=None)
        if name == "checkpoint-reanchor":
            p.add_argument("--replace-existing", action="store_true")
            p.add_argument("--all-unanchored", action="store_true")
    return ap


def _checkpoint_verify(store: "JobStore", a) -> int:
    """checkpoint-verify: one job or all jobs that have a checkpoint file or an anchor; exit 1 when any fails; writes nothing."""
    ids = [a.job] if a.job else [j.job_id for j in store.list(with_result=False)
                                 if store.checkpoint_path(j.job_id).exists() or store.anchor_get(j.job_id)]
    results, bad = [], 0
    for jid in ids:
        if store.get(jid, with_result=False) is None:
            _out({"error": "unknown job"})
            return 4
        try:
            results.append({"job": jid, "verified": True, **store.verify_checkpoint(jid)})
        except JobCheckpointError as exc:
            bad += 1
            results.append({"job": jid, "verified": False, "error": f"{type(exc).__name__}: {exc}",
                            "kind": getattr(exc, "kind", None)})
    _out(results[0] if a.job else {"jobs": results, "failed": bad})
    return 1 if bad else 0


def _checkpoint_change(store: "JobStore", log: "JsonLog", a) -> int:
    """reseal, reanchor and discard: they change a checkpoint or its anchor, so the caller holds the runner ownership."""
    if a.cmd == "checkpoint-reanchor" and a.all_unanchored:
        if a.job or a.replace_existing:
            _out({"error": "--all-unanchored cannot be combined with --job or --replace-existing"})
            return 2
        todo = [j for j in store.list(with_result=False) if store.checkpoint_path(j.job_id).exists()
                and store.anchor_get(j.job_id) is None]
        done = [reanchor_db(store.checkpoint_path(j.job_id), job_id=j.job_id, attempt_id=j.attempt_id,
                            db_anchor=store, operator=a.operator, reason=a.reason, log=log.emit)
                for j in todo]
        _out({"reanchored": len(done), "jobs": [r["job_id"] for r in done]})
        return 0
    if not a.job:
        _out({"error": "--job is required"})
        return 2
    job = store.get(a.job, with_result=False)
    if job is None:
        _out({"error": "unknown job"})
        return 4
    path = store.checkpoint_path(a.job)
    if a.cmd == "checkpoint-reseal":
        rec = reseal_legacy(path, job_id=a.job, attempt_id=job.attempt_id, operator=a.operator, reason=a.reason,
                            log=log.emit, db_anchor=store)
        _out({"resealed": True, **rec})
    elif a.cmd == "checkpoint-reanchor":
        rec = reanchor_db(path, job_id=a.job, attempt_id=job.attempt_id, db_anchor=store, operator=a.operator,
                          reason=a.reason, replace_existing=a.replace_existing,
                          expect_db_rows=a.expect_db_rows, log=log.emit)
        _out({"reanchored": True, **rec})
    else:
        rec = discard_checkpoint(path, job_id=a.job, db_anchor=store, operator=a.operator, reason=a.reason,
                                 expect_db_rows=a.expect_db_rows, log=log.emit)
        _out({"discarded": True, **rec})
    return 0


def _operator_main(argv: list[str]) -> int:
    """snapshot-export SRC DEST_DIR [--name N] [--replace]   publish a verified immutable public snapshot (docs in
                                                           jobs_snapshot.py);
    snapshot-verify DB                                      verify a published snapshot offline (writes nothing);
    checkpoint-verify --db DB [--job ID]                    verify chain, file anchor and database anchor (all jobs when
                                                           --job is omitted; exit 1 when any fails); writes nothing;
    checkpoint-reseal --db DB --job ID --operator NAME --reason TEXT   convert one LEGACY checkpoint to format v2 and anchor it;
    checkpoint-reanchor --db DB (--job ID | --all-unanchored) --operator NAME --reason TEXT [--replace-existing --expect-db-rows N]
                                                           accept the checkpoint file as it is and write its head into the
                                                           database anchor (pre-v3 checkpoints, or an explicit decision after
                                                           a disagreement); refused while a runner owns the database;
    checkpoint-discard --db DB --job ID --operator NAME --reason TEXT [--expect-db-rows N]
                                                           set the checkpoint aside (renamed, kept) and drop the database row:
                                                           the job's work starts over."""
    a = _operator_parser().parse_args(argv)
    try:
        if a.cmd == "snapshot-export":
            body = jobs_snapshot.export_snapshot(a.src, a.dest_dir, name=a.name, replace=a.replace)
            _out({"published": True, "schema_version": body["schema_version"], "tables": body["tables"],
                  "db_sha256": body["db_sha256"], "manifest_sha256": body["manifest_sha256"]})
        elif a.cmd == "snapshot-verify":
            ident = jobs_snapshot.verify_snapshot(a.db)
            _out({"verified": True, "schema_version": ident.schema_version, "tables": ident.tables,
                  "db_sha256": ident.db_sha256, "warnings": list(ident.warnings)})
        else:
            if not Path(a.db).is_file():
                _out({"error": "job database not found"})
                return 1
            store = JobStore(a.db)
            log = JsonLog(store.work_dir / "jobs.log.jsonl")
            if a.cmd == "checkpoint-verify":
                return _checkpoint_verify(store, a)
            with _runner_ownership(store) as owner:
                if owner is None:
                    _out({"error": "a runner owns this job database; stop it before changing a checkpoint or its anchor"})
                    return 1
                return _checkpoint_change(store, log, a)
    except (jobs_snapshot.SnapshotExportError, jobs_snapshot.SnapshotUnavailableError, JobCheckpointError,
            ValueError, OSError, sqlite3.Error, RuntimeError) as exc:
        _out({"error": f"{type(exc).__name__}: {exc}"})
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    """Exit codes: 0 success; 1 some job failed or cancel refused; 3 stopped before the queue drained; 4 unknown job; 2 usage.
    Operator commands (snapshot-export, snapshot-verify, checkpoint-reseal, checkpoint-verify, checkpoint-reanchor,
    checkpoint-discard): 0 ok, 1 refused or failed."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in _OPERATOR_COMMANDS:
        return _operator_main(argv)
    ap = argparse.ArgumentParser(prog="python -m hipparchus.jobs")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("submit", "run", "status", "cancel"):
        p = sub.add_parser(name)
        p.add_argument("--db", required=True)
        p.add_argument("--root", default=None, help="directory the input paths are relative to (default: repository root)")
        if name == "submit":
            p.add_argument("--type", required=True)
            p.add_argument("--params", default="{}", help="JSON object")
            p.add_argument("--input", action="append", default=[])
            p.add_argument("--max-attempts", type=int, default=3)
            p.add_argument("--timeout", type=float, default=None)
        if name == "run":
            p.add_argument("--module", action="append", default=[], help="module that registers job types (operator-chosen)")
            p.add_argument("--max-workers", type=int, default=2)
            p.add_argument("--timeout", type=float, default=None)
            p.add_argument("--memory-mb", type=int, default=None)
            p.add_argument("--stale-after", type=float, default=30.0)
            p.add_argument("--max-seconds", type=float, default=None)
        if name in ("status", "cancel"):
            p.add_argument("--job", required=(name == "cancel"))
    a = ap.parse_args(argv)
    store = JobStore(a.db, a.root)
    out = lambda o: print(json.dumps(mf.scrub(o), sort_keys=True))
    if a.cmd == "submit":
        job, created = store.submit(a.type, json.loads(a.params), a.input, a.max_attempts, a.timeout)
        out({**job.public(), "created": created})
        return 0
    if a.cmd == "status":
        if a.job:
            j = store.get(a.job, with_result=False)
            if j is None:
                out({"error": "unknown job"})
                return 4
            out({**j.public(), "attempt_log": store.attempt_log(a.job)})
        else:
            out([j.public() for j in store.list(with_result=False)])
        return 0
    if a.cmd == "cancel":
        if store.get(a.job, with_result=False) is None:
            out({"error": "unknown job"})
            return 4
        ok = store.cancel(a.job)
        out({"job_id": a.job, "cancel_accepted": ok})
        return 0 if ok else 1
    r = Runner(store, a.module, a.max_workers, a.timeout, a.memory_mb * 1024 * 1024 if a.memory_mb else None, a.stale_after)
    try:
        policy_version = store.policy_version()
        s = r.run(until_idle=True, max_seconds=a.max_seconds)
        final_policy_version = store.policy_version()
    except DatabaseReplacedError as exc:
        out({"error": str(exc)})
        return 1
    out({**s, "policy_version": policy_version, "policy_version_at_exit": final_policy_version})
    return 3 if not s["drained"] else 1 if s["failed"] else 0


if __name__ == "__main__":
    # We call main() of the canonical module, not of this __main__ copy: spawned children unpickle
    # hipparchus.jobs._child_main and must share the one registry that job modules register into.
    import hipparchus.jobs as _canonical
    sys.exit(_canonical.main())
