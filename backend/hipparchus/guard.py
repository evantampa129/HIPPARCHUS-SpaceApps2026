"""Limits for running the demo on a public, no-login host.

Pipeline stage: EXPLAIN (protection of the public demo).
Inputs : the client address and the requested route.
Outputs: pass-through, or a 429/503 refusal when limits are exceeded.

Off by default: serve.py only adds this when HIPPARCHUS_PUBLIC=1, so local use
and the tests behave exactly as before. On a free host the danger is not data
leaks (everything here is public SPHEREx data and every route is a GET) but one
visitor, or a bot, using up the CPU, the disk or our share of IRSA. So:

- per-IP sliding-window rate limits, stricter for the slow routes;
- a global cap on analyses / archive searches running at once (no queue: a
  full server answers 503 at once instead of piling up threads);
- a time limit per slow request; the work keeps running and its result is
  cached, so retrying later is instant;
- strict checks of the query parameters before anything reaches the archive,
  and a cap on how many epochs one analysis may download;
- a size cap on the cutout cache with least-recently-used eviction, and a cap
  on finished analyses kept in memory;
- GET/HEAD only (but a visitor may stop their own run, and classroom mode may start a class and count an answer, neither with a request body
  that is read), and cross-origin reads only from listed origins.

It is plain ASGI (not BaseHTTPMiddleware) so a timed-out request can answer
504 while the real work finishes in the background and still holds its slot.
"""

from __future__ import annotations

import asyncio
import hmac
import ipaddress
import json
import math
import os
import re
import stat
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

from hipparchus import fov as fovmod
from hipparchus import progress as progressmod
from hipparchus.quality import WAVELENGTH_SOURCES


# Reads a yes/no setting from the environment, and refuses a value that is neither.
def environment_flag(env, name: str) -> bool:
    value = env.get(name, "").strip().lower()
    if value in ("1", "true", "yes", "on"):
        return True
    if value in ("", "0", "false", "no", "off"):
        return False
    raise RuntimeError(f"invalid boolean setting for {name}")


MAX_FORWARDED_BYTES = 4096
# Who may embed the app in a frame: itself, the Hugging Face Space page and its *.hf.space host. X-Frame-Options is not sent (it cannot name two sites).
FRAME_ANCESTORS = ("'self'", "https://huggingface.co", "https://*.hf.space")
FRAME_ANCESTORS_POLICY = "frame-ancestors " + " ".join(FRAME_ANCESTORS)


def _parse_ip(text: str):
    """An IP address from one X-Forwarded-For entry (also 'a.b.c.d:port' and '[v6]:port'), or None. IPv4-mapped IPv6 becomes IPv4; a zone id is dropped."""
    text = text.strip()
    if text.startswith("["):
        end = text.find("]")
        host = text[1:end] if end > 0 else ""
    elif text.count(":") == 1 and "." in text:
        host = text.split(":")[0]
    else:
        host = text
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv6Address):
        ip = ip.ipv4_mapped or ipaddress.IPv6Address(int(ip))
    return ip


def forwarded_address(headers, peer, hops: int) -> str:
    """The client address, given how many trusted proxies sit in front of us. Shared by the public guard and the operator authentication.

    With hops = 0 the header is ignored and the socket peer is the client. With hops = n > 0 we read the n-th entry FROM THE RIGHT of the combined
    X-Forwarded-For: each trusted proxy appends the address it saw, so everything further left was written by the client and could be forged. We
    fail to the socket peer, never to a client-written value, when the chain does not look like n trusted proxies produced it:
      * several X-Forwarded-For header lines are one list (RFC 9110, 5.3), so we join them; the first line alone could be a forged one while the
        proxy's own entry sits in a later line;
      * fewer than n entries means the request did not pass through all n proxies (for instance a direct connection): the peer is the client;
      * an entry that is not an IP address cannot have been written by a proxy: the peer is the client.
    The result is the canonical text of the address (reported in the audit log as such)."""
    peer_text = str(peer[0]) if peer else "unknown"
    peer_ip = _parse_ip(peer_text)
    peer_addr = str(peer_ip) if peer_ip is not None else peer_text
    if not hops:
        return peer_addr
    lines = [v for k, v in headers if k == b"x-forwarded-for"]
    if sum(map(len, lines)) > MAX_FORWARDED_BYTES:        # no proxy chain writes this much; splitting millions of entries would be a cost the client chooses
        return peer_addr
    entries = [e.strip() for v in lines for e in v.decode("latin-1").split(",") if e.strip()]
    if len(entries) < hops:
        return peer_addr
    ip = _parse_ip(entries[-hops])
    return str(ip) if ip is not None else peer_addr


