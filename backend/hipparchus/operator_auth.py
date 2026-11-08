"""Optional bearer-token authentication for the operator job API (/api/jobs...).

Pipeline stage: EXPLAIN (access control of the operator API).
Inputs : a token file and the Authorization header of each request.
Outputs: pass-through of the request, or a 401/403 refusal for /api/jobs routes.

Off by default. serve.py mounts OperatorAuth only when HIPPARCHUS_OPERATOR_TOKEN_FILE is set, and never in public mode (the public read-only job snapshot
keeps its own gating; a token file in public mode is ignored and reported by deploycheck). Everything outside /api/jobs (evidence, candidates, health,
analysis routes) passes through untouched.

- the token comes from a regular file the process owns with no group/other permission bits (mode 0600 or stricter); otherwise start-up fails;
- a token must be 32..256 characters of printable ASCII without spaces; a trailing newline in the file is ignored;
- the request must carry `Authorization: Bearer <token>`; the comparison is hmac.compare_digest on SHA-256 digests (fixed length: no length oracle);
- failed attempts are counted per client in a sliding window (same idea as guard.RateLimiter); over the limit -> 429 with Retry-After, even for a
  correct token, so a throttled client cannot keep guessing;
- the client is the socket peer. X-Forwarded-For is honoured only when HIPPARCHUS_TRUSTED_PROXY_HOPS is EXPLICITLY set to n > 0 (there is no default
  of 1 here: a forgeable header must not reset the throttle); how the header is read (all lines joined, the n-th entry from the right, the peer when
  the chain is shorter than n or an entry is not an IP address) is guard.forwarded_address; an IPv6 client is throttled by its /64;
- opt-in rotation without restart (HIPPARCHUS_OPERATOR_TOKEN_RELOAD=1): the file is stat'ed on every job-API request and re-read when its identity
  (device, inode, size, mtime, ctime) changes, with exactly the same checks as at start-up. A NEW file that fails any check FAILS CLOSED: every job-API
  request answers 503 (never 200) until a valid file is in place; the previous token is NOT kept, because a file whose permissions were loosened or
  whose content was damaged is exactly the case where the old secret may be compromised. Start-up still refuses a bad file as before;
- opt-in append-only audit log (HIPPARCHUS_OPERATOR_AUDIT_LOG=path): one JSON line per decision (UTC time, event, client, method, the fixed route prefix
  /api/jobs, status). Never the token, the header, the query, a job id or the rest of the path. The file is opened O_APPEND|O_NOFOLLOW, created 0600, and
  refused at start-up if it is not a regular file owned by this user without group/other access. If a SUCCESSFUL authentication cannot be recorded the
  request is refused (503): an unaudited privileged call is the thing the log exists to prevent. Failure records that cannot be written are only logged;
- responses carry generic bodies only; the token and the Authorization header are never logged, echoed or included in an error.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import math
import os
import re
import stat
import time
from collections import deque
from datetime import UTC, datetime

from hipparchus.guard import forwarded_address, rate_key

log = logging.getLogger("hipparchus.operator_auth")

PROTECTED_PREFIX = ("api", "jobs")
TOKEN_RE = re.compile(r"^[\x21-\x7e]{32,256}$")
MAX_HEADERS_BYTES = 16384     # all header lines together
MAX_HEADER_LEN = 512          # a longer Authorization header is rejected without being compared


class OperatorAuthError(RuntimeError):
    """The token file is unusable: the application must not start."""


# Read the operator token from a file after checking it is a regular file, owned by us and private (mode 0600).
def load_token(path: str | os.PathLike) -> str:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError as e:
        raise OperatorAuthError(f"operator token file cannot be opened ({type(e).__name__})") from None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise OperatorAuthError("operator token file is not a regular file")
        if st.st_mode & 0o077:
            raise OperatorAuthError("operator token file must not be accessible by group or others (use mode 0600)")
        if st.st_uid != os.getuid():
            raise OperatorAuthError("operator token file must be owned by the user running the server")
        if st.st_size > 4096:
            raise OperatorAuthError("operator token file is too large")
        raw = os.read(fd, 4097)
    finally:
        os.close(fd)
    token = raw.decode("utf-8", "replace").strip("\r\n")
    if not TOKEN_RE.match(token):
        raise OperatorAuthError("operator token must be 32 to 256 printable ASCII characters without spaces")
    return token


class AuditError(RuntimeError):
    """The audit log cannot be opened safely or written."""


REPEATABLE = {"throttled", "token_unavailable"}      # refusals that a client can repeat at will (see OperatorAuth._record)
REPEAT_WINDOW_S = 300
EVENTS = {"ok", "missing", "wrong", "throttled", "token_reloaded", "token_rejected", "token_unavailable"}


class AuditLog:
    """Append-only JSON-lines log of operator authentication decisions. Contains no secret and no client-supplied text beyond a sanitised address."""

    def __init__(self, path: str | os.PathLike, clock=time.time):
        self.clock = clock
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        try:
            self.fd = os.open(path, flags, 0o600)
        except OSError as e:
            raise AuditError(f"operator audit log cannot be opened ({type(e).__name__})") from None
        st = os.fstat(self.fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
            os.close(self.fd)
            raise AuditError("operator audit log must be a regular file owned by this user with mode 0600 or stricter")

    # Keep a client address only if it looks like an IP address, otherwise log "invalid".
    @staticmethod
    def _client(value: str) -> str:
        return value if re.fullmatch(r"[0-9A-Fa-f:.]{1,45}", value or "") else "invalid"

    # Append one audit line (time, event, client, method, status) to the log file.
    def write(self, event: str, client: str, method: str, status: int) -> None:
        assert event in EVENTS
        method = method if re.fullmatch(r"[A-Z]{3,10}", method or "") else "OTHER"
        line = json.dumps({"ts": datetime.fromtimestamp(self.clock(), tz=UTC).isoformat(timespec="seconds"), "event": event,
                           "client": self._client(client), "method": method, "route": "/api/jobs", "status": status},
                          separators=(",", ":")) + "\n"
        data = line.encode()
        try:
            while data:                                      # O_APPEND: each write lands at the end whatever other writers do
                data = data[os.write(self.fd, data):]
        except OSError as e:
            raise AuditError(f"operator audit log cannot be written ({type(e).__name__})") from None


class TokenSource:
    """The token digest, re-read when the file's identity changes. Used only when rotation is enabled."""

    def __init__(self, path, audit: AuditLog | None = None):
        self.path, self.audit = str(path), audit
        self._sig = self._signature()
        self._digest: bytes | None = hashlib.sha256(load_token(self.path).encode()).digest()      # start-up: a bad file raises, as before

    # Fingerprint of the token file (device, inode, size, times) used to notice that it changed.
    def _signature(self):
        try:
            st = os.lstat(self.path)
        except OSError:
            return None
        return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)

    def digest(self) -> bytes | None:
        """The current digest, or None when the present file is unusable (fail closed)."""
        sig = self._signature()
        if sig != self._sig:
            self._sig = sig
            try:
                self._digest = hashlib.sha256(load_token(self.path).encode()).digest()
                log.warning("operator token file changed: new token loaded")
                self._record("token_reloaded")
            except OperatorAuthError as e:
                self._digest = None
                log.error("operator token file changed but is unusable: job API closed until fixed (%s)", e)
                self._record("token_rejected")
        return self._digest

    # Write an audit line for a token-file event; a failing log is reported, not raised.
    def _record(self, event: str) -> None:
        if self.audit is not None:
            try:
                self.audit.write(event, "-", "-", 0)
            except AuditError as e:
                log.error("%s", e)


