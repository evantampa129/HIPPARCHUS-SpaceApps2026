"""Contract tests for the read-only candidate API. Offline: the evidence directory is a tmp copy."""

import hashlib
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import candidates_api as ca

CID = "hc-0123456789ab"
CID2 = "hc-ba9876543210"


# Make one measurement record with the given significance.
def _meas(sig):
    return {"pair_kind": "comparison", "obs_a": "A_1", "obs_b": "B_1", "mjd_a": 1.0, "mjd_b": 2.0,
            "lambda_a_um": 1.1, "lambda_b_um": 1.2, "flux_a": 0.1, "flux_b": 2.0, "err_a": 0.1, "err_b": 0.2,
            "delta_flux": 1.9, "delta_flux_err": 0.2, "significance": sig, "group": "visit0",
            "source_kind": "detected", "reason": "flagged pixel in aperture"}


# Make one candidate record, with an optional reliability block.
def _rec(cid, reliability=None):
    r = {"candidate_id": cid, "state": "NEW", "field": "f", "ra": 10.0, "dec": 20.0,
         "statistic": {"name": "nominal significance, uncalibrated", "max_abs": 9.5},
         "n_tests_in_run": 5, "measurements": [_meas(9.5), _meas(float("nan"))],
         "negative_controls": {"blank_sky": "x"},
         "limitations": ["first limitation", "second"]}
    if reliability is not None:
        r["reliability"] = reliability
    return r


# Write a candidates file to a temporary evidence folder and point the API at it.
@pytest.fixture
def evidence(tmp_path, monkeypatch):
    rel = {"category": "REQUIRES_REVIEW", "reasons": ["why"], "p_value_record": {"status": "NUMERICAL_ONLY"}}
    cands = {"candidates": [_rec(CID, rel), _rec(CID2), {"candidate_id": "../../etc/passwd"}]}
    (tmp_path / ca.CANDIDATES_FILE).write_text(json.dumps(cands))
    (tmp_path / ca.INVESTIGATION_FILE).write_text(json.dumps(
        {"label": "dev", "candidate_1": {"candidate_id": CID, "reading": "stored reading text"}}))
    (tmp_path / ca.SINGLE_PIXEL_FILE).write_text(json.dumps({"label": "single pixel", "reading": "pixel text"}))
    monkeypatch.setattr(ca, "EVIDENCE_DIR", tmp_path)
    return tmp_path


# Test client for the candidates router.
@pytest.fixture
def client(evidence):
    app = FastAPI()
    app.include_router(ca.router)
    return TestClient(app)


# ---- the pure status rule ----

@pytest.mark.parametrize("record,status", [
    ({}, "INCONCLUSIVE"),
    ({"reliability": {}}, "INCONCLUSIVE"),
    ({"reliability": {"category": "DISCOVERY"}}, "INCONCLUSIVE"),
    ({"reliability": {"category": None}}, "INCONCLUSIVE"),
    *[({"reliability": {"category": c}}, c) for c in ca.STATUSES],
])
def test_status_category(record, status):
    s = ca.derive_status(record)
    assert s["scientific_status"] == status
    assert s["is_discovery"] is False


def test_statistical_validity_strings():
    assert ca.derive_status({})["statistical_validity"] == "NOT_CALIBRATED: nominal significance only; no valid p-value"
    for st in (None, "NUMERICAL_ONLY", "UNCALIBRATED_SCORE", "MATCHED"):
        rec = {"reliability": {"category": "SUPPORTED_CANDIDATE", "p_value_record": {"status": st}}}
        assert ca.derive_status(rec)["statistical_validity"] == ca.VALIDITY_NOT_CALIBRATED
    rec = {"reliability": {"p_value_record": {"status": "ASSUMPTIONS_STATED_UNVERIFIED"}}}
    assert ca.derive_status(rec)["statistical_validity"] == "assumptions stated, not verified"
    assert ca.derive_status(rec)["is_discovery"] is False


def test_status_rule_tolerates_garbage():
    assert ca.derive_status({"reliability": "x"})["scientific_status"] == "INCONCLUSIVE"
    assert ca.derive_status({"reliability": {"p_value_record": 3}})["is_discovery"] is False


# ---- endpoints ----

def test_list(client):
    j = client.get("/api/candidates").json()
    assert j["notice"] == "Candidates are not confirmed discoveries; hipparchus is not endorsed by NASA."
    assert [c["candidate_id"] for c in j["candidates"]] == [CID, CID2]  # the malformed id is dropped
    a, b = j["candidates"]
    assert a["status"]["scientific_status"] == "REQUIRES_REVIEW" and b["status"]["scientific_status"] == "INCONCLUSIVE"
    assert all(c["status"]["is_discovery"] is False for c in j["candidates"])
    assert a["n_measurements"] == 2 and a["max_abs_nominal_significance"] == 9.5
    assert a["headline_limitation"] == "first limitation"
    assert {"ra", "dec", "field", "state"} <= set(a)


def test_detail(client, evidence):
    j = client.get(f"/api/candidates/{CID}").json()
    assert j["status"]["is_discovery"] is False
    assert j["status"]["statistical_validity"] == ca.VALIDITY_NOT_CALIBRATED
    m = j["measurements"]
    assert m[0]["obs_a"] == "A_1" and m[0]["nominal_significance"] == 9.5 and m[0]["quality_note"]
    assert m[1]["nominal_significance"] is None  # NaN is not valid JSON
    assert j["limitations"] == ["first limitation", "second"]
    assert [e["text"] for e in j["investigation"]] == ["stored reading text", "pixel text"]
    raw = (evidence / ca.CANDIDATES_FILE).read_bytes()
    prov = {p["path"].rsplit("/", 1)[-1]: p for p in j["provenance"]}
    assert prov[ca.CANDIDATES_FILE]["sha256"] == hashlib.sha256(raw).hexdigest()
    assert set(prov) == {ca.CANDIDATES_FILE, ca.INVESTIGATION_FILE, ca.SINGLE_PIXEL_FILE}


def test_detail_without_investigation(client):
    j = client.get(f"/api/candidates/{CID2}").json()
    assert j["investigation"] == []
    assert [p["path"].rsplit("/", 1)[-1] for p in j["provenance"]] == [ca.CANDIDATES_FILE]


def test_unknown_and_invalid_ids(client):
    assert client.get("/api/candidates/hc-ffffffffffff").status_code == 404
    for bad in ("hc-0123456789AB", "hc-0123456789a", "hc-0123456789abc", "x", "..%2F..%2Fetc%2Fpasswd",
                "hc-0123456789ab%2F..", "%2e%2e"):
        assert client.get(f"/api/candidates/{bad}").status_code == 404, bad


def test_read_only(client):
    for method in ("post", "put", "delete", "patch"):
        assert getattr(client, method)(f"/api/candidates/{CID}").status_code == 405
        assert getattr(client, method)("/api/candidates").status_code == 405


def test_size_limit_and_bad_files(client, evidence, monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(ca, "MAX_FILE_BYTES", 10)
        assert client.get("/api/candidates").status_code == 500
    (evidence / ca.CANDIDATES_FILE).write_text("{not json")
    assert client.get("/api/candidates").status_code == 500
    (evidence / ca.CANDIDATES_FILE).unlink()
    assert client.get("/api/candidates").status_code == 404


def test_serve_wiring_keeps_existing_routes():
    from hipparchus import serve
    c = TestClient(serve.app)
    assert c.get("/api/targets").status_code == 200  # the mounted api is unchanged
    r = c.get("/api/candidates")
    assert r.status_code == 200 and r.json()["notice"] == ca.NOTICE
