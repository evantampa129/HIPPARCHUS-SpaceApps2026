"""Live progress of a running analysis, read by the page while /analyze is still working.

Pipeline stage: Observe, Verify (progress reporting only; nothing here changes a result).
Inputs : calls from pipeline.analyze with the stage and counts.
Outputs: a small dict per progress id (stage, done, total) served by GET /progress/<id>.

A request answered from stored results (every cutout of the position is already in the cache: the three presets with their baked cutouts) also says so:
`stored` is true and `message` is "Loading a stored result" followed by only the step that is running now. A live request has `stored` false and
`message` null, so nothing about downloads from the archive is ever said about a stored result.

The page makes up an id, sends it with /analyze and polls /progress/<id>. The registry is in memory, holds at most
MAX_ENTRIES ids and forgets an id TTL seconds after its last update, so it cannot grow without bound.
"""

from __future__ import annotations

import re
import threading
import time

MAX_ENTRIES = 64
TTL = 600.0
ID_RE = re.compile(r"^[0-9a-f]{8,32}$")
# The stages in the order they happen, with the totals each reports.
STAGES = ("archive", "download", "pairs", "done", "waiting", "cancelled", "unknown")

_LOCK = threading.Lock()
_ENTRIES: dict[str, dict] = {}
STORED_MESSAGE = "Loading a stored result"


def _message(e: dict) -> str | None:
    """"Loading a stored result" plus the current step only (never a download or an estimate in minutes); None for a live request or when finished."""
    if not e.get("stored"):
        return None
    stage = e.get("stage")
    if stage == "archive":
        return f"{STORED_MESSAGE}: reading the saved list of exposures."
    if stage == "download":
        n = e.get("n", 0)
        return (f"{STORED_MESSAGE}: reading the saved photos, {e.get('checked', 0)} of {n}." if n else f"{STORED_MESSAGE}: no exposure of this detector covers the position.")
    if stage == "pairs":
        return f"{STORED_MESSAGE}: comparing pairs, {e.get('pairs_done', 0)} of {e.get('pairs_total', 0)}."
    if stage == "waiting":
        return f"{STORED_MESSAGE}: another request for the same position is already running."
    return None


class Cancelled(Exception):
    """Raised inside a running analysis, at the next safe point (after one cutout or one pair is finished), when its owner asked for it to stop."""


def request_cancel(pid: str) -> bool:
    """Ask the running job of this progress id to stop. False when no such job is known."""
    with _LOCK:
        e = _ENTRIES.get(pid)
        if e is None or e.get("stage") in ("done", "cancelled"):
            return False
        e["_cancel"] = True
        e["_t"] = time.monotonic()
        return True


# Raise Cancelled if the owner has asked this job to stop.
def _check(pid: str) -> None:
    with _LOCK:
        e = _ENTRIES.get(pid)
        stop = bool(e and e.get("_cancel"))
    if stop:
        raise Cancelled(pid)


# True when the id matches the allowed pattern.
def valid_id(pid: str | None) -> bool:
    return bool(pid) and ID_RE.fullmatch(pid) is not None


# Drop entries older than the time limit and, if still too many, the oldest ones.
def _prune(now: float) -> None:
    for k in [k for k, v in _ENTRIES.items() if now - v["_t"] > TTL]:
        del _ENTRIES[k]
    while len(_ENTRIES) > MAX_ENTRIES:
        del _ENTRIES[next(iter(_ENTRIES))]


# Merge fields into the progress entry of a job, creating it if needed.
def update(pid: str, **fields) -> None:
    now = time.monotonic()
    with _LOCK:
        e = _ENTRIES.setdefault(pid, {"stage": "archive", "downloaded": 0, "checked": 0, "n": 0, "pairs_done": 0, "pairs_total": 0, "stored": False})
        e.update(fields)
        e["_t"] = now
        _prune(now)


# Public fields of a job's progress entry, or an unknown entry when there is none.
def read(pid: str, pictures_after: int | None = None) -> dict:
    with _LOCK:
        e = _ENTRIES.get(pid)
        if e is None:
            return {"stage": "unknown", "downloaded": 0, "checked": 0, "n": 0, "pairs_done": 0, "pairs_total": 0, "stored": False, "message": None}
        out = {**{k: v for k, v in e.items() if not k.startswith("_")}, "message": _message(e)}
        if pictures_after is not None:       # the older pictures made so far, without the ones the page already has
            out["pictures"] = e.get("_pictures", [])[pictures_after:]
        return out


# Keep one finished picture of a running job, so the page can show it before the whole answer is there.
def add_picture(pid: str, picture: dict) -> None:
    with _LOCK:
        e = _ENTRIES.get(pid)
        if e is not None:
            e["_pictures"] = [*e.get("_pictures", []), picture]


class Tracker:
    """What pipeline.analyze calls. Counting in `one` runs on several threads, so increments take the lock."""

    def __init__(self, pid: str, stored: bool = False) -> None:
        self.pid = pid
        self.stored = stored   # the request is for a preset position whose cutouts are all in the cache (decided by the endpoint from the file names)

    # Move the job to a new stage; a requested stop takes effect here.
    def stage(self, name: str, **fields) -> None:
        if name not in ("done", "cancelled"):
            _check(self.pid)   # a stop asked for by the owner takes effect at the next stage change
        update(self.pid, stage=name, stored=self.stored, **fields)

    # Count one finished unit of work; a requested stop takes effect here.
    def bump(self, key: str) -> None:
        _check(self.pid)   # ...and after each finished cutout or pair; every cache file is written atomically, so a stop leaves none half-written
        with _LOCK:
            e = _ENTRIES.get(self.pid)
            if e is not None:
                e[key] = e.get(key, 0) + 1
                e["_t"] = time.monotonic()