def rate_key(address: str) -> str:
    """The key under which limits are counted: an IPv4 address as is, an IPv6 address as its /64 (one subscriber holds a whole /64 and could
    otherwise rotate through 2**64 addresses to get a fresh quota each time)."""
    ip = _parse_ip(address)
    if isinstance(ip, ipaddress.IPv6Address):
        return str(ipaddress.ip_network((ip, 64), strict=False))
    return address


SLOW_ROUTES = {"/api/analyze": "analyze", "/api/observations": "search", "/api/sky/frames": "analyze", "/api/sky/wise": "analyze"}
CANCEL_PATH_RE = re.compile(r"/api/cancel/[0-9a-fA-F]{8,32}")
CLASS_NEW_PATH = "/api/class"                                                  # classroom mode: start a class
CLASS_ANSWER_PATH_RE = re.compile(r"/api/class/[A-HJ-NP-Z2-9]{6}/answer")      # classroom mode: count one answer
DETECTOR_RE = re.compile(r"^SPHEREx-D[1-6]$")
ALLOWED_PARAMS = {"analyze": {"ra", "dec", "detector", "limit", "wavelength_source", "fov_arcmin", "progress_id"}, "search": {"ra", "dec", "fov_arcmin"},
                  "wise": {"ra", "dec", "fov_arcmin", "progress_id"}}


# Reads an integer setting, with a default for a bad value.
def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


# Reads a rate such as "12/3600" as (requests, seconds), with a default for a bad value.
def _rate(spec: str, default: tuple[int, int]) -> tuple[int, int]:
    # "12/3600" = at most 12 requests in any 3600 s window.
    try:
        n, w = spec.split("/")
        return max(1, int(n)), max(1, int(w))
    except (ValueError, AttributeError):
        return default


