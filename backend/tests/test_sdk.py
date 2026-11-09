"""SDK contract tests: online (FastAPI TestClient) and offline must agree, and the scientific status rules hold."""

import dataclasses
import json
import re
from pathlib import Path

import hipparchus_sdk as sdk
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import candidates_api as ca
from hipparchus import manifest as mf
from hipparchus_sdk import types as T

# Two candidate ids in the server's format.
CID = "hc-0123456789ab"
CID2 = "hc-ba9876543210"


# One measurement record of a candidate with the given significance.
def _meas(sig):
    return {"pair_kind": "comparison", "obs_a": "A_1", "obs_b": "B_1", "mjd_a": 1.0, "mjd_b": 2.0, "lambda_a_um": 1.1,
            "lambda_b_um": 1.2, "flux_a": 0.1, "flux_b": 2.0, "err_a": 0.1, "err_b": 0.2, "delta_flux": 1.9,
            "delta_flux_err": 0.2, "significance": sig, "group": "visit0", "source_kind": "detected", "reason": "flag"}


# One candidate record with two measurements, optionally with a reliability block.
def _rec(cid, rel=None):
    r = {"candidate_id": cid, "state": "NEW", "field": "f", "ra": 10.0, "dec": 20.0,
         "statistic": {"name": "nominal significance, uncalibrated", "max_abs": 9.5}, "n_tests_in_run": 5,
         "measurements": [_meas(9.5), _meas(float("nan"))], "negative_controls": {"blank_sky": "x"}, "limitations": ["first", "second"]}
    if rel:
        r["reliability"] = rel
    return r


# Write a small set of evidence files (two candidates, notes and a manifest) into a temporary folder.
@pytest.fixture
def evidence(tmp_path):
    rel = {"category": "REQUIRES_REVIEW", "reasons": ["why"], "p_value_record": {"status": "NUMERICAL_ONLY"}}
    (tmp_path / ca.CANDIDATES_FILE).write_text(json.dumps({"candidates": [_rec(CID, rel), _rec(CID2)]}))
    (tmp_path / ca.INVESTIGATION_FILE).write_text(json.dumps({"label": "dev", "candidate_1": {"candidate_id": CID, "reading": "text"}}))
    (tmp_path / ca.SINGLE_PIXEL_FILE).write_text(json.dumps({"label": "sp", "reading": "pixel"}))
    (tmp_path / ca.MANIFEST_FILE).write_text(json.dumps({"exposures": [{"obs_id": "A_1", "detector": "D1", "mjd_mid": 1.5}]}))
    return tmp_path


# An SDK client that talks to the candidates router through a test client.
@pytest.fixture
def remote(evidence, monkeypatch):
    monkeypatch.setattr(ca, "EVIDENCE_DIR", evidence)
    app = FastAPI()
    app.include_router(ca.router)
    return sdk.RemoteClient(http=TestClient(app))


# An SDK client that reads the same evidence files directly from disk.
@pytest.fixture
def offline(evidence):
    return sdk.OfflineClient(evidence)


# ---------- online == offline ----------

def test_online_and_offline_return_identical_objects(remote, offline):
    assert remote.list_candidates() == offline.list_candidates()
    assert remote.get_candidate(CID) == offline.get_candidate(CID)
    assert remote.get_candidate(CID2) == offline.get_candidate(CID2)
    assert remote.list_cutouts(CID) == offline.list_cutouts(CID)


def test_offline_restores_the_module_directory(offline):
    before = ca.EVIDENCE_DIR
    offline.list_candidates()
    assert ca.EVIDENCE_DIR == before
    with pytest.raises(sdk.NotFound):
        offline.get_candidate("hc-ffffffffffff")
    assert ca.EVIDENCE_DIR == before


@pytest.mark.parametrize("which", ["remote", "offline"])
def test_status_is_carried_through_unchanged(which, request):
    c = request.getfixturevalue(which)
    a, b = c.list_candidates().candidates
    assert (a.status.scientific_status, a.status.is_discovery, a.status.statistical_validity) == (
        "REQUIRES_REVIEW", False, ca.VALIDITY_NOT_CALIBRATED)
    assert a.status.status_reasons == ("why",)
    assert b.status.scientific_status == "INCONCLUSIVE" and b.status.is_discovery is False
    d = c.get_candidate(CID)
    assert d.status == a.status and d.notice == ca.NOTICE
    assert d.statistic == {"name": "nominal significance, uncalibrated", "max_abs": 9.5}
    assert d.measurements[1].nominal_significance is None          # NaN stays absent, it is not turned into a number
    assert [i.text for i in d.investigation] == ["text", "pixel"] and len(d.provenance) == 3


def test_cutout_list(remote):
    cl = remote.list_cutouts(CID)
    assert [c.obs_id for c in cl.cutouts] == ["A_1"] and cl.cutouts[0].roles[0].startswith("measurement")
    assert cl.max_stamp_pixels == ca.STAMP_MAX


# ---------- never a probability, never a discovery ----------

def test_no_probability_vocabulary_in_the_types():
    for cls in (T.Status, T.Measurement, T.CandidateSummary, T.CandidateDetail):
        for f in dataclasses.fields(cls):
            assert not re.search(r"prob|p_value|pvalue|confidence|likelihood", f.name), f.name
    assert not [n for n in dir(T.CandidateDetail) if re.search(r"prob|p_value", n)]


