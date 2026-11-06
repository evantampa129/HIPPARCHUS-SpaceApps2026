"""Contract validators for run manifest, job ledger and per-hypothesis telemetry (content + operational files).

Source: pre-pilot/TELEMETRY.md, pre-pilot/LIMITS_AND_GATES.md. VALIDATES records only; nothing here measures or
runs anything.
"""
from fractions import Fraction

from . import common
from .constants import COUNTER_NAMES, RESOURCE_LIMIT_MAX

CONTENT_FORBIDDEN_KEYS = ("pid", "started_at", "finished_at", "timestamp", "monotonic_wall_s", "cpu_s", "hostname",
                          "host_load", "peak_rss", "cgroup", "exit_code", "signal")
RESOURCE_LIMIT_FIELDS = tuple(RESOURCE_LIMIT_MAX) + ("blas_threads", "concurrent_jobs")


def validate_run_manifest(doc):
    errors = [f"schema: {e}" for e in common.schema_errors("telemetry.run_manifest", doc)]
    return errors


def _limit_errors(limits, where):
    errs = []
    for name, cap in RESOURCE_LIMIT_MAX.items():
        if limits[name] > cap:
            errs.append(f"TC-13 {where}: {name}={limits[name]} exceeds the frozen cap {cap}")
    if limits["blas_threads"] != 1 or limits["concurrent_jobs"] != 1:
        errs.append(f"TC-13 {where}: one job and one BLAS thread are required")
    return errs


def validate_job_row(doc):
    errors = [f"schema: {e}" for e in common.schema_errors("telemetry.job_row", doc)]
    if errors:
        return errors
    errors += _limit_errors(doc["resource_limits"], "job")
    status = doc["status"]
    expected = max(1, len(doc["q_inverse_au_exact"]))
    if doc["arm"] == "observed" and doc["q_inverse_au_exact"]:
        errors.append("TC-05 observed job must have an empty q list")
    if status == "OK":
        if not (doc["attempted_hypotheses"] == doc["completed_hypotheses"] == expected):
            errors.append("TC-08 an OK job needs every expected hypothesis attempted and completed")
        if doc["output_sha256"] is None or doc["pooled_memberships_sha256"] is None:
            errors.append("TC-02 an OK job needs the output hash and the official pooled memberships hash")
    else:
        if doc["output_sha256"] is not None:
            errors.append("TC-20 a non-OK job must not publish an output hash")
        if doc["reason"] is None or doc["phase"] is None:
            errors.append("TC-02 a non-OK job needs a reason and a phase")
    if status == "SKIPPED" and (doc["attempted_hypotheses"] != 0 or doc["phase"] != "before_start"):
        errors.append("TC-03 SKIPPED means skipped before start with zero attempted hypotheses")
    if doc["completed_hypotheses"] > doc["attempted_hypotheses"] or doc["attempted_hypotheses"] > expected:
        errors.append("TC-09 attempted/completed counts are inconsistent with the expected hypothesis count")
    return errors


def validate_hypothesis_content(doc):
    errors = [f"TC-11 operational field {key!r} must not appear in canonical content" for key in doc
              if isinstance(doc, dict) and any(tok in key.lower() for tok in CONTENT_FORBIDDEN_KEYS)]
    errors += [f"schema: {e}" for e in common.schema_errors("telemetry.hypothesis_content", doc)]
    if errors:
        return errors
    errors += _limit_errors(doc["resource_limits"], "hypothesis")
    for key in doc:
        if any(tok in key.lower() for tok in CONTENT_FORBIDDEN_KEYS):
            errors.append(f"TC-11 operational field {key!r} must not appear in canonical content")
    status, key = doc["status"], doc["key"]
    if doc["arm"] == "observed":
        if key["index"] != 0 or doc["q_inverse_au_exact"] is not None or doc["q_float_hex"] is not None:
            errors.append("TC-05 the observed hypothesis has index 0 and q null")
    else:
        if doc["q_inverse_au_exact"] is None or doc["q_float_hex"] is None:
            errors.append("TC-04 grid hypotheses need exact q and the hex IEEE value used")
        else:
            try:
                if float(Fraction(doc["q_inverse_au_exact"])).hex() != doc["q_float_hex"]:
                    errors.append("TC-04 q_float_hex does not equal the IEEE value of the exact q")
            except (ValueError, ZeroDivisionError):
                errors.append("TC-04 q_inverse_au_exact is not an exact rational string")
    counters = doc["counters"]
    if status == "NOT_RUN":
        if counters is not None or doc["outcome_available"] or doc["counter_null_reasons"]:
            errors.append("TC-07 NOT_RUN carries no counters and no outcome")
    else:
        if counters is None:
            errors.append("TC-06 a started hypothesis needs a counters object")
        else:
            if set(counters) != set(COUNTER_NAMES):
                errors.append(f"TC-06 counters must have exactly the keys {list(COUNTER_NAMES)}")
            for name, value in counters.items():
                if value is None and not doc["counter_null_reasons"].get(name):
                    errors.append(f"TC-06 unknown counter {name!r} is null and needs a reason")
                if value is not None and (not isinstance(value, int) or isinstance(value, bool) or value < 0):
                    errors.append(f"TC-06 counter {name!r} must be a non-negative integer or null")
            if status == "OK" and counters.get("n_accepted_sets") is None:
                errors.append("TC-02 an OK hypothesis needs an explicit accepted-set count")
        if doc["counters_provenance"] is None:
            errors.append("TC-06 counters need a declared provenance and stage")
    if (status == "OK") != bool(doc["outcome_available"]):
        errors.append("TC-20 only an OK hypothesis has an outcome; partial results stay outside the denominators")
    if status == "OK" and doc["output_sha256"] is None:
        errors.append("TC-02 an OK hypothesis needs its output hash")
    if status != "OK" and doc["output_sha256"] is not None:
        errors.append("TC-20 a non-OK hypothesis must not publish an output hash")
    return errors


