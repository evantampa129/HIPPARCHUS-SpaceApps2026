"""The Sesame client: every failure class, failover, retries with backoff, the circuit breaker, no network."""

import importlib.util
from pathlib import Path

import httpx
import pytest
from hipparchus import resolve_cache as rc
from hipparchus.sesame import DEFAULT_ENDPOINTS, SesameClient

# Folder with saved Sesame replies.
FX = Path(__file__).parent / "fixtures"
# Saved reply for a known object (GD 71).
GD71 = (FX / "sesame_gd71.xml").read_bytes()
# Saved reply for an object the service does not know.
UNKNOWN = (FX / "sesame_unknown.xml").read_bytes()
# Two fake Sesame endpoints.
A, B = "https://a.test/sesame", "https://b.test/sesame"


class Clock:
    """A fake clock whose sleep advances it, so backoff and cool-downs run instantly and are inspectable."""
    def __init__(self):
        self.t, self.sleeps = 1000.0, []

    def now(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s


def make(handlers, **kw):
    """handlers: {host: [response or exception, ...]}; the last item repeats."""
    seen = []

    def handler(request):
        host = request.url.host
        seen.append(host)
        items = handlers[host]
        item = items.pop(0) if len(items) > 1 else items[0]
        if isinstance(item, Exception):
            raise item
        return item

    clock = Clock()
    client = httpx.Client(transport=httpx.MockTransport(handler))
    opts = dict(endpoints=(A, B), client=client, sleep=clock.sleep, clock=clock.now, rng=lambda: 0.5, min_interval=0.0)
    opts.update(kw)
    return SesameClient(**opts), seen, clock


# A successful reply carrying the given body.
def ok(body=GD71):
    return httpx.Response(200, content=body)


def test_success_keeps_the_resolver_fields_and_records_the_attempt():
    c, seen, _ = make({"a.test": [ok()], "b.test": [ok()]})
    r = c.resolve("GD 71")
    assert r["status"] == "ok" and r["simbad_name"] == "GD 71" and seen == ["a.test"]
    assert r["j2000"] == [88.11508275, 15.88700802] and r["pm_mas_yr"] == [76.728, -172.96]
    assert r["resolver_url"] == f"{A}?GD%2071"
    assert r["_service"]["endpoint"] == A and r["_service"]["attempts"][0]["outcome"] == "ok"


def test_output_equals_the_survey_resolver_for_the_same_answer(monkeypatch):
    spec = importlib.util.spec_from_file_location("sv", Path(__file__).parents[1] / "scripts" / "survey_calibration_coverage.py")
    sv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sv)
    monkeypatch.setattr(sv, "SESAME_MIRRORS", [A])
    monkeypatch.setattr(sv.httpx, "get", lambda url, **kw: httpx.Response(200, content=GD71, request=httpx.Request("GET", url)))
    old = sv.resolve("GD 71")
    c, _, _ = make({"a.test": [ok()]}, endpoints=(A,))
    assert rc.scientific_part(c.resolve("GD 71")) == old


def test_unknown_object_is_a_real_negative_and_not_an_error():
    c, seen, _ = make({"a.test": [ok(UNKNOWN)], "b.test": [ok()]})
    r = c.resolve("Zzz Nonexistent Object 99")
    assert r["status"] == "not_resolved" and seen == ["a.test"]  # a valid "nothing found" is not retried elsewhere


@pytest.mark.parametrize("fail,label", [
    (httpx.ConnectTimeout("t"), "connect_timeout"), (httpx.ReadTimeout("t"), "read_timeout"),
    (httpx.ConnectError("down"), "connect_error"), (httpx.Response(503), "http_5xx"),
])
def test_transient_failures_are_retried_with_backoff_then_fail_over(fail, label):
    c, seen, clock = make({"a.test": [fail], "b.test": [ok()]})
    r = c.resolve("GD 71")
    assert r["status"] == "ok" and r["_service"]["endpoint"] == B
    assert seen == ["a.test"] * 3 + ["b.test"]                       # 1 try + 2 retries, then the next endpoint
    assert [a["outcome"] for a in r["_service"]["attempts"]] == [label] * 3 + ["ok"]
    assert clock.sleeps == [0.375, 0.75]                             # equal jitter at rng 0.5: base*2**k * (0.5 + 0.25)


