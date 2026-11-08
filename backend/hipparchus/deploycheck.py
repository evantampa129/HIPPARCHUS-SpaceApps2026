"""Deployment checker: reports unsafe combinations of the environment settings. Reads only the environment and file metadata; no network, no writes.

Pipeline stage: EXPLAIN (deployment safety).
Inputs : the process environment variables and file metadata.
Outputs: a list of findings with severity; exit code 1 on any error.

    python -m hipparchus.deploycheck [--json]      exit 1 when any finding has severity "error", else 0

serve.py also calls log_findings() at start-up in public mode: it logs each finding and can never raise. Rules (id: severity):
  PROXY-UNDECLARED  error in live / warning stored-only: public with HIPPARCHUS_TRUSTED_PROXY_HOPS unset (the default 1 trusts X-Forwarded-For)
  PROXY-NOT-DECLARED  hops >= 1 without HIPPARCHUS_PROXY_DECLARED=1 (operator attestation: the process is reachable ONLY through a proxy that appends
                     X-Forwarded-For): a direct client can forge its address and defeat the per-client limits; error in live, warning otherwise
  LIVE-WITHOUT-PUBLIC  warning: HIPPARCHUS_PUBLIC_LIVE without HIPPARCHUS_PUBLIC (no effect)
  OFFLINE-AND-LIVE  error: HIPPARCHUS_OFFLINE with HIPPARCHUS_PUBLIC_LIVE (contradiction: offline wins, live never happens)
  LIVE-NO-BUDGET  warning: public live without HIPPARCHUS_LIVE_BUDGET=1
  BUDGET-NOT-LIVE  warning: HIPPARCHUS_LIVE_BUDGET=1 outside public live mode (ignored)
  BUDGET-FILE  error: budget enabled but its state directory is not writable
  JOBS-DB-PUBLIC  error: HIPPARCHUS_JOBS_DB in public mode, with or without HIPPARCHUS_JOBS_PUBLIC_READONLY=1 (the application refuses to start)
  CACHE-NOT-PERSISTENT  warning: public with HIPPARCHUS_CACHE_DIR unset or under a temporary directory
  RATE-LIMIT  warning: a HIPPARCHUS_RATE_* value that is malformed, has a zero (treated as 1) or is far above the defaults
  CORS-WILDCARD  warning: HIPPARCHUS_CORS_ORIGINS contains "*" (the guard compares origins exactly, so it is inert today, but the intent is unsafe)
  MANIFEST-DIR-TRACKED  error in live / warning stored-only: HIPPARCHUS_RUNTIME_MANIFEST_DIR is the tracked data/manifests directory
  MAX-ANALYSES-HIGH  warning: HIPPARCHUS_MAX_ANALYSES above 4
  INVALID-BOOLEAN  error: a boolean switch with an unrecognised value (the application raises at import)
  OPERATOR-TOKEN-PUBLIC  warning: HIPPARCHUS_OPERATOR_TOKEN_FILE in public mode (ignored; the job API is not authenticated there)
  SYNTHETIC-CUTOUTS  error: HIPPARCHUS_SYNTHETIC_CUTOUTS (generated test pixels) in public mode, without HIPPARCHUS_OFFLINE=1, or HIPPARCHUS_CACHE_DIR holding
                     the synthetic marker while the flag is unset: the application refuses to start (they must never be mistaken for real cutouts)
  OPERATOR-TOKEN-FILE  error: the token file is missing, not a regular file, group/other accessible or not owned by this user
"""

from __future__ import annotations

import json
import logging
import os
import stat
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

SWITCHES = ("HIPPARCHUS_PUBLIC", "HIPPARCHUS_PUBLIC_LIVE", "HIPPARCHUS_OFFLINE", "HIPPARCHUS_LIVE_BUDGET", "HIPPARCHUS_PROXY_DECLARED",
            "HIPPARCHUS_JOBS_PUBLIC_READONLY")
TRACKED_MANIFEST_DIR = Path(__file__).resolve().parents[2] / "data" / "manifests"
DEFAULT_RUNTIME_DIR = Path(__file__).resolve().parents[2] / "data" / "runtime"
TEMP_PREFIXES = ("/tmp", "/var/tmp", "/dev/shm", "/run/shm")
# per-hour thresholds above which a rate limit no longer protects anything (defaults: analyze 12/h, search 180/h, other 36000/h)
RATE_DEFAULT_PER_HOUR = {"ANALYZE": 12, "SEARCH": 180, "OTHER": 36000}
RATE_HIGH_FACTOR = 10
LOG = logging.getLogger("hipparchus.deploycheck")


# One problem found in the environment: which rule, how serious, and what to do.
@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str        # "error" | "warning"
    message: str


def _flag(env, name: str) -> bool | None:
    """True/False, or None when the value is not a recognised boolean."""
    v = env.get(name, "").strip().lower()
    if v in ("1", "true", "yes", "on"):
        return True
    if v in ("", "0", "false", "no", "off"):
        return False
    return None


# True if the path lies under one of the given directories.
def _under(path: str, prefixes) -> bool:
    p = os.path.normpath(os.path.abspath(path))
    return any(p == q or p.startswith(q + os.sep) for q in prefixes)


