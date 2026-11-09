"""Deployment checker (hipparchus/deploycheck.py): every rule, the exit code, and the never-raises start-up call. Environment and file metadata only."""

import json
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest
from hipparchus import deploycheck as D

SAFE_LIVE = {"HIPPARCHUS_PUBLIC": "1", "HIPPARCHUS_PUBLIC_LIVE": "1", "HIPPARCHUS_TRUSTED_PROXY_HOPS": "0", "HIPPARCHUS_CACHE_DIR": "/srv/hipparchus/cache",
             "HIPPARCHUS_LIVE_BUDGET": "1", "HIPPARCHUS_LIVE_BUDGET_FILE": "{tmp}/b.json", "HIPPARCHUS_RUNTIME_MANIFEST_DIR": "{tmp}/runtime/manifests"}
SAFE_STORED = {"HIPPARCHUS_PUBLIC": "1", "HIPPARCHUS_TRUSTED_PROXY_HOPS": "0", "HIPPARCHUS_CACHE_DIR": "/srv/hipparchus/cache"}


# Build a settings environment from a base, filling in the temporary path; UNSET removes a variable.
def env(tmp_path, base, **kw):
    e = {k: v.format(tmp=tmp_path) for k, v in base.items()}
    e.update({k: str(v) for k, v in kw.items()})
    return {k: v for k, v in e.items() if v != "UNSET"}


# Findings that belong to one rule.
def hit(findings, rule):
    return [f for f in findings if f.rule == rule]


def test_safe_configurations_have_no_findings(tmp_path):
    assert D.check(env(tmp_path, SAFE_LIVE)) == []
    assert D.check(env(tmp_path, SAFE_STORED)) == []
    assert D.check({}) == []                                  # local use: nothing to say


def test_proxy_topology_undeclared(tmp_path):
    f = hit(D.check(env(tmp_path, SAFE_LIVE, HIPPARCHUS_TRUSTED_PROXY_HOPS="UNSET")), "PROXY-UNDECLARED")
    assert [x.severity for x in f] == ["error"]
    f = hit(D.check(env(tmp_path, SAFE_STORED, HIPPARCHUS_TRUSTED_PROXY_HOPS="UNSET")), "PROXY-UNDECLARED")
    assert [x.severity for x in f] == ["warning"]
    assert hit(D.check(env(tmp_path, SAFE_LIVE, HIPPARCHUS_TRUSTED_PROXY_HOPS="two")), "PROXY-UNDECLARED")


def test_hops_without_a_declared_proxy(tmp_path):
    f = hit(D.check(env(tmp_path, SAFE_LIVE, HIPPARCHUS_TRUSTED_PROXY_HOPS="1")), "PROXY-NOT-DECLARED")
    assert [x.severity for x in f] == ["error"]
    assert hit(D.check(env(tmp_path, SAFE_LIVE, HIPPARCHUS_TRUSTED_PROXY_HOPS="1", HIPPARCHUS_PROXY_DECLARED="1")), "PROXY-NOT-DECLARED") == []
    assert [x.severity for x in hit(D.check(env(tmp_path, SAFE_STORED, HIPPARCHUS_TRUSTED_PROXY_HOPS="2")), "PROXY-NOT-DECLARED")] == ["warning"]
    # unset hops: the default of 1 applies, so both rules fire
    unset = D.check(env(tmp_path, SAFE_LIVE, HIPPARCHUS_TRUSTED_PROXY_HOPS="UNSET"))
    assert hit(unset, "PROXY-UNDECLARED") and hit(unset, "PROXY-NOT-DECLARED")


def test_live_flag_without_public_and_offline_with_live(tmp_path):
    assert [x.severity for x in hit(D.check({"HIPPARCHUS_PUBLIC_LIVE": "1"}), "LIVE-WITHOUT-PUBLIC")] == ["warning"]
    f = hit(D.check(env(tmp_path, SAFE_LIVE, HIPPARCHUS_OFFLINE="1")), "OFFLINE-AND-LIVE")
    assert [x.severity for x in f] == ["error"]
    assert hit(D.check(env(tmp_path, SAFE_STORED, HIPPARCHUS_OFFLINE="1")), "OFFLINE-AND-LIVE") == []


