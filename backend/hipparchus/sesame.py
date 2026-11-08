"""Name resolution through Sesame that fails loudly, quickly and politely.

Pipeline stage: OBSERVE (target name resolution).
Inputs : a star name and the Sesame mirror list.
Outputs: a position with status and a _service diagnostic record.

The survey scripts resolved names with one 40 s timeout per mirror and no memory: while the main CDS server
was down, every name cost 40 s before the second mirror was tried. This client keeps the same answer
contract as the survey's resolve() and adds:

* a short connect timeout (a dead host is found in seconds) and a longer read timeout;
* retries with exponential backoff and jitter for transient failures only (timeouts, connection errors, 5xx);
* failover to the next endpoint, and a circuit breaker that skips an endpoint after repeated failures for a
  cool-down, so an outage costs one short attempt per cool-down instead of one per name;
* a minimum gap between requests to one endpoint;
* an explicit class for every failed attempt, kept in the result under "_service" with the time it took.

The result keeps the survey's three statuses and adds one:
    ok                  a position was found
    not_resolved        a valid Sesame answer that says nothing was found (a real negative)
    sesame_unreachable  no endpoint gave a usable answer; "errors" says why for each
    invalid_response    an endpoint answered 200 but not with a Sesame document, or with unusable numbers
A failure is never reported as not_resolved, and an invalid answer is never reported as ok.
"""

from __future__ import annotations

import logging
import math
import random
import time
import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Callable
from urllib.parse import quote

import httpx

log = logging.getLogger("hipparchus.sesame")

DEFAULT_ENDPOINTS = ("https://cds.unistra.fr/cgi-bin/nph-sesame/-oxp/SNV",
                     "https://vizier.cfa.harvard.edu/cgi-bin/nph-sesame/-oxp/SNV")
EPOCH = 2026.0  # the survey moves every position to this epoch with the SIMBAD proper motion


