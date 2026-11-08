"""The operator's catalogue of job types that the HTTP layer may ever submit.

Pipeline stage: EXPLAIN (policy for remote job submission).
Inputs : a job name and JSON parameters from the HTTP layer.
Outputs: the validated, allowlisted job description, or a refusal before queueing.

hipparchus.jobs registers callables by name; that is the engine. This module is the policy on top of it for
the API (api_jobs.py): which names exist for remote submission, what scientific status each one declares, and
how its parameters are validated BEFORE anything is queued. It imports only jobs and manifest, so a spawned
job process that imports this module does not pay for FastAPI.

Nothing scientific is registered here. The only built-in type is `selftest`, a small deterministic job that
exercises the queue, the checkpoint, failures and result handling. A succeeded `selftest` says the plumbing
works and nothing else.

REQUIRES EXPLICIT AUTHORISATION (not registered, not enabled, refused even if an operator lists them in
HIPPARCHUS_JOBS_ALLOW, because a name that is not in this catalogue cannot be submitted):
  * M0 calibration redesign runs (m0_redesign_fit_only.py and anything that touches the holdout split);
  * M2 feasibility simulations and the dev-field analysis (m2_feasibility_*.py);
  * M1 injection-recovery, M3 linking and M4 Bayes-baseline benchmarks;
  * any job that downloads from IRSA/MAST or reads a protected holdout file (the five held-out
    calibration stars, PROTECTED_*, calibration_full holdout rows).
To add one, a reviewer-approved change must call declare_job() for it in an operator-chosen module; there is
deliberately no environment switch that does this.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from hipparchus import jobs

# What a job's result may be called. None of these is "validated": a succeeded job is a finished computation,
# not a calibrated or reviewed scientific result.
SCIENTIFIC_STATUSES = ("NOT_CALIBRATED", "EXPERIMENTAL", "INFRASTRUCTURE_TEST")
DEFAULT_SCIENTIFIC_STATUS = "NOT_CALIBRATED"

REQUIRES_EXPLICIT_AUTHORISATION = (
    "m0_redesign_fit_only", "m2_feasibility_simulations", "m2_feasibility_devfield", "injection_recovery",
    "benchmark_linking", "benchmark_bayes_baseline", "analyze_calibration_fit",
    "any job that downloads data", "any job that reads a protected holdout file")


# Describes one kind of job: its name, scientific status and how its parameters are checked.
@dataclass(frozen=True)
class JobSpec:
    name: str
    scientific_status: str
    description: str
    validate_params: Callable[[dict[str, Any]], None]  # raises ValueError for a bad parameter set
    resumable: bool = False


CATALOG: dict[str, JobSpec] = {}


def declare_job(name: str, scientific_status: str, description: str,
                validate_params: Callable[[dict[str, Any]], None], *, resumable: bool = False) -> JobSpec:
    """Make `name` submittable (when the operator also allows it). The callable itself is registered with
    hipparchus.jobs.register; declaring a name that the engine does not know is refused."""
    if scientific_status not in SCIENTIFIC_STATUSES:
        raise ValueError(f"scientific_status must be one of {SCIENTIFIC_STATUSES}")
    if name not in jobs.registered():
        raise ValueError(f"job type {name!r} is not registered with hipparchus.jobs")
    spec = JobSpec(name, scientific_status, description, validate_params, resumable=resumable is True)
    jobs._set_resumable(name, spec.resumable)
    CATALOG[name] = spec
    return spec


# Scientific status of a job name, with a default for unknown names.
def status_of(name: str) -> str:
    spec = CATALOG.get(name)
    return spec.scientific_status if spec else DEFAULT_SCIENTIFIC_STATUS


# ---------- selftest ----------

SELFTEST_MAX_SLEEP_S = 5.0
SELFTEST_MAX_RESULT_BYTES = 600_000     # under the store's 1 MiB cap, over the API's default result cap


# Checks the parameters of the self-test job.
def _validate_selftest(p: dict[str, Any]) -> None:
    allowed = {"sleep_s", "fail", "error_text", "value", "steps", "result_bytes"}
    extra = set(p) - allowed
    if extra:
        raise ValueError(f"unknown selftest parameter(s): {sorted(extra)}")
    s = p.get("sleep_s", 0)
    if isinstance(s, bool) or not isinstance(s, (int, float)) or not 0 <= s <= SELFTEST_MAX_SLEEP_S:
        raise ValueError(f"sleep_s must be a number in [0, {SELFTEST_MAX_SLEEP_S}]")
    if not isinstance(p.get("fail", False), bool):
        raise ValueError("fail must be a boolean")
    for key, limit in (("error_text", 500), ("value", 200)):
        if not isinstance(p.get(key, ""), str) or len(p.get(key, "")) > limit:
            raise ValueError(f"{key} must be a string of at most {limit} characters")
    for key, limit in (("steps", 20), ("result_bytes", SELFTEST_MAX_RESULT_BYTES)):
        v = p.get(key, 0)
        if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= limit:
            raise ValueError(f"{key} must be an integer in [0, {limit}]")


@jobs.register("selftest")
def selftest(ctx):
    """Deterministic plumbing check. `steps` checkpoint rows are written once each across restarts."""
    p = ctx.params
    done = ctx.checkpoint.done("step")
    for i in range(int(p.get("steps", 0))):
        if i not in done:
            ctx.checkpoint.append({"step": i})
    if p.get("sleep_s"):
        time.sleep(float(p["sleep_s"]))
    if p.get("fail"):
        raise RuntimeError(p.get("error_text") or "selftest failure requested")
    return {"value": p.get("value", ""), "steps_done": len(ctx.checkpoint.done("step")),
            "padding": "x" * int(p.get("result_bytes", 0))}


declare_job("selftest", "INFRASTRUCTURE_TEST", "queue/checkpoint/result plumbing check; no scientific content",
            _validate_selftest, resumable=True)
