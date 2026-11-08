"""HTTP layer over the M5 job engine (hipparchus.jobs). Opt-in, allowlisted, never validating.

Pipeline stage: EXPLAIN (HTTP access to the job engine).
Inputs : HTTP requests carrying a job name, parameters and input paths.
Outputs: JSON job status and results; nothing is exposed unless HIPPARCHUS_JOBS_DB is set.

Policy (each point has a test in tests/test_api_jobs.py):
  * the router exists only when the operator sets HIPPARCHUS_JOBS_DB (see router_from_env); serve.py mounts it
    in a guarded block, so without that variable nothing changes;
  * a client submits a registered job NAME, JSON parameters and optional input paths under the configured input
    root. Never a command, never a module, never an absolute path;
  * only names in the operator allowlist (HIPPARCHUS_JOBS_ALLOW, default empty) that are also declared in
    hipparchus.jobs_registry can be submitted. Expensive scientific jobs are not declared there;
  * the runner is not started by default. HIPPARCHUS_JOBS_RUNNER=1 starts one in-process worker thread on the
    first accepted submission; otherwise the operator runs `python -m hipparchus.jobs run`. max_workers defaults
    to 1, with a wall-clock timeout and an address-space cap from the existing Runner options;
  * public deployments require HIPPARCHUS_JOBS_PUBLIC_READONLY, which itself selects the snapshot-only mode.
    That mode publishes job status metadata and leaves results, manifests and checkpoint progress to operators;
  * responses carry scientific_status, is_discovery=False and validated=False. A SUCCEEDED job is a finished
    computation. It is never a calibrated or validated result;
  * only `application/json` (UTF-8) bodies are accepted on the POST routes: any other Content-Type is a 415 before the body
    is parsed (a request without a body, such as cancel and retry, needs no Content-Type);
  * input files are checked by resolved identity (symlinks, hard links, unreadable files and, when the operator sets
    HIPPARCHUS_JOBS_INPUT_SUBDIRS=a,b/c, files outside those subdirectories of the input root; default: no restriction; the
    variable is validated at startup). A protected NAME is refused by the request validator with 422 (a lexical check that
    reveals nothing about existence); a missing file and every identity refusal (symlink, protected canonical path, hard link,
    unreadable, outside the root or the allowed subdirectories) get one and the same 404. This is NOT a full existence-oracle
    fix: an ordinary existing file still answers 200 where a missing one answers 404, and the job_id commits to the file hash.
    The file is opened once with O_NOFOLLOW and checked and hashed through that descriptor; only a swap of a parent
    directory between the path resolution and the open remains possible. The refusal reason is logged (WARNING, code only);
  * changes against the first M5 release, for operators: /manifest answers 409 when no staged digest exists; /result answers
    409 for a SUCCEEDED row with attempts < 1 or no attempt-log row; the scrubbing of logs and manifest parameters is wider
    (see manifest.scrub_text) and manifests written before it still verify; JobStatus has an optional manifest_alarm;
    new files are 0600 and new directories 0700 (JsonLog, runner lock, checkpoints; see jobs.py); listings use named columns;
  * the 409 checks on /result and /manifest are consistency checks against the store, not tamper protection: anyone who can
    write the database can write a consistent record;
  * operator results retain their exact JSON values. Job authors control what results contain; errors and
    authored provenance retain the existing targeted scrubbing.

Not changed here: GET /api/analyze still starts archive work from a GET and is protected only by PublicGuard in
public mode. This router does not make that safer or worse.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import sqlite3
import threading
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi import Path as PathParam
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.requests import ClientDisconnect

from hipparchus import jobs, jobs_registry
from hipparchus import manifest as mf
from hipparchus.guard import environment_flag
from hipparchus.protection import PROTECTED_MATCHER

JOB_ID_PATTERN = r"^[0-9a-f]{64}$"
NAME_PATTERN = r"^[a-z][a-z0-9_.]{0,63}$"
INPUT_PATTERN = r"^[A-Za-z0-9_][A-Za-z0-9_./-]{0,199}$"
MAX_BODY_BYTES = 16 * 1024
BODY_READ_TIMEOUT_S = 5.0
MAX_JSON_DEPTH = 40
SHUTDOWN_TIMEOUT_S = 12.0
MAX_PARAMS_BYTES = 4 * 1024
MAX_INPUTS = 8
MAX_INPUT_FILE_BYTES = 64 * 1024 * 1024
MAX_LIST = 100
MAX_PROGRESS_FILE_BYTES = 8 * 1024 * 1024
MAX_MANIFEST_BYTES = 1 << 20
NOTICE = ("A job that SUCCEEDED has finished; it is not a validated, calibrated or reviewed scientific result "
          "and never a discovery.")
VALIDITY = "NOT_CALIBRATED: no p-value or error rate is implied by a job state"
# Protected names are no longer written here: hipparchus.protection keeps only their SHA-256 digests. Its rule is the old one
# (boundary-free canonical spellings plus separator-tolerant spellings with a letter boundary on the left of the short names
# and a digit boundary on the right), so threshold_output.csv, avgd.5000.csv and sigd500.dat still pass.
_PROTECTED = PROTECTED_MATCHER
State = Literal["QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "CANCELLED"]
ScientificStatus = Literal["NOT_CALIBRATED", "EXPERIMENTAL", "INFRASTRUCTURE_TEST"]


# ---------- settings ----------

# Settings of the jobs service: database, input folder, allowed job names and limits.
@dataclass
class JobsSettings:
    db_path: Path
    input_root: Path
    allow: frozenset[str] = frozenset()
    run_in_process: bool = False
    read_only: bool = False
    max_workers: int = 1
    default_timeout_s: float = 300.0
    memory_limit_mb: int | None = 2048
    max_result_bytes: int = 256 * 1024
    modules: tuple[str, ...] = ("hipparchus.jobs_registry",)
    clock: Callable[[], float] = field(default=time.time)
    replace_policy: bool = False
    snapshot_rehash_s: float = 300.0   # public mode: how often the snapshot file is fully re-hashed while serving
    input_subdirs: tuple[str, ...] = ()  # when set, a declared input must resolve inside one of these subdirectories of the root

    # Builds the settings from environment variables and refuses an unsafe public setup.
    @classmethod
    def from_env(cls, env: dict[str, str]) -> JobsSettings:
        db = Path(env["HIPPARCHUS_JOBS_DB"])
        read_only = environment_flag(env, "HIPPARCHUS_JOBS_PUBLIC_READONLY")
        if environment_flag(env, "HIPPARCHUS_PUBLIC") and not read_only:
            raise RuntimeError("jobs refused in public mode without HIPPARCHUS_JOBS_PUBLIC_READONLY=1")
        root = env.get("HIPPARCHUS_JOBS_INPUT_ROOT")
        names = frozenset(n.strip() for n in env.get("HIPPARCHUS_JOBS_ALLOW", "").split(",") if n.strip())
        mods = tuple(m.strip() for m in env.get("HIPPARCHUS_JOBS_MODULES", "").split(",") if m.strip())
        subdirs = tuple(d.strip().rstrip("/") for d in env.get("HIPPARCHUS_JOBS_INPUT_SUBDIRS", "").split(",") if d.strip())
        for d in subdirs:
            if not re.fullmatch(INPUT_PATTERN, d) or ".." in d.split("/") or "" in d.split("/"):
                raise RuntimeError("HIPPARCHUS_JOBS_INPUT_SUBDIRS must list relative subdirectories of the input root")

        # Reads a number from the environment and keeps it inside the allowed range.
        def num(key: str, default: float, lo: float, hi: float) -> float:
            try:
                return min(hi, max(lo, float(env.get(key, default))))
            except ValueError:
                return default
        return cls(db_path=db, input_root=Path(root) if root else Path(str(db) + ".inputs"), allow=names,
                   run_in_process=env.get("HIPPARCHUS_JOBS_RUNNER") == "1",
                   read_only=read_only,
                   replace_policy=env.get("HIPPARCHUS_JOBS_POLICY_REPLACE") == "1",
                   snapshot_rehash_s=num("HIPPARCHUS_JOBS_SNAPSHOT_REHASH_S", 300, 1, 86400),
                   max_workers=int(num("HIPPARCHUS_JOBS_WORKERS", 1, 1, 4)),
                   default_timeout_s=num("HIPPARCHUS_JOBS_TIMEOUT_S", 300, 1, 86400),
                   memory_limit_mb=int(num("HIPPARCHUS_JOBS_MEMORY_MB", 2048, 64, 65536)),
                   input_subdirs=subdirs, modules=("hipparchus.jobs_registry",) + mods)


# ---------- models ----------

# Base model that refuses unknown fields.
class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# Body of a request to submit a job.
class SubmitRequest(_Strict):
    name: str = Field(pattern=NAME_PATTERN)
    params: dict[str, Any] = Field(default_factory=dict)
    inputs: list[str] = Field(default_factory=list, max_length=MAX_INPUTS)
    max_attempts: int = Field(default=1, ge=1, le=3)
    timeout_s: float | None = Field(default=None, gt=0, le=3600)

    # Checks that the parameters are plain finite JSON and not too large.
    @field_validator("params")
    @classmethod
    def _params_small_and_finite(cls, v: dict[str, Any]) -> dict[str, Any]:
        try:
            blob = json.dumps(v, allow_nan=False, sort_keys=True)
        except (TypeError, ValueError):
            raise ValueError("params must be plain finite JSON") from None
        if len(blob) > MAX_PARAMS_BYTES:
            raise ValueError(f"params exceed {MAX_PARAMS_BYTES} bytes")
        return v

    # Checks that every input path is relative, stays under the input root and is not protected.
    @field_validator("inputs")
    @classmethod
    def _inputs_relative(cls, v: list[str]) -> list[str]:
        for p in v:
            parts = p.split("/")
            if not re.fullmatch(INPUT_PATTERN, p) or ".." in parts or "" in parts or p.startswith("/"):
                raise ValueError("input paths must be relative, under the input root, without '..'")
            if _PROTECTED.search(p):
                raise ValueError("protected or holdout files cannot be declared as job inputs")
        return v


class JobSafety(_Strict):
    """Carried by every job response so the page can never show a finished job as a validated result."""
    # No defaults on purpose: a default makes the field optional in the OpenAPI schema, and these must be required.
    scientific_status: ScientificStatus
    is_discovery: Literal[False]
    validated: Literal[False]
    statistical_validity: str
    notice: str


# Fields every job answer carries to say it is not a validated science result.
def _safe(status: str = "NOT_CALIBRATED") -> dict[str, Any]:
    return {"scientific_status": status, "is_discovery": False, "validated": False,
            "statistical_validity": VALIDITY, "notice": NOTICE}


# Response shape for the progress of a job.
class Progress(_Strict):
    checkpoint_rows: int | None      # complete JSONL rows written so far; None when unknown or file too large


# Response shape for the state of one job.
class JobStatus(JobSafety):
    job_id: str
    name: str
    state: State
    attempts: int
    max_attempts: int
    exit_status: int | None          # real process exit status; None when no process ran or it was lost
    error: str | None                # scrubbed, path-free, at most 300 characters
    cancel_requested: bool
    has_result: bool
    created_utc: str | None
    started_utc: str | None
    finished_utc: str | None
    progress: Progress | None = None
    # "pending": the terminal record's manifest is still in the outbox (the runner retries); "corrupt": the staged record can
    # never be written and an operator must look. None when the manifest is written (or in public read-only mode).
    manifest_alarm: Literal["pending", "corrupt"] | None = None


# Response shape for a submitted job.
class SubmitResponse(JobSafety):
    job_id: str
    created: bool                    # False: the same work was already queued, running or finished
    state: State


# Response shape for which jobs this server allows.
class PolicyInfo(_Strict):
    read_only: bool
    allowed_job_names: list[str]
    in_process_runner: bool
    max_workers: int


# Response shape for a page of jobs.
class JobList(JobSafety):
    policy: PolicyInfo
    jobs: list[JobStatus]
    limit: int
    offset: int


# Response shape for the result of a finished job.
class JobResult(JobSafety):
    job_id: str
    name: str
    result: Any


# Response shape for the manifest of a job.
class JobManifest(JobSafety):
    job_id: str
    manifest: dict[str, Any]


# Response shape for a cancel request.
class CancelResponse(JobSafety):
    job_id: str
    cancel_accepted: bool
    state: State


# ---------- helpers ----------

# Scrubs paths out of a text and cuts it to a length limit.
def _safe_text(text: str | None, limit: int = 300) -> str | None:
    if not text:
        return None
    return mf.scrub_text(text, absolute_paths=True)[:limit]


# Formats a Unix time as an ISO UTC string, or None.
def _iso(t: float | None) -> str | None:
    return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if t else None


def _media_type(header: str | None) -> str | None:
    """`application/json` when the header names exactly that type with no parameter other than charset=utf-8; else None.
    Our parser reads UTF-8 only, so a declared different charset is an unsupported media type too."""
    if not header:
        return None
    media, *params = (part.strip() for part in header.split(";"))
    for param in params:
        key, _, value = param.partition("=")
        if key.strip().lower() != "charset" or value.strip().strip('"').lower() not in ("utf-8", "utf8"):
            return None
    return media.lower() if media.lower() == "application/json" else None


class _BoundedRoute(APIRoute):
    """Count actual ASGI body bytes before passing a bounded, validated body to FastAPI."""

    # Wraps the route handler so a POST body is checked while it is read.
    def get_route_handler(self):
        inner = super().get_route_handler()

        # Checks the headers and the size of a POST body, then passes it on.
        async def handler(request: Request):
            if request.method != "POST":
                return await inner(request)
            lengths = request.headers.getlist("content-length")
            if request.headers.getlist("transfer-encoding"):
                if lengths:
                    raise HTTPException(400, "conflicting request framing")
                raise HTTPException(411, "a Content-Length is required")
            declared = None
            media = _media_type(request.headers.get("content-type"))
            if lengths:
                if len(lengths) != 1 or not re.fullmatch(r"[0-9]+", lengths[0]):
                    raise HTTPException(400, "bad Content-Length")
                digits = lengths[0].lstrip("0") or "0"
                declared = int(digits) if len(digits) <= len(str(MAX_BODY_BYTES)) else MAX_BODY_BYTES + 1
            if declared is not None and declared > MAX_BODY_BYTES:
                raise HTTPException(413, f"request body exceeds {MAX_BODY_BYTES} bytes")
            if declared and media != "application/json":   # a body is declared: refuse its type before reading it
                raise HTTPException(415, "the request body must be application/json (UTF-8)")
            body = bytearray()
            try:
                async with asyncio.timeout(BODY_READ_TIMEOUT_S):
                    async for chunk in request.stream():
                        if len(body) + len(chunk) > MAX_BODY_BYTES:
                            raise HTTPException(413, f"request body exceeds {MAX_BODY_BYTES} bytes")
                        body.extend(chunk)
            except TimeoutError:
                raise HTTPException(408, "request body read timed out") from None
            except ClientDisconnect:
                raise HTTPException(400, "request body disconnected") from None
            if declared is not None and len(body) != declared:
                raise HTTPException(400, "request body length does not match Content-Length")
            payload = bytes(body)
            if payload and media != "application/json":   # no length was declared: refuse the type before parsing
                raise HTTPException(415, "the request body must be application/json (UTF-8)")
            if payload:
                try:
                    mf.strict_json_loads(payload, max_depth=MAX_JSON_DEPTH)
                except (ValueError, RecursionError):
                    raise HTTPException(422, "request body must be valid UTF-8 JSON with finite numbers") from None

            # Hands the checked body to the route once, then falls back to the real stream.
            async def receive():
                nonlocal payload
                if payload is not None:
                    message = {"type": "http.request", "body": payload, "more_body": False}
                    payload = None
                    return message
                return await request.receive()

            return await inner(Request(request.scope, receive))
        return handler


class JobService:
    """Store, optional runner thread and the view functions; the router is a thin shell around it."""

    # Opens the job store and prepares the runner state.
    def __init__(self, s: JobsSettings):
        self.s = s
        self.instance_id = uuid4().hex
        if not s.read_only:
            s.input_root.mkdir(parents=True, exist_ok=True)
        self.store = jobs.JobStore(s.db_path, s.input_root, clock=s.clock, read_only=s.read_only,
                                   snapshot_rehash_s=s.snapshot_rehash_s)
        self.input_policy = jobs.InputPolicy(protected=_PROTECTED, subdirs=s.input_subdirs, max_bytes=MAX_INPUT_FILE_BYTES)
        self._stopping = threading.Event()
        self._spawn_lock = threading.Lock()
        self._runner: jobs.Runner | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    # Job names that are both allowed by the settings and known to the catalogue.
    def _allowed_types(self) -> frozenset[str]:
        return frozenset(n for n in self.s.allow if n in jobs_registry.CATALOG)

    # The runner is created lazily because its construction imports the operator's modules.
    @property
    def runner(self) -> jobs.Runner:
        if self._runner is None:
            mem = self.s.memory_limit_mb * 1024 * 1024 if self.s.memory_limit_mb else None
            self._runner = jobs.Runner(self.store, self.s.modules, max_workers=self.s.max_workers,
                                       default_timeout_s=self.s.default_timeout_s, memory_limit_bytes=mem,
                                       allowed_types=self._allowed_types, stop_event=self._stopping,
                                       spawn_lock=self._spawn_lock)
        return self._runner

    def run_pending(self, max_seconds: float = 120.0) -> dict[str, Any]:
        """Drain the queue in the calling thread (used by tests and by the optional worker thread)."""
        return self.runner.run(until_idle=True, max_seconds=max_seconds)

    # Starts the background runner thread once, unless the service is read only or not in-process.
    def ensure_runner(self) -> None:
        if not self.s.run_in_process or self.s.read_only:
            return
        with self._lock:
            if self._thread is None and not self._stopping.is_set():
                self._thread = threading.Thread(target=self._loop, name="jobs-runner", daemon=True)
                self._thread.start()

    def startup_recovery(self, *, start_runner: bool = True) -> dict[str, Any]:
        """Publish the operator policy at mount and reconcile the queue when no runner owns it."""
        if self.s.read_only:
            return {"cancelled_disabled": [], "recovered": [], "runner": False}
        runner = self.runner  # imports declarations before we compute the catalogue-derived policy
        version, cancelled = self.store.set_execution_allowlist(
            self._allowed_types(), instance_id=self.instance_id, replace=self.s.replace_policy)
        recovered = runner.recover_pending()
        started = False
        if start_runner and self.s.run_in_process and self.store.pending() > 0:
            self.ensure_runner()
            started = True
        return {"cancelled_disabled": cancelled, "recovered": [r[0] for r in recovered], "runner": started,
                "policy_version": version}

    # Stops the runner thread and waits for it.
    def shutdown(self) -> None:
        with self._spawn_lock:
            self._stopping.set()
        with self._lock:
            thread = self._thread
        if thread is not None:
            thread.join(SHUTDOWN_TIMEOUT_S)
            if thread.is_alive():
                raise RuntimeError("web job runner did not stop within the shutdown deadline")

    # Runner thread body: runs queued jobs until idle, then waits.
    def _loop(self) -> None:
        while not self._stopping.is_set():
            try:
                # No time window: Runner.run(max_seconds=...) stops every child at the window boundary, which killed any
                # job longer than the window while the API accepts timeout_s up to 3600. Each job keeps its own timeout.
                summary = self.runner.run(until_idle=True, max_seconds=None)
                if summary.get("busy") or summary.get("policy_mismatch") or summary.get("policy_blocked"):
                    self._stopping.wait(1.0)
            except jobs.DatabaseReplacedError as e:
                logging.getLogger("hipparchus.jobs").error("%s", e)
                with self._lock:
                    self._thread = None
                return
            except Exception as e:  # a broken runner must not kill the web process; jobs stay queued/recoverable
                logging.getLogger("hipparchus.jobs").error("in-process runner error: %s", _safe_text(repr(e)))
                self._stopping.wait(1.0)
            with self._lock:
                # Checked under the lock that ensure_runner also takes, so a job submitted just now is not missed.
                if self._stopping.is_set() or self.store.pending() == 0:
                    self._thread = None
                    return
        with self._lock:
            self._thread = None

    # views
    def _alarms(self, job_ids: list[str]) -> dict[str, str]:
        if self.s.read_only:
            return {}
        try:
            return self.store.manifest_alarms(job_ids)
        except (jobs.DatabaseReplacedError, sqlite3.Error):
            return {}

    # Builds the status answer for one job.
    def _status(self, j: jobs.Job, progress: bool, alarms: dict[str, str] | None = None) -> JobStatus:
        alarms = self._alarms([j.job_id]) if alarms is None else alarms
        return JobStatus(
            **_safe(jobs_registry.status_of(j.job_type)), job_id=j.job_id, name=j.job_type, state=j.state,
            attempts=j.attempts, max_attempts=j.max_attempts, exit_status=j.exit_status,
            error=None if self.s.read_only else _safe_text(j.error),
            cancel_requested=j.cancel_requested, has_result=j.has_result, created_utc=_iso(j.created_at),
            started_utc=_iso(j.started_at), finished_utc=_iso(j.finished_at),
            manifest_alarm=alarms.get(j.job_id) if j.state in jobs.TERMINAL else None,
            progress=Progress(checkpoint_rows=self._progress(j.job_id)) if progress and not self.s.read_only else None)

    # Number of complete checkpoint rows written so far.
    def _progress(self, job_id: str) -> int | None:
        # We read the file directly: jobs.Checkpoint() repairs a torn tail, and a read route must not write.
        p = self.store.work_dir / "checkpoints" / f"{job_id}.jsonl"
        try:
            if not p.is_file():
                return 0
            with p.open("rb") as file:
                data = file.read(MAX_PROGRESS_FILE_BYTES + 1)
            if len(data) > MAX_PROGRESS_FILE_BYTES:
                return None
            # Chain-verified count of complete rows (an in-flight partial row is ignored); unknown (None) when the
            # file does not verify. No lock, no write, no anchor: this route never modifies anything.
            return jobs.Checkpoint.count_rows(data, job_id)
        except (OSError, ValueError, RecursionError):
            return None

    # Loads one job, or answers 404 or 503.
    def _get(self, job_id: str, with_result: bool = False) -> jobs.Job:
        try:
            j = self.store.get(job_id, with_result=with_result)
        except (jobs.DatabaseReplacedError, jobs.SnapshotUnavailableError):
            raise HTTPException(503, "job database is unavailable") from None
        if j is None:
            raise HTTPException(404, "unknown job")
        return j

    # Reads one page of jobs.
    def _page(self, state: str | None, limit: int, offset: int) -> list[jobs.Job]:
        # A bounded, column-limited, read-only query: no stored result is loaded and no write lock is taken.
        try:
            return self.store.page(state, limit, offset)
        except (jobs.DatabaseReplacedError, jobs.SnapshotUnavailableError):
            raise HTTPException(503, "job database is unavailable") from None

    def require_snapshot(self) -> None:
        """Public read-only mode: every route first re-checks the snapshot; a change turns the jobs API off (503)."""
        try:
            self.store.snapshot_check()
        except (jobs.DatabaseReplacedError, jobs.SnapshotUnavailableError) as exc:
            if getattr(self, "_logged_trip", None) is None:
                self._logged_trip = getattr(exc, "code", type(exc).__name__)
                logging.getLogger("hipparchus.jobs").error("public jobs snapshot turned off: %s", self._logged_trip)
            raise HTTPException(503, "job database is unavailable") from None

    # Describes what this server allows: read-only mode, job names and worker count.
    def policy(self) -> PolicyInfo:
        allowed = [] if self.s.read_only else sorted(self.store.effective_policy(self._allowed_types()))
        return PolicyInfo(read_only=self.s.read_only, allowed_job_names=allowed,
                          in_process_runner=self.s.run_in_process and not self.s.read_only, max_workers=self.s.max_workers)


INPUT_UNAVAILABLE = "declared input is not available as a job input"


def _check_input_files(policy: jobs.InputPolicy, root: Path, inputs: list[str]) -> None:
    """One answer, 404, for a missing input and for every kind of refusal (symlink, protected name, hard link, outside the
    root or the allowed subdirectories, not a regular file, too large): the route must not tell a client which files exist.
    The reason goes to the operator log as a code, without the path."""
    for rel in inputs:
        try:
            policy.check(root, rel)
        except jobs.InputRefused as exc:
            logging.getLogger("hipparchus.jobs").warning("job input refused: %s", exc.kind)
            raise HTTPException(404, INPUT_UNAVAILABLE) from None


# ---------- router ----------

def _manifest_matches(service: JobService, j, man: dict) -> bool:
    """True when the parsed manifest was staged for this very job and agrees with its stored state."""
    run = man["run"]
    digest = service.store.manifest_digest(j.job_id)
    return not (digest is None or man.get("record_sha256") != digest      # every real manifest was staged with its digest first
                or j.state not in jobs.TERMINAL or man["job_type"] != j.job_type
                or man["inputs"] != mf.input_entries(j.inputs)
                or not mf.parameters_match(man["parameters"], j.params)   # the current rules or those of older manifests
                or ("attempt_id" in run and run["attempt_id"] != j.attempt_id)
                or (run["state"], run["attempts"], run["exit_status"]) != (j.state, j.attempts, j.exit_status))


# Builds the startup and shutdown hook that runs the in-process runner.
def _lifespan(service: JobService):
    s = service.s

    # Starts queued work at startup and stops the runner at shutdown.
    @asynccontextmanager
    async def lifespan(app):
        if not s.read_only and s.run_in_process:
            service._stopping.clear()
            if service.store.pending():
                service.ensure_runner()
            try:
                yield
            finally:
                await asyncio.to_thread(service.shutdown)
        else:
            yield
    return lifespan


def _add_read_routes(router: APIRouter, service: JobService, job_id_param) -> None:
    """The routes that exist in every mode: list, status, result and manifest."""
    s = service.s

    # Lists jobs, optionally by state.
    @router.get("", response_model=JobList)
    def list_jobs(state: State | None = None, limit: int = Query(50, ge=1, le=MAX_LIST), offset: int = Query(0, ge=0, le=100_000)):
        found = service._page(state, limit, offset)
        alarms = service._alarms([j.job_id for j in found if j.state in jobs.TERMINAL])
        return JobList(**_safe(), policy=service.policy(), jobs=[service._status(j, False, alarms) for j in found], limit=limit, offset=offset)

    # Returns the status of one job.
    @router.get("/{job_id}", response_model=JobStatus)
    def get_job(job_id: str = job_id_param):
        return service._status(service._get(job_id), True)

    # Returns the result of a succeeded job, for operators only.
    @router.get("/{job_id}/result", response_model=JobResult)
    def get_result(job_id: str = job_id_param):
        if s.read_only:
            raise HTTPException(403, "job results are available to operators only")
        j = service._get(job_id)
        if j.state != jobs.SUCCEEDED or not j.has_result:
            raise HTTPException(409, f"no result: the job is {j.state}")
        if j.attempts < 1 or j.attempt_id < 1:
            # A claimed job always has attempts >= 1 and an attempt-log row. A SUCCEEDED row with neither never ran here
            # (it was written into the database by hand), so we do not serve it as the result of a computation.
            raise HTTPException(409, "no result: the job record has no execution history")
        try:
            j = service._get(job_id, with_result=True)
        except jobs.CorruptResultError as e:
            raise HTTPException(409, str(e)) from None
        blob = json.dumps(j.result, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
        if len(blob) > s.max_result_bytes:
            raise HTTPException(413, f"result is larger than {s.max_result_bytes} bytes and is not served over HTTP")
        return JobResult(**_safe(jobs_registry.status_of(j.job_type)), job_id=j.job_id, name=j.job_type,
                         result=j.result)

    # Returns the manifest of a job, for operators only.
    @router.get("/{job_id}/manifest", response_model=JobManifest)
    def get_manifest(job_id: str = job_id_param):
        if s.read_only:
            raise HTTPException(403, "job manifests are available to operators only")
        j = service._get(job_id)
        p = service.store.work_dir / "manifests" / f"{job_id}.json"
        if not p.is_file():
            raise HTTPException(404, "no manifest yet: it is written when a job ends")
        try:
            with p.open("rb") as file:
                raw = file.read(MAX_MANIFEST_BYTES + 1)
            if len(raw) > MAX_MANIFEST_BYTES:
                raise HTTPException(413, "manifest too large to serve")
            man = mf.parse_manifest(raw)
            if not _manifest_matches(service, j, man):
                raise ValueError("manifest does not match job state")
        except (OSError, KeyError, ValueError, TypeError, RecursionError):
            raise HTTPException(409, "job manifest failed integrity verification") from None
        return JobManifest(**_safe(jobs_registry.status_of(j.job_type)), job_id=job_id, manifest=man)


def _add_write_routes(router: APIRouter, service: JobService, job_id_param) -> None:
    """The routes of an operator server: submit, cancel and retry. A public read-only server never defines them."""
    s = service.s

    # Submits a job if its type is enabled on this server.
    @router.post("", response_model=SubmitResponse)
    def submit(body: SubmitRequest, request: Request):
        spec = jobs_registry.CATALOG.get(body.name)
        allowed = service._allowed_types()
        # One answer for "unknown" and "not allowed": the route does not reveal what else exists.
        if spec is None or body.name not in service.store.effective_policy(allowed):
            raise HTTPException(403, "this job type is not enabled on this server")
        try:
            spec.validate_params(body.params)
        except ValueError as e:
            raise HTTPException(422, _safe_text(str(e))) from None
        _check_input_files(service.input_policy, s.input_root, body.inputs)
        try:
            job, created = service.store.submit(body.name, body.params, body.inputs, body.max_attempts, body.timeout_s,
                                                allowed_types=allowed, input_policy=service.input_policy)
        except jobs.JobTypeDisabled as e:
            raise HTTPException(403, str(e)) from None
        except jobs.InputRefused:
            raise HTTPException(404, INPUT_UNAVAILABLE) from None
        except ValueError:
            raise HTTPException(400, "input is outside the input root") from None
        if created or job.state == jobs.QUEUED:  # an idempotent resubmission of an orphaned QUEUED job restarts the runner
            service.ensure_runner()
        return SubmitResponse(**_safe(spec.scientific_status), job_id=job.job_id, created=created, state=job.state)

    # Cancels a job that has not finished.
    @router.post("/{job_id}/cancel", response_model=CancelResponse)
    def cancel(job_id: str = job_id_param):
        j = service._get(job_id)
        if j.state in jobs.TERMINAL:
            raise HTTPException(409, f"job is already {j.state}")
        ok = service.store.cancel(job_id)
        now = service._get(job_id)   # the job may have moved on while we were cancelling
        if not ok and now.state == jobs.RUNNING and now.has_result:
            # The result is already stored, so the job will end SUCCEEDED whatever we do: we say cancel_accepted=false and
            # report the real state, settling the orphan first when no runner owns it (a live runner settles it itself).
            service.runner.finish_orphan_result(job_id)
        if ok and service._get(job_id).state == jobs.RUNNING:
            service.runner.finish_orphan_cancel(job_id)
            if service._get(job_id).state == jobs.RUNNING:
                service.ensure_runner()
        return CancelResponse(**_safe(jobs_registry.status_of(j.job_type)), job_id=job_id, cancel_accepted=ok,
                              state=service._get(job_id).state)

    # Runs a finished job again if its type is enabled.
    @router.post("/{job_id}/retry", response_model=JobStatus)
    def retry(job_id: str = job_id_param):
        j = service._get(job_id)
        spec = jobs_registry.CATALOG.get(j.job_type)
        allowed = service._allowed_types()
        if spec is None or j.job_type not in service.store.effective_policy(allowed):
            raise HTTPException(403, "this job type is not enabled on this server")
        if j.state != jobs.FAILED or j.has_result:
            raise HTTPException(409, "only a failed job without a stored result can be retried")
        try:
            body = SubmitRequest(name=j.job_type, params=j.params, inputs=[e["path"] for e in j.inputs],
                                 max_attempts=j.max_attempts, timeout_s=j.timeout_s)
            spec.validate_params(body.params)
        except (KeyError, TypeError, ValueError):
            raise HTTPException(422, "stored job does not satisfy the submission rules") from None
        _check_input_files(service.input_policy, s.input_root, body.inputs)
        try:
            if any(entry["status"] != "match" for entry in mf.verify_inputs(j.inputs, s.input_root)):
                raise HTTPException(409, "input changed since submission")
            accepted = service.store.retry(job_id, allowed_types=allowed, failed_only=True,
                                           expected_attempt_id=j.attempt_id)
        except jobs.JobTypeDisabled as e:
            raise HTTPException(403, str(e)) from None
        except jobs.DatabaseReplacedError:
            raise HTTPException(503, "job database is unavailable") from None
        except (KeyError, OSError, ValueError):
            raise HTTPException(400, "stored job input is invalid or unreadable") from None
        if not accepted:
            raise HTTPException(409, "job is no longer eligible for retry")
        service.ensure_runner()
        return service._status(service._get(job_id), False)


# Builds the jobs router; in read-only mode the write routes are not defined.
def build_router(service: JobService) -> APIRouter:
    s = service.s
    router = APIRouter(prefix="/api/jobs", tags=["jobs"], route_class=_BoundedRoute, lifespan=_lifespan(service),
                       dependencies=[Depends(service.require_snapshot)] if s.read_only else [])
    job_id_param = PathParam(pattern=JOB_ID_PATTERN)
    _add_read_routes(router, service, job_id_param)
    if s.read_only:  # public read-only mode: the write routes are not even defined
        return router
    _add_write_routes(router, service, job_id_param)
    return router


def unavailable_router() -> APIRouter:
    """Mounted instead of the jobs API when the public snapshot does not verify: every /api/jobs request answers a fixed,
    non-leaking 503 (writes get 405 as in the normal read-only mode); the rest of the application is unaffected."""
    router = APIRouter(prefix="/api/jobs", tags=["jobs"])

    # Answers 503 on every jobs path.
    @router.get("", include_in_schema=False)
    @router.get("/{rest:path}", include_in_schema=False)
    def _off(rest: str = ""):
        raise HTTPException(503, "job database is unavailable")
    return router


def router_from_env(env: dict[str, str] | None = None) -> APIRouter | None:
    """None when the operator did not opt in. Raises in public mode unless the read-only switch is also set.
    In public read-only mode a snapshot that does not verify is NOT fatal for the application: the jobs API is replaced by
    unavailable_router() (503) and the reason code goes to the operator log, never to the client. There is no fallback
    to a writable or live database."""
    env = dict(os.environ if env is None else env)
    if not env.get("HIPPARCHUS_JOBS_DB"):
        return None
    settings = JobsSettings.from_env(env)
    if settings.read_only:
        try:
            service = JobService(settings)
        except (FileNotFoundError, jobs.SnapshotUnavailableError, jobs.DatabaseReplacedError, sqlite3.Error,
                RuntimeError) as exc:
            logging.getLogger("hipparchus.jobs").error("public jobs snapshot not mounted: %s",
                                                       getattr(exc, "code", type(exc).__name__))
            return unavailable_router()
        service.startup_recovery(start_runner=False)
        return build_router(service)
    service = JobService(settings)
    service.startup_recovery(start_runner=False)
    return build_router(service)