def test_budget_rules(tmp_path):
    assert [x.severity for x in hit(D.check(env(tmp_path, SAFE_LIVE, HIPPARCHUS_LIVE_BUDGET="UNSET")), "LIVE-NO-BUDGET")] == ["warning"]
    assert hit(D.check(env(tmp_path, SAFE_STORED, HIPPARCHUS_LIVE_BUDGET="1")), "BUDGET-NOT-LIVE")
    ro = tmp_path / "ro"; ro.mkdir(); ro.chmod(0o500)
    try:
        if os.access(ro, os.W_OK):
            pytest.skip("running as a user that ignores directory permissions")
        f = hit(D.check(env(tmp_path, SAFE_LIVE, HIPPARCHUS_LIVE_BUDGET_FILE=ro / "b.json")), "BUDGET-FILE")
        assert [x.severity for x in f] == ["error"]
    finally:
        ro.chmod(0o700)


def test_jobs_database_in_public_mode(tmp_path):
    f = hit(D.check(env(tmp_path, SAFE_STORED, HIPPARCHUS_JOBS_DB="/x/jobs.db")), "JOBS-DB-PUBLIC")
    assert [x.severity for x in f] == ["error"]
    # SEC.10: the read-only snapshot is no longer an accepted public setting either (it listed job metadata to anonymous clients)
    assert [x.severity for x in hit(D.check(env(tmp_path, SAFE_STORED, HIPPARCHUS_JOBS_DB="/x/jobs.db", HIPPARCHUS_JOBS_PUBLIC_READONLY="1")), "JOBS-DB-PUBLIC")] == ["error"]
    assert [x.severity for x in hit(D.check(env(tmp_path, SAFE_LIVE, HIPPARCHUS_JOBS_DB="/x/jobs.db", HIPPARCHUS_JOBS_PUBLIC_READONLY="1")), "JOBS-DB-PUBLIC")] == ["error"]
    assert hit(D.check({"HIPPARCHUS_JOBS_DB": "/x/jobs.db"}), "JOBS-DB-PUBLIC") == []     # operator mode: not this rule


@pytest.mark.parametrize("cache", ["UNSET", "/tmp/hip", "/var/tmp/x", "/dev/shm/c", "/tmp"])
def test_cache_not_persistent(tmp_path, cache):
    assert [x.severity for x in hit(D.check(env(tmp_path, SAFE_STORED, HIPPARCHUS_CACHE_DIR=cache)), "CACHE-NOT-PERSISTENT")] == ["warning"]


def test_cache_prefix_lookalikes_are_not_flagged(tmp_path):
    assert hit(D.check(env(tmp_path, SAFE_STORED, HIPPARCHUS_CACHE_DIR="/tmpfoo/cache")), "CACHE-NOT-PERSISTENT") == []


@pytest.mark.parametrize("name,spec,flagged", [
    ("ANALYZE", "0/3600", True), ("ANALYZE", "12/0", True), ("ANALYZE", "garbage", True), ("ANALYZE", "100000/60", True), ("ANALYZE", "-5/60", True),
    ("SEARCH", "100000/10", True), ("OTHER", "10000000/60", True),
    ("ANALYZE", "12/3600", False), ("ANALYZE", "30/3600", False), ("SEARCH", "30/600", False), ("OTHER", "600/60", False)])
def test_rate_limits(tmp_path, name, spec, flagged):
    f = hit(D.check(env(tmp_path, SAFE_STORED, **{f"HIPPARCHUS_RATE_{name}": spec})), "RATE-LIMIT")
    assert bool(f) is flagged and all(x.severity == "warning" for x in f)


def test_cors_wildcard(tmp_path):
    assert hit(D.check(env(tmp_path, SAFE_STORED, HIPPARCHUS_CORS_ORIGINS="https://a.example, *")), "CORS-WILDCARD")
    assert hit(D.check(env(tmp_path, SAFE_STORED, HIPPARCHUS_CORS_ORIGINS="https://a.example")), "CORS-WILDCARD") == []