def test_backoff_grows_stays_in_bounds_and_is_capped():
    c, _, _ = make({"a.test": [ok()]}, rng=lambda: 0.0)
    assert [c.backoff(k) for k in range(6)] == [0.25, 0.5, 1.0, 2.0, 4.0, 4.0]       # lower edge: half the delay, capped at 8 / 2
    c2, _, _ = make({"a.test": [ok()]}, rng=lambda: 1.0)
    assert [c2.backoff(k) for k in range(6)] == [0.5, 1.0, 2.0, 4.0, 8.0, 8.0]


def test_client_errors_do_not_retry_and_fail_over_at_once():
    c, seen, _ = make({"a.test": [httpx.Response(404)], "b.test": [ok()]})
    r = c.resolve("GD 71")
    assert seen == ["a.test", "b.test"] and r["status"] == "ok"
    assert r["_service"]["attempts"][0]["outcome"] == "http_4xx"


@pytest.mark.parametrize("body", [b"<html><body>Service unavailable</body></html>", b"", b"<other><x/></other>",
                                  b"<Sesame><Target><Resolver><jradeg>x</jradeg><jdedeg>1</jdedeg></Resolver></Target></Sesame>",
                                  b"<Sesame><Target><Resolver><jradeg>400</jradeg><jdedeg>1</jdedeg></Resolver></Target></Sesame>"])
def test_a_document_that_is_not_a_usable_sesame_answer_is_invalid_not_negative_and_not_ok(body):
    c, _, _ = make({"a.test": [ok(body)], "b.test": [ok(body)]})
    r = c.resolve("GD 71")
    assert r["status"] == "invalid_response" and r["status"] not in ("ok", "not_resolved")
    assert all(a["outcome"].startswith("invalid_response") for a in r["_service"]["attempts"])


def test_all_endpoints_down_is_unreachable_with_every_reason():
    c, _, _ = make({"a.test": [httpx.ConnectTimeout("t")], "b.test": [httpx.Response(500)]})
    r = c.resolve("GD 71")
    assert r["status"] == "sesame_unreachable" and "positions" not in r and "ra" not in r
    assert len(r["errors"]) == 2 and "connect_timeout" in r["errors"][0] and "http_5xx" in r["errors"][1]


def test_circuit_breaker_skips_a_dead_endpoint_then_retries_it_after_the_cooldown():
    c, seen, clock = make({"a.test": [httpx.ConnectTimeout("t")], "b.test": [ok()]}, breaker_threshold=2, breaker_cooldown=300.0)
    c.resolve("one"); c.resolve("two")                               # two failed calls open the circuit
    assert c.stats["breaker_opened"] == 1
    n = seen.count("a.test")
    r = c.resolve("three")
    assert seen.count("a.test") == n and r["_service"]["attempts"][0]["outcome"] == "circuit_open"  # no time wasted on A
    clock.t += 301
    c.resolve("four")
    assert seen.count("a.test") == n + 3                             # tried again after the cool-down


def test_a_success_resets_the_failure_count():
    c, _, _ = make({"a.test": [httpx.ConnectTimeout("t"), httpx.ConnectTimeout("t"), httpx.ConnectTimeout("t"), ok()],
                    "b.test": [ok()]}, breaker_threshold=2)
    c.resolve("one")                                                 # A fails once (3 attempts), B answers
    assert c._failures[A] == 1
    c.resolve("two")                                                 # A answers now
    assert c._failures[A] == 0 and A not in c._open_until


def test_requests_to_one_endpoint_are_spaced():
    c, _, clock = make({"a.test": [ok()]}, endpoints=(A,), min_interval=0.25)
    c.resolve("one"); c.resolve("two")
    assert clock.sleeps == [0.25]                                    # the second request waited for the gap


def test_defaults_are_the_surveys_two_mirrors_in_order():
    assert DEFAULT_ENDPOINTS[0].startswith("https://cds.unistra.fr/") and DEFAULT_ENDPOINTS[1].startswith("https://vizier.cfa.harvard.edu/")


def test_client_and_cache_together_cached_equals_uncached_and_failures_stay_failures(tmp_path):
    c, seen, _ = make({"a.test": [ok()]}, endpoints=(A,))
    first = rc.cached_resolve("GD 71", c.resolve, tmp_path)
    second = rc.cached_resolve("gd 71", c.resolve, tmp_path)
    assert seen == ["a.test"] and second["_cache"]["state"] == "hit"
    assert rc.scientific_part(first) == rc.scientific_part(second)
    down, _, _ = make({"a.test": [httpx.ConnectError("x")]}, endpoints=(A,), retries=0)
    bad = rc.cached_resolve("LTT 1020", down.resolve, tmp_path)
    assert bad["status"] == "sesame_unreachable" and rc.load(tmp_path, "sesame", "LTT 1020") is None
