"""Stage-level checkpoint and resume for long scripts, with a refusal to resume on changed inputs, settings or code.

Pipeline stage: EXPLAIN (resumable scripts).
Inputs : a run identity: inputs, settings and code hashes, plus finished stage results.
Outputs: a fsynced stage document, or a refusal to resume on changed inputs, settings or code.

Relation to the existing pieces (reused, not duplicated):
  * hipparchus.jobs.Checkpoint is an append-only JSONL of work ITEMS inside one running job; it has no notion of a
    run identity, so it cannot tell that the thresholds or the script changed between two runs. This module is the
    layer above it for scripts: one small JSON document per run, listing finished STAGES and their results.
  * hashing, canonical JSON, scrubbing and input path rules come from hipparchus.manifest;
  * cache_io.atomic_write does not fsync, so the one write routine here adds it (temp file in the same directory,
    fsync, os.replace, fsync of the directory).

What is refused, with a clear exception, never silently reused:
  * a checkpoint whose checksum or JSON is damaged                          -> CheckpointCorrupt
  * a different run id                                                      -> CheckpointMismatch
  * different input files, different configuration, different script code   -> CheckpointIncompatible
  * a second live writer of the same checkpoint                             -> CheckpointLocked
  * recording into a run that is already finished                          -> CheckpointFinished
force_new=True does not delete anything: the old document is renamed to an `.archived` file next to it.

Run status has exactly four values. Nothing here infers validation: COMPLETED_AND_VALIDATED needs the caller to
pass validated=True together with a named reviewer, and the default way to finish is COMPLETED_WITH_NEGATIVE_RESULT.
"""

from __future__ import annotations

import hmac
import json
import os
import re
import tempfile
import threading
from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from hipparchus import manifest as mf

try:  # POSIX only; without it the single-writer lock is not enforced (documented limit)
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

SCHEMA = "hipparchus.checkpoint/1"
INCOMPLETE, FAILED = "INCOMPLETE", "FAILED"
COMPLETED_WITH_NEGATIVE_RESULT, COMPLETED_AND_VALIDATED = "COMPLETED_WITH_NEGATIVE_RESULT", "COMPLETED_AND_VALIDATED"
STATUSES = (INCOMPLETE, FAILED, COMPLETED_WITH_NEGATIVE_RESULT, COMPLETED_AND_VALIDATED)
FINISHED = (COMPLETED_WITH_NEGATIVE_RESULT, COMPLETED_AND_VALIDATED)
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
_STAGE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_OPEN_LOCK_FDS: set[int] = set()
_LOCK_FDS_GUARD = threading.Lock()


# A fork child inherits every lock descriptor, and a flock belongs to the open file description, so the lock stays held
# until the CHILD closes its copy. Closing it in an after-fork hook is not enough on its own: the hook runs only when the
# child is scheduled, so under CPU load the parent could return from fork(), close its own copy, and fail to re-take the
# lock ("another process holds ..."; reproduced 9/200 under load, 0/200 idle). The parent therefore waits, in
# after_in_parent, until the child's hook has closed the descriptors (EOF on a pipe whose write end the child closes last).
_FORK_SYNC: tuple[int, int] | None = None


# Before a fork: takes the lock-list guard and opens a pipe the parent will wait on.
def _before_fork() -> None:
    global _FORK_SYNC
    _LOCK_FDS_GUARD.acquire()
    try:
        _FORK_SYNC = os.pipe() if _OPEN_LOCK_FDS else None
    except BaseException:
        _LOCK_FDS_GUARD.release()
        raise


# After a fork, in the parent: waits until the child has closed the inherited lock files, then lets go of the guard.
def _after_fork_parent() -> None:
    global _FORK_SYNC
    sync, _FORK_SYNC = _FORK_SYNC, None
    try:
        if sync is not None:
            os.close(sync[1])
            try:
                os.read(sync[0], 1)    # returns b"" when the child closed its write end (or died)
            finally:
                os.close(sync[0])
    finally:
        _LOCK_FDS_GUARD.release()