# Limits and switches of the public guard, with defaults suited to a small server.
@dataclass
class Settings:
    rates: dict[str, tuple[int, int]] = field(default_factory=lambda: {
        "analyze": (10, 3600), "search": (30, 600), "other": (600, 60), "class_new": (20, 3600)})
    max_analyses: int = 2          # free CPU Spaces have 2 vCPU / 16 GB
    max_searches: int = 4
    analyze_timeout_s: float = 420.0
    search_timeout_s: float = 240.0
    max_epochs: int = 60           # about one detector's full SPHEREx history at most positions
    cache_max_bytes: int = 3 * 1024**3
    max_manifests: int = 500
    max_results: int = 12          # finished analyses kept in memory for their images
    max_query_len: int = 256
    max_header_bytes: int = 16384  # all request header lines together; larger -> 431 (the server in front of us has no reliable limit of its own)
    trusted_proxy_hops: int = 1    # 0: ignore X-Forwarded-For
    cors_origins: tuple[str, ...] = ()

    # Builds the settings from environment variables.
    @classmethod
    def from_env(cls) -> Settings:
        s = cls()
        s.rates = {
            "analyze": _rate(os.environ.get("HIPPARCHUS_RATE_ANALYZE", ""), s.rates["analyze"]),
            "search": _rate(os.environ.get("HIPPARCHUS_RATE_SEARCH", ""), s.rates["search"]),
            "other": _rate(os.environ.get("HIPPARCHUS_RATE_OTHER", ""), s.rates["other"]),
            "class_new": _rate(os.environ.get("HIPPARCHUS_RATE_CLASS_NEW", ""), s.rates["class_new"]),
        }
        s.max_analyses = max(1, _env_int("HIPPARCHUS_MAX_ANALYSES", s.max_analyses))
        s.max_searches = max(1, _env_int("HIPPARCHUS_MAX_SEARCHES", s.max_searches))
        s.analyze_timeout_s = _env_int("HIPPARCHUS_ANALYZE_TIMEOUT_S", int(s.analyze_timeout_s))
        s.search_timeout_s = _env_int("HIPPARCHUS_SEARCH_TIMEOUT_S", int(s.search_timeout_s))
        s.max_epochs = max(2, _env_int("HIPPARCHUS_MAX_EPOCHS", s.max_epochs))
        s.cache_max_bytes = _env_int("HIPPARCHUS_CACHE_MAX_MB", s.cache_max_bytes // 1024**2) * 1024**2
        s.max_manifests = _env_int("HIPPARCHUS_MAX_MANIFESTS", s.max_manifests)
        s.max_results = max(1, _env_int("HIPPARCHUS_MAX_RESULTS", s.max_results))
        s.max_header_bytes = max(1024, _env_int("HIPPARCHUS_MAX_HEADER_BYTES", s.max_header_bytes))
        s.trusted_proxy_hops = max(0, _env_int("HIPPARCHUS_TRUSTED_PROXY_HOPS", s.trusted_proxy_hops))
        s.cors_origins = tuple(o.strip() for o in os.environ.get("HIPPARCHUS_CORS_ORIGINS", "").split(",")
                               if o.strip())
        return s


class RateLimiter:
    """Sliding window per (client, bucket). In memory: one process, one replica."""

    # Sets the rates and the clock.
    def __init__(self, rates: dict[str, tuple[int, int]], clock=time.monotonic):
        self.rates = rates
        self.clock = clock
        self.hits: dict[tuple[str, str], deque] = {}
        self._last_scan = float("-inf")

    def check(self, client: str, bucket: str) -> float:
        """Record a hit and return 0, or return the seconds to wait if over the limit."""
        n, window = self.rates[bucket]
        now = self.clock()
        q = self.hits.setdefault((client, bucket), deque())
        while q and q[0] <= now - window:
            q.popleft()
        if len(q) >= n:
            return max(1.0, q[0] + window - now)
        q.append(now)
        self._forget_idle(now)
        return 0.0

    MAX_KEYS = 20000

    def _forget_idle(self, now: float) -> None:
        """We bound the table. Above MAX_KEYS we scan (at most once per second, so the scan cannot become a CPU cost per request) and drop idle keys;
        above twice the cap we scan at once and, if live keys alone are too many (an attacker rotating through addresses), drop the oldest ones too.
        A scan then frees at least MAX_KEYS entries, so the cost per request stays constant on average."""
        n = len(self.hits)
        if n <= self.MAX_KEYS or (n <= 2 * self.MAX_KEYS and now - self._last_scan < 1.0):
            return
        self._scan(now)

    # Drops windows that have expired and keeps the table under its size cap.
    def _scan(self, now: float) -> None:
        self._last_scan = now
        for k in [k for k, v in self.hits.items() if not v or v[-1] <= now - self.rates[k[1]][1]]:
            del self.hits[k]
        for k in list(self.hits)[:max(0, len(self.hits) - self.MAX_KEYS)]:     # dicts keep insertion order: the first keys are the oldest
            del self.hits[k]


def validate_query(kind: str, query: str, max_epochs: int) -> tuple[str | None, str]:
    """Check the parameters of a slow route. Returns (error, query to forward)."""
    try:
        pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=bool(query))
    except ValueError:
        return "Malformed query string.", query
    params: dict[str, str] = {}
    for k, v in pairs:
        if k not in ALLOWED_PARAMS[kind]:
            return f"Unknown parameter '{k}'.", query
        if k in params:
            return f"Parameter '{k}' given twice.", query
        params[k] = v
    for k in ("ra", "dec"):
        if k not in params:
            return f"Missing parameter '{k}'.", query
        try:
            x = float(params[k])
        except ValueError:
            return f"'{k}' must be a number in degrees.", query
        if not math.isfinite(x):
            return f"'{k}' must be a finite number.", query
        if k == "ra" and not 0 <= x < 360:
            return "'ra' must be in [0, 360) degrees.", query
        if k == "dec" and not -90 <= x <= 90:
            return "'dec' must be in [-90, 90] degrees.", query
    if "progress_id" in params and not progressmod.valid_id(params["progress_id"]):
        return "'progress_id' must be 8 to 32 hexadecimal digits.", query
    if "fov_arcmin" in params:
        try:
            fovmod.parse_fov(params["fov_arcmin"])
        except fovmod.FovError as e:
            return str(e), query
    if kind == "analyze":
        if not DETECTOR_RE.match(params.get("detector", "")):
            return "'detector' must be one of SPHEREx-D1 ... SPHEREx-D6.", query
        if "wavelength_source" in params and params["wavelength_source"] not in WAVELENGTH_SOURCES:
            return "'wavelength_source' must be wcs, wcs_nosip, or cwave.", query
        if "limit" in params:
            try:
                lim = int(params["limit"])
            except ValueError:
                return "'limit' must be an integer.", query
            if not 2 <= lim <= max_epochs:
                return f"'limit' must be between 2 and {max_epochs} on this public server.", query
        else:
            # The page asks for every epoch; we cap that here so one request
            # cannot download thousands of cutouts at a deep-field position.
            params["limit"] = str(max_epochs)
    return None, urlencode(params)