def test_description_never_presents_significance_as_probability(remote):
    for text in (remote.list_candidates().candidates[0].describe(), remote.get_candidate(CID).describe()):
        assert "not a probability" in text and "not a discovery" in text and "%" not in text
    assert "not a probability" in T.format_significance(9.5)
    assert T.format_significance(None) == "n/a"


def test_is_discovery_true_is_refused():
    base = {"scientific_status": "X", "is_discovery": True, "statistical_validity": "v", "status_reasons": [], "note": None}
    with pytest.raises(T.ContractViolation):
        T.Status.parse(base)
    for bad in ("false", 0, None):
        with pytest.raises(T.ContractViolation):
            T.Status.parse({**base, "is_discovery": bad})
    assert T.Status.parse({**base, "is_discovery": False}).is_discovery is False


def test_server_sending_a_discovery_is_a_contract_violation(evidence, monkeypatch):
    monkeypatch.setattr(ca, "EVIDENCE_DIR", evidence)
    monkeypatch.setattr(ca, "derive_status", lambda r: {"scientific_status": "SUPPORTED_CANDIDATE", "is_discovery": True, "statistical_validity": "x",
                         "status_reasons": [], "note": None})
    app = FastAPI()
    app.include_router(ca.router)
    with pytest.raises(T.ContractViolation):
        sdk.RemoteClient(http=TestClient(app)).list_candidates()


def test_types_are_immutable(remote):
    c = remote.list_candidates().candidates[0]
    with pytest.raises(dataclasses.FrozenInstanceError):
        c.status = None
    with pytest.raises(dataclasses.FrozenInstanceError):
        c.status.is_discovery = True


# ---------- errors and inputs ----------

@pytest.mark.parametrize("bad", ["../../etc/passwd", "hc-0123456789AB", "hc-0123456789ab/cutouts", "", "hc-12", "x" * 500])
def test_ids_are_validated_before_any_request(remote, offline, bad):
    for c in (remote, offline):
        with pytest.raises(ValueError):
            c.get_candidate(bad)
        with pytest.raises(ValueError):
            c.list_cutouts(bad)


def test_not_found_and_server_errors_are_typed(remote, evidence):
    with pytest.raises(sdk.NotFound) as e:
        remote.get_candidate("hc-ffffffffffff")
    assert e.value.status == 404
    (evidence / ca.CANDIDATES_FILE).write_text("{bad")
    with pytest.raises(sdk.ApiError) as e2:
        remote.list_candidates()
    assert e2.value.status == 500 and not isinstance(e2.value, sdk.NotFound)


def test_malformed_body_is_a_contract_violation(evidence):
    import httpx
    t = httpx.MockTransport(lambda req: httpx.Response(200, json={"notice": "n", "candidates": [{"candidate_id": "hc-0123456789ab"}], "provenance": []}))
    with pytest.raises(T.ContractViolation):
        sdk.RemoteClient("http://x", http=httpx.Client(transport=t, base_url="http://x")).list_candidates()
    t = httpx.MockTransport(lambda req: (_ for _ in ()).throw(httpx.ConnectError("down")))
    with pytest.raises(sdk.ApiError) as e:
        sdk.RemoteClient("http://x", http=httpx.Client(transport=t, base_url="http://x")).list_candidates()
    assert e.value.status is None


def test_id_pattern_matches_the_server():
    assert T.ID_PATTERN == ca.ID_PATTERN


# ---------- manifest helper ----------

def _repo_like(tmp_path, evidence):
    """The API reports paths relative to the repository; we mirror that under a tmp root."""
    root = tmp_path / "repo"
    (root / "submission" / "benchmark").mkdir(parents=True)
    for f in (x for x in evidence.iterdir() if x.is_file()):
        (root / "submission" / "benchmark" / f.name).write_bytes(f.read_bytes())
    return root


def test_candidate_manifest_records_status_honestly_and_detects_drift(tmp_path, evidence, remote, monkeypatch):
    root = _repo_like(tmp_path, evidence)
    detail = remote.get_candidate(CID)
    # We rewrite the reported paths as the repository-relative ones the real API would send.
    detail = dataclasses.replace(detail, provenance=tuple(
        dataclasses.replace(p, path=f"submission/benchmark/{Path(p.path).name}") for p in detail.provenance))
    man = sdk.candidate_manifest(detail, exit_status=0, root=root, include_git=False, parameters={"purpose": "test"})
    assert man["run"]["exit_status"] == 0 and man["parameters"]["candidate_id"] == CID
    assert mf.verify(man, root)["ok"]
    assert str(Path.home()) not in json.dumps(man)
    with pytest.raises(TypeError):
        sdk.candidate_manifest(detail, root=root)                      # exit_status is mandatory
    assert sdk.candidate_manifest(detail, exit_status=None, root=root, include_git=False)["run"]["outcome"] == "unknown"
    (root / "submission/benchmark" / ca.CANDIDATES_FILE).write_text("{}")   # local data differs from what the API hashed
    with pytest.raises(sdk.ProvenanceMismatch):
        sdk.candidate_manifest(detail, exit_status=0, root=root, include_git=False)
