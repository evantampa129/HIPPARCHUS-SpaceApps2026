"""Operator auth wave 2: token rotation without restart (fail closed), the append-only audit log, throttle behaviour. In-process ASGI, no network."""

import json
import os
import threading
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import operator_auth as O

T1 = "first-" + "A1b2C3d4" * 5
T2 = "second-" + "Z9y8X7w6" * 5
H = lambda t: {"Authorization": f"Bearer {t}"}


# Small app with the job routes; counts how often the protected route is reached.
def stub(calls=None):
    app = FastAPI()
    def hit():
        if calls is not None: calls.append(1)
        return {"ok": True}
    for p in ("/api/jobs", "/api/jobs/{x}"):
        app.add_api_route(p, hit, methods=["GET", "POST"])
    app.add_api_route("/api/evidence", lambda: {"ok": True}, methods=["GET"])
    return app


# Write a token file with the given content and permissions.
def tokfile(tmp_path, content=T1, mode=0o600, name="tok"):
    p = tmp_path / name; p.write_text(content + "\n"); p.chmod(mode); return p


# Client behind operator auth with a rotating token file; returns the file path and the client.
def rotating(tmp_path, audit=None, **kw):
    p = tokfile(tmp_path)
    src = O.TokenSource(p, audit)
    return p, TestClient(O.OperatorAuth(stub(), source=src, audit=audit, throttle=O.FailureThrottle(max_failures=1000), **kw), raise_server_exceptions=False)


# Replace the token file atomically with new content.
def replace_with(p: Path, content: str, mode=0o600):
    tmp = p.with_name(p.name + ".new"); tmp.write_text(content + "\n"); tmp.chmod(mode); os.replace(tmp, p)


# -- rotation ------------------------------------------------------------------------------------------------------------------------------------------
def test_rotation_by_atomic_replace_switches_tokens_without_restart(tmp_path):
    p, c = rotating(tmp_path)
    assert c.get("/api/jobs", headers=H(T1)).status_code == 200
    replace_with(p, T2)
    assert c.get("/api/jobs", headers=H(T2)).status_code == 200
    assert c.get("/api/jobs", headers=H(T1)).status_code == 403             # the old token stops working at once


def test_rotation_by_in_place_rewrite_with_a_different_size_or_time(tmp_path):
    p, c = rotating(tmp_path)
    assert c.get("/api/jobs", headers=H(T1)).status_code == 200
    p.write_text(T2 + "-longer-suffix-to-change-the-size\n")
    assert c.get("/api/jobs", headers=H(T2 + "-longer-suffix-to-change-the-size")).status_code == 200
    assert c.get("/api/jobs", headers=H(T1)).status_code == 403


@pytest.mark.parametrize("bad,mode", [(T2, 0o644), (T2, 0o640), (T2, 0o666), ("short", 0o600), ("", 0o600), ("x y " * 20, 0o600), ("é" * 40, 0o600)])
def test_a_bad_new_file_fails_closed_and_the_old_token_is_not_kept(tmp_path, bad, mode):
    p, c = rotating(tmp_path)
    assert c.get("/api/jobs", headers=H(T1)).status_code == 200
    replace_with(p, bad, mode)
    for tok in (T1, T2, "x" * 40):
        r = c.get("/api/jobs", headers=H(tok))
        assert r.status_code == 503 and r.json() == {"detail": "Operator authentication is unavailable."} and r.headers["retry-after"] == "60", tok
    assert c.get("/api/jobs").status_code == 503
    assert c.get("/api/evidence").status_code == 200                          # everything outside the job API is unaffected
    replace_with(p, T2)                                                       # the operator fixes the file: service resumes
    assert c.get("/api/jobs", headers=H(T2)).status_code == 200


def test_missing_file_symlink_and_directory_swaps_fail_closed_then_recover(tmp_path):
    p, c = rotating(tmp_path)
    p.unlink()
    assert c.get("/api/jobs", headers=H(T1)).status_code == 503
    real = tokfile(tmp_path, T2, name="real"); p.symlink_to(real)
    assert c.get("/api/jobs", headers=H(T2)).status_code == 503               # a symlink is refused exactly as at start-up
    p.unlink(); p.mkdir()
    assert c.get("/api/jobs", headers=H(T2)).status_code == 503
    p.rmdir(); replace_with(p, T2)
    assert c.get("/api/jobs", headers=H(T2)).status_code == 200