ORPHAN_TEMP_AGE_S = 3600.0


def _sweep_orphan_temp_files(directory: Path, max_age_s: float = ORPHAN_TEMP_AGE_S, now: float | None = None) -> int:
    """Remove `.<name>.<random>.tmp` files that cache_io.atomic_write leaves behind when a process is killed between writing and renaming.
    Only old ones: a young one may belong to a write in progress in another thread or worker."""
    now = time.time() if now is None else now
    removed = 0
    for p in directory.glob(".*.tmp"):
        try:
            st = p.lstat()
            if stat.S_ISREG(st.st_mode) and now - st.st_mtime > max_age_s:
                p.unlink()
                removed += 1
        except FileNotFoundError:
            continue
    return removed


def prune_cache(cache_dir: Path, max_bytes: int, protected=frozenset()) -> int:
    """Delete least-recently-used cutouts (FITS + its JSON) until under 80 % of the cap.

    We only touch top-level cutout files and the WISE ones under wise/; calibration/ and sia/ stay. `protected` are file names (e.g. the preset targets' cutouts) that are never
    deleted; they still count towards the size.
    Returns the number of cutouts removed.
    """
    if max_bytes <= 0 or not cache_dir.is_dir():
        return 0
    _sweep_orphan_temp_files(cache_dir)
    _sweep_orphan_temp_files(cache_dir / "wise")
    items = []
    total = 0
    for p in [*cache_dir.glob("*.fits"), *cache_dir.glob("wise/*.fits")]:
        try:
            st = p.lstat()                    # never follow a link: a planted symlink must not inflate the size or make us stat outside the cache
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(st.st_mode):
            continue
        items.append((max(st.st_atime, st.st_mtime), st.st_size, p))
        total += st.st_size
    if total <= max_bytes:
        return 0
    removed = 0
    for _, size, p in sorted(items):
        if total <= 0.8 * max_bytes:
            break
        if p.name in protected:
            continue
        for f in (p, p.with_suffix(".json")):
            try:
                f.unlink()
            except FileNotFoundError:
                pass
        total -= size
        removed += 1
    return removed


def prune_manifests(manifest_dir: Path, keep: int, protected: set[str]) -> int:
    """Keep at most `keep` saved archive listings; the preset targets' are never deleted."""
    if keep <= 0 or not manifest_dir.is_dir():
        return 0
    found = []
    for p in manifest_dir.glob("obs_*.json"):
        if p.name in protected:
            continue
        try:
            found.append((p.lstat().st_mtime, p))       # another worker may delete a listing between glob and stat
        except FileNotFoundError:
            continue
    files = [p for _, p in sorted(found)]
    extra = len(files) + len(protected) - keep
    for p in files[:max(0, extra)]:
        p.unlink(missing_ok=True)
    return max(0, extra)