# Checks that public, live, offline and synthetic-cutout settings do not contradict each other.
def _check_modes(env, add, flags):
    public, live, offline = flags["HIPPARCHUS_PUBLIC"], flags["HIPPARCHUS_PUBLIC_LIVE"], flags["HIPPARCHUS_OFFLINE"]
    synthetic = env.get("HIPPARCHUS_SYNTHETIC_CUTOUTS", "").strip().lower() in ("1", "true", "yes", "on")
    cache_dir = env.get("HIPPARCHUS_CACHE_DIR", "").strip()
    marked = bool(cache_dir) and (Path(cache_dir) / "SYNTHETIC_CUTOUTS.json").is_file()
    if synthetic and (public or not offline):
        add("SYNTHETIC-CUTOUTS", "error", "HIPPARCHUS_SYNTHETIC_CUTOUTS=1 serves generated test pixels: it is refused in public mode and needs HIPPARCHUS_OFFLINE=1. "
            "Unset it on any deployment.")
    elif marked and not synthetic:
        add("SYNTHETIC-CUTOUTS", "error", "HIPPARCHUS_CACHE_DIR holds the synthetic cutout marker (SYNTHETIC_CUTOUTS.json): point it at real data, or set "
            "HIPPARCHUS_SYNTHETIC_CUTOUTS=1 in an offline test run. The application refuses to start otherwise.")
    if live and not public:
        add("LIVE-WITHOUT-PUBLIC", "warning", "HIPPARCHUS_PUBLIC_LIVE is set without HIPPARCHUS_PUBLIC=1: it has no effect.")
    if offline and live:
        add("OFFLINE-AND-LIVE", "error", "HIPPARCHUS_OFFLINE and HIPPARCHUS_PUBLIC_LIVE are both set: offline wins and live access never happens.")


# Checks the settings that a public deployment needs, such as the proxy hops and the data folders.
def _check_public(env, add, flags, sev_live, public_live, budget):
    hops_raw = env.get("HIPPARCHUS_TRUSTED_PROXY_HOPS", "").strip()
    try:
        hops = int(hops_raw) if hops_raw else None
    except ValueError:
        hops = None
        add("PROXY-UNDECLARED", sev_live, "HIPPARCHUS_TRUSTED_PROXY_HOPS is not an integer; the default (1, trust X-Forwarded-For) applies.")
    if hops_raw == "":
        add("PROXY-UNDECLARED", sev_live, "HIPPARCHUS_TRUSTED_PROXY_HOPS is unset: the default of 1 trusts X-Forwarded-For. Declare the topology "
            "(0 = no proxy, n = number of trusted proxies).")
    effective = 1 if hops is None else hops
    if effective >= 1 and not flags["HIPPARCHUS_PROXY_DECLARED"]:
        add("PROXY-NOT-DECLARED", sev_live, f"{effective} trusted proxy hop(s) are assumed but HIPPARCHUS_PROXY_DECLARED=1 is not set. If the server "
            "is reachable without that proxy, clients can forge X-Forwarded-For and defeat the per-client limits.")

    if public_live and not budget:
        add("LIVE-NO-BUDGET", "warning", "Public live mode without HIPPARCHUS_LIVE_BUDGET=1: no daily cap on analyses or downloaded bytes.")

    if env.get("HIPPARCHUS_JOBS_DB"):
        add("JOBS-DB-PUBLIC", "error", "HIPPARCHUS_JOBS_DB is set in public mode: the application refuses to start, because even the read-only snapshot "
            "(HIPPARCHUS_JOBS_PUBLIC_READONLY=1) would show job ids, names, timings, errors and policy to anonymous clients. Use a non-public "
            "server behind HIPPARCHUS_OPERATOR_TOKEN_FILE for the job API.")

    cache = env.get("HIPPARCHUS_CACHE_DIR", "").strip()
    if not cache:
        add("CACHE-NOT-PERSISTENT", "warning", "HIPPARCHUS_CACHE_DIR is unset: the cache lives inside the application tree and is lost with the "
            "container; stored presets need their cutouts on a persistent volume.")
    elif _under(cache, TEMP_PREFIXES):
        add("CACHE-NOT-PERSISTENT", "warning", "HIPPARCHUS_CACHE_DIR points into a temporary directory that does not survive a restart.")

    if env.get("HIPPARCHUS_OPERATOR_TOKEN_FILE"):
        add("OPERATOR-TOKEN-PUBLIC", "warning", "HIPPARCHUS_OPERATOR_TOKEN_FILE is ignored in public mode: operator authentication is never mounted "
            "on a public server.")

    for item in (x.strip() for x in env.get("HIPPARCHUS_CORS_ORIGINS", "").split(",")):
        if item == "*":
            add("CORS-WILDCARD", "warning", "HIPPARCHUS_CORS_ORIGINS contains '*'; list explicit origins.")
            break

    manifest = env.get("HIPPARCHUS_RUNTIME_MANIFEST_DIR", "").strip()
    if manifest and Path(manifest).resolve() == TRACKED_MANIFEST_DIR.resolve():
        add("MANIFEST-DIR-TRACKED", sev_live, "HIPPARCHUS_RUNTIME_MANIFEST_DIR is the tracked data/manifests directory: live listings would be "
            "written and pruned next to the published evidence.")

    for key, default in RATE_DEFAULT_PER_HOUR.items():
        spec = env.get(f"HIPPARCHUS_RATE_{key}", "").strip()
        if not spec:
            continue
        try:
            n, w = spec.split("/")
            n, w = int(n), int(w)
        except ValueError:
            add("RATE-LIMIT", "warning", f"HIPPARCHUS_RATE_{key}={spec!r} is malformed (expected N/SECONDS): the default applies.")
            continue
        if n <= 0 or w <= 0:
            add("RATE-LIMIT", "warning", f"HIPPARCHUS_RATE_{key}={spec!r}: zero or negative values are treated as 1, not as 'off'.")
        elif n * 3600 / w > RATE_HIGH_FACTOR * default:
            add("RATE-LIMIT", "warning", f"HIPPARCHUS_RATE_{key}={spec!r} allows over {RATE_HIGH_FACTOR}x the default rate per hour: effectively no limit.")

    try:
        if int(env.get("HIPPARCHUS_MAX_ANALYSES", "2")) > 4:
            add("MAX-ANALYSES-HIGH", "warning", "HIPPARCHUS_MAX_ANALYSES above 4 can exhaust a small host (2 vCPU / 16 GB).")
    except ValueError:
        pass