# Client for the Sesame name resolver with retries, back-off, a circuit breaker per endpoint and a minimum gap between requests.
class SesameClient:
    def __init__(self, endpoints=DEFAULT_ENDPOINTS, *, epoch: float = EPOCH, connect_timeout: float = 5.0,
                 read_timeout: float = 30.0, retries: int = 2, backoff_base: float = 0.5, backoff_cap: float = 8.0,
                 breaker_threshold: int = 2, breaker_cooldown: float = 300.0, min_interval: float = 0.25,
                 client: httpx.Client | None = None, sleep: Callable[[float], None] = time.sleep,
                 rng: Callable[[], float] = random.random, clock: Callable[[], float] = time.monotonic):
        self.endpoints, self.epoch, self.retries = tuple(endpoints), epoch, retries
        self.timeout = httpx.Timeout(read_timeout, connect=connect_timeout)
        self.backoff_base, self.backoff_cap = backoff_base, backoff_cap
        self.breaker_threshold, self.breaker_cooldown, self.min_interval = breaker_threshold, breaker_cooldown, min_interval
        self.client = client or httpx.Client(follow_redirects=True)
        self._sleep, self._rng, self._clock = sleep, rng, clock
        self._failures = Counter()          # consecutive failed calls per endpoint
        self._open_until: dict[str, float] = {}
        self._last_request: dict[str, float] = {}
        self.stats = Counter()

    # -- timing and breaker -----------------------------------------------------------------------
    def backoff(self, attempt: int) -> float:
        """Equal jitter: half the exponential delay plus a random half, capped."""
        d = min(self.backoff_cap, self.backoff_base * 2 ** attempt)
        return d / 2 + self._rng() * d / 2

    # True while the circuit of an endpoint is open and requests to it are skipped.
    def _circuit_open(self, url: str) -> bool:
        until = self._open_until.get(url)
        return until is not None and self._clock() < until

    # Record the outcome of a request and open the circuit after repeated failures.
    def _record(self, url: str, ok: bool) -> None:
        if ok:
            self._failures[url] = 0
            self._open_until.pop(url, None)
            return
        self._failures[url] += 1
        if self._failures[url] >= self.breaker_threshold:
            self._open_until[url] = self._clock() + self.breaker_cooldown
            self.stats["breaker_opened"] += 1
            log.warning("sesame endpoint %s skipped for %.0f s after %d failed calls", url, self.breaker_cooldown,
                        self._failures[url])

    # -- one request ------------------------------------------------------------------------------
    def _request(self, base: str, name: str):
        """(response or None, class of failure or None, seconds)."""
        gap = self.min_interval - (self._clock() - self._last_request.get(base, -math.inf))
        if gap > 0:
            self._sleep(gap)
        self._last_request[base] = self._clock()
        t0 = self._clock()
        self.stats["requests"] += 1
        try:
            r = self.client.get(f"{base}?{quote(name)}", timeout=self.timeout)
        except httpx.ConnectTimeout:
            return None, "connect_timeout", self._clock() - t0
        except httpx.ReadTimeout:
            return None, "read_timeout", self._clock() - t0
        except httpx.TimeoutException:
            return None, "timeout", self._clock() - t0
        except httpx.TransportError as e:
            return None, "connect_error" if isinstance(e, httpx.ConnectError) else "transport_error", self._clock() - t0
        dt = self._clock() - t0
        if r.status_code >= 500:
            return r, "http_5xx", dt
        if r.status_code >= 400:
            return r, "http_4xx", dt
        return r, None, dt

    TRANSIENT = {"connect_timeout", "read_timeout", "timeout", "connect_error", "transport_error", "http_5xx"}

    def _parse(self, response) -> dict:
        """The survey's mapping from a Sesame document to a result; raises ValueError if it is not one."""
        try:
            root = ET.fromstring(response.content)
        except ET.ParseError as e:
            raise ValueError("not XML") from e
        if root.tag != "Sesame":
            raise ValueError(f"root element {root.tag!r}, not Sesame")
        res = root.find(".//Resolver")
        if res is None or res.find("jradeg") is None:
            return {"status": "not_resolved"}
        try:
            ra, dec = float(res.findtext("jradeg")), float(res.findtext("jdedeg"))
            pmra = float(res.findtext("pm/pmRA") or 0.0)  # mas/yr, already times cos(dec)
            pmde = float(res.findtext("pm/pmDE") or 0.0)
        except (TypeError, ValueError) as e:
            raise ValueError("unusable numbers in the Resolver block") from e
        if not (math.isfinite(ra) and math.isfinite(dec) and 0.0 <= ra <= 360.0 and -90.0 <= dec <= 90.0
                and math.isfinite(pmra) and math.isfinite(pmde)):
            raise ValueError("position outside the sky")
        dt = self.epoch - 2000.0
        return {"status": "ok", "simbad_name": res.findtext("oname"), "j2000": [ra, dec], "pm_mas_yr": [pmra, pmde],
                "ra": round(ra + pmra * dt / 3.6e6 / math.cos(math.radians(dec)), 6),
                "dec": round(dec + pmde * dt / 3.6e6, 6), "resolver_url": str(response.request.url)}

    # -- the public call --------------------------------------------------------------------------
    def resolve(self, name: str) -> dict:
        attempts, errors = [], []
        for base in self.endpoints:
            if self._circuit_open(base):
                attempts.append({"endpoint": base, "outcome": "circuit_open", "seconds": 0.0})
                errors.append(f"{base}: circuit open")
                self.stats["skipped_open_circuit"] += 1
                continue
            outcome, result = None, None
            for attempt in range(self.retries + 1):
                r, failure, secs = self._request(base, name)
                if failure is None:
                    try:
                        result, outcome = self._parse(r), "ok"
                    except ValueError as e:
                        failure, outcome = "invalid_response", f"invalid_response ({e})"
                else:
                    outcome = failure
                attempts.append({"endpoint": base, "outcome": outcome, "seconds": round(secs, 3)})
                self.stats[failure or "answered"] += 1
                if failure is None or failure not in self.TRANSIENT:
                    break
                if attempt < self.retries:
                    self._sleep(self.backoff(attempt))
            self._record(base, failure is None)
            if failure is None:
                return {**result, "_service": {"endpoint": base, "attempts": attempts}}
            errors.append(f"{base}: {outcome}")
            if failure == "invalid_response":
                invalid = {"status": "invalid_response", "errors": errors, "_service": {"endpoint": base, "attempts": attempts}}
        # No endpoint gave a usable answer. A document that was not Sesame's is reported as such, not as an outage.
        if any(a["outcome"].startswith("invalid_response") for a in attempts) and \
                all(a["outcome"].startswith(("invalid_response", "circuit_open")) for a in attempts):
            return invalid
        return {"status": "sesame_unreachable", "errors": errors, "_service": {"attempts": attempts}}