class AggregateStats:
    """Aggregate counters for /stats: requests per UTC day by route group and by status class, nothing else.
    It never sees a client address, a query string, a target name or a header; there is no per-request record, so none can be exported."""
    GROUPS = ("analyze", "search", "page", "other")
    KEEP_DAYS = 30

    # Starts empty counters for today.
    def __init__(self, now=None):
        self._now = now or (lambda: __import__("datetime").datetime.now(__import__("datetime").timezone.utc))
        self.started = self._now().date().isoformat()
        self.days: dict[str, dict[str, int]] = {}

    # Counts one response for its route group and status class, and forgets old days.
    def record(self, group: str, status: int) -> None:
        day = self._now().date().isoformat()
        row = self.days.setdefault(day, {})
        key = f"{group if group in self.GROUPS else 'other'}_{status // 100}xx"
        row[key] = row.get(key, 0) + 1
        for old in sorted(self.days)[:-self.KEEP_DAYS]:
            del self.days[old]

    # The counters as a JSON-ready report.
    def report(self) -> dict:
        return {"counting_since": self.started, "unit": "requests per UTC day, by route group and status class",
                "days": self.days,
                "privacy": "Aggregate counters only, kept in memory and reset at restart. No address, query, target name or header is read or stored."}


# ASGI wrapper that limits rates and concurrency, blocks unsafe paths and adds safe headers for a public server.
class PublicGuard:
    # Sets the app to wrap and the folders and limits the guard protects.
    def __init__(self, app, settings: Settings | None = None, *, cache_dir: Path | None = None,
                 manifest_dir: Path | None = None, protected_manifests: set[str] | None = None,
                 results: dict | None = None, results_lock=None, clock=time.monotonic,
                 budget=None, presets=(), protected_cutouts=frozenset(), stored_only: bool = False):
        self.app = app
        self.s = settings or Settings.from_env()
        self.limiter = RateLimiter(self.s.rates, clock)
        self.cache_dir = cache_dir
        self.manifest_dir = manifest_dir
        self.protected = protected_manifests or set()
        self.results = results
        self.results_lock = results_lock
        # Bounded-live budget (hipparchus/budget.py): None = off (default). presets = (ra, dec, detector) of the stored targets: never charged.
        self.budget = budget
        # Stored-only server (archive.PUBLIC_STORED_ONLY): it can run no live analysis, so a request for a position that is not stored is answered with a refusal that
        # costs nothing. It must not use up the visitor's allowance of live analyses either (that allowance does not exist here).
        self.stored_only = stored_only
        self.presets = [(float(a), float(b), d) for a, b, d in presets]
        self.protected_cutouts = protected_cutouts        # a set of cutout file names, or a callable returning one (evaluated when pruning)
        self.active = {"analyze": 0, "search": 0}
        self.stats = AggregateStats()
        self.active_by_client: dict[str, int] = {}
        self._salt = os.urandom(16)
        self.caps = {"analyze": self.s.max_analyses, "search": self.s.max_searches}
        self.timeouts = {"analyze": self.s.analyze_timeout_s, "search": self.s.search_timeout_s}

    # -- helpers ----------------------------------------------------------
    def client_ip(self, scope) -> str:
        """The address of the client: from forwarded_address(), aggregated by rate_key(). It is used only to make client_key(); it is never stored."""
        return rate_key(forwarded_address(scope.get("headers", []), scope.get("client"), self.s.trusted_proxy_hops))

    def client_key(self, scope) -> str:
        """What the limits count by: a salted hash of the client address. The salt is random, made when the process starts and kept only in memory, so the
        stored key cannot be turned back into an address (not even by trying all IPv4 addresses without the salt), and it changes at every restart."""
        return hmac.new(self._salt, self.client_ip(scope).encode(), "sha256").hexdigest()[:24]

    # Sends a small JSON error with an optional machine-readable code.
    @staticmethod
    async def _send_json(send, status: int, detail: str, extra: list | None = None, code: str | None = None):
        # `code` (hipparchus.errors) is the stable, machine-readable cause; `detail` stays the sentence it always was.
        body = json.dumps({"detail": detail, **({"code": code} if code else {})}).encode()
        headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
                   (b"cache-control", b"no-store")] + (extra or [])
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})

    # Wraps send so responses get safety headers and only allowed origins get CORS headers.
    def _wrap_send(self, send, scope):
        origin = next((v.decode("latin-1") for k, v in scope.get("headers", []) if k == b"origin"), None)
        allowed = origin in self.s.cors_origins

        # Adds the headers to the start of each response.
        async def wrapped(msg):
            if msg["type"] == "http.response.start":
                headers = [(k, v) for k, v in msg.get("headers", [])
                           if allowed or not k.lower().startswith(b"access-control-")]
                headers += [(b"x-content-type-options", b"nosniff"),
                            (b"referrer-policy", b"no-referrer"),
                            (b"content-security-policy", FRAME_ANCESTORS_POLICY.encode())]
                msg = {**msg, "headers": headers}
            await send(msg)
        return wrapped

    # Releases the slot of a finished slow request and trims old results.
    def _after_slow(self, kind: str, client: str):
        self.active[kind] -= 1
        self.active_by_client[client] -= 1
        if not self.active_by_client[client]:
            del self.active_by_client[client]
        self._trim_results()
        # We only delete cutouts when no analysis could be reading them right now.
        # This runs on the event loop thread, so no analysis can start meanwhile.
        if not self.active["analyze"] and self.cache_dir is not None:
            try:
                protected = self.protected_cutouts() if callable(self.protected_cutouts) else self.protected_cutouts
            except Exception:  # a failing lookup must never turn into deleting protected files: skip pruning this time
                protected = None
            if protected is not None:
                prune_cache(self.cache_dir, self.s.cache_max_bytes, protected)
        if kind == "search" and self.manifest_dir is not None:
            prune_manifests(self.manifest_dir, self.s.max_manifests, self.protected)

    # Evicts the oldest stored results beyond the cap, under the lock.
    def _trim_results(self):
        if self.results is None:
            return
        lock = self.results_lock
        if lock:
            lock.acquire()
        try:
            while len(self.results) > self.s.max_results:
                self.results.pop(next(iter(self.results)))  # oldest first (insertion order)
        finally:
            if lock:
                lock.release()

    # True if the request asks for the position of a preset target.
    def _is_preset(self, kind: str, query: str) -> bool:
        p = dict(parse_qsl(query))
        try:
            ra, dec = float(p["ra"]), float(p["dec"])
        except (KeyError, ValueError):
            return False
        # A non-default field of view of an analysis is never "the stored analysis": it needs a download, so it is charged and limited like any live request.
        if kind == "analyze" and "fov_arcmin" in p:
            try:
                if not fovmod.parse_fov(p["fov_arcmin"]).is_default:
                    return False
            except fovmod.FovError:
                return False
        return any(ra == a and dec == b and (kind == "search" or p.get("detector") == d) for a, b, d in self.presets)

    # True if the analysis for this query is already cached, so it costs no new work.
    @staticmethod
    def _result_cached(query: str) -> bool:
        try:
            from hipparchus import api
            return api.result_is_cached(query)
        except Exception:  # the check only ever saves a visitor a count; on any doubt the request is counted
            return False

    # True if this exact film is already rendered and in memory.
    @staticmethod
    def _film_cached(query: str) -> bool:
        try:
            from hipparchus import api_sky
            return api_sky.film_is_cached(query)
        except Exception:  # on any doubt the request is counted
            return False

    # True if the WISE pictures of this position are already kept.
    @staticmethod
    def _history_kept(query: str) -> bool:
        try:
            from hipparchus import api_sky
            return api_sky.history_is_cached(query)
        except Exception:  # on any doubt the request is counted
            return False

    # A film's `limit` above the server's cap is lowered to the cap.
    def _clamp_limit(self, query: str) -> str:
        cap = self.s.max_epochs
        if self.budget is not None:
            cap = min(cap, self.budget.live_limit)
        pairs = parse_qsl(query, keep_blank_values=True)
        return urlencode([(k, str(cap) if k == "limit" and v.isdigit() and int(v) > cap else v) for k, v in pairs])

    # Answers 429 with the wait time.
    async def _rate_refused(self, send, wait: float, live: bool = False):
        seconds = math.ceil(wait)
        what = ("You have reached the limit of live analyses for your address; results already on screen are kept, and stored targets and results already computed do not count. "
                if live else "Too many requests from your address. ")
        return await self._send_json(send, 429, f"{what}Try again in {seconds} s.", [(b"retry-after", str(seconds).encode())], code="rate_limited")

    def _live_limit(self, kind: str, original: str, query: str):
        """Bounded-live: a non-preset analysis may ask for at most budget.live_limit epochs. Returns (error, query)."""
        cap = self.budget.live_limit
        params = dict(parse_qsl(query))
        if "limit" in dict(parse_qsl(original)):
            if int(params["limit"]) > cap:
                return f"'limit' must be between 2 and {cap} for live analysis of a position that is not a stored target.", query
            return None, query
        params["limit"] = str(cap)
        return None, urlencode(params)

    # -- ASGI -------------------------------------------------------------
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        send = self._wrap_send(send, scope)
        if scope["path"].rstrip("/") == "/stats" and scope["method"] in ("GET", "HEAD"):
            body = json.dumps(self.stats.report()).encode()
            await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json"),
                        (b"content-length", str(len(body)).encode()), (b"cache-control", b"no-store")]})
            return await send({"type": "http.response.body", "body": body})
        group = SLOW_ROUTES.get(scope["path"].rstrip("/")) or ("page" if scope["path"] in ("/", "/index.html") else "other")
        inner_send = send

        # Counts the status of the response and passes it on.
        async def send(msg, _g=group):  # noqa: F811 - counts the status of the response, nothing else
            if msg["type"] == "http.response.start":
                self.stats.record(_g, msg["status"])
            await inner_send(msg)
        if scope["method"] == "POST" and CANCEL_PATH_RE.fullmatch(scope["path"]):
            # The one write the public demo accepts: a visitor stopping their own live run (the page's random progress id is the job id). It changes no data and
            # without it the run goes on and holds the visitor's slot until it ends. Counted against the light budget like any other route.
            wait = self.limiter.check(self.client_key(scope), "other")
            return await (self._rate_refused(send, wait) if wait else self.app(scope, receive, send))
        if scope["method"] == "POST" and (scope["path"] == CLASS_NEW_PATH or CLASS_ANSWER_PATH_RE.fullmatch(scope["path"])):
            # Classroom mode: the only other writes, both to counts held in memory for 24 hours (hipparchus.api_class). Nothing a visitor types is stored.
            if len(scope.get("query_string", b"")) > self.s.max_query_len:
                return await self._send_json(send, 414, "Query string too long.", code="query_too_long")
            headers = scope.get("headers", [])
            if sum(len(k) + len(v) + 4 for k, v in headers) > self.s.max_header_bytes:
                return await self._send_json(send, 431, "Request header fields too large.", code="headers_too_large")
            if any(k == b"transfer-encoding" or (k == b"content-length" and v.strip() != b"0") for k, v in headers):
                return await self._send_json(send, 413, "This request takes no body.", code="body_not_accepted")
            bucket = "class_new" if scope["path"] == CLASS_NEW_PATH else "other"
            wait = self.limiter.check(self.client_key(scope), bucket)
            return await (self._rate_refused(send, wait) if wait else self.app(scope, receive, send))
        if scope["method"] not in ("GET", "HEAD"):
            return await self._send_json(send, 405, "This public demo is read-only.",
                                         [(b"allow", b"GET, HEAD")], code="read_only")
        if len(scope.get("query_string", b"")) > self.s.max_query_len:
            return await self._send_json(send, 414, "Query string too long.", code="query_too_long")
        if sum(len(k) + len(v) + 4 for k, v in scope.get("headers", [])) > self.s.max_header_bytes:
            return await self._send_json(send, 431, "Request header fields too large.", code="headers_too_large")

        path = scope["path"]
        kind = SLOW_ROUTES.get(path.rstrip("/"))
        client = self.client_key(scope)
        if kind is None:
            wait = self.limiter.check(client, "other")
            if wait:
                return await self._rate_refused(send, wait)
            return await self.app(scope, receive, send)

        film = path.rstrip("/") == "/api/sky/frames"
        wise = path.rstrip("/") == "/api/sky/wise"          # counted and charged like an analysis; it takes a position and a field, no detector
        raw = scope.get("query_string", b"").decode("latin-1")
        if film:
            # A film asked for more exposures than this server allows gets as many as it allows (a picture, not a comparison: fewer is still useful).
            raw = self._clamp_limit(raw)
        err, query = validate_query("wise" if wise else kind, raw, self.s.max_epochs)
        if err:
            wait = self.limiter.check(client, "other")
            return await (self._rate_refused(send, wait) if wait else self._send_json(send, 422, err, code="bad_request"))
        # A stored target (preset) and an analysis that is already answered from memory cost no archive request: neither counts toward the
        # per-visitor limit of live analyses or toward the daily allowance. Only a live analysis does.
        # The sky film has its own, wider default field, so a preset's stored files never answer it: it is charged unless this very film is already in memory.
        preset = not film and not wise and self._is_preset(kind, query)
        if self.budget is not None and kind == "analyze" and not preset and not wise:
            err, query = self._live_limit(kind, raw, query)
            if err:
                return await self._send_json(send, 422, err, code="bad_request")
        if film:
            free = self._film_cached(query)      # also in stored-only mode: rendering a film costs processor time even without a download
        elif wise:
            free = self._history_kept(query)
        else:
            free = (self.stored_only and kind in ("analyze", "search")) or (kind == "analyze" and (preset or self._result_cached(query)))
        # A film asked for while the visitor's last one is still stopping is refused before it is counted, so that retrying does not use up the hour's allowance.
        if not (film and not free and self.active_by_client.get(client)):
            wait = self.limiter.check(client, "other" if free else kind)
            if wait:
                return await self._rate_refused(send, wait, live=not free)
        if self.active_by_client.get(client):
            return await self._send_json(send, 429, "You already have a request running; wait for it to finish.",
                                         [(b"retry-after", b"30")], code="request_running")
        if self.active[kind] >= self.caps[kind]:
            return await self._send_json(
                send, 503, "The server is busy with other analyses; please try again in a minute.",
                [(b"retry-after", b"60")], code="server_busy")

        if self.budget is not None and not preset and not free:
            # charged last, so a request refused above (429/503/422) costs nothing
            d = self.budget.reserve("analyses" if kind == "analyze" else "searches")
            if not d.ok:
                return await self._send_json(send, 503, d.message, [(b"retry-after", str(d.retry_after).encode())], code="daily_limit")

        scope = {**scope, "query_string": query.encode()}
        self.active[kind] += 1
        self.active_by_client[client] = self.active_by_client.get(client, 0) + 1
        state = {"started": False, "timed_out": False}

        # Passes messages on, but drops any that arrive after a timeout answer was sent.
        async def guarded_send(msg):
            if state["timed_out"]:
                return  # the client already got a 504, so we drop the late answer
            if msg["type"] == "http.response.start":
                state["started"] = True
            await send(msg)

        task = asyncio.ensure_future(self.app(scope, receive, guarded_send))
        task.add_done_callback(lambda t: (self._after_slow(kind, client),
                                          t.cancelled() or t.exception()))
        done, _ = await asyncio.wait({task}, timeout=self.timeouts[kind])
        if task in done:
            return task.result()
        if not state["started"]:
            state["timed_out"] = True
            return await self._send_json(
                send, 504, "Still working (first downloads from IRSA can take several minutes). "
                           "The result is cached when ready: run the same request again shortly.",
                [(b"retry-after", b"60")], code="analysis_timeout")
        await task  # the answer is already streaming, so we let it finish