# After a fork, in the child: closes the lock files it inherited and releases the waiting parent.
def _close_inherited_locks() -> None:
    global _FORK_SYNC
    sync, _FORK_SYNC = _FORK_SYNC, None
    try:
        try:
            for fd in _OPEN_LOCK_FDS:
                os.close(fd)
            _OPEN_LOCK_FDS.clear()
        finally:
            if sync is not None:
                os.close(sync[0])
                os.close(sync[1])      # last: this releases the waiting parent
    finally:
        _LOCK_FDS_GUARD.release()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(before=_before_fork, after_in_parent=_after_fork_parent, after_in_child=_close_inherited_locks)


# Base class of every checkpoint error.
class CheckpointError(Exception):
    pass


# The checkpoint file cannot be read or fails its checksum.
class CheckpointCorrupt(CheckpointError):
    pass


# The checkpoint belongs to a different run.
class CheckpointMismatch(CheckpointError):
    pass


# The checkpoint was made with different settings, inputs or code; it lists the differences.
class CheckpointIncompatible(CheckpointError):
    def __init__(self, differences: dict[str, Any]):
        self.differences = differences
        super().__init__("checkpoint does not match this run: " + ", ".join(sorted(differences))
                         + " differ (use force_new=True to archive the old checkpoint and start again)")


# Another process holds the checkpoint lock.
class CheckpointLocked(CheckpointError):
    pass


# The run is already finished and cannot take more work.
class CheckpointFinished(CheckpointError):
    pass


# A stage of the run failed.
class StageFailed(CheckpointError):
    pass


