"""Exported, verified, immutable SQLite snapshots for the public read-only jobs API (docs/M5_FINDING_5).

Pipeline stage: EXPLAIN (publication of job state).
Inputs : a quiesced jobs SQLite database.
Outputs: a read-only snapshot database and its sha256-sealed manifest.

A public snapshot is never "a copy of the live file". It is produced by `export_snapshot` (CLI:
`python -m hipparchus.jobs snapshot-export SRC DEST_DIR`) from a quiesced database with the SQLite backup API,
converted to journal_mode=DELETE (no WAL, no sidecars), made mode 0444, and published together with a manifest
`<db>.snapshot.json` (format version, schema version, export time, source id, row counts, sha256 of the database file and
sha256 of the manifest's canonical body). Publication order: temp names in the destination directory, fsync of files,
database renamed into place, manifest written and renamed LAST (the manifest rename is the commit point), fsync of the
directory. Failed exports remove their temp files and, when they created it, the database they had already renamed.

`verify_snapshot` is what the public server runs when the jobs API mounts. `SnapshotGuard` then keeps checking while
serving: every request compares a cheap stat tuple (device, inode, size, mtime, ctime, mode, link count, sidecars) and a full
re-hash/re-verification runs on a timer. Any change latches the jobs API OFF (explicit 503) until the process restarts;
nothing falls back to a writable or live database, and the server creates or modifies no file.

Schema versions: a snapshot may be schema 1, 2 or 3 (manifest "schema_version" is the database's PRAGMA user_version; the
manifest format_version stays 1). A v3 snapshot carries the `checkpoint_anchors` and `checkpoint_anchor_events` tables as they were
at export: digests and counts, plus the operator names and reasons of recovery actions. Publish such a snapshot only where those
may be read. The public API never queries those tables, and a snapshot is never used to verify a checkpoint.

Honest limits: SQLite is still opened `mode=ro&immutable=1` (no locks, no sidecars created). The hash is verified
before and after open, and the stat tuple while serving, but a determined local writer can change bytes between two checks
(the guard narrows the window to the stat/hash interval; it cannot close it). Mount the snapshot on a read-only
filesystem (or a directory the service user cannot write) for a real guarantee. An attacker who can rewrite the snapshot
AND its manifest can publish a consistent forgery: the manifest is a digest, not a signature. The directory being
writable is reported as a warning, not refused (a read-only mount cannot be proved from inside the process).
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import stat
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from hipparchus import manifest as mf

SNAPSHOT_FORMAT = "hipparchus.jobs.snapshot"
SNAPSHOT_FORMAT_VERSION = 1
SUPPORTED_SCHEMAS = (1, 2, 3)
MANIFEST_SUFFIX = ".snapshot.json"
SIDECARS = ("-wal", "-shm", "-journal")
MAX_MANIFEST_BYTES = 64 * 1024
DEFAULT_REHASH_S = 300.0
_MANIFEST_KEYS = {"format", "format_version", "schema_version", "exported_at", "source_id", "tables", "db_file",
                  "db_size", "db_sha256", "manifest_sha256"}


class SnapshotUnavailableError(RuntimeError):
    """The jobs snapshot is not usable (not verified, or it changed). `code` is a short stable reason for the operator log;
    the message stays generic so nothing about paths or contents leaks to a client."""

    # Sets the message and the short reason code.
    def __init__(self, message: str = "read-only jobs require a verified offline SQLite snapshot", code: str = "unavailable"):
        super().__init__(message)
        self.code = code


# Raised when the snapshot fails its check.
class SnapshotVerificationError(SnapshotUnavailableError):
    pass


# Raised when a snapshot could not be exported.
class SnapshotExportError(RuntimeError):
    pass


# Path of the manifest that goes with a database file.
def manifest_path(db: Path | str) -> Path:
    return Path(str(db) + MANIFEST_SUFFIX)


# Builds the verification error for a reason code and message.
def _fail(code: str, message: str) -> SnapshotVerificationError:
    return SnapshotVerificationError(f"jobs snapshot verification failed: {message}", code)


# Current UTC time as text.
def _utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# Flushes a file or folder to disk.
def _fsync_path(path: Path, flags: int = os.O_RDONLY) -> None:
    fd = os.open(path, flags)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


# Hash of a manifest body, leaving out its own hash field.
def _body_digest(body: dict[str, Any]) -> str:
    return mf.sha256_text(mf.canonical({k: v for k, v in body.items() if k != "manifest_sha256"}))


# Row count of every table in the database.
def _table_counts(conn: sqlite3.Connection) -> dict[str, int]:
    names = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    return {n: conn.execute('SELECT COUNT(*) FROM "' + n.replace('"', '""') + '"').fetchone()[0] for n in names}


# ---------- export ----------

def export_snapshot(src: Path | str, dest_dir: Path | str, *, name: str | None = None, replace: bool = False,
                    clock: Callable[[], str] = _utc_now) -> dict[str, Any]:
    """Publish a verified snapshot of the quiesced database `src` into `dest_dir`. Returns the manifest.

    Quiescence is proved, not assumed: the source is opened read-only, refused when any job is RUNNING, and read inside
    one read transaction by the backup API (a consistent page image). `replace=True` is the explicit rotation step: it
    changes the published identity, so a running public server turns the jobs API off (503) until it is restarted."""
    src = Path(src)
    dest = Path(dest_dir)
    try:
        info = os.lstat(src)
    except OSError:
        raise SnapshotExportError("source database is missing or unreadable") from None
    if not stat.S_ISREG(info.st_mode):
        raise SnapshotExportError("source database must be a regular file (no symlink)")
    db_name = name or src.name
    if not db_name or "/" in db_name or db_name.startswith(".") or db_name.endswith(MANIFEST_SUFFIX) \
            or any(db_name.endswith(s) for s in SIDECARS):
        raise SnapshotExportError("unsupported snapshot file name")
    dest.mkdir(parents=True, exist_ok=True)
    final_db, final_man = dest / db_name, manifest_path(dest / db_name)
    try:
        if os.path.samefile(src, final_db):
            raise SnapshotExportError("destination would overwrite the source database")
    except FileNotFoundError:
        pass
    if not replace and (os.path.lexists(final_db) or os.path.lexists(final_man)):
        raise SnapshotExportError("a snapshot already exists there; use --replace to rotate it explicitly")
    token = secrets.token_hex(6)
    tmp_db, tmp_man = dest / f".{db_name}.tmp-{token}", dest / f".{db_name}{MANIFEST_SUFFIX}.tmp-{token}"
    created_final = False
    try:
        source = sqlite3.connect(src.as_uri() + "?mode=ro", uri=True, timeout=30)
        try:
            version = source.execute("PRAGMA user_version").fetchone()[0]
            if version not in SUPPORTED_SCHEMAS:
                raise SnapshotExportError("source schema version is not supported")
            if source.execute("SELECT COUNT(*) FROM jobs WHERE state='RUNNING'").fetchone()[0]:
                raise SnapshotExportError("source is not quiesced: a job is RUNNING; stop the runner first")
            if source.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise SnapshotExportError("source database failed quick_check")
            fd = os.open(tmp_db, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            os.close(fd)
            target = sqlite3.connect(tmp_db)
            try:
                source.backup(target)
                if target.execute("PRAGMA journal_mode=DELETE").fetchone()[0].lower() != "delete":
                    raise SnapshotExportError("could not switch the snapshot to journal_mode=DELETE")
                if target.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise SnapshotExportError("snapshot failed quick_check")
                counts = _table_counts(target)
                if target.execute("PRAGMA user_version").fetchone()[0] != version:
                    raise SnapshotExportError("schema version changed during export")
            finally:
                target.close()
        finally:
            source.close()
        if any(os.path.lexists(str(tmp_db) + s) for s in SIDECARS):
            raise SnapshotExportError("export left a SQLite sidecar behind")
        os.chmod(tmp_db, 0o444)
        _fsync_path(tmp_db)
        body: dict[str, Any] = {
            "format": SNAPSHOT_FORMAT, "format_version": SNAPSHOT_FORMAT_VERSION, "schema_version": version,
            "exported_at": clock(),
            "source_id": mf.sha256_text(f"hipparchus-jobs-source|{src.resolve()}|{info.st_dev}:{info.st_ino}")[:16],
            "tables": counts, "db_file": db_name, "db_size": tmp_db.stat().st_size,
            "db_sha256": mf.sha256_file(tmp_db)}
        body["manifest_sha256"] = _body_digest(body)
        fd = os.open(tmp_man, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
        try:
            os.write(fd, (json.dumps(body, sort_keys=True, indent=2) + "\n").encode())
            os.fsync(fd)
        finally:
            os.close(fd)
        _fsync_path(dest)
        if replace and os.path.lexists(final_man):
            os.unlink(final_man)       # the old pair is withdrawn first: readers see no manifest, i.e. nothing, not a mix
        os.rename(tmp_db, final_db)
        created_final = True
        os.rename(tmp_man, final_man)  # commit point
        _fsync_path(dest)
        return body
    except BaseException:
        for leftover in (tmp_db, tmp_man):
            try:
                os.unlink(leftover)
            except OSError:
                pass
        if created_final and not os.path.lexists(final_man):
            try:
                os.chmod(final_db, 0o644)
                os.unlink(final_db)
            except OSError:
                pass
        raise


# ---------- verification ----------

# What identifies a verified snapshot: file stats, schema version and hashes.
@dataclass(frozen=True)
class SnapshotIdentity:
    stat: tuple[int, ...]            # (dev, ino, size, mtime_ns, ctime_ns, mode, nlink) of the database file
    manifest_stat: tuple[int, ...]
    schema_version: int
    db_sha256: str
    manifest_sha256: str
    exported_at: str
    tables: dict[str, int]
    warnings: tuple[str, ...] = field(default=())

    @property
    def device_inode(self) -> tuple[int, int]:
        return self.stat[0], self.stat[1]


# Tuple of the file facts used to notice a changed file.
def _stat_tuple(info: os.stat_result) -> tuple[int, ...]:
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns, stat.S_IMODE(info.st_mode),
            info.st_nlink)


# File info for a plain file; refuses a missing file, a link or a special file.
def _regular(path: Path, what: str) -> os.stat_result:
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        raise _fail("missing", f"{what} is missing") from None
    except OSError:
        raise _fail("unreadable", f"{what} is unreadable") from None
    if stat.S_ISLNK(info.st_mode):
        raise _fail("symlink", f"{what} is a symbolic link")
    if not stat.S_ISREG(info.st_mode):
        raise _fail("not_regular", f"{what} is not a regular file")
    if info.st_nlink != 1:
        raise _fail("hardlink", f"{what} has more than one hard link")
    if info.st_mode & 0o222:
        raise _fail("writable", f"{what} has a write permission bit")
    return info


# Reads the manifest without following links and with a size limit.
def _read_manifest(path: Path) -> dict[str, Any]:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        try:
            raw = os.read(fd, MAX_MANIFEST_BYTES + 1)
        finally:
            os.close(fd)
    except OSError:
        raise _fail("manifest_unreadable", "manifest is unreadable") from None
    if len(raw) > MAX_MANIFEST_BYTES:
        raise _fail("manifest_malformed", "manifest is too large")
    try:
        body = mf.strict_json_loads(raw)
    except (ValueError, RecursionError):
        raise _fail("manifest_malformed", "manifest is not valid JSON") from None
    if not isinstance(body, dict) or set(body) != _MANIFEST_KEYS or body["format"] != SNAPSHOT_FORMAT:
        raise _fail("manifest_malformed", "manifest has unexpected fields")
    if body["format_version"] != SNAPSHOT_FORMAT_VERSION:
        raise _fail("manifest_version", "manifest format version is not supported")
    if (not isinstance(body["schema_version"], int) or not isinstance(body["db_size"], int)
            or not isinstance(body["tables"], dict) or not isinstance(body["db_sha256"], str)
            or not isinstance(body["manifest_sha256"], str)):
        raise _fail("manifest_malformed", "manifest field types are wrong")
    if body["manifest_sha256"] != _body_digest(body):
        raise _fail("manifest_digest", "manifest was edited (its own digest does not match)")
    if body["schema_version"] not in SUPPORTED_SCHEMAS:
        raise _fail("schema", "snapshot schema version is not supported")
    return body


def verify_snapshot(db: Path | str, *, deep: bool = True) -> SnapshotIdentity:
    """Raise SnapshotVerificationError (with a short `.code`) unless `db` is an intact, published, immutable snapshot.
    Writes nothing. deep=False skips the SQLite-level checks (used by the periodic re-hash, which compares to the
    identity recorded at mount instead)."""
    db = Path(db)
    info = _regular(db, "snapshot")
    for suffix in SIDECARS:
        if os.path.lexists(str(db) + suffix):
            raise _fail("sidecar", "a SQLite sidecar file exists next to the snapshot")
    man_path = manifest_path(db)
    man_info = _regular(man_path, "manifest")
    body = _read_manifest(man_path)
    try:
        fd = os.open(db, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        raise _fail("unreadable", "snapshot is unreadable") from None
    try:
        opened = os.fstat(fd)
        if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
            raise _fail("replaced", "snapshot changed while it was being opened")
        h, size, header = hashlib.sha256(), 0, b""
        while block := os.read(fd, 1 << 20):
            if not header:
                header = block[:100]
            h.update(block)
            size += len(block)
    finally:
        os.close(fd)
    if size != body["db_size"] or size != info.st_size:
        raise _fail("size", "snapshot size differs from its manifest")
    if h.hexdigest() != body["db_sha256"]:
        raise _fail("digest", "snapshot content differs from its manifest")
    if len(header) < 100 or header[:16] != b"SQLite format 3\x00" or header[18:20] != b"\x01\x01":
        raise _fail("journal_mode", "snapshot is not a rollback-journal (journal_mode=DELETE) SQLite file")
    if deep:
        uri = db.as_uri() + "?mode=ro&immutable=1"
        try:
            conn = sqlite3.connect(uri, uri=True, timeout=5)
            try:
                version = conn.execute("PRAGMA user_version").fetchone()[0]
                if version != body["schema_version"] or version not in SUPPORTED_SCHEMAS:
                    raise _fail("schema", "snapshot schema version differs from its manifest or is unsupported")
                if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise _fail("quick_check", "snapshot failed PRAGMA quick_check")
                if _table_counts(conn) != body["tables"]:
                    raise _fail("row_counts", "snapshot row counts differ from its manifest")
            finally:
                conn.close()
        except sqlite3.Error:
            raise _fail("sqlite", "snapshot could not be read by SQLite") from None
    try:
        after = os.lstat(db)
    except OSError:
        raise _fail("replaced", "snapshot disappeared during verification") from None
    if _stat_tuple(after) != _stat_tuple(info):
        raise _fail("replaced", "snapshot changed during verification")
    warnings = ()
    try:
        if os.access(db.parent, os.W_OK):
            warnings = ("the snapshot directory is writable by this user; mount it read-only for a real guarantee",)
    except OSError:
        pass
    return SnapshotIdentity(_stat_tuple(after), _stat_tuple(man_info), body["schema_version"], body["db_sha256"],
                            body["manifest_sha256"], str(body["exported_at"]), dict(body["tables"]), warnings)


class SnapshotGuard:
    """Verify at mount, then keep verifying. Latches off on the first change: `check()` raises forever after."""

    # Verifies the snapshot at start and remembers its identity and the checking interval.
    def __init__(self, db: Path | str, *, rehash_interval_s: float = DEFAULT_REHASH_S,
                 clock: Callable[[], float] = time.monotonic, on_trip: Callable[[str], None] | None = None):
        self.db = Path(db)
        self._manifest = manifest_path(self.db)
        self.identity = verify_snapshot(self.db)          # raises: the caller decides what an unmounted API looks like
        self._interval, self._clock, self._on_trip = float(rehash_interval_s), clock, on_trip
        self._last_hash = clock()
        self._lock = threading.Lock()
        self.tripped: str | None = None
        self.rehashes = 0

    # Switches the guard off for good on the first problem and reports the reason once.
    def _trip(self, code: str) -> SnapshotUnavailableError:
        if self.tripped is None:
            self.tripped = code
            if self._on_trip:
                try:
                    self._on_trip(code)
                except Exception:
                    pass
        return SnapshotUnavailableError("jobs snapshot is unavailable", self.tripped)

    # File stats of the database and the manifest.
    def _stat_state(self) -> tuple[tuple[int, ...], tuple[int, ...]]:
        return _stat_tuple(os.lstat(self.db)), _stat_tuple(os.lstat(self._manifest))

    # Raises if the snapshot changed since it was verified; rehashes it from time to time.
    def check(self) -> None:
        with self._lock:
            if self.tripped is not None:
                raise SnapshotUnavailableError("jobs snapshot is unavailable", self.tripped)
            try:
                if any(os.path.lexists(str(self.db) + s) for s in SIDECARS):
                    raise self._trip("sidecar")
                db_stat, man_stat = self._stat_state()
            except OSError:
                raise self._trip("missing") from None
            if db_stat != self.identity.stat or man_stat != self.identity.manifest_stat:
                raise self._trip("changed")
            if self._interval >= 0 and self._clock() - self._last_hash >= self._interval:
                try:
                    again = verify_snapshot(self.db, deep=False)
                except SnapshotUnavailableError as exc:
                    raise self._trip(exc.code) from None
                self.rehashes += 1
                self._last_hash = self._clock()
                if (again.db_sha256, again.manifest_sha256, again.stat) != (
                        self.identity.db_sha256, self.identity.manifest_sha256, self.identity.stat):
                    raise self._trip("changed")