def test_runtime_manifest_dir_equal_to_the_tracked_directory(tmp_path):
    e = env(tmp_path, SAFE_LIVE, HIPPARCHUS_RUNTIME_MANIFEST_DIR=D.TRACKED_MANIFEST_DIR)
    assert [x.severity for x in hit(D.check(e), "MANIFEST-DIR-TRACKED")] == ["error"]
    alias = tmp_path / "alias"; alias.symlink_to(D.TRACKED_MANIFEST_DIR)
    assert hit(D.check(env(tmp_path, SAFE_LIVE, HIPPARCHUS_RUNTIME_MANIFEST_DIR=alias)), "MANIFEST-DIR-TRACKED")      # a symlink to it counts
    assert [x.severity for x in hit(D.check(env(tmp_path, SAFE_STORED, HIPPARCHUS_RUNTIME_MANIFEST_DIR=D.TRACKED_MANIFEST_DIR)), "MANIFEST-DIR-TRACKED")] == ["warning"]


def test_max_analyses_high(tmp_path):
    assert hit(D.check(env(tmp_path, SAFE_STORED, HIPPARCHUS_MAX_ANALYSES="16")), "MAX-ANALYSES-HIGH")
    assert hit(D.check(env(tmp_path, SAFE_STORED, HIPPARCHUS_MAX_ANALYSES="4")), "MAX-ANALYSES-HIGH") == []
    assert hit(D.check(env(tmp_path, SAFE_STORED, HIPPARCHUS_MAX_ANALYSES="many")), "MAX-ANALYSES-HIGH") == []


def test_invalid_booleans_are_errors(tmp_path):
    f = hit(D.check(env(tmp_path, SAFE_STORED, HIPPARCHUS_PUBLIC_LIVE="maybe")), "INVALID-BOOLEAN")
    assert [x.severity for x in f] == ["error"] and "HIPPARCHUS_PUBLIC_LIVE" in f[0].message


def test_operator_token_rules(tmp_path):
    tok = tmp_path / "tok"; tok.write_text("x" * 40); tok.chmod(0o600)
    assert D.check({"HIPPARCHUS_OPERATOR_TOKEN_FILE": str(tok)}) == []
    tok.chmod(0o640)
    assert [x.severity for x in hit(D.check({"HIPPARCHUS_OPERATOR_TOKEN_FILE": str(tok)}), "OPERATOR-TOKEN-FILE")] == ["error"]
    assert [x.severity for x in hit(D.check({"HIPPARCHUS_OPERATOR_TOKEN_FILE": str(tmp_path / "missing")}), "OPERATOR-TOKEN-FILE")] == ["error"]
    assert hit(D.check({"HIPPARCHUS_OPERATOR_TOKEN_FILE": str(tmp_path)}), "OPERATOR-TOKEN-FILE")                 # a directory
    link = tmp_path / "link"; tok.chmod(0o600); link.symlink_to(tok)
    assert hit(D.check({"HIPPARCHUS_OPERATOR_TOKEN_FILE": str(link)}), "OPERATOR-TOKEN-FILE")                      # symlinks are refused by the loader too
    f = hit(D.check(env(tmp_path, SAFE_STORED, HIPPARCHUS_OPERATOR_TOKEN_FILE=tok)), "OPERATOR-TOKEN-PUBLIC")
    assert [x.severity for x in f] == ["warning"]


def test_findings_never_contain_secret_values(tmp_path):
    tok = tmp_path / "tok"; tok.write_text("SECRETSECRETSECRETSECRETSECRETSECRET"); tok.chmod(0o644)
    text = json.dumps([f.__dict__ for f in D.check({"HIPPARCHUS_OPERATOR_TOKEN_FILE": str(tok)})])
    assert "SECRET" not in text


def test_log_findings_logs_and_never_raises(tmp_path, caplog, monkeypatch):
    with caplog.at_level(logging.WARNING, logger="hipparchus.deploycheck"):
        found = D.log_findings(env(tmp_path, SAFE_LIVE, HIPPARCHUS_TRUSTED_PROXY_HOPS="UNSET"))
    assert found and any("PROXY-UNDECLARED" in r.getMessage() and r.levelno == logging.ERROR for r in caplog.records)
    monkeypatch.setattr(D, "check", lambda env=None: (_ for _ in ()).throw(RuntimeError("boom")))
    assert D.log_findings({}) == []