def test_a_reload_is_only_attempted_when_the_file_identity_changes(tmp_path, monkeypatch):
    p, c = rotating(tmp_path)
    reads = []
    real = O.load_token
    monkeypatch.setattr(O, "load_token", lambda path: reads.append(path) or real(path))
    for _ in range(5):
        assert c.get("/api/jobs", headers=H(T1)).status_code == 200
    assert reads == []
    replace_with(p, T2); c.get("/api/jobs", headers=H(T2)); c.get("/api/jobs", headers=H(T2))
    assert len(reads) == 1


def test_default_behaviour_is_unchanged_rotation_is_opt_in(tmp_path):
    p = tokfile(tmp_path)
    a = O.OperatorAuth.from_env(stub(), {"HIPPARCHUS_OPERATOR_TOKEN_FILE": str(p)})
    c = TestClient(a)
    replace_with(p, T2)
    assert a.source is None and c.get("/api/jobs", headers=H(T1)).status_code == 200 and c.get("/api/jobs", headers=H(T2)).status_code == 403
    b = O.OperatorAuth.from_env(stub(), {"HIPPARCHUS_OPERATOR_TOKEN_FILE": str(p), "HIPPARCHUS_OPERATOR_TOKEN_RELOAD": "1"})
    assert b.source is not None
    with pytest.raises(O.OperatorAuthError):                                  # start-up still refuses a bad file, also with rotation on
        O.OperatorAuth.from_env(stub(), {"HIPPARCHUS_OPERATOR_TOKEN_FILE": str(tokfile(tmp_path, mode=0o644, name="bad")), "HIPPARCHUS_OPERATOR_TOKEN_RELOAD": "1"})


def test_the_unavailable_answer_and_logs_never_contain_the_tokens(tmp_path, caplog):
    import logging
    p, c = rotating(tmp_path)
    with caplog.at_level(logging.DEBUG):
        replace_with(p, T2, 0o644)
        r = c.get("/api/jobs", headers=H(T2))
    assert T1 not in r.text and T2 not in r.text
    assert T1 not in caplog.text and T2 not in caplog.text and "first-" not in caplog.text and "second-" not in caplog.text


# -- audit log -------------------------------------------------------------------------------------------------------------------------------------------
def lines(path):
    return [json.loads(l) for l in Path(path).read_text().splitlines()]


def test_audit_records_each_decision_without_any_secret_or_raw_path(tmp_path):
    log = tmp_path / "audit.log"
    audit = O.AuditLog(log, clock=lambda: 1_800_000_000)
    c = TestClient(O.OperatorAuth(stub(), T1, audit=audit, throttle=O.FailureThrottle(max_failures=3)), raise_server_exceptions=False)
    c.get("/api/jobs/SECRETJOBID123?secretq=zzz", headers=H(T1))
    c.get("/api/jobs/OTHERJOB", headers=H("w" * 40))
    c.get("/api/jobs")
    c.post("/api/jobs", headers={"Authorization": "Bearer SECRETGUESSSECRETGUESSSECRETGUESS"})
    c.get("/api/jobs", headers=H(T1))                                             # throttled now (3 failures)
    ev = lines(log)
    assert [e["event"] for e in ev] == ["ok", "wrong", "missing", "wrong", "throttled"]
    assert [e["status"] for e in ev] == [200, 403, 401, 403, 429] and all(e["route"] == "/api/jobs" for e in ev)
    assert {e["method"] for e in ev} == {"GET", "POST"} and all(set(e) == {"ts", "event", "client", "method", "route", "status"} for e in ev)
    assert ev[0]["ts"] == "2027-01-15T08:00:00+00:00"
    text = log.read_text()
    for secret in (T1, "SECRETJOBID123", "secretq", "OTHERJOB", "SECRETGUESS", "Bearer", "w" * 40, "Authorization"):
        assert secret not in text, secret


