"""Bounded-live budget (option B of SAFEST_DESIGN.md): a global daily allowance for live archive work.

Pipeline stage: EXPLAIN/serving guard (limits live archive work in the public app).
Inputs : HTTP requests to live analysis, search and explore endpoints; HIPPARCHUS_LIVE_* environment variables.
Outputs: an allow or refuse decision per request and a per-day counter shared by all clients.


Meaningful only with HIPPARCHUS_PUBLIC=1 and HIPPARCHUS_PUBLIC_LIVE=1, and only active when HIPPARCHUS_LIVE_BUDGET=1 (serve.py wires it; nothing changes
otherwise). All clients share one allowance, so a forged X-Forwarded-For cannot multiply it.

Environment (all optional; an unreadable or negative number means 0 = refuse, never "unlimited"):
  HIPPARCHUS_LIVE_BUDGET=1                       switch
  HIPPARCHUS_LIVE_MAX_ANALYSES_PER_DAY   (60)    live /analyze requests per UTC day, all clients
  HIPPARCHUS_LIVE_MAX_SEARCHES_PER_DAY   (100)   live /observations requests per UTC day
  HIPPARCHUS_LIVE_MAX_DOWNLOAD_MB_PER_DAY (1024) cutout bytes downloaded per UTC day
  HIPPARCHUS_LIVE_MAX_EXPLORE_FETCHES_PER_DAY (2000) outbound GETs of /explore/resolve and /explore/hips (CDS Sesame, HiPS probes) per UTC day
  HIPPARCHUS_LIVE_ANALYSIS_LIMIT         (8)     epochs per live analysis of a non-preset position (explicit larger `limit` -> 422)
  HIPPARCHUS_LIVE_BUDGET_FILE            (<runtime dir>/live_budget.json) counters, JSON, atomic writes, flock

Bytes are RESERVED before a download (the worst case, cutouts.MAX_BYTES = 20 MiB, is added to the counter, refused when it would pass the cap) and
RECONCILED afterwards (the unused part is returned, whatever happened: success, error, cancellation): the counter can therefore never exceed the cap, bytes
that were never received are never charged, and a process that dies mid-download leaves at most 20 MiB charged (conservative). Consequence: the last
20 MiB below the cap cannot be used by a download.

Rules: preset targets (the stored ones) are never charged for an analysis or a search, and are served from stored cutouts without a download; a cutout
that has to be downloaded is charged in bytes whatever the request. A missing state file is a fresh day; a corrupt, truncated, unreadable or unwritable one
REFUSES all live work (it never grants a fresh budget); the operator repairs or removes the file. Counters reset at UTC midnight; a state dated in the
future keeps its counters. Several threads, workers or processes may share one file: every change is a read-modify-write under flock.
"""

from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from hipparchus.cache_io import atomic_write

try:  # POSIX only; on other systems the in-process lock still serialises one process
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_FIELDS = ("analyses", "searches", "bytes")
_OPTIONAL = ("fetches",)       # added later: a file without it is still valid and counts as 0


class BudgetStateError(RuntimeError):
    """The state file is corrupt or cannot be read or written: live access must be refused."""


class BudgetExhausted(RuntimeError):
    """Raised inside a download when the budget forbids it; the pipeline reports it per epoch."""


# Answer of a budget check: allowed or not, the message to show, and when to retry.
@dataclass(frozen=True)
class Decision:
    ok: bool
    message: str = ""
    retry_after: int = 0
    day: str = ""                # reserve_bytes: the UTC day the reservation belongs to


# Reads a non-negative integer limit from the environment, with a default.
def _limit(env, name: str, default: int) -> int:
    raw = env.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return max(0, int(raw.strip()))
    except ValueError:
        return 0  # fail closed on a typo


