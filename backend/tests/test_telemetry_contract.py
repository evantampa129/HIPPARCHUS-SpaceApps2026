import json
from fractions import Fraction

import pytest
from contract_helpers import check_fixture, first_fixture, fixture_params
from m3_contracts import adapter, common, telemetry
from m3_contracts.constants import COUNTER_NAMES, RESOURCE_LIMIT_MAX

# Reference records taken from the contract fixtures.
JOB = first_fixture("telemetry.job", "job_row_ok")
CONTENT = first_fixture("telemetry.ledger", "ledger_grid3_ok")["hypotheses"][0]
OPER = first_fixture("telemetry.pair", "pair_ok")["operational"]
# Every resource-limit field plus the two extra limits.
LIMITS = list(RESOURCE_LIMIT_MAX) + ["blas_threads", "concurrent_jobs"]


@pytest.mark.parametrize("path,wrapper", fixture_params("telemetry.", "valid"))
def test_valid_fixture_accepted(path, wrapper):
    check_fixture(wrapper)


@pytest.mark.parametrize("path,wrapper", fixture_params("telemetry.", "invalid"))
def test_invalid_fixture_rejected_for_the_stated_rule(path, wrapper):
    check_fixture(wrapper)


@pytest.mark.parametrize("field", LIMITS)
def test_every_resource_limit_field_is_mandatory_on_job_and_hypothesis_records(field):
    job = json.loads(json.dumps(JOB)); del job["resource_limits"][field]
    assert any(f"missing required property '{field}'" in e for e in telemetry.validate_job_row(job))
    content = json.loads(json.dumps(CONTENT)); del content["resource_limits"][field]
    assert any(f"missing required property '{field}'" in e for e in telemetry.validate_hypothesis_content(content))


def test_resource_limits_block_itself_is_mandatory_and_capped():
    assert set(JOB["resource_limits"]) == set(LIMITS)
    for rec, fn in ((JOB, telemetry.validate_job_row), (CONTENT, telemetry.validate_hypothesis_content)):
        broken = json.loads(json.dumps(rec)); del broken["resource_limits"]
        assert any("resource_limits" in e for e in fn(broken))
    assert RESOURCE_LIMIT_MAX["job_wall_seconds"] == 12 and RESOURCE_LIMIT_MAX["global_wall_seconds"] == 600
    assert RESOURCE_LIMIT_MAX["memory_hard_limit_mib"] == 1024 and RESOURCE_LIMIT_MAX["max_tasks"] == 8


# Build a job row and one ledger row per scheduled q for a family and arm.
def _ledger(family, arm, drop=None):
    job = json.loads(json.dumps(JOB))
    qs = adapter.expected_q_schedule(family, arm)
    job.update(arm=arm, family=family, q_inverse_au_exact=qs, attempted_hypotheses=len(qs),
               completed_hypotheses=len(qs), job_id=f"job-{arm}-{family}")
    rows = []
    for i, q in enumerate(qs):
        c = json.loads(json.dumps(CONTENT))
        c.update(arm=arm, family=family, q_inverse_au_exact=q, q_float_hex=float(Fraction(q)).hex())
        c["key"] = {"job_id": job["job_id"], "attempt_id": job["attempt_id"], "index": i}
        rows.append(c)
    return job, rows


@pytest.mark.parametrize("family,arm,n", [("main", "grid_1", 1), ("main", "grid_3", 3), ("main", "grid_full", 6),
                                          ("wide", "grid_full", 20), ("near", "grid_full", 49)])
def test_one_line_per_hypothesis_for_1_3_6_20_49(family, arm, n):
    job, rows = _ledger(family, arm)
    assert len(rows) == n and telemetry.validate_job_ledger(job, rows) == []
    assert any("exactly" in e for e in telemetry.validate_job_ledger(job, rows[:-1]))
    assert any("exactly" in e for e in telemetry.validate_job_ledger(job, rows + [rows[-1]]))
    if n > 1:
        swapped = list(rows); swapped[0], swapped[1] = swapped[1], swapped[0]
        assert any("order" in e for e in telemetry.validate_job_ledger(job, swapped))
        # q/index mapping: the 49-value case cannot hide a swapped q under the right index
        bad = json.loads(json.dumps(rows)); bad[0]["q_inverse_au_exact"], bad[1]["q_inverse_au_exact"] = \
            bad[1]["q_inverse_au_exact"], bad[0]["q_inverse_au_exact"]
        bad[0]["q_float_hex"], bad[1]["q_float_hex"] = bad[1]["q_float_hex"], bad[0]["q_float_hex"]
        assert any("ordered q" in e for e in telemetry.validate_job_ledger(job, bad))


def test_failed_or_partial_hypotheses_never_enter_an_ok_job():
    job, rows = _ledger("main", "grid_3")
    rows[1] = json.loads(json.dumps(rows[1])); rows[1].update(status="BUDGET_EXCEEDED", outcome_available=False,
                                                              output_sha256=None)
    rows[1]["counters"]["n_accepted_sets"] = 4  # partial candidates exist...
    assert telemetry.validate_job_ledger(job, rows) != []  # ...but the job cannot be OK


def test_content_and_operational_files_are_separated_by_a_content_hash():
    assert not any(any(t in k for t in telemetry.CONTENT_FORBIDDEN_KEYS) for k in CONTENT)
    pair = telemetry.validate_hypothesis_pair(CONTENT, OPER)
    assert pair == []
    louder = dict(OPER, pid=99999, host_load_1min=9.9, monotonic_wall_s=7.0)
    assert telemetry.validate_hypothesis_pair(CONTENT, louder) == []  # operational noise leaves the content hash alone
    assert louder["content_sha256"] == common.canonical_sha256(CONTENT)
    changed = dict(CONTENT, geometry="other")
    assert telemetry.validate_hypothesis_pair(changed, OPER) != []  # content change breaks the link


def test_hex_ieee_q_round_trips_for_every_scheduled_q():
    for fam in ("main", "wide", "near"):
        for q in adapter.expected_q_schedule(fam, "grid_full"):
            assert float.fromhex(float(Fraction(q)).hex()) == float(Fraction(q))


def test_counter_set_is_the_declared_one_and_unknowns_need_reasons():
    assert set(CONTENT["counters"]) == set(COUNTER_NAMES)
    assert CONTENT["counters"]["edges"] is None and CONTENT["counter_null_reasons"]["edges"]
    assert CONTENT["counters_provenance"]["source"] and CONTENT["counters_provenance"]["stage"]


def test_shipped_telemetry_fixtures_never_claim_a_real_approval():
    for _, w in common.load_fixtures("telemetry"):
        doc = w["document"]
        if w["contract"] == "telemetry.run_manifest" and w["kind"] == "valid":
            assert doc["approval_id"].startswith("FIXTURE-") and doc["reviewer_freeze_receipt"].startswith("FIXTURE-")
            assert doc["fixture"] is True