def test_audit_file_is_created_0600_appended_never_truncated_and_refuses_unsafe_files(tmp_path):
    log = tmp_path / "audit.log"
    a = O.AuditLog(log); a.write("ok", "1.2.3.4", "GET", 200)
    assert oct(log.stat().st_mode & 0o777) == "0o600"
    first = log.read_text()
    b = O.AuditLog(log); b.write("wrong", "1.2.3.4", "GET", 403)                  # a restart appends to the same file
    assert log.read_text().startswith(first) and len(lines(log)) == 2
    log.chmod(0o644)
    with pytest.raises(O.AuditError, match="mode 0600"):
        O.AuditLog(log)
    link = tmp_path / "link.log"; link.symlink_to(tmp_path / "target.log")
    with pytest.raises(O.AuditError):
        O.AuditLog(link)
    with pytest.raises(O.AuditError):
        O.AuditLog(tmp_path)                                                      # a directory
    with pytest.raises(O.AuditError):
        O.AuditLog(tmp_path / "no" / "such" / "dir.log")


def test_audit_writes_are_append_only_whatever_the_file_offset(tmp_path):
    log = tmp_path / "audit.log"
    a = O.AuditLog(log); a.write("ok", "1.1.1.1", "GET", 200)
    os.lseek(a.fd, 0, os.SEEK_SET)                                                # even a stray seek cannot overwrite earlier records
    a.write("ok", "2.2.2.2", "GET", 200)
    assert [e["client"] for e in lines(log)] == ["1.1.1.1", "2.2.2.2"]


def test_concurrent_writers_never_interleave_records(tmp_path):
    log = tmp_path / "audit.log"
    audits = [O.AuditLog(log) for _ in range(4)]
    barrier = threading.Barrier(8)
    # One thread writing 100 audit records.
    def work(i):
        barrier.wait()
        for _ in range(100): audits[i % 4].write("wrong", f"10.0.0.{i}", "GET", 403)
    ts = [threading.Thread(target=work, args=(i,)) for i in range(8)]; [t.start() for t in ts]; [t.join() for t in ts]
    ev = lines(log)                                                               # every line parses: no torn or mixed record
    assert len(ev) == 800 and {e["client"] for e in ev} == {f"10.0.0.{i}" for i in range(8)}


def test_client_text_is_sanitised_so_a_header_cannot_forge_log_lines(tmp_path):
    log = tmp_path / "audit.log"
    audit = O.AuditLog(log)
    c = TestClient(O.OperatorAuth(stub(), T1, audit=audit, trusted_proxy_hops=1, throttle=O.FailureThrottle(max_failures=1000)))
    c.get("/api/jobs", headers={**H("w" * 40), "X-Forwarded-For": '1.1.1.1"}\n{"event":"ok","status":200'})
    c.get("/api/jobs", headers={**H("w" * 40), "X-Forwarded-For": "2001:db8::1"})
    ev = lines(log)
    assert [e["client"] for e in ev] == ["invalid", "2001:db8::1"] and len(ev) == 2
    assert O.AuditLog(tmp_path / "m.log").write.__self__ is not None
    a = O.AuditLog(tmp_path / "m2.log"); a.write("ok", "x", "get\n", 200)
    assert lines(tmp_path / "m2.log")[0]["method"] == "OTHER"


def test_a_successful_authentication_that_cannot_be_audited_is_refused(tmp_path):
    audit = O.AuditLog(tmp_path / "audit.log")
    calls = []
    c = TestClient(O.OperatorAuth(stub(calls), T1, audit=audit, throttle=O.FailureThrottle(max_failures=1000)), raise_server_exceptions=False)
    assert c.get("/api/jobs", headers=H(T1)).status_code == 200
    os.close(audit.fd)                                                            # the log becomes unwritable
    r = c.get("/api/jobs", headers=H(T1))
    assert r.status_code == 503 and r.json() == {"detail": "Operator authentication is unavailable."} and len(calls) == 1, "the privileged call must not run unaudited"
    assert c.get("/api/jobs", headers=H("w" * 40)).status_code == 403             # failures are still answered (their record is best effort)
    assert c.get("/api/jobs").status_code == 401