# Run the deploy check command in a clean child process and return the result.
def run_cli(tmp_path, base, *args, **kw):
    site = Path(__import__("fastapi").__file__).resolve().parents[1]
    backend = Path(__file__).resolve().parents[1]
    e = {"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "/tmp"), "PYTHONPATH": f"{backend}:{site}", "PYTHONDONTWRITEBYTECODE": "1", **env(tmp_path, base, **kw)}
    return subprocess.run([sys.executable, "-S", "-m", "hipparchus.deploycheck", *args], capture_output=True, text=True, env=e, cwd=str(tmp_path), timeout=60)


def test_cli_exit_codes(tmp_path):
    ok = run_cli(tmp_path, SAFE_LIVE)
    assert ok.returncode == 0 and "no findings" in ok.stdout
    bad = run_cli(tmp_path, SAFE_LIVE, HIPPARCHUS_OFFLINE="1")
    assert bad.returncode == 1 and "OFFLINE-AND-LIVE" in bad.stdout
    warn = run_cli(tmp_path, SAFE_STORED, HIPPARCHUS_CORS_ORIGINS="*")
    assert warn.returncode == 0 and "CORS-WILDCARD" in warn.stdout            # warnings alone do not fail
    js = run_cli(tmp_path, SAFE_LIVE, "--json", HIPPARCHUS_OFFLINE="1")
    assert js.returncode == 1 and any(r["rule"] == "OFFLINE-AND-LIVE" for r in json.loads(js.stdout))


def test_serve_logs_findings_at_startup_in_public_mode_and_survives(tmp_path):
    code = ("import os,sys,logging; logging.basicConfig(level=logging.WARNING, stream=sys.stdout); sys.path[:0]=[sys.argv[1]+'/tests']\n"
            "import network_guard as G; G.install()\n"
            "from hipparchus import serve; print('IMPORTED', type(serve.app).__name__)")
    site = Path(__import__("fastapi").__file__).resolve().parents[1]; backend = Path(__file__).resolve().parents[1]
    e = {"PATH": os.environ["PATH"], "HOME": "/tmp", "PYTHONPATH": f"{backend}:{site}", "PYTHONDONTWRITEBYTECODE": "1", "HIPPARCHUS_PUBLIC": "1",
         "HIPPARCHUS_CACHE_DIR": str(tmp_path / "c"), "HIPPARCHUS_RUNTIME_MANIFEST_DIR": str(tmp_path / "m")}
    r = subprocess.run([sys.executable, "-S", "-c", code, str(backend)], capture_output=True, text=True, env=e, cwd=str(backend), timeout=120)
    assert "IMPORTED PublicGuard" in r.stdout, r.stdout[-500:] + r.stderr[-800:]
    assert "PROXY-UNDECLARED" in r.stdout


def test_synthetic_cutouts_are_a_deployment_error(tmp_path):
    marked = tmp_path / "cache"
    marked.mkdir()
    (marked / "SYNTHETIC_CUTOUTS.json").write_text("{}")
    assert [x.severity for x in hit(D.check(env(tmp_path, SAFE_STORED, HIPPARCHUS_SYNTHETIC_CUTOUTS="1")), "SYNTHETIC-CUTOUTS")] == ["error"]
    assert [x.severity for x in hit(D.check({"HIPPARCHUS_SYNTHETIC_CUTOUTS": "1"}), "SYNTHETIC-CUTOUTS")] == ["error"]                 # not offline
    assert hit(D.check({"HIPPARCHUS_SYNTHETIC_CUTOUTS": "1", "HIPPARCHUS_OFFLINE": "1"}), "SYNTHETIC-CUTOUTS") == []                  # the offline test run
    assert [x.severity for x in hit(D.check({"HIPPARCHUS_CACHE_DIR": str(marked)}), "SYNTHETIC-CUTOUTS")] == ["error"]                 # marked cache without the flag
    assert hit(D.check({"HIPPARCHUS_CACHE_DIR": str(tmp_path)}), "SYNTHETIC-CUTOUTS") == []
