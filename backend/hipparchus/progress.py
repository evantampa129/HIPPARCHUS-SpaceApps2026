"""Live progress of a running analysis, read by the page while /analyze is still working.

Pipeline stage: Observe, Verify (progress reporting only; nothing here changes a result).
Inputs : calls from pipeline.analyze with the stage and counts.
Outputs: a small dict per progress id (stage, done, total) served by GET /progress/<id>.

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
STAGES = ("archive", "download", "pairs", "done", "waiting", "unknown")

_LOCK = threading.Lock()
_ENTRIES: dict[str, dict] = {}


def valid_id(pid: str | None) -> bool:
    return bool(pid) and ID_RE.fullmatch(pid) is not None


def _prune(now: float) -> None:
    for k in [k for k, v in _ENTRIES.items() if now - v["_t"] > TTL]:
        del _ENTRIES[k]
    while len(_ENTRIES) > MAX_ENTRIES:
        del _ENTRIES[next(iter(_ENTRIES))]


def update(pid: str, **fields) -> None:
    now = time.monotonic()
    with _LOCK:
        e = _ENTRIES.setdefault(pid, {"stage": "archive", "downloaded": 0, "checked": 0, "n": 0, "pairs_done": 0, "pairs_total": 0})
        e.update(fields)
        e["_t"] = now
        _prune(now)


def read(pid: str) -> dict:
    with _LOCK:
        e = _ENTRIES.get(pid)
        if e is None:
            return {"stage": "unknown", "downloaded": 0, "checked": 0, "n": 0, "pairs_done": 0, "pairs_total": 0}
        return {k: v for k, v in e.items() if not k.startswith("_")}


class Tracker:
    """What pipeline.analyze calls. Counting in `one` runs on several threads, so increments take the lock."""

    def __init__(self, pid: str) -> None:
        self.pid = pid

    def stage(self, name: str, **fields) -> None:
        update(self.pid, stage=name, **fields)

    def bump(self, key: str) -> None:
        with _LOCK:
            e = _ENTRIES.get(self.pid)
            if e is not None:
                e[key] = e.get(key, 0) + 1
                e["_t"] = time.monotonic()
