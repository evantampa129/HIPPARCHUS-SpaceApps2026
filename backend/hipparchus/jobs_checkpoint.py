"""Hash-chained, optionally HMAC-keyed job checkpoints (format v2) with an out-of-band anchor file.

Pipeline stage: EXPLAIN (integrity of long runs).
Inputs : job and attempt identity, the work items, an optional HMAC key.
Outputs: a hash-chained JSONL checkpoint and an out-of-band anchor file, or a refusal to resume.

Why this exists (docs/M5_FINDING_4): the old checkpoint wrote one unkeyed sha256 per row. That detects accidental
corruption only; deletion, truncation at a row boundary, reordering, replacement by an older file and reuse of another
job's file all passed. Format v2 closes those, within the limits written at the end of this docstring.

File layout (JSON Lines, canonical JSON, one fsynced append per row):
  line 1  header: {"type":"header","format":"hipparchus.jobs.checkpoint","format_version":2,"hash":"sha256"|"hmac-sha256",
          "job_id":..,"attempt_id":..,"created_at":..,"key_id":..|null[, "resealed_from":{..}],"digest":GENESIS}
  line n  {"seq":n,"job_id":..,"attempt_id":..,"prev_digest":..,"row":{..},"digest":D}
  GENESIS = H(domain || "header" || canonical(header without digest))
  D       = H(domain || canonical({"row","seq","job_id","attempt_id","prev_digest"}))   (the canonical object is an
            unambiguous encoding of canonical(row)||seq||job_id||attempt_id||prev_digest)
  H is sha256, or HMAC-SHA256 under the operator key when one is configured (then the header says "hmac-sha256").

Anchor `<checkpoint>.anchor` (outside the checkpoint, NOT in SQLite: no schema change): {head digest, row count, key_id,
job_id, last attempt id} protected by the same hash/HMAC, replaced atomically (temp file, fsync, rename, fsync of the
directory) after each append (anchor_every) and at finish(). Resume requires: chain valid, anchor valid, anchor
count <= file rows and the file's digest at the anchored count equal to the anchored head. The file may be LONGER than the
anchor (a crash between an append and its anchor update); it may never be shorter or differ inside the anchored prefix.

Database anchor (schema v3, `checkpoint_anchors` table of the jobs database; present when the checkpoint is created through
JobStore.checkpoint()): {row count, head digest, hash/key id, `every`, attempt id} protected by the same hash/HMAC, written
AFTER the row is fsynced in the file and BEFORE the file anchor is replaced, and in the same SQLite transaction as the
result when a job ends (JobStore.set_result). SQLite and the file cannot share one transaction, so the order is fixed and the
three legal states are defined: file == database (normal); file longer than the database by 1..`every` rows (a crash after the
fsynced append and before the commit: the rows are chain-valid and anchored by the prefix); file anchor older than the
database (a crash between the database write and the file-anchor replace). Anything else refuses the resume and done():
file SHORTER than the database count (truncation, rollback to an older once-genuine pair), a different digest at the
database count (replacement), the file longer by more than `every`, a missing database row for a file that holds rows
(a pre-v3 checkpoint: operator `checkpoint-reanchor`), a missing file for a database count above 0, a database row that
fails its own digest, or a hash/key mismatch. No path repairs anything silently: the operator commands `checkpoint-reanchor`
and `checkpoint-discard` (name and reason mandatory, old state recorded in `checkpoint_anchor_events` and in a log next to
the checkpoint) are the only ways to accept a changed file or to start over.

File modes: the checkpoint, its anchor, its lock file and the reseal and anchor-recovery logs are created with mode 0600
(see also the "File modes" paragraph of jobs.py). Existing files keep their mode; a legacy file that is resealed is rewritten
through atomic_write_bytes and so becomes 0600, while its archived legacy copy is a hard link and keeps the old mode.

What this gives and what it does not:
  * Without a key: detects accidental corruption, deletion/reorder/truncation/duplication inside the file, reuse of
    another job's file, a file older than the anchor or than the database anchor, a missing anchor or file. An attacker who can
    write the checkpoint, its anchor AND the jobs database can recompute every digest and replace all three: unkeyed mode is
    NOT authentication.
  * With an operator key (file mode 0600, outside the repository, never in the database): such an attacker cannot forge a
    chain, a file anchor or a database anchor row. Replacing the checkpoint and its anchor file with an older once-genuine pair
    is now detected (the database count is higher). The same rollback is NOT detected when the jobs database is restored
    together with the files (whole-host restore) or when the attacker can write the database and holds the key. Whoever holds the
    key and write access to file and database can forge everything.
  * Rows written after the last anchor update are not protected against removal: the legal lag is `every` rows (default 1, the
    in-flight row); a crash in that window is indistinguishable from removing those rows. A standalone Checkpoint (no
    database, e.g. in tests) keeps the v2 behaviour and its documented limit.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import stat
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from hipparchus import manifest as mf

try:
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

FORMAT = "hipparchus.jobs.checkpoint"
ANCHOR_FORMAT = "hipparchus.jobs.checkpoint.anchor"
FORMAT_VERSION = 2
KEY_FILE_ENV = "HIPPARCHUS_CHECKPOINT_KEY_FILE"
KEY_ID_ENV = "HIPPARCHUS_CHECKPOINT_KEY_ID"
MIN_KEY_BYTES = 32
_DOMAIN = b"hipparchus.jobs.checkpoint.v2\0"
_ANCHOR_DOMAIN = b"hipparchus.jobs.checkpoint.anchor.v1\0"
_DB_ANCHOR_DOMAIN = b"hipparchus.jobs.checkpoint.dbanchor.v1\0"
DB_ANCHOR_KEYS = ("job_id", "row_count", "head_digest", "hash", "key_id", "every", "attempt_id", "written_at",
                  "anchor_digest")
_ID = re.compile(r"^[A-Za-z0-9_.-]{1,128}$")
_HEADER_KEYS = {"type", "format", "format_version", "hash", "job_id", "attempt_id", "created_at", "key_id", "digest",
                "resealed_from"}
_ROW_KEYS = {"seq", "job_id", "attempt_id", "prev_digest", "row", "digest"}
_ANCHOR_KEYS = {"format", "version", "job_id", "hash", "key_id", "row_count", "head_digest", "attempt_id", "written_at",
                "anchor_digest"}


class JobCheckpointError(ValueError):
    """Base of every checkpoint authenticity failure. A ValueError so older `except ValueError` callers still stop."""


class JobCheckpointCorrupt(JobCheckpointError):
    """A committed row, the header or the sequence is damaged or was altered."""


class JobCheckpointLegacy(JobCheckpointError):
    """The file is a legacy (unchained) checkpoint; strict mode refuses it. Operator action: reseal or restart."""


class JobCheckpointKeyError(JobCheckpointError):
    """The key is missing, unreadable, unsafe, or does not match the file."""


class JobCheckpointBinding(JobCheckpointError):
    """The file belongs to another job or attempt, or its header does not match."""


class JobCheckpointAnchor(JobCheckpointError):
    """The anchor is missing, invalid, or contradicts the file (rollback, truncation or replacement)."""


class JobCheckpointDbAnchor(JobCheckpointAnchor):
    """The database anchor disagrees with the file. `kind` is a stable short code for the operator log:
    missing | behind | differs | ahead | invalid | key | changed | stale."""

    # Sets the message and the kind of the error.
    def __init__(self, message: str, kind: str):
        super().__init__(message)
        self.kind = kind


class JobCheckpointTorn(JobCheckpointError):
    """The file ends in an incomplete row (a crash during an append). Call recover() to cut it explicitly."""


# ---------- helpers ----------

# Current UTC time as text.
def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# Flushes a folder to disk so a new file name survives a crash.
def _fsync_dir(directory: Path) -> None:
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


# Writes all the bytes, looping because one write may take only part.
def _write_all(fd: int, data: bytes) -> None:
    # We loop because os.write may write fewer bytes than requested; a silent short write would corrupt the chain.
    view = memoryview(data)
    while view:
        n = os.write(fd, view)
        if n <= 0:
            raise OSError("incomplete checkpoint write")
        view = view[n:]


def atomic_write_bytes(path: Path, data: bytes, mode: int = 0o600) -> None:
    """Temp name in the same directory, fsync, rename, fsync of the directory. The temporary file is created with `mode`
    (private by default), so the checkpoint and its anchor never exist with wider permissions."""
    # We write to a unique temporary name in the same directory so the final rename stays on one filesystem (atomic).
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}-{secrets.token_hex(4)}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        try:
            _write_all(fd, data)
            # We flush the data to disk before the rename, so a crash never exposes a renamed but empty file.
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    # We also sync the directory entry, otherwise the rename itself could be lost after a power failure.
    _fsync_dir(path.parent)


def load_key(path: str | os.PathLike | None = None, env: dict[str, str] | None = None) -> tuple[bytes, str] | None:
    """The operator key from a FILE, or None when no key file is configured (then the chain is unkeyed).

    The file must be a regular file (no symlink), owned by the caller, mode 0600-or-stricter (no group/other bits),
    32..4096 bytes, and outside the repository. A key problem raises: an unusable key never degrades to 'no key'."""
    env = os.environ if env is None else env
    configured = str(path) if path is not None else env.get(KEY_FILE_ENV, "")
    if not configured:
        return None
    p = Path(configured)
    try:
        resolved = p.resolve(strict=True)
        if resolved == mf.REPO_ROOT or mf.REPO_ROOT in resolved.parents:
            raise JobCheckpointKeyError("the checkpoint key file must not live inside the repository")
        fd = os.open(p, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        raise JobCheckpointKeyError("checkpoint key file is missing or unreadable") from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise JobCheckpointKeyError("checkpoint key file is not a regular file")
        if info.st_mode & 0o077:
            raise JobCheckpointKeyError("checkpoint key file must be mode 0600 (no group or other access)")
        if info.st_uid != os.geteuid():
            raise JobCheckpointKeyError("checkpoint key file must be owned by the service user")
        if not MIN_KEY_BYTES <= info.st_size <= 4096:
            raise JobCheckpointKeyError(f"checkpoint key file must hold {MIN_KEY_BYTES}..4096 bytes")
        key = os.read(fd, 4097).rstrip(b"\r\n")
    finally:
        os.close(fd)
    if len(key) < MIN_KEY_BYTES:
        raise JobCheckpointKeyError(f"checkpoint key must hold at least {MIN_KEY_BYTES} bytes")
    key_id = env.get(KEY_ID_ENV) or hmac.new(key, b"hipparchus checkpoint key id", "sha256").hexdigest()[:16]
    if not _ID.match(key_id):
        raise JobCheckpointKeyError("checkpoint key id has unsupported characters")
    return key, key_id


class _Scan:
    """Result of verifying a v2 byte string."""

    # Sets up an empty scan result.
    def __init__(self):
        self.header: dict[str, Any] = {}
        self.rows: list[dict[str, Any]] = []
        # We keep the genesis digest at index 0 so that row n is always chained to digests[n-1].
        self.digests: list[str] = []      # digests[0] = genesis, digests[n] = digest of row n
        self.last_attempt = 0
        self.torn_bytes = 0
        self.valid_size = 0
        self.db_record: dict[str, Any] | None = None   # the database anchor row that was checked, if any
        self.db_lag = 0                                # rows in the file beyond the database anchor

    @property
    def head(self) -> str:
        return self.digests[-1]


_ENV = object()


class Checkpoint:
    """Append-only, hash-chained list of finished work items for ONE job (see the module docstring).

    strict (default): legacy/unchained files are refused. mode="legacy": a legacy file can be READ (rows()/done() work,
    `.label` says "legacy-unauthenticated") but never appended to; v2 files are verified exactly as in strict mode.
    Nothing is created by constructing the object or by reading; append() creates the file."""

    # Sets the file, the job and the way digests and anchors are kept; nothing is created yet.
    def __init__(self, path: Path | str, *, job_id: str, attempt_id: int = 0, mode: str = "strict",
                 key: Any = _ENV, bound_attempt: bool = False, anchor_every: int = 1,
                 clock: Callable[[], str] = _now, db_anchor: Any = None, db_every: int = 1):
        if mode not in ("strict", "legacy"):
            raise ValueError("checkpoint mode must be 'strict' or 'legacy'")
        if not isinstance(job_id, str) or not _ID.match(job_id):
            raise ValueError("bad checkpoint job id")
        if not isinstance(attempt_id, int) or isinstance(attempt_id, bool) or attempt_id < 0:
            raise ValueError("bad checkpoint attempt id")
        self.path = Path(path)
        self.anchor_path = Path(str(self.path) + ".anchor")
        self.lock_path = Path(str(self.path) + ".lock")
        self.job_id, self.attempt_id, self.mode = job_id, attempt_id, mode
        self.bound_attempt, self.anchor_every, self._clock = bound_attempt, max(1, int(anchor_every)), clock
        # `db_anchor` is an object with anchor_get(job_id) and anchor_put(job_id, attempt_id, record, prev) (JobStore has both);
        # None keeps the standalone v2 behaviour.
        self._db, self.db_every = db_anchor, max(1, int(db_every))
        if key is _ENV:
            loaded = load_key()
            key = loaded
        if key is not None and not isinstance(key, tuple):
            key = (bytes(key), hmac.new(bytes(key), b"hipparchus checkpoint key id", "sha256").hexdigest()[:16])
        self._key, self.key_id = (key[0], key[1]) if key else (None, None)
        self.n_bad = 0            # kept for old callers: corruption now raises, so this stays 0
        self.repaired_bytes = 0   # set by recover()
        self.db_lag = 0           # set by recover(): rows the file holds beyond the database anchor (legal: a crash window)
        self.legacy = False       # True after a legacy file was read in mode="legacy"
        # (stat, rows, head, last attempt, digests): digests[0] is the genesis digest, digests[n] the digest of row n
        self._cache: tuple[tuple[int, int, int, int], int, str, int, list[str]] | None = None

    # -- identity of the format
    @property
    def label(self) -> str:
        return "legacy-unauthenticated" if self.legacy else f"v{FORMAT_VERSION}-{self._hash_name}"

    # Name of the hash in use: keyed when a key is set.
    @property
    def _hash_name(self) -> str:
        return "hmac-sha256" if self._key else "sha256"

    # Hash of a payload, keyed when a key is set.
    def _h(self, payload: bytes) -> str:
        if self._key:
            return hmac.new(self._key, payload, "sha256").hexdigest()
        return hashlib.sha256(payload).hexdigest()

    # -- digests
    def _genesis(self, header: dict[str, Any]) -> str:
        body = {k: v for k, v in header.items() if k != "digest"}
        return self._h(_DOMAIN + b"header\0" + mf.canonical(body).encode())

    # Digest of one row, tied to its position, job, attempt and the previous digest.
    def _row_digest(self, row: dict[str, Any], seq: int, attempt_id: int, prev: str) -> str:
        obj = {"row": row, "seq": seq, "job_id": self.job_id, "attempt_id": attempt_id, "prev_digest": prev}
        return self._h(_DOMAIN + mf.canonical(obj).encode())

    # Digest of an anchor body.
    def _anchor_digest(self, body: dict[str, Any]) -> str:
        return self._h(_ANCHOR_DOMAIN + mf.canonical(body).encode())

    # -- database anchor
    def _db_record(self, count: int, head: str, attempt_id: int) -> dict[str, Any]:
        body = {"job_id": self.job_id, "row_count": count, "head_digest": head, "hash": self._hash_name,
                "key_id": self.key_id, "every": self.db_every, "attempt_id": attempt_id, "written_at": self._clock()}
        return {**body, "anchor_digest": self._h(_DB_ANCHOR_DOMAIN + mf.canonical(body).encode())}

    def _judge_db(self, s: _Scan, *, final: bool = False) -> None:
        """Compare the scanned file with the database anchor (see the module docstring for the three legal states)."""
        if self._db is None:
            return
        rec = self._db.anchor_get(self.job_id)
        s.db_record, rows = rec, len(s.rows)
        if rec is None:
            if rows == 0:
                return   # a crash between creating the header and the first database write: nothing to protect yet
            raise JobCheckpointDbAnchor(
                f"the jobs database holds no anchor for a checkpoint with {rows} rows (a pre-v3 checkpoint, or the anchor "
                "row was removed); an operator must run checkpoint-reanchor", "missing")
        if set(rec) != set(DB_ANCHOR_KEYS):
            raise JobCheckpointDbAnchor("database anchor row has unexpected fields", "invalid")
        body = {k: v for k, v in rec.items() if k != "anchor_digest"}
        if not hmac.compare_digest(str(rec["anchor_digest"]), self._h(_DB_ANCHOR_DOMAIN + mf.canonical(body).encode())):
            raise (JobCheckpointDbAnchor("database anchor digest mismatch: wrong key or altered row", "key") if self._key
                   else JobCheckpointDbAnchor("database anchor digest mismatch", "invalid"))
        if rec["job_id"] != self.job_id or rec["hash"] != self._hash_name or rec["key_id"] != self.key_id:
            raise JobCheckpointDbAnchor("database anchor belongs to another job or key", "key")
        count, every = rec["row_count"], rec["every"]
        if (not isinstance(count, int) or isinstance(count, bool) or count < 0 or not isinstance(every, int)
                or isinstance(every, bool) or every < 1):
            raise JobCheckpointDbAnchor("database anchor row has invalid numbers", "invalid")
        if count > rows:
            raise JobCheckpointDbAnchor(
                f"checkpoint holds {rows} rows but the database anchor records {count}: truncated, rolled back to an older "
                "pair, or replaced", "behind")
        if not (count == 0 and rows == 0) and not hmac.compare_digest(str(rec["head_digest"]), s.digests[count]):
            raise JobCheckpointDbAnchor("checkpoint differs from the database anchor inside the anchored prefix", "differs")
        s.db_lag = rows - count
        if s.db_lag > every or (final and s.db_lag):
            raise JobCheckpointDbAnchor(
                f"checkpoint is {s.db_lag} rows ahead of the database anchor (at most {0 if final else every} allowed)", "ahead")

    # Stores an anchor record for the current head in the database.
    def _put_db(self, count: int, head: str, attempt_id: int, prev: dict[str, Any] | None) -> dict[str, Any]:
        rec = self._db_record(count, head, attempt_id)
        self._db.anchor_put(self.job_id, attempt_id, rec, prev)
        return rec

    # -- locking
    @contextmanager
    def _lock(self, exclusive: bool, *, create: bool) -> Iterator[None]:
        if fcntl is None:
            raise JobCheckpointError("flock is unavailable on this platform; checkpoints cannot be shared safely")
        fd = None
        try:
            if create:
                mf.mkdir_private(self.path.parent)
                fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o600)
            else:
                try:
                    fd = os.open(self.lock_path, os.O_RDWR)
                except FileNotFoundError:
                    fd = None
                except OSError:
                    fd = None    # read-only directory: a reader goes on; a half-written row would raise, not pass
            if fd is not None:
                fcntl.flock(fd, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
            yield
        finally:
            if fd is not None:
                os.close(fd)   # closing releases the flock

    # -- verification
    def _corrupt(self, where: str, why: str) -> JobCheckpointCorrupt:
        return JobCheckpointCorrupt(f"corrupt committed job checkpoint row ({where}): {why}")

    # Builds the header line that starts a checkpoint file.
    def _header_line(self, attempt_id: int, *, resealed_from: dict[str, Any] | None = None) -> bytes:
        header = {"type": "header", "format": FORMAT, "format_version": FORMAT_VERSION, "hash": self._hash_name,
                  "job_id": self.job_id, "attempt_id": attempt_id, "created_at": self._clock(), "key_id": self.key_id}
        if resealed_from is not None:
            header["resealed_from"] = resealed_from
        header["digest"] = self._genesis(header)
        return (mf.canonical(header) + "\n").encode()

    def _scan(self, data: bytes, *, tolerate_torn: bool) -> _Scan:
        """Verify header and chain of `data`. A trailing incomplete line is reported in torn_bytes (never verified)."""
        s = _Scan()
        end = data.rfind(b"\n") + 1
        s.torn_bytes, s.valid_size = len(data) - end, end
        if s.torn_bytes and not tolerate_torn:
            raise JobCheckpointTorn("checkpoint ends in an incomplete row (interrupted append); recover() cuts it explicitly")
        lines = data[:end].split(b"\n")[:-1]
        if not lines:
            if s.torn_bytes:
                raise JobCheckpointTorn("checkpoint holds only an incomplete header; remove it and restart, or reseal")
            raise self._corrupt("header", "empty checkpoint file")
        try:
            first = mf.strict_json_loads(lines[0])
        except (ValueError, RecursionError):
            raise self._corrupt("header", "unreadable header") from None
        if not isinstance(first, dict):
            raise self._corrupt("header", "header must be an object")
        if first.get("type") != "header" or first.get("format") != FORMAT:
            raise JobCheckpointLegacy("legacy (unchained) job checkpoint refused in strict mode; reseal it or restart the job")
        if first.get("format_version") != FORMAT_VERSION:
            raise JobCheckpointCorrupt(f"unsupported checkpoint format version {first.get('format_version')!r}")
        if not set(first) <= _HEADER_KEYS or not {"hash", "job_id", "attempt_id", "created_at", "key_id", "digest"} <= set(first):
            raise self._corrupt("header", "unexpected header fields")
        if first["hash"] not in ("sha256", "hmac-sha256"):
            raise self._corrupt("header", "unknown hash algorithm")
        keyed_file = first["hash"] == "hmac-sha256"
        if keyed_file and not self._key:
            raise JobCheckpointKeyError("this checkpoint is HMAC-keyed and no key is configured")
        if not keyed_file and self._key:
            raise JobCheckpointKeyError("an HMAC key is configured but this checkpoint is not keyed (downgrade refused)")
        if first["key_id"] != self.key_id:
            raise JobCheckpointKeyError("checkpoint key id does not match the configured key")
        if first["job_id"] != self.job_id:
            raise JobCheckpointBinding("checkpoint belongs to another job")
        attempt0 = first["attempt_id"]
        if not isinstance(attempt0, int) or isinstance(attempt0, bool) or attempt0 < 0:
            raise self._corrupt("header", "bad attempt id")
        if not hmac.compare_digest(str(first["digest"]), self._genesis(first)):
            raise (JobCheckpointKeyError("checkpoint digest mismatch: wrong key or altered header") if keyed_file
                   else self._corrupt("header", "header digest mismatch"))
        s.header, s.digests, s.last_attempt = first, [first["digest"]], attempt0
        for n, line in enumerate(lines[1:], start=1):
            try:
                rec = mf.strict_json_loads(line)
            except (ValueError, RecursionError):
                raise self._corrupt(str(n), "unreadable row") from None
            if not isinstance(rec, dict) or set(rec) != _ROW_KEYS:
                raise self._corrupt(str(n), "unexpected row fields")
            if rec["seq"] != n or isinstance(rec["seq"], bool):
                raise self._corrupt(str(n), f"sequence gap, duplicate or reorder (found {rec['seq']!r})")
            if rec["job_id"] != self.job_id:
                raise JobCheckpointBinding(f"row {n} belongs to another job")
            attempt = rec["attempt_id"]
            if not isinstance(attempt, int) or isinstance(attempt, bool) or attempt < s.last_attempt:
                raise JobCheckpointBinding(f"row {n} has a wrong or decreasing attempt id")
            if self.bound_attempt and attempt > self.attempt_id:
                raise JobCheckpointBinding(f"row {n} comes from a later attempt than this one")
            if rec["prev_digest"] != s.head:
                raise self._corrupt(str(n), "chain break (prev_digest differs)")
            row = rec["row"]
            if not isinstance(row, dict):
                raise self._corrupt(str(n), "row must be an object")
            if not hmac.compare_digest(str(rec["digest"]), self._row_digest(row, n, attempt, rec["prev_digest"])):
                raise (JobCheckpointKeyError(f"row {n}: digest mismatch (wrong key or altered row)") if keyed_file
                       else self._corrupt(str(n), "digest mismatch"))
            s.rows.append(row)
            s.digests.append(rec["digest"])
            s.last_attempt = attempt
        return s

    def _check_anchor(self, s: _Scan) -> int:
        """Verify the anchor against the scanned file. Returns the anchored row count."""
        try:
            raw = self.anchor_path.read_bytes()
        except FileNotFoundError:
            if len(s.rows) == 0:
                return 0   # a crash between creating the header and writing the first anchor: nothing to protect yet
            raise JobCheckpointAnchor("checkpoint anchor is missing: rollback or deletion cannot be excluded") from None
        except OSError:
            raise JobCheckpointAnchor("checkpoint anchor is unreadable") from None
        try:
            a = mf.strict_json_loads(raw)
        except (ValueError, RecursionError):
            raise JobCheckpointAnchor("checkpoint anchor is not valid JSON") from None
        if not isinstance(a, dict) or set(a) != _ANCHOR_KEYS or a.get("format") != ANCHOR_FORMAT:
            raise JobCheckpointAnchor("checkpoint anchor has unexpected fields")
        body = {k: v for k, v in a.items() if k != "anchor_digest"}
        if not hmac.compare_digest(str(a["anchor_digest"]), self._anchor_digest(body)):
            raise (JobCheckpointKeyError("anchor digest mismatch: wrong key or altered anchor") if self._key
                   else JobCheckpointAnchor("anchor digest mismatch"))
        if a["job_id"] != self.job_id or a["hash"] != self._hash_name or a["key_id"] != self.key_id:
            raise JobCheckpointAnchor("anchor belongs to another job or key")
        count = a["row_count"]
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            raise JobCheckpointAnchor("anchor row count is invalid")
        if count > len(s.rows):
            raise JobCheckpointAnchor("checkpoint is shorter than its anchor (truncated, rolled back or replaced)")
        if not hmac.compare_digest(str(a["head_digest"]), s.digests[count]):
            raise JobCheckpointAnchor("checkpoint differs from its anchor inside the anchored prefix (replaced or altered)")
        return count

    # Builds the anchor file content for the current row count and head.
    def _anchor_bytes(self, s_rows: int, head: str, last_attempt: int) -> bytes:
        body = {"format": ANCHOR_FORMAT, "version": 1, "job_id": self.job_id, "hash": self._hash_name,
                "key_id": self.key_id, "row_count": s_rows, "head_digest": head, "attempt_id": last_attempt,
                "written_at": self._clock()}
        return (mf.canonical({**body, "anchor_digest": self._anchor_digest(body)}) + "\n").encode()

    # Raises when the checkpoint file is missing although its anchor exists.
    def _missing_file(self) -> None:
        if self.anchor_path.exists():
            raise JobCheckpointAnchor("checkpoint file is missing but its anchor exists (deleted or moved)")
        rec = self._db.anchor_get(self.job_id) if self._db is not None else None
        if rec is not None and rec.get("row_count"):
            raise JobCheckpointDbAnchor(
                f"checkpoint file is missing but the database anchor records {rec['row_count']} rows", "behind")

    # Reads the file and verifies every row, optionally accepting a half-written last row.
    def _read_verified(self, *, tolerate_torn: bool = False, final: bool = False) -> _Scan:
        if not self.path.exists():
            self._missing_file()
            return None  # type: ignore[return-value]
        data = self.path.read_bytes()
        s = self._scan(data, tolerate_torn=tolerate_torn)
        self._check_anchor(s)
        self._judge_db(s, final=final)
        return s

    # -- legacy reading (explicitly labelled, read-only)
    @staticmethod
    def decode_legacy_row(line: bytes) -> dict[str, Any]:
        record = mf.strict_json_loads(line)
        if not isinstance(record, dict):
            raise ValueError("checkpoint row must be an object")
        if "_hipparchus_row_sha256" in record:
            row = record.get("row")
            if not isinstance(row, dict) or mf.sha256_text(mf.canonical(row)) != record["_hipparchus_row_sha256"]:
                raise ValueError("checkpoint row checksum mismatch")
            return row
        return record

    # Reads the rows of an old file that had no hash chain.
    def _legacy_rows(self, data: bytes) -> list[dict[str, Any]]:
        out = []
        for i, line in enumerate(data.split(b"\n")[:-1], start=1):   # an unterminated tail is ignored, never repaired
            try:
                out.append(self.decode_legacy_row(line))
            except (ValueError, RecursionError):
                raise self._corrupt(f"legacy {i}", "unreadable or checksum mismatch") from None
        return out

    # True if the file is an old one without a hash chain.
    def _is_legacy(self, data: bytes) -> bool:
        first = data.split(b"\n", 1)[0]
        if not data:
            return False
        try:
            rec = mf.strict_json_loads(first)
        except (ValueError, RecursionError):
            return b"\n" not in data   # one torn legacy row: still legacy; strict _scan will refuse it as torn/legacy
        return not (isinstance(rec, dict) and rec.get("format") == FORMAT)

    # -- public API
    def rows(self) -> list[dict[str, Any]]:
        """All rows, after verifying chain and anchor (strict) or the legacy per-row checks (legacy mode only)."""
        self.n_bad = 0
        with self._lock(False, create=False):
            if self.mode == "legacy" and self.path.exists():
                data = self.path.read_bytes()
                if self._is_legacy(data):
                    self.legacy = True
                    return self._legacy_rows(data)
            self.legacy = False
            s = self._read_verified()
            return [] if s is None else [dict(r) for r in s.rows]

    def done(self, key: str = "id") -> set[Any]:
        """Items that may be skipped. Only authenticated (chain+anchor verified) rows count in strict mode; any
        verification failure raises, it never falls back to 'nothing done' or 'everything done'."""
        return {r[key] for r in self.rows() if isinstance(r, dict) and key in r}

    def verify(self, *, final: bool = False) -> dict[str, Any]:
        """Explicit chain+anchor verification summary (raises on any failure). final=True is for a job that has ended: the
        file must then equal the database anchor exactly (no legal lag)."""
        with self._lock(False, create=False):
            s = self._read_verified(final=final)
        if s is None:
            return {"rows": 0, "exists": False, "label": self.label}
        out = {"rows": len(s.rows), "exists": True, "head": s.head, "label": self.label, "hash": s.header["hash"],
               "key_id": s.header["key_id"], "attempt_id": s.last_attempt,
               "resealed_from": s.header.get("resealed_from")}
        if self._db is not None:
            out["db_anchor_rows"] = None if s.db_record is None else s.db_record["row_count"]
            out["db_lag"] = s.db_lag
        return out

    def recover(self) -> int:
        """Operator/resume step: verify the chain and anchor of an EXISTING file and cut an incomplete last row.
        Returns the number of bytes cut (also in .repaired_bytes). Everything else wrong raises."""
        self.repaired_bytes = 0
        if not self.path.exists() and not self.anchor_path.exists():
            self._missing_file()   # database progress with no files at all is a disagreement, not a fresh start
            return 0
        with self._lock(True, create=True):
            if not self.path.exists():
                raise JobCheckpointAnchor("checkpoint file is missing but its anchor exists (deleted or moved)")
            data = self.path.read_bytes()
            if self.mode == "legacy" and self._is_legacy(data):
                self.legacy = True
                return 0   # legacy files are never modified
            s = self._scan(data, tolerate_torn=True)
            self._check_anchor(s)
            self._judge_db(s)
            self.db_lag = s.db_lag
            if s.torn_bytes:
                with open(self.path, "r+b") as f:
                    f.truncate(s.valid_size)
                    f.flush()
                    os.fsync(f.fileno())
                self.repaired_bytes = s.torn_bytes
            self._cache = None
        return self.repaired_bytes

    def append(self, row: dict[str, Any]) -> None:
        """Order of one append (each step durable before the next): file row fsynced -> database anchor committed -> file
        anchor replaced. A failure of the database write removes the row again (best effort); a crash in between leaves
        one of the legal states described in the module docstring."""
        stored = mf.jsonable(row, finite=True)
        if not isinstance(stored, dict):
            raise ValueError("checkpoint row must be an object")
        mf.strict_json_loads(mf.canonical(stored))
        with self._lock(True, create=True):
            rows, head, last_attempt, digests, db_rec = self._state_for_append()
            if self.attempt_id < last_attempt:
                raise JobCheckpointBinding("this attempt is older than the last checkpoint row")
            seq = rows + 1
            digest = self._row_digest(stored, seq, self.attempt_id, head)
            line = (mf.canonical({"seq": seq, "job_id": self.job_id, "attempt_id": self.attempt_id, "prev_digest": head,
                                  "row": stored, "digest": digest}) + "\n").encode()
            fd = os.open(self.path, os.O_WRONLY | os.O_APPEND, 0o600)   # no O_CREAT: the file exists, the mode is only for show
            try:
                before = os.fstat(fd).st_size
                try:
                    _write_all(fd, line)
                    os.fsync(fd)
                except BaseException as exc:
                    self._cache = None
                    self._rollback(fd, before)
                    raise JobCheckpointError(f"checkpoint append failed and was rolled back: {type(exc).__name__}") from exc
                info = os.fstat(fd)
                if self._db is not None and seq % self.db_every == 0:
                    try:
                        self._put_db(seq, digest, self.attempt_id, db_rec)
                    except BaseException as exc:
                        self._cache = None
                        self._rollback(fd, before)
                        if isinstance(exc, JobCheckpointError):
                            raise
                        raise JobCheckpointError(
                            f"database anchor write failed, the row was removed again: {type(exc).__name__}: {exc}") from exc
                    info = os.fstat(fd)
            finally:
                os.close(fd)
            self._cache = ((info.st_size, info.st_ino, info.st_mtime_ns, info.st_ctime_ns), seq, digest, self.attempt_id,
                           digests + [digest])
            if seq % self.anchor_every == 0:
                atomic_write_bytes(self.anchor_path, self._anchor_bytes(seq, digest, self.attempt_id))

    # Cuts the file back to a given size after a failed write.
    @staticmethod
    def _rollback(fd: int, size: int) -> None:
        try:   # do not leave a half row (disk full) or an unacknowledged row behind
            os.ftruncate(fd, size)
            os.fsync(fd)
        except OSError:
            pass

    def _state_for_append(self) -> tuple[int, str, int, list[str], dict[str, Any] | None]:
        """(rows, head digest, last attempt, digests, database anchor row) of a verified file, creating it when absent.
        Caller holds LOCK_EX."""
        if not self.path.exists():
            self._missing_file()
            line = self._header_line(self.attempt_id)
            atomic_write_bytes(self.path, line)
            header = mf.strict_json_loads(line)
            atomic_write_bytes(self.anchor_path, self._anchor_bytes(0, header["digest"], self.attempt_id))
            self._cache = None
            return self._ensure_db_zero(0, header["digest"], self.attempt_id, [header["digest"]])
        info = os.stat(self.path)
        sig = (info.st_size, info.st_ino, info.st_mtime_ns, info.st_ctime_ns)
        if self._cache is not None and self._cache[0] == sig:
            s = _Scan()
            s.rows, s.digests = [None] * self._cache[1], self._cache[4]   # type: ignore[list-item]
            self._judge_db(s)   # the cache is trusted for the file only; the database is read on every append
            return self._ensure_db_zero(self._cache[1], self._cache[2], self._cache[3], self._cache[4], s.db_record)
        data = self.path.read_bytes()
        if self._is_legacy(data):
            raise JobCheckpointLegacy("legacy (unchained) job checkpoint is read-only; reseal it or restart the job")
        s = self._scan(data, tolerate_torn=False)
        self._check_anchor(s)
        self._judge_db(s)
        self._cache = (sig, len(s.rows), s.head, s.last_attempt, list(s.digests))
        return self._ensure_db_zero(len(s.rows), s.head, s.last_attempt, list(s.digests), s.db_record)

    def _ensure_db_zero(self, rows: int, head: str, last_attempt: int, digests: list[str],
                        db_rec: dict[str, Any] | None = None) -> tuple[int, str, int, list[str], dict[str, Any] | None]:
        """A file that holds only its header gets its database row (count 0) before the first row is appended, so a later
        deletion of the file is a disagreement and not a fresh start."""
        if self._db is not None and rows == 0 and (db_rec is None or db_rec["head_digest"] != head):
            db_rec = self._put_db(0, head, self.attempt_id, db_rec)
        return rows, head, last_attempt, digests, db_rec

    def finish(self, *, defer_db: bool = False) -> dict[str, Any] | None:
        """Verify the whole chain and write the anchor at the head (called when a job ends). None when the job never
        used a checkpoint. With a database and defer_db=True the database anchor is NOT written here: the result carries
        "db_update" = (record, previous row) for JobStore.set_result, which commits it in the same transaction as the
        job's result."""
        if not self.path.exists() and not self.anchor_path.exists():
            self._missing_file()
            return None
        with self._lock(True, create=True):
            s = self._read_verified()
            if s is None:
                return None
            atomic_write_bytes(self.anchor_path, self._anchor_bytes(len(s.rows), s.head, s.last_attempt))
            self._cache = None
            out: dict[str, Any] = {"rows": len(s.rows), "head": s.head}
            if self._db is not None:
                attempt = max(self.attempt_id, s.last_attempt)
                rec, prev = self._db_record(len(s.rows), s.head, attempt), s.db_record
                if defer_db:
                    out["db_update"] = (rec, prev)
                else:
                    self._db.anchor_put(self.job_id, attempt, rec, prev)
            return out

    def anchor_update(self) -> tuple[dict[str, Any], dict[str, Any] | None] | None:
        """What the database anchor must become for the file as it is now, or None when it already is that (or no file ever
        existed). Verifies chain, file anchor and the current database row first (raises like done()). The runner calls this
        after an attempt's process has ended and hands the result to JobStore.finish_attempt, which commits it in the same
        transaction as the attempt's state change: the legal one-row lag of a crash is closed when the attempt is closed."""
        if self._db is None:
            return None
        if not self.path.exists() and not self.anchor_path.exists():
            self._missing_file()   # database progress with no files: raises, the runner logs it and still ends the attempt
            return None
        with self._lock(False, create=False):
            s = self._read_verified()
        if s is None or (s.db_record is not None and s.db_record["row_count"] == len(s.rows)
                         and s.db_record["head_digest"] == s.head):
            return None
        return self._db_record(len(s.rows), s.head, max(self.attempt_id, s.last_attempt)), s.db_record

    # -- read-only progress (no lock, no write, no anchor): used by the status route
    @classmethod
    def count_rows(cls, data: bytes, job_id: str, *, key: Any = _ENV) -> int:
        """Rows that verify in the chain of `data`; a trailing incomplete line is ignored. Raises on any damage."""
        probe = cls("/nonexistent/.probe", job_id=job_id, key=key)
        return len(probe._scan(data, tolerate_torn=True).rows)