# Checks the live-budget settings.
def _check_budget(env, add, public_live):
    if not public_live:
        add("BUDGET-NOT-LIVE", "warning", "HIPPARCHUS_LIVE_BUDGET=1 has no effect outside public live mode.")
    else:
        bfile = env.get("HIPPARCHUS_LIVE_BUDGET_FILE", "").strip()
        runtime = env.get("HIPPARCHUS_RUNTIME_MANIFEST_DIR", "").strip()
        directory = Path(bfile).parent if bfile else (Path(runtime).parent if runtime else DEFAULT_RUNTIME_DIR)
        probe = directory
        while not probe.exists() and probe != probe.parent:
            probe = probe.parent
        if not (probe.is_dir() and os.access(probe, os.W_OK | os.X_OK)):
            add("BUDGET-FILE", "error", "The directory for the live budget state is not writable: live access would be refused (fail closed).")


# Checks that the operator token file exists, is a plain file, is private (0600) and is owned by the server user.
def _check_token(env, add, public):
    token = env.get("HIPPARCHUS_OPERATOR_TOKEN_FILE", "").strip()
    if token and not public:
        try:
            st = os.stat(token, follow_symlinks=False)
            if not stat.S_ISREG(st.st_mode):
                add("OPERATOR-TOKEN-FILE", "error", "The operator token file is not a regular file.")
            elif st.st_mode & 0o077:
                add("OPERATOR-TOKEN-FILE", "error", "The operator token file is accessible by group or others; use mode 0600.")
            elif st.st_uid != os.getuid():
                add("OPERATOR-TOKEN-FILE", "error", "The operator token file is not owned by the user running the server.")
        except OSError:
            add("OPERATOR-TOKEN-FILE", "error", "The operator token file does not exist or cannot be read.")


# Runs every check on an environment and returns the findings.
def check(env=None) -> list[Finding]:
    env = os.environ if env is None else env
    out: list[Finding] = []

    # Collects one finding.
    def add(rule, severity, message):
        out.append(Finding(rule, severity, message))

    flags = {}
    for name in SWITCHES:
        v = _flag(env, name)
        if v is None:
            add("INVALID-BOOLEAN", "error", f"{name} has an unrecognised value; use 1/0, true/false, yes/no or on/off.")
            v = False
        flags[name] = v
    public, live, offline = flags["HIPPARCHUS_PUBLIC"], flags["HIPPARCHUS_PUBLIC_LIVE"], flags["HIPPARCHUS_OFFLINE"]
    budget = flags["HIPPARCHUS_LIVE_BUDGET"]
    public_live = public and live
    sev_live = "error" if public_live else "warning"
    _check_modes(env, add, flags)
    if public:
        _check_public(env, add, flags, sev_live, public_live, budget)
    if budget:
        _check_budget(env, add, public_live)
    _check_token(env, add, public)
    return out


def log_findings(env=None) -> list[Finding]:
    """For start-up: log every finding and NEVER raise (a broken checker must not take the application down)."""
    try:
        findings = check(env)
    except Exception as e:  # noqa: BLE001
        LOG.warning("deployment check could not run (%s)", type(e).__name__)
        return []
    for f in findings:
        (LOG.error if f.severity == "error" else LOG.warning)("deployment check %s [%s]: %s", f.severity, f.rule, f.message)
    return findings


# Command line entry point: prints the findings and returns the exit code.
def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    findings = check()
    if "--json" in argv:
        print(json.dumps([asdict(f) for f in findings], indent=1))
    else:
        for f in findings:
            print(f"{f.severity.upper():7} {f.rule}: {f.message}")
        if not findings:
            print("no findings")
    return 1 if any(f.severity == "error" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