def test_rotation_events_are_audited_without_the_token(tmp_path):
    log = tmp_path / "audit.log"
    p, c = rotating(tmp_path, O.AuditLog(log))
    c.get("/api/jobs", headers=H(T1))
    replace_with(p, T2); c.get("/api/jobs", headers=H(T2))
    replace_with(p, T2, 0o644); c.get("/api/jobs", headers=H(T2))
    replace_with(p, T2); c.get("/api/jobs", headers=H(T2))
    assert [e["event"] for e in lines(log)] == ["ok", "token_reloaded", "ok", "token_rejected", "token_unavailable", "token_reloaded", "ok"]
    assert T1 not in log.read_text() and T2 not in log.read_text()


def test_from_env_wires_the_audit_log_and_refuses_an_unsafe_one(tmp_path):
    p = tokfile(tmp_path); log = tmp_path / "a.log"
    a = O.OperatorAuth.from_env(stub(), {"HIPPARCHUS_OPERATOR_TOKEN_FILE": str(p), "HIPPARCHUS_OPERATOR_AUDIT_LOG": str(log)})
    TestClient(a).get("/api/jobs", headers=H(T1)); assert lines(log)[0]["event"] == "ok"
    log.chmod(0o666)
    with pytest.raises(O.AuditError):
        O.OperatorAuth.from_env(stub(), {"HIPPARCHUS_OPERATOR_TOKEN_FILE": str(p), "HIPPARCHUS_OPERATOR_AUDIT_LOG": str(log)})


# -- throttling -------------------------------------------------------------------------------------------------------------------------------------------
def test_throttle_boundaries_are_exact():
    now = [0.0]; t = O.FailureThrottle(max_failures=3, window_s=100, clock=lambda: now[0])
    for i in range(2):
        t.fail("c"); assert t.retry_after("c") == 0
    now[0] = 10; t.fail("c")
    assert t.retry_after("c") == 90                                               # until the OLDEST failure leaves the window
    now[0] = 99.9; assert t.retry_after("c") == 1
    now[0] = 100.0; assert t.retry_after("c") == 0                                # the oldest two have left, one failure remains
    assert t.retry_after("never-seen") == 0 and "never-seen" not in t.hits


def test_concurrent_failures_are_all_counted_and_trip_the_throttle_exactly(tmp_path):
    t = O.FailureThrottle(max_failures=50, window_s=1000)
    barrier = threading.Barrier(10)
    # One thread failing the throttle five times.
    def work():
        barrier.wait()
        for _ in range(5): t.fail("c")
    ts = [threading.Thread(target=work) for _ in range(10)]; [x.start() for x in ts]; [x.join() for x in ts]
    assert len(t.hits["c"]) == 50 and t.retry_after("c") > 0


def test_throttled_clients_do_not_block_others_and_503_unavailable_is_not_counted(tmp_path):
    p, c = rotating(tmp_path)
    t = O.FailureThrottle(max_failures=2, window_s=60)
    c2 = TestClient(O.OperatorAuth(stub(), source=O.TokenSource(p), throttle=t, trusted_proxy_hops=1), raise_server_exceptions=False)
    replace_with(p, T1, 0o644)
    for _ in range(5):
        assert c2.get("/api/jobs", headers={**H("w" * 40), "X-Forwarded-For": "5.5.5.5"}).status_code == 503
    assert t.hits == {}                                                            # an outage of the token file is not the client's failure
    replace_with(p, T1)
    for _ in range(2):
        assert c2.get("/api/jobs", headers={**H("w" * 40), "X-Forwarded-For": "5.5.5.5"}).status_code == 403
    assert c2.get("/api/jobs", headers={**H(T1), "X-Forwarded-For": "5.5.5.5"}).status_code == 429
    assert c2.get("/api/jobs", headers={**H(T1), "X-Forwarded-For": "6.6.6.6"}).status_code == 200
