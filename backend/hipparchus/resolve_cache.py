"""A persistent cache for name resolution, which serves only answers that succeeded.

Pipeline stage: OBSERVE (target name resolution).
Inputs : a service name and a star name; the on-disk cache directory.
Outputs: a cached good answer, or a miss; failures are logged, never served.

Resolving a star name through Sesame is a slow network call whose answer does not change, so a survey
that repeats it for every name wastes most of its time. We keep each good answer on disk and never serve
anything else: a failed, empty or implausible answer is recorded for diagnosis and asked again next time,
so a failure can never turn into "this name has no position".

Layout, one directory per service:
    <key>.json       a good answer (state "ok"), the only file read back as a result
    <key>.fail.json  the last failed attempt (diagnostic only, never served)
    <key>.lock       an empty file used to serialise lookups of one name across processes
The key is the SHA-256 of the service name and the name with runs of spaces collapsed and case folded.
Nothing else is merged: "GD 71" and "GD71", or "WD 1057+719" and "WD 1057-719", are different keys.

The result is the resolver's own dict, unchanged, plus one key "_cache" that says where it came from
(hit or miss, the key, the requested name, when the network answered). scientific_part() removes it, so a
cached and an uncached run can be compared field by field.

Writes go through cache_io.atomic_write, so a reader sees a whole old file or a whole new one. Two threads
or two processes asking for the same name at once make one network call: the second waits on the lock and
then reads the entry the first wrote. A cache that cannot be read or written never changes the answer.
"""

from __future__ import annotations

import hashlib
import json
import math
import threading
from collections.abc import Callable
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from hipparchus.cache_io import atomic_write

try:  # POSIX file locks; without them we still never write a partial file, we only may repeat a request
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

SCHEMA = 1
_THREAD_LOCKS: dict[str, threading.Lock] = {}
_THREAD_LOCKS_GUARD = threading.Lock()


# Normalised form of a name used for cache keys: spaces collapsed and case folded.
def normalise(name: str) -> str:
    # We only collapse spaces and fold case, because merging "GD 71" with "GD71" could serve the wrong star.
    return " ".join(name.split()).casefold()


# Cache key for a resolver service and a name.
def cache_key(service: str, name: str) -> str:
    return hashlib.sha256(f"{service}\n{normalise(name)}".encode()).hexdigest()


# Current UTC time (a separate function so a test can replace it).
def _now() -> datetime:
    return datetime.now(UTC)


def _valid_ok(result) -> str | None:
    """None if this is a usable good answer, else the reason it is not."""
    if not isinstance(result, dict) or result.get("status") != "ok":
        return "status is not ok"
    # We reject an answer without a finite, in-range position, so a bad reply is never cached as a star.
    for k, lo, hi in (("ra", 0.0, 360.0), ("dec", -90.0, 90.0)):
        v = result.get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
            return f"{k} is missing or outside [{lo:g}, {hi:g}]"
    return None


def load(cache_dir: Path, service: str, name: str, max_age_days: float | None = None,
         now: datetime | None = None) -> dict | None:
    """The stored good answer for this name, or None (missing, unreadable, mismatched, implausible or too old)."""
    key = cache_key(service, name)
    try:
        entry = json.loads((cache_dir / f"{key}.json").read_text())
        if entry["schema"] != SCHEMA or entry["key"] != key or entry["state"] != "ok":
            return None
        if normalise(entry["name"]) != normalise(name) or entry["service"] != service:
            return None
        result = entry["result"]
        if _valid_ok(result) is not None:
            return None
        if max_age_days is not None:
            age = ((now or _now()) - datetime.fromisoformat(entry["fetched_utc"])).total_seconds() / 86400
            if age > max_age_days:
                return None
        return result
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


# Fetch time and requested name stored in one cache entry.
def _entry_info(cache_dir: Path, key: str) -> dict:
    try:
        e = json.loads((cache_dir / f"{key}.json").read_text())
        return {"fetched_utc": e["fetched_utc"], "requested_name": e["name"]}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def store(cache_dir: Path, service: str, name: str, result: dict, now: datetime | None = None) -> str:
    """Write a good answer as <key>.json, anything else as <key>.fail.json. Returns the state written."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    key, stamp = cache_key(service, name), (now or _now()).isoformat(timespec="seconds")
    reason = _valid_ok(result)
    entry = {"schema": SCHEMA, "key": key, "service": service, "name": name, "fetched_utc": stamp,
             "state": "ok" if reason is None else "error", "result": result}
    if reason is not None:
        entry["reason"] = reason
    path = cache_dir / (f"{key}.json" if reason is None else f"{key}.fail.json")
    atomic_write(path, (json.dumps(entry, indent=1) + "\n").encode())
    return entry["state"]


@contextmanager
def _single_flight(cache_dir: Path, key: str):
    """One lookup of this key at a time in this process (a lock) and across processes (a file lock)."""
    with _THREAD_LOCKS_GUARD:
        tl = _THREAD_LOCKS.setdefault(f"{cache_dir}:{key}", threading.Lock())
    with tl:
        fh = None
        try:
            if fcntl is not None:
                cache_dir.mkdir(parents=True, exist_ok=True)
                fh = open(cache_dir / f"{key}.lock", "a")
                fcntl.flock(fh, fcntl.LOCK_EX)
        except OSError:
            fh = None  # no lock file possible: we go on, atomic writes still keep every file whole
        try:
            yield
        finally:
            if fh is not None:
                fh.close()


def scientific_part(result: dict) -> dict:
    """The resolver's answer without the cache bookkeeping."""
    return {k: v for k, v in result.items() if k not in ("_cache", "_service")}


def cached_resolve(name: str, fetch: Callable[[str], dict], cache_dir: Path, service: str = "sesame",
                   max_age_days: float | None = None, now: datetime | None = None) -> dict:
    """fetch(name) once per good answer. Returns fetch's dict plus "_cache" (see the module text).

    An answer that says ok but has no usable position is returned as status "invalid_response" and is
    not stored as good. An exception from fetch propagates and nothing is stored.
    """
    key = cache_key(service, name)
    base = {"service": service, "key": key, "requested_name": name}
    hit = load(cache_dir, service, name, max_age_days, now)
    if hit is not None:
        return {**hit, "_cache": {**base, "state": "hit", **_entry_info(cache_dir, key)}}
    with _single_flight(cache_dir, key):
        hit = load(cache_dir, service, name, max_age_days, now)  # another caller may have filled it while we waited
        if hit is not None:
            return {**hit, "_cache": {**base, "state": "hit", **_entry_info(cache_dir, key)}}
        result = fetch(name)
        stamp = (now or _now()).isoformat(timespec="seconds")
        if isinstance(result, dict) and result.get("status") == "ok" and _valid_ok(result) is not None:
            result = {"status": "invalid_response", "reason": _valid_ok(result), "raw_status": "ok"}
        elif not isinstance(result, dict):
            result = {"status": "invalid_response", "reason": f"resolver returned {type(result).__name__}"}
        try:
            state = store(cache_dir, service, name, result, now)
        except OSError as e:  # the cache is unusable: the answer is still correct, we only could not keep it
            state = f"not_stored ({type(e).__name__})"
        return {**result, "_cache": {**base, "state": "miss", "stored_as": state, "fetched_utc": stamp}}