# ---------- explicit, operator-initiated migration ----------

def reseal_legacy(path: Path | str, *, job_id: str, attempt_id: int, operator: str, reason: str,
                  key: Any = _ENV, log: Callable[..., None] | None = None, db_anchor: Any = None) -> dict[str, Any]:
    """Convert a LEGACY checkpoint to format v2. Rows are taken as they are (they were never authenticated: this
    records an operator decision, it proves nothing about the past). The old file is kept as `<name>.legacy.<sha8>`
    (a hard link made before the atomic replace) and the old file's sha256 is written into the header, the audit log
    `<name>.reseal.log` and the returned record. Refuses a v2 file, a torn tail, or any unreadable legacy row."""
    if not isinstance(operator, str) or not _ID.match(operator):
        raise ValueError("reseal requires an operator name ([A-Za-z0-9_.-], at most 128 characters)")
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        raise ValueError("reseal requires a reason (1..500 characters)")
    cp = Checkpoint(path, job_id=job_id, attempt_id=attempt_id, mode="legacy", key=key, db_anchor=db_anchor)
    with cp._lock(True, create=True):
        if not cp.path.is_file():
            raise JobCheckpointError("no checkpoint file to reseal")
        if db_anchor is not None and db_anchor.anchor_get(job_id) is not None:
            raise JobCheckpointDbAnchor("the database already holds an anchor for this job; use checkpoint-reanchor", "changed")
        data = cp.path.read_bytes()
        if not cp._is_legacy(data):
            raise JobCheckpointError("checkpoint is already in format v2; nothing to reseal")
        if not data.endswith(b"\n"):
            raise JobCheckpointTorn("legacy checkpoint ends in an incomplete row; refusing to guess what it contained")
        rows = cp._legacy_rows(data)
        old_sha = hashlib.sha256(data).hexdigest()
        at = _now()
        resealed = {"sha256": old_sha, "rows": len(rows), "operator": operator, "reason": reason.strip(), "at": at}
        header_line = cp._header_line(attempt_id, resealed_from=resealed)
        genesis = mf.strict_json_loads(header_line)["digest"]
        out, head = [header_line], genesis
        for n, row in enumerate(rows, start=1):
            stored = mf.jsonable(row, finite=True)
            digest = cp._row_digest(stored, n, attempt_id, head)
            out.append((mf.canonical({"seq": n, "job_id": job_id, "attempt_id": attempt_id, "prev_digest": head,
                                      "row": stored, "digest": digest}) + "\n").encode())
            head = digest
        archive = cp.path.with_name(f"{cp.path.name}.legacy.{old_sha[:8]}")
        if not archive.exists():
            os.link(cp.path, archive)
        atomic_write_bytes(cp.path, b"".join(out))
        atomic_write_bytes(cp.anchor_path, cp._anchor_bytes(len(rows), head, attempt_id))
        if db_anchor is not None:
            db_anchor.anchor_replace(job_id, cp._db_record(len(rows), head, attempt_id), None, "reseal", operator, reason.strip())
        record = {"event": "checkpoint_resealed", "ts": at, "job_id": job_id, "old_file": archive.name, **resealed,
                  "new_head": head, "hash": cp._hash_name, "key_id": cp.key_id}
        fd = os.open(str(cp.path) + ".reseal.log", os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            _write_all(fd, (mf.canonical(record) + "\n").encode())
            os.fsync(fd)
        finally:
            os.close(fd)
    if log is not None:
        log("checkpoint_resealed", job_id=job_id[:12], rows=len(rows), operator=operator, old_sha256=old_sha)
    return record


# ---------- explicit, operator-initiated recovery of the database anchor ----------

# Appends a record of an anchor recovery to a log file next to the checkpoint.
def _recovery_log(cp: Checkpoint, record: dict[str, Any]) -> None:
    fd = os.open(str(cp.path) + ".anchor-recovery.log", os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        _write_all(fd, (mf.canonical(record) + "\n").encode())
        os.fsync(fd)
    finally:
        os.close(fd)


# Checks the operator name and the reason given for a recovery.
def _operator_args(operator: Any, reason: Any) -> str:
    if not isinstance(operator, str) or not _ID.match(operator):
        raise ValueError("this operation requires an operator name ([A-Za-z0-9_.-], at most 128 characters)")
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        raise ValueError("this operation requires a reason (1..500 characters)")
    return reason.strip()


def reanchor_db(path: Path | str, *, job_id: str, attempt_id: int, db_anchor: Any, operator: str, reason: str,
                replace_existing: bool = False, expect_db_rows: int | None = None, key: Any = _ENV,
                log: Callable[..., None] | None = None) -> dict[str, Any]:
    """Operator decision: ACCEPT the checkpoint file as it is and write its head into the database anchor.

    Without an existing database row this adopts a pre-v3 checkpoint (the file's chain and file anchor are verified first;
    nothing in the past is proved). With a row that disagrees with the file (rolled back, replaced, ahead) it needs
    replace_existing=True AND expect_db_rows equal to the row count the operator saw, so a blind or stale command cannot
    overwrite a newer anchor. A torn tail is cut and its size recorded. The old database row, the file's sha256, the operator
    and the reason go to `checkpoint_anchor_events` and to `<checkpoint>.anchor-recovery.log`."""
    note = _operator_args(operator, reason)
    cp = Checkpoint(path, job_id=job_id, attempt_id=attempt_id, key=key, db_anchor=None)
    with cp._lock(True, create=True):
        if not cp.path.is_file():
            raise JobCheckpointError("no checkpoint file to anchor (use checkpoint-discard to forget the database anchor)")
        data = cp.path.read_bytes()
        if cp._is_legacy(data):
            raise JobCheckpointLegacy("legacy checkpoint: reseal it first (checkpoint-reseal)")
        s = cp._scan(data, tolerate_torn=True)
        cp._check_anchor(s)
        old = db_anchor.anchor_get(job_id)
        if old is not None:
            if not replace_existing:
                raise JobCheckpointDbAnchor("the database already holds an anchor; replacing it needs an explicit decision "
                                            "(replace_existing with expect_db_rows)", "changed")
            if expect_db_rows is None or expect_db_rows != old["row_count"]:
                raise JobCheckpointDbAnchor(
                    f"expect_db_rows {expect_db_rows!r} does not match the database anchor ({old['row_count']} rows)", "changed")
        cut = s.torn_bytes
        if cut:
            with open(cp.path, "r+b") as f:
                f.truncate(s.valid_size)
                f.flush()
                os.fsync(f.fileno())
        attempt = max(attempt_id, s.last_attempt)
        rec = cp._db_record(len(s.rows), s.head, attempt)
        db_anchor.anchor_replace(job_id, rec, old, "replace" if old is not None else "adopt", operator, note)
        record = {"event": "checkpoint_db_anchor_" + ("replaced" if old is not None else "adopted"), "ts": _now(),
                  "job_id": job_id, "operator": operator, "reason": note, "file_sha256": hashlib.sha256(data).hexdigest(),
                  "file_rows": len(s.rows), "torn_bytes_cut": cut, "old_db_rows": None if old is None else old["row_count"],
                  "old_db_head": None if old is None else old["head_digest"], "new_head": s.head}
        _recovery_log(cp, record)
    if log is not None:
        log(record["event"], job_id=job_id[:12], rows=len(s.rows), operator=operator, old_db_rows=record["old_db_rows"])
    return record


def discard_checkpoint(path: Path | str, *, job_id: str, db_anchor: Any, operator: str, reason: str,
                       expect_db_rows: int | None = None, key: Any = _ENV,
                       log: Callable[..., None] | None = None) -> dict[str, Any]:
    """Operator decision: forget this job's checkpoint and start its work over. The file and its file anchor are renamed
    to `<name>.discarded.<sha8>` (kept as evidence, never deleted), then the database row is removed in one transaction that
    also records the old row, the operator and the reason. Used when the file was lost or rolled back and no genuine copy
    can be restored. When a database row exists, expect_db_rows must equal its row count."""
    note = _operator_args(operator, reason)
    cp = Checkpoint(path, job_id=job_id, attempt_id=0, key=key, db_anchor=None)
    with cp._lock(True, create=True):
        old = db_anchor.anchor_get(job_id)
        if old is not None and expect_db_rows != old["row_count"]:
            raise JobCheckpointDbAnchor(
                f"expect_db_rows {expect_db_rows!r} does not match the database anchor ({old['row_count']} rows)", "changed")
        moved: list[str] = []
        sha = "none"
        if cp.path.exists():
            data = cp.path.read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            target = cp.path.with_name(f"{cp.path.name}.discarded.{sha[:8]}")
            os.replace(cp.path, target)
            moved.append(target.name)
        if cp.anchor_path.exists():
            asha = hashlib.sha256(cp.anchor_path.read_bytes()).hexdigest()
            target = cp.anchor_path.with_name(f"{cp.anchor_path.name}.discarded.{asha[:8]}")
            os.replace(cp.anchor_path, target)
            moved.append(target.name)
        _fsync_dir(cp.path.parent)
        db_anchor.anchor_clear(job_id, old, operator, note)
        record = {"event": "checkpoint_discarded", "ts": _now(), "job_id": job_id, "operator": operator, "reason": note,
                  "file_sha256": sha, "moved": moved, "old_db_rows": None if old is None else old["row_count"],
                  "old_db_head": None if old is None else old["head_digest"]}
        _recovery_log(cp, record)
    if log is not None:
        log("checkpoint_discarded", job_id=job_id[:12], operator=operator, moved=len(moved))
    return record