# Daily budget of live requests and downloads, kept in a file so it survives restarts and is shared by workers.
class LiveBudget:
    # Sets the daily limits and the clock.
    def __init__(self, path: Path, *, max_analyses: int = 20, max_searches: int = 100, max_bytes: int = 1024 * 1024**2,
                 live_limit: int = 8, max_fetches: int = 2000, clock=time.time):
        self.path = Path(path)
        self.max_analyses, self.max_searches, self.max_bytes = max_analyses, max_searches, max_bytes
        self.live_limit, self.max_fetches = live_limit, max_fetches
        self.clock = clock                       # injectable: seconds since the epoch (UTC)
        self._lock = threading.Lock()

    # Builds the budget from environment variables.
    @classmethod
    def from_env(cls, env, default_dir: Path) -> LiveBudget:
        return cls(Path(env.get("HIPPARCHUS_LIVE_BUDGET_FILE") or Path(default_dir) / "live_budget.json"),
                   max_analyses=_limit(env, "HIPPARCHUS_LIVE_MAX_ANALYSES_PER_DAY", 60),
                   max_searches=_limit(env, "HIPPARCHUS_LIVE_MAX_SEARCHES_PER_DAY", 100),
                   max_bytes=_limit(env, "HIPPARCHUS_LIVE_MAX_DOWNLOAD_MB_PER_DAY", 1024) * 1024**2,
                   live_limit=max(2, _limit(env, "HIPPARCHUS_LIVE_ANALYSIS_LIMIT", 8)),
                   max_fetches=_limit(env, "HIPPARCHUS_LIVE_MAX_EXPLORE_FETCHES_PER_DAY", 2000))

    # -- time ---------------------------------------------------------------
    def _today(self) -> str:
        return datetime.fromtimestamp(self.clock(), tz=UTC).strftime("%Y-%m-%d")

    # Seconds until the next UTC midnight, when the budget resets.
    def seconds_to_reset(self) -> int:
        now = datetime.fromtimestamp(self.clock(), tz=UTC)
        nxt = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return max(1, int((nxt - now).total_seconds()) + 1)

    # -- state --------------------------------------------------------------
    def _read(self) -> dict:
        try:
            raw = self.path.read_text()
        except FileNotFoundError:
            return {"version": 1, "day": self._today(), **{f: 0 for f in _FIELDS + _OPTIONAL}}
        except OSError as e:
            raise BudgetStateError(f"budget state unreadable ({type(e).__name__})") from None
        try:
            # We validate the whole state before trusting it: a malformed file must refuse live work, never grant a fresh budget.
            st = json.loads(raw)
            if (not isinstance(st, dict) or st.get("version") != 1 or not isinstance(st.get("day"), str) or not _DAY.match(st["day"])
                    or any(type(st.get(f)) is not int or st[f] < 0 for f in _FIELDS)
                    or any(f in st and (type(st[f]) is not int or st[f] < 0) for f in _OPTIONAL)):
                raise ValueError
            for f in _OPTIONAL:
                st.setdefault(f, 0)
            datetime.strptime(st["day"], "%Y-%m-%d")
        except ValueError:
            raise BudgetStateError("budget state corrupt") from None
        # We reset the counters only when the stored day is in the past, so that a clock stepping backwards cannot refill the budget.
        if self._today() > st["day"]:                       # a state dated in the future is kept as is (conservative against clock steps back)
            st = {"version": 1, "day": self._today(), **{f: 0 for f in _FIELDS + _OPTIONAL}}
        return st

    def _update(self, fn):
        """Read-modify-write under the thread lock and an flock; raises BudgetStateError on any state problem."""
        with self._lock:
            lockfile = None
            try:
                # We take the file lock before reading so that concurrent workers cannot lose each other's updates.
                self.path.parent.mkdir(parents=True, exist_ok=True)
                if fcntl is not None:
                    lockfile = open(str(self.path) + ".lock", "a")
                    fcntl.flock(lockfile, fcntl.LOCK_EX)
                st = self._read()
                result = fn(st)
                # We write the state back only when the callback changed it, which avoids needless disk writes.
                if st.pop("_dirty", False):
                    atomic_write(self.path, json.dumps(st).encode())
                return result
            except OSError as e:
                raise BudgetStateError(f"budget state unwritable ({type(e).__name__})") from None
            finally:
                if lockfile is not None:
                    lockfile.close()

    # Refusal used when the budget file cannot be read or written.
    def _refuse_state(self, e: BudgetStateError) -> Decision:
        return Decision(False, "Live analysis is paused: the server's daily budget state is unavailable. Stored targets remain available.", 3600)

    # Refusal used when a daily limit is used up.
    def _exhausted(self, what: str) -> Decision:
        return Decision(False, f"The daily live {what} budget of this public server is used up. Live access resumes at 00:00 UTC; "
                               "stored targets remain available.", self.seconds_to_reset())

    # -- operations -----------------------------------------------------------
    def reserve(self, kind: str) -> Decision:
        """Charge one live 'analyses' or 'searches' request atomically; refuse when exhausted."""
        cap = {"analyses": self.max_analyses, "searches": self.max_searches, "fetches": self.max_fetches}[kind]
        what = {"analyses": "analysis", "searches": "search", "fetches": "name-resolution and sky-layer lookup"}[kind]

        # Counts one request of this kind, or refuses it when the limit is reached.
        def fn(st):
            if kind == "analyses" and st["bytes"] >= self.max_bytes:
                return self._exhausted("download")
            if st[kind] >= cap:
                return self._exhausted(what)
            st[kind] += 1
            st["_dirty"] = True
            return Decision(True)
        try:
            return self._update(fn)
        except BudgetStateError as e:
            return self._refuse_state(e)

    # Refuses when the byte limit of the day is already used.
    def check_bytes(self) -> Decision:
        try:
            return self._update(lambda st: self._exhausted("download") if st["bytes"] >= self.max_bytes else Decision(True))
        except BudgetStateError as e:
            return self._refuse_state(e)

    def reserve_bytes(self, n: int) -> Decision:
        """Add the worst case `n` to today's byte counter, or refuse when that would pass the cap. Pair with settle_bytes()."""
        # Adds the reserved bytes to today's count, or refuses when they would go over the limit.
        def fn(st):
            if st["bytes"] + n > self.max_bytes:
                return self._exhausted("download")
            st["bytes"] += n
            st["_dirty"] = True
            return Decision(True, day=st["day"])
        try:
            return self._update(fn)
        except BudgetStateError as e:
            return self._refuse_state(e)

    def settle_bytes(self, day: str, reserved: int, actual: int) -> None:
        """Return the part of a reservation that was not used. A reservation of an earlier UTC day is left alone (that day's counter is gone)."""
        refund = reserved - min(actual, reserved)
        if refund <= 0:
            return

        # Takes the unused bytes of a reservation back off today's count.
        def fn(st):
            if st["day"] == day:
                st["bytes"] = max(0, st["bytes"] - refund)
                st["_dirty"] = True
        try:
            self._update(fn)
        except BudgetStateError:
            pass  # stays charged: the conservative direction

    # Adds bytes that were actually downloaded to today's count.
    def add_bytes(self, n: int) -> None:
        if n <= 0:
            return

        # Adds the bytes to today's count.
        def fn(st):
            st["bytes"] += int(n)
            st["_dirty"] = True
        try:
            self._update(fn)
        except BudgetStateError:
            pass  # the next check_bytes() fails the same way; a failed write never grants budget

    def has_allowance(self) -> bool:
        """True only when the state is readable and nothing is used up: gates live archive listings of the (uncharged) stored targets."""
        try:
            return self._update(lambda st: st["analyses"] < self.max_analyses and st["searches"] < self.max_searches and st["bytes"] < self.max_bytes
                            and st["fetches"] < self.max_fetches)
        except BudgetStateError:
            return False

    # Copy of today's counters.
    def snapshot(self) -> dict:
        return self._update(lambda st: dict(st))