def validate_hypothesis_operational(doc):
    return [f"schema: {e}" for e in common.schema_errors("telemetry.hypothesis_operational", doc)]


def validate_hypothesis_pair(content, operational):
    errors = [f"content: {e}" for e in validate_hypothesis_content(content)]
    errors += [f"operational: {e}" for e in validate_hypothesis_operational(operational)]
    if errors:
        return errors
    if operational["key"] != content["key"]:
        errors.append("TC-09 operational and content records have different keys")
    if operational["content_sha256"] != common.canonical_sha256(content):
        errors.append("TC-12 operational content_sha256 does not match the canonical content record")
    status, lim = content["status"], content["resource_limits"]
    if status == "NOT_RUN":
        if operational["monotonic_wall_s"] is not None or operational["cpu_s"] is not None:
            errors.append("TC-07 a NOT_RUN hypothesis has no timings")
        return errors
    if operational["monotonic_wall_s"] is None or operational["cpu_s"] is None:
        errors.append("TC-10 timings are mandatory for a started hypothesis")
    if operational["peak_rss_bytes"] is None and not operational["peak_rss_missing_reason"]:
        errors.append("TC-10 peak RSS is null without a reason")
    if status == "MEMORY_CAP" and not operational["oom_event_observed"]:
        errors.append("TC-15 MEMORY_CAP requires an observed OOM event; otherwise classify as another failure")
    if status == "TIMEOUT" and operational["limit_guard_hit"] not in ("job_wall", "global_wall"):
        errors.append("TC-19 TIMEOUT must name the wall-clock guard that fired")
    if status == "OUTPUT_CAP" and operational["limit_guard_hit"] != "output_bytes":
        errors.append("TC-19 OUTPUT_CAP must name the output guard")
    if status == "OK":
        if operational["limit_guard_hit"] != "none":
            errors.append("TC-19 an OK hypothesis cannot have hit a guard")
        if (operational["monotonic_wall_s"] or 0) > lim["job_wall_seconds"]:
            errors.append("TC-13 an OK hypothesis exceeded the job wall limit")
        if operational["output_bytes"] > lim["max_output_bytes_per_job"]:
            errors.append("TC-13 an OK hypothesis exceeded the output byte limit")
    return errors


def validate_job_ledger(job, contents):
    """One terminal content line per expected hypothesis; exact index/q/order; OK job implies all OK."""
    errors = [f"job: {e}" for e in validate_job_row(job)]
    for i, c in enumerate(contents):
        errors += [f"hypothesis[{i}]: {e}" for e in validate_hypothesis_content(c)]
    if errors:
        return errors
    qs = job["q_inverse_au_exact"]
    want = max(1, len(qs))
    idx = [c["key"]["index"] for c in contents]
    if sorted(idx) != list(range(want)):
        errors.append(f"TC-09 hypothesis indices must be exactly 0..{want - 1}, one line each (got {sorted(idx)})")
        return errors
    if idx != sorted(idx):
        errors.append("TC-09 hypothesis lines are not in index order")
    for c in contents:
        k = c["key"]
        if (k["job_id"], k["attempt_id"]) != (job["job_id"], job["attempt_id"]) or c["arm"] != job["arm"]:
            errors.append("TC-01 hypothesis key/arm does not match its job")
        if qs and c["q_inverse_au_exact"] != qs[k["index"]]:
            errors.append(f"TC-04 hypothesis {k['index']} q differs from the job's ordered q list")
    ok = [c["status"] == "OK" for c in contents]
    started = [c["status"] != "NOT_RUN" for c in contents]
    if job["status"] == "OK" and not all(ok):
        errors.append("TC-08 an incomplete or failed hypothesis excludes a job from OK")
    if job["status"] != "OK" and all(ok):
        errors.append("TC-08 a non-OK job cannot have every hypothesis OK")
    if job["attempted_hypotheses"] != sum(started) or job["completed_hypotheses"] != sum(ok):
        errors.append("TC-09 job attempted/completed counts differ from the hypothesis lines")
    return errors
