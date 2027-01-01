"""Contracts of the primary user journey (Explore -> Discover -> Analyze -> Verify).

The legacy routes (/observations, /analyze) have no Pydantic response model, so we check the real responses against the TypeScript
interfaces the page declares in frontend/src/api.ts (every non-optional field must be present with the declared kind), plus the
shared status vocabulary and the identifier rules. We never add fields to a response to satisfy the page."""

import json
import math
import re
import socket
from pathlib import Path

import httpx
import pytest
import test_api_contracts as T
from fastapi.testclient import TestClient
from hipparchus import archive, candidates_api, evidence_api

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "frontend" / "src"
DEMO = ROOT / "demo" / "offline"
FIXTURE = Path(__file__).parent / "fixtures" / "sia_dr1_barnard.xml"

KIND = {"number": (int, float), "string": (str,), "boolean": (bool,), "array": (list,), "object": (dict,)}


def check_against_ts(file: str, ts_name: str, payload: dict, label: str) -> list[str]:
    """Every non-optional TS field is present; its declared kind (and null-ness) matches the value."""
    ifaces, aliases = T.parse_ts((SRC / file).read_text())
    problems = []
    for name, (optional, text) in T.ts_fields(ts_name, ifaces).items():
        t = T.ts_type(text, aliases)
        if name not in payload:
            if not optional:
                problems.append(f"{label}: required field {name!r} is missing")
            continue
        v = payload[name]
        if v is None:
            if not t["null"] and not optional:
                problems.append(f"{label}: {name!r} is null but the page does not allow null")
        elif t["kind"] and not isinstance(v, KIND[t["kind"]]):
            problems.append(f"{label}: {name!r} is {type(v).__name__}, the page declares {t['kind']}")
        elif t["literals"] is not None and v not in t["literals"]:
            problems.append(f"{label}: {name!r}={v!r} is not in {t['literals']}")
    return problems


# True when every number inside a nested value is finite.
def finite(x) -> bool:
    if isinstance(x, float):
        return math.isfinite(x)
    if isinstance(x, dict):
        return all(finite(v) for v in x.values())
    if isinstance(x, list):
        return all(finite(v) for v in x)
    return True


# A test client with the listing folders moved to a temporary directory and no sleeping.
@pytest.fixture
def client(tmp_path, monkeypatch):
    from hipparchus import api
    monkeypatch.setattr(archive, "MANIFEST_DIR", tmp_path / "tracked")
    monkeypatch.setattr(archive, "RUNTIME_MANIFEST_DIR", tmp_path / "runtime")
    monkeypatch.setattr(archive.time, "sleep", lambda s: None)
    return TestClient(api.app)


def test_observations_contract_for_live_cached_and_unavailable_answers(client, monkeypatch):
    body = FIXTURE.read_bytes()
    ra, dec = 269.452, 4.693
    monkeypatch.setattr(archive.httpx, "get", lambda url, params, timeout: httpx.Response(200, content=body, request=httpx.Request("GET", url)))
    live = client.get("/observations", params={"ra": ra, "dec": dec}).json()
    assert live["archive_status"] == "live" and check_against_ts("api.ts", "Observations", live, "live") == []

    # Stand-in for an HTTP call to an archive that cannot be reached.
    def down(url, params, timeout):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(archive.httpx, "get", down)
    cached = client.get("/observations", params={"ra": ra, "dec": dec}).json()
    assert cached["archive_status"] == "cached" and check_against_ts("api.ts", "Observations", cached, "cached") == []
    other = client.get("/observations", params={"ra": 10.0, "dec": 10.0}).json()
    assert other["archive_status"] == "unavailable" and check_against_ts("api.ts", "Observations", other, "unavailable") == []
    assert all(finite(x) for x in (live, cached, other))


def test_observations_rejects_out_of_range_coordinates(client):
    for params in ({"ra": 360, "dec": 0}, {"ra": -1, "dec": 0}, {"ra": 0, "dec": 91}, {"ra": "x", "dec": 0}, {"ra": float("nan"), "dec": 0}):
        assert client.get("/observations", params=params).status_code == 422


@pytest.mark.skipif(not (DEMO / "DEMO_MANIFEST.json").is_file(), reason="demo/offline is not present in this checkout")
def test_analysis_contract_on_the_demonstration_data(monkeypatch):
    from hipparchus import api, cutouts, serve
    monkeypatch.setattr(archive, "OFFLINE", True)
    monkeypatch.setattr(cutouts, "OFFLINE", True)
    monkeypatch.setattr(archive, "RUNTIME_MANIFEST_DIR", DEMO / "manifests")
    monkeypatch.setattr(cutouts, "CACHE_DIR", DEMO / "cache")
    api._RESULTS.clear()
    monkeypatch.setattr(socket.socket, "connect", lambda *a, **k: (_ for _ in ()).throw(AssertionError("network")))
    r = TestClient(serve.app).get("/api/analyze", params={"ra": 76.956, "dec": 30.401, "detector": "SPHEREx-D1"})
    a = r.json()
    assert r.status_code == 200 and check_against_ts("api.ts", "Analysis", a, "analysis") == []
    for e in a["epochs"]:
        assert check_against_ts("api.ts", "Epoch", e, e["obs_id"]) == []
    for p in a["comparisons"]:
        assert check_against_ts("api.ts", "Pair", p, f"pair {p.get('pair_id')}") == []
    assert finite(a)
    assert not re.search(r"/home/|/tmp/", json.dumps(a)), "an internal path leaked into the analysis"


def test_status_vocabulary_is_one_set_in_python_and_typescript():
    _, ev_alias = T.parse_ts((SRC / "evidence.ts").read_text())
    from typing import get_args
    assert set(ev_alias["ModuleStatus"]) == set(get_args(evidence_api.ModuleStatus)) == {"BLOCKED", "EXPERIMENTAL", "NOT_CALIBRATED"}
    assert set(ev_alias["CandidateStatus"]) == set(get_args(candidates_api.ScientificStatus))
    assert set(ev_alias["EvidenceState"]) == set(get_args(evidence_api.EvidenceState))
    assert set(ev_alias["ArtifactCheck"]) == set(get_args(evidence_api.ArtifactCheck))
    # no status anywhere claims validation
    for name in ("ModuleStatus", "CandidateStatus"):
        assert not any("VALID" in v and "NOT" not in v and "UN" not in v for v in ev_alias[name]), name


def test_frontend_never_builds_a_link_from_server_text():
    # The reproduction links are built from a validated id, never from a URL string the server sends.
    ts = (SRC / "evidence.ts").read_text()
    assert "reproLinks" in ts and 'CASE_ID = /^[a-z0-9_]{1,40}$/' in ts
    repro = (SRC / "Reproduction.tsx").read_text()
    assert "c.bundle" not in repro and "c.report" not in repro


@pytest.mark.parametrize("path", ["/api/analysis/zzzz/epoch/2025W36_1A_0233_2.png", "/api/analysis/../epoch/x.png", "/api/analysis/0000000000000000/epoch/..%2f..%2fetc.png",
                                  "/api/analysis/0000000000000000/pair/999/diff.png"])
def test_analysis_artifact_routes_return_clean_errors_for_unknown_ids(path):
    from hipparchus import serve
    r = TestClient(serve.app).get(path)
    assert r.status_code in (404, 422) and "/home/" not in r.text and "Traceback" not in r.text