class DownloadGate:
    """The object cutouts.py calls around every real download. A stored target's cutout is downloaded only while the whole budget has allowance
    (same rule as listing_gate); any other position was charged at admission and is limited by the byte budget."""

    # Sets the budget and the positions of the stored targets.
    def __init__(self, budget: LiveBudget, presets=()):
        self.budget = budget
        self.stored = {(float(a), float(b)) for a, b, _ in presets}

    # Refuses a download when the budget is used up; stored targets are allowed only while the whole budget has room.
    def before_download(self, ra=None, dec=None) -> None:
        if ra is not None and (float(ra), float(dec)) in self.stored:
            if not self.budget.has_allowance():
                raise BudgetExhausted("Live downloads are paused for the stored targets: the daily budget is used up or its state is unavailable.")
            return
        d = self.budget.check_bytes()
        if not d.ok:
            raise BudgetExhausted(d.message)

    # Adds the size of a finished download to the budget.
    def record(self, n: int) -> None:
        self.budget.add_bytes(n)

    def reserve(self, ra, dec, n: int):
        """Reserve `n` bytes for one download; returns a token for settle(). Raises BudgetExhausted (no connection may then be made)."""
        if (float(ra), float(dec)) in self.stored and not self.budget.has_allowance():
            raise BudgetExhausted("Live downloads are paused for the stored targets: the daily budget is used up or its state is unavailable.")
        d = self.budget.reserve_bytes(n)
        if not d.ok:
            raise BudgetExhausted(d.message)
        return (d.day, n)

    # Gives back the part of the reservation that the download did not use.
    def settle(self, token, actual: int) -> None:
        self.budget.settle_bytes(token[0], token[1], actual)


def listing_gate(budget: LiveBudget, presets):
    """archive.LISTING_GATE: positions that were charged at admission always query; a stored target queries only while the budget has allowance."""
    stored = {(float(a), float(b)) for a, b, _ in presets}

    # True for a charged position, or for a stored target while the budget has room.
    def gate(ra: float, dec: float) -> bool:
        return (float(ra), float(dec)) not in stored or budget.has_allowance()
    return gate


def fetch_gate(budget: LiveBudget):
    """api_explore.FETCH_GATE: one unit per real outbound GET of /explore/resolve and /explore/hips. Returns None (allowed) or the refusal message."""
    # Charges one outbound request; returns None to allow it or the refusal message.
    def gate():
        d = budget.reserve("fetches")
        return None if d.ok else d.message
    return gate