class FailureThrottle:
    """Sliding window of FAILED attempts per client; check() before the comparison, fail() after a wrong one."""

    def __init__(self, max_failures: int = 5, window_s: int = 300, clock=time.monotonic):
        self.max, self.window, self.clock = max_failures, window_s, clock
        self.hits: dict[str, deque] = {}

    # Seconds until this client may try again, or 0 when it is not blocked.
    def retry_after(self, client: str) -> int:
        q = self.hits.get(client)
        if not q:
            return 0
        now = self.clock()
        while q and q[0] <= now - self.window:
            q.popleft()
        if len(q) >= self.max:
            return max(1, math.ceil(q[0] + self.window - now))
        return 0

    # Count one failed attempt for a client.
    def fail(self, client: str) -> None:
        now = self.clock()
        self.hits.setdefault(client, deque()).append(now)
        if len(self.hits) > 20000:                         # forget idle clients so the table cannot grow forever
            for k in [k for k, v in self.hits.items() if not v or v[-1] <= now - self.window]:
                del self.hits[k]


# ASGI middleware that asks for the operator token on the job API and passes all other requests through.
class OperatorAuth:
    def __init__(self, app, token: str | None = None, *, throttle: FailureThrottle | None = None, trusted_proxy_hops: int = 0,
                 source: TokenSource | None = None, audit: AuditLog | None = None):
        self.app = app
        self.source, self.audit = source, audit
        self._digest = hashlib.sha256(token.encode()).digest() if token is not None else None
        self.throttle = throttle or FailureThrottle()
        self.hops = max(0, trusted_proxy_hops)
        self._noted: dict[tuple[str, str], float] = {}      # last audit line of a repeatable event, per (event, client)

    # Build the middleware from the HIPPARCHUS_OPERATOR_* environment settings.
    @classmethod
    def from_env(cls, app, env=None):
        env = os.environ if env is None else env
        raw = env.get("HIPPARCHUS_TRUSTED_PROXY_HOPS", "").strip()
        try:
            hops = int(raw) if raw else 0
        except ValueError:
            hops = 0
        audit = AuditLog(env["HIPPARCHUS_OPERATOR_AUDIT_LOG"]) if env.get("HIPPARCHUS_OPERATOR_AUDIT_LOG") else None
        path = env["HIPPARCHUS_OPERATOR_TOKEN_FILE"]
        if env.get("HIPPARCHUS_OPERATOR_TOKEN_RELOAD", "").strip().lower() in ("1", "true", "yes", "on"):
            return cls(app, trusted_proxy_hops=hops, source=TokenSource(path, audit), audit=audit)
        return cls(app, load_token(path), trusted_proxy_hops=hops, audit=audit)

    # True when the path belongs to the protected job API; repeated slashes do not change the answer.
    @staticmethod
    def protects(path: str) -> bool:
        parts = tuple(p for p in path.split("/") if p)        # '//api//jobs' and a trailing slash name the same resource
        return parts[:2] == PROTECTED_PREFIX

    def _client(self, scope) -> str:
        """The client address (canonical text; see guard.forwarded_address for how X-Forwarded-For is trusted). The throttle counts by rate_key()."""
        return forwarded_address(scope.get("headers", []), scope.get("client"), self.hops)

    def _record(self, event: str, client: str, scope, status: int, *, required: bool = False) -> bool:
        """Write an audit record. A failure is fatal only for `required` records (successful authentication): returns False then."""
        if self.audit is None:
            return True
        if event in REPEATABLE:
            # A client that keeps hammering a closed door must not be able to grow the log without bound: we record the first refusal of each kind per
            # client and then at most one more per window (the counts are in the throttle, not in the log).
            now, key = time.monotonic(), (event, client)
            if now - self._noted.get(key, float("-inf")) < REPEAT_WINDOW_S:
                return True
            if len(self._noted) > 10000:
                self._noted = {k: t for k, t in self._noted.items() if now - t < REPEAT_WINDOW_S}
            self._noted[key] = now
        try:
            self.audit.write(event, client, scope.get("method", ""), status)
            return True
        except AuditError as e:
            log.error("%s", e)
            return not required

    def _authorised(self, scope) -> bool | None:
        """True: valid token. False: well-formed but wrong. None: absent or malformed."""
        values = [v for k, v in scope.get("headers", []) if k == b"authorization"]
        if len(values) != 1 or len(values[0]) > MAX_HEADER_LEN:
            return None
        parts = values[0].decode("latin-1").split(" ")
        if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1]:
            return None
        given = hashlib.sha256(parts[1].encode("latin-1")).digest()
        digest = self.source.digest() if self.source is not None else self._digest
        if digest is None:
            return None
        return hmac.compare_digest(given, digest)

    # Send a small JSON error response.
    @staticmethod
    async def _reply(send, status: int, detail: str, extra=()):
        body = json.dumps({"detail": detail}).encode()
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
                                (b"cache-control", b"no-store")] + list(extra)})
        await send({"type": "http.response.body", "body": body})

    # Check the token on protected requests, count failures, and forward everything else.
    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket") or not self.protects(scope.get("path", "")):
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":                      # the job API has no websocket routes; never let one through
            return await send({"type": "websocket.close", "code": 1008})
        # An oversized Authorization header is handled below as a failed attempt (counted, audited, never compared); the cap here is for everything else.
        if sum(len(k) + len(v) + 4 for k, v in scope.get("headers", []) if k != b"authorization") > MAX_HEADERS_BYTES:
            return await self._reply(send, 431, "Request header fields too large.")
        client = self._client(scope)
        if self.source is not None and self.source.digest() is None:     # rotation enabled and the current file is unusable: closed for everybody
            self._record("token_unavailable", client, scope, 503)
            return await self._reply(send, 503, "Operator authentication is unavailable.", [(b"retry-after", b"60")])
        key = rate_key(client)
        wait = self.throttle.retry_after(key)
        if wait:
            self._record("throttled", client, scope, 429)
            return await self._reply(send, 429, "Too many failed attempts.", [(b"retry-after", str(wait).encode())])
        ok = self._authorised(scope)
        if ok:
            if not self._record("ok", client, scope, 200, required=True):
                return await self._reply(send, 503, "Operator authentication is unavailable.", [(b"retry-after", b"60")])
            return await self.app(scope, receive, send)
        self.throttle.fail(key)
        log.warning("operator authentication failed for a job API request from %s", client)
        if ok is None:
            self._record("missing", client, scope, 401)
            return await self._reply(send, 401, "Authentication required.", [(b"www-authenticate", b"Bearer")])
        self._record("wrong", client, scope, 403)
        return await self._reply(send, 403, "Forbidden.")
