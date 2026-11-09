"""Policy layer of the job catalogue (hipparchus.jobs_registry): parameter validation, declare_job refusals,
status defaults and the selftest plumbing job. No job is queued and no process is spawned here."""

import types

import pytest
from hipparchus import jobs
from hipparchus import jobs_registry as R


@pytest.mark.parametrize("params", [
    {}, {"sleep_s": 0}, {"sleep_s": 5.0}, {"fail": True, "error_text": "x" * 500}, {"value": "v" * 200},
    {"steps": 20}, {"result_bytes": R.SELFTEST_MAX_RESULT_BYTES},
])
def test_selftest_accepts_declared_bounds(params):
    R._validate_selftest(params)


@pytest.mark.parametrize("params", [
    {"unknown": 1},                              # unknown key
    {"sleep_s": -0.1}, {"sleep_s": 5.01}, {"sleep_s": True}, {"sleep_s": "1"},
    {"fail": 1}, {"fail": "yes"},                # must be a real boolean
    {"error_text": "x" * 501}, {"error_text": 3},
    {"value": "v" * 201},
    {"steps": 21}, {"steps": -1}, {"steps": 1.5}, {"steps": True},
    {"result_bytes": R.SELFTEST_MAX_RESULT_BYTES + 1},
])
def test_selftest_rejects_out_of_bounds(params):
    with pytest.raises(ValueError):
        R._validate_selftest(params)


def test_selftest_is_declared_as_infrastructure_only():
    spec = R.CATALOG["selftest"]
    assert spec.scientific_status == "INFRASTRUCTURE_TEST" and spec.resumable is True
    assert R.status_of("selftest") == "INFRASTRUCTURE_TEST"


def test_unknown_job_defaults_to_not_calibrated():
    assert R.status_of("no_such_job") == R.DEFAULT_SCIENTIFIC_STATUS == "NOT_CALIBRATED"
    # no status offered by the catalogue claims a validated result
    assert not any("VALID" in s and s != "INFRASTRUCTURE_TEST" for s in R.SCIENTIFIC_STATUSES)


def test_declare_job_refuses_bad_status_and_unregistered_names(monkeypatch):
    monkeypatch.setattr(R, "CATALOG", {})
    with pytest.raises(ValueError, match="scientific_status"):
        R.declare_job("selftest", "VALIDATED", "x", lambda p: None)
    with pytest.raises(ValueError, match="not registered"):
        R.declare_job("definitely_not_registered", "EXPERIMENTAL", "x", lambda p: None)
    assert R.CATALOG == {}      # a refused declaration leaves nothing behind


def test_declare_job_records_spec_and_only_strict_true_means_resumable(monkeypatch):
    calls = []
    monkeypatch.setattr(R, "CATALOG", {})
    monkeypatch.setattr(jobs, "registered", lambda: ["fake_job"])
    monkeypatch.setattr(jobs, "_set_resumable", lambda name, flag: calls.append((name, flag)))
    spec = R.declare_job("fake_job", "EXPERIMENTAL", "d", lambda p: None, resumable=1)   # truthy, not True
    assert spec.resumable is False and calls == [("fake_job", False)]
    spec = R.declare_job("fake_job", "EXPERIMENTAL", "d", lambda p: None, resumable=True)
    assert spec.resumable is True and calls[-1] == ("fake_job", True)
    assert R.CATALOG["fake_job"] is spec and R.status_of("fake_job") == "EXPERIMENTAL"


def test_explicit_authorisation_list_is_not_in_the_catalogue():
    # a name that is not declared cannot be submitted: the gated scientific jobs must stay undeclared
    gated = [n for n in R.REQUIRES_EXPLICIT_AUTHORISATION if " " not in n]
    assert gated and not (set(gated) & set(R.CATALOG))


# In-memory stand-in for the job checkpoint.
class _Checkpoint:
    def __init__(self):
        self.rows = []

    def done(self, key):
        return {r[key] for r in self.rows if key in r}

    def append(self, row):
        self.rows.append(row)


def test_selftest_writes_each_step_once_across_a_restart():
    cp = _Checkpoint()
    ctx = types.SimpleNamespace(params={"steps": 3, "value": "ok", "result_bytes": 4}, checkpoint=cp)
    first = R.selftest(ctx)
    again = R.selftest(ctx)      # a restarted run sees the finished steps and writes nothing new
    assert len(cp.rows) == 3 and first["steps_done"] == again["steps_done"] == 3
    assert first["value"] == "ok" and first["padding"] == "xxxx"


def test_selftest_failure_uses_requested_text_or_default():
    cp = _Checkpoint()
    with pytest.raises(RuntimeError, match="boom"):
        R.selftest(types.SimpleNamespace(params={"fail": True, "error_text": "boom"}, checkpoint=cp))
    with pytest.raises(RuntimeError, match="selftest failure requested"):
        R.selftest(types.SimpleNamespace(params={"fail": True}, checkpoint=cp))