# Current UTC time as text.
def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def atomic_write_durable(path: Path, data: bytes) -> None:
    """Temp file next to the target, fsync, os.replace, fsync of the directory. A crash leaves the old file whole
    plus, at worst, an orphaned `.tmp` that nothing reads."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        # The orphan is left in place on a hard crash; on a Python-level error we remove our own temp file.
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    dfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)


def fingerprint_inputs(paths: Iterable[Path | str], root: Path = mf.REPO_ROOT) -> dict[str, str]:
    """{root-relative posix path: sha256}. Paths outside the root are refused (manifest rule): an absolute path
    would both leak the home directory and make the fingerprint depend on where the repository lives."""
    return {e["path"]: e["sha256"] for e in mf.input_entries(paths, root)}


def fingerprint_config(config: dict[str, Any]) -> str:
    """sha256 of the canonical JSON of the parameters that change the numbers: thresholds, seed, sizes, scenario
    names. Not paths, not timestamps, not worker counts (see the checkpoint integration design notes)."""
    return mf.sha256_text(mf.canonical(mf.jsonable(config, finite=True)))


def fingerprint_code(code_file: Path | str, modules: Iterable[str] = ()) -> dict[str, str]:
    """sha256 of the script file, and of any imported modules the caller names (found without importing them)."""
    out = {"script": mf.sha256_file(code_file)}
    out.update({f"module:{k}": v["sha256"] for k, v in mf.module_entries(modules).items()})
    return out


# Checksum of a checkpoint body.
def _checksum(body: dict[str, Any]) -> str:
    return mf.sha256_text(mf.canonical(body))


class RunCheckpoint:
    """One run of one script. Open it with the fingerprints of THIS invocation; it either resumes a compatible
    document, starts a new one, or raises."""

    # Opens or creates the checkpoint of a run, takes its lock and refuses a file that does not match the run.
    def __init__(self, path: Path | str, run_id: str, *, config: dict[str, Any], inputs: Iterable[Path | str] = (),
                 code_file: Path | str, modules: Iterable[str] = (), root: Path = mf.REPO_ROOT,
                 expected_stages: Sequence[str] = (), force_new: bool = False, integrity_key: bytes | None = None):
        if not _RUN_ID.match(run_id):
            raise ValueError("run_id must be 1-96 characters of letters, digits, '_', '.', '-'")
        self.path, self.run_id = Path(path), run_id
        self._owner_pid = os.getpid()
        if integrity_key is not None and (not isinstance(integrity_key, bytes) or len(integrity_key) < 32):
            raise ValueError("checkpoint integrity key must contain at least 32 bytes")
        self._integrity_key = integrity_key
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.expected_stages = tuple(expected_stages)
        for s in self.expected_stages:
            self._check_stage(s)
        self.fingerprints = {"inputs": fingerprint_inputs(inputs, root), "config": fingerprint_config(config),
                             "code": fingerprint_code(code_file, modules), "environment": mf.environment()}
        self._lock_fd = None
        self._acquire()
        try:
            self.archived_to: Path | None = None
            if self.path.exists():
                if force_new:
                    self.archived_to = self._archive()
                    self._state = self._fresh()
                else:
                    self._state = self._load()
                    self._require_compatible()
                    if self._state["status"] == FAILED:   # resuming a failed run: it is being attempted again
                        self._save({**self._state, "status": INCOMPLETE})
            else:
                self._state = self._fresh()
            if not self.path.exists():
                self._save(self._state)
        except BaseException:
            self.close()
            raise

    # -- lock
    def _acquire(self) -> None:
        if fcntl is None:
            raise CheckpointLocked("checkpoint writing requires POSIX flock support")
        with _LOCK_FDS_GUARD:
            self._lock_fd = os.open(str(self.path) + ".lock", os.O_RDWR | os.O_CREAT, 0o644)
            try:
                fcntl.flock(self._lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                os.close(self._lock_fd)
                self._lock_fd = None
                raise CheckpointLocked(f"another process holds {self.path.name}") from None
            _OPEN_LOCK_FDS.add(self._lock_fd)

    # Releases the lock; only the process that took it does so.
    def close(self) -> None:
        if self._lock_fd is not None:
            if os.getpid() == self._owner_pid:
                with _LOCK_FDS_GUARD:
                    _OPEN_LOCK_FDS.discard(self._lock_fd)
                    os.close(self._lock_fd)
            self._lock_fd = None

    # Lets the checkpoint be used in a with block.
    def __enter__(self) -> RunCheckpoint:
        return self

    # Closes the checkpoint at the end of a with block.
    def __exit__(self, *exc) -> None:
        self.close()

    # -- document
    def _fresh(self) -> dict[str, Any]:
        now = _now()
        return {"schema": SCHEMA, "run_id": self.run_id, "status": INCOMPLETE, "fingerprints": self.fingerprints,
                "expected_stages": list(self.expected_stages), "stages": {}, "failures": [], "validated_by": None,
                "created_utc": now, "updated_utc": now}

    # Reads the checkpoint file and checks its checksum and signature.
    def _load(self) -> dict[str, Any]:
        try:
            doc = mf.strict_json_loads(self.path.read_bytes())
            body = {k: v for k, v in doc.items() if k not in ("checksum", "auth_tag")}
            ok = doc.get("schema") == SCHEMA and doc.get("checksum") == _checksum(body) and doc.get("status") in STATUSES
            if self._integrity_key is not None:
                tag = doc.get("auth_tag")
                ok = ok and isinstance(tag, str) and hmac.compare_digest(tag, self._auth_tag(body))
            elif "auth_tag" in doc:
                ok = False
            if ok:
                stages, failures, expected = body["stages"], body["failures"], body["expected_stages"]
                ok = (isinstance(stages, dict) and all(isinstance(s, dict) and "result" in s for s in stages.values())
                      and isinstance(failures, list) and all(isinstance(f, dict) for f in failures)
                      and isinstance(expected, list) and all(isinstance(s, str) for s in expected)
                      and isinstance(body["run_id"], str) and isinstance(body["fingerprints"]["config"], str)
                      and isinstance(body["fingerprints"]["inputs"], dict) and isinstance(body["fingerprints"]["code"], dict)
                      and (body.get("validated_by") is None or isinstance(body["validated_by"], str)))
                if body["status"] in FINISHED:
                    ok = ok and all(s in stages for s in expected)
                if body["status"] == COMPLETED_AND_VALIDATED:
                    ok = ok and bool(expected) and not failures and self._reviewer_label(body.get("validated_by"))
        except (ValueError, OSError, AttributeError, TypeError, KeyError, RecursionError) as e:
            raise CheckpointCorrupt(f"{self.path.name} is unreadable ({type(e).__name__})") from None
        if not ok:
            raise CheckpointCorrupt(f"{self.path.name} failed its checksum or has an unknown schema/status")
        return body

    # Keyed signature of a body, used when an integrity key is set.
    def _auth_tag(self, body: dict[str, Any]) -> str:
        return hmac.digest(self._integrity_key, mf.canonical(body).encode(), "sha256").hex()

    # Writes the new state to disk with its checksum.
    def _save(self, candidate: dict[str, Any]) -> None:
        state = {**candidate, "updated_utc": _now()}
        doc = {**state, "checksum": _checksum(state)}
        if self._integrity_key is not None:
            doc["auth_tag"] = self._auth_tag(state)
        data = (json.dumps(doc, indent=1, sort_keys=True, allow_nan=False) + "\n").encode()
        try:
            atomic_write_durable(self.path, data)
        except BaseException:
            # We can lose acknowledgement after replace. Reopening is required to decide which stages are present.
            self.close()
            raise
        self._state = state

    # Moves an old checkpoint aside under a time-stamped name.
    def _archive(self) -> Path:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        n = 0
        while True:
            dest = self.path.with_name(f"{self.path.stem}.{stamp}{'' if n == 0 else f'.{n}'}.archived{self.path.suffix}")
            if not dest.exists():
                break
            n += 1
        os.replace(self.path, dest)   # a rename: nothing is deleted, a corrupt file is archived too
        return dest

    # Checks that the saved run has the same settings, inputs and code as this one.
    def _require_compatible(self) -> None:
        s = self._state
        if s["run_id"] != self.run_id:
            raise CheckpointMismatch(f"checkpoint belongs to run {s['run_id']!r}, not {self.run_id!r}")
        old, new = s["fingerprints"], self.fingerprints
        diff: dict[str, Any] = {}
        if old["config"] != new["config"]:
            diff["config"] = {"recorded": old["config"][:12], "now": new["config"][:12]}
        for key in ("inputs", "code"):
            a, b = old[key], new[key]
            if a != b:
                diff[key] = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
        if tuple(s.get("expected_stages", ())) != self.expected_stages:  # the stage list is part of the run identity
            diff["expected_stages"] = {"recorded": list(s.get("expected_stages", ())), "now": list(self.expected_stages)}
        if old.get("environment") != new["environment"]:
            diff["environment"] = {"recorded": old.get("environment"), "now": new["environment"]}
        if diff:
            raise CheckpointIncompatible(diff)

    # -- reading
    @staticmethod
    def _check_stage(name: str) -> None:
        if not isinstance(name, str) or not _STAGE.match(name):
            raise ValueError(f"bad stage name {name!r}")

    @property
    def status(self) -> str:
        return self._state["status"]

    @property
    def validated_by(self) -> str | None:
        return self._state["validated_by"]

    @property
    def failures(self) -> list[dict[str, Any]]:
        return json.loads(json.dumps(self._state["failures"]))

    # True if the stage is already recorded.
    def is_done(self, stage: str) -> bool:
        return stage in self._state["stages"]

    # Names of the stages recorded so far.
    def done_stages(self) -> list[str]:
        return list(self._state["stages"])

    # Stored result of a finished stage.
    def stage_result(self, stage: str) -> Any:
        if stage not in self._state["stages"]:
            raise KeyError(stage)
        return json.loads(json.dumps(self._state["stages"][stage]["result"]))

    # -- writing
    def _writable(self) -> None:
        if os.getpid() != self._owner_pid or self._lock_fd is None:
            raise CheckpointLocked("this process does not own the checkpoint")
        if self._state["status"] in FINISHED:
            raise CheckpointFinished(f"run {self.run_id!r} is already {self._state['status']}")

    def record_stage(self, stage: str, result: Any) -> Any:
        """Store a finished stage and return its result as stored (plain JSON), so a fresh run and a resumed run
        hand the next stage identical objects."""
        self._check_stage(stage)
        self._writable()
        if stage in self._state["stages"]:
            raise CheckpointError(f"stage {stage!r} is already recorded; stages are written once")
        stored = mf.strict_json_loads(mf.canonical(mf.jsonable(result, finite=True)))
        stages = self._state["stages"]
        entry = {"result": stored, "completed_utc": _now(), "seq": len(stages)}
        self._save({**self._state, "stages": {**stages, stage: entry}, "status": INCOMPLETE})
        return json.loads(json.dumps(stored))

    # Records that a stage failed, with the error.
    def record_failure(self, stage: str, error: BaseException | str) -> None:
        self._check_stage(stage)
        self._writable()
        text = f"{type(error).__name__}: {error}" if isinstance(error, BaseException) else str(error)
        failure = {"stage": stage, "error": mf.scrub_text(text)[:500], "utc": _now()}
        self._save({**self._state, "failures": [*self._state["failures"], failure], "status": FAILED})

    # True for a reviewer name that is real enough to count: not a placeholder.
    @staticmethod
    def _reviewer_label(label: str | None) -> bool:
        return (isinstance(label, str) and len(label.strip()) >= 3
                and label.strip().lower() not in {"n/a", "none", "unknown", "anonymous"}
                and any(ch.isalpha() for ch in label))

    def finish(self, *, complete: bool = True, validated: bool = False, approved_by: str | None = None) -> str:
        """Declare how the run ended. complete=False leaves it INCOMPLETE. complete=True gives
        COMPLETED_WITH_NEGATIVE_RESULT unless validated=True (the literal True) comes with a reviewer name.
        Every expected stage must be recorded before a run can be called complete."""
        self._writable()
        if not complete:
            self._save({**self._state, "status": INCOMPLETE})
            return INCOMPLETE
        missing = [s for s in self.expected_stages if s not in self._state["stages"]]
        if missing:
            raise CheckpointError(f"cannot complete: stages not recorded: {missing}")
        if validated is True:
            if not self._reviewer_label(approved_by):
                raise CheckpointError("validated=True needs approved_by: the reviewer who approved this validation "
                                      "(a name of at least 3 characters; this is a self-declared label, not a signature)")
            if not self.expected_stages:
                raise CheckpointError("validated=True needs a declared list of expected_stages: nothing can be validated "
                                      "when no stage was declared")
            if self._state["failures"]:
                raise CheckpointError("validated=True refused: the run has recorded failures")
            updates = {"status": COMPLETED_AND_VALIDATED, "validated_by": mf.scrub_text(approved_by.strip())[:100]}
        elif validated is not False:
            raise CheckpointError("validated must be the literal True or False")
        else:
            updates = {"status": COMPLETED_WITH_NEGATIVE_RESULT}
        self._save({**self._state, **updates})
        return self._state["status"]


def run_stages(stages: Sequence[tuple[str, Callable[[dict[str, Any]], Any]]] | dict[str, Callable[[dict[str, Any]], Any]],
               checkpoint: RunCheckpoint) -> dict[str, Any]:
    """Run stages in order, skipping those already recorded. Each callable receives the dict of earlier stage
    results (as stored JSON) and returns this stage's JSON-able result. A failure is recorded (status FAILED) and
    raised as StageFailed; the next run resumes at that stage. Returns {stage: result} for every stage, finished
    earlier or now. This does NOT finish the run: the caller decides the outcome with checkpoint.finish()."""
    items = list(stages.items()) if isinstance(stages, dict) else list(stages)
    if len({n for n, _ in items}) != len(items):
        raise ValueError("duplicate stage names")
    results: dict[str, Any] = {}
    for name, fn in items:
        if checkpoint.is_done(name):
            results[name] = checkpoint.stage_result(name)
            continue
        try:
            value = fn(dict(results))
        except Exception as e:
            checkpoint.record_failure(name, e)
            raise StageFailed(f"stage {name!r} failed: {type(e).__name__}") from e
        results[name] = checkpoint.record_stage(name, value)
    return results
