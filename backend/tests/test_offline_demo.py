"""The offline demonstration dataset (demo/offline): integrity, determinism, no network, explicit unavailable states.

The dataset is built by scripts/build_offline_demo.py from cutouts already in the local cache. It is large (about 44 MB) and its
redistribution terms are unverified, so a checkout may not contain it: these tests then SKIP, unless HIPPARCHUS_DEMO_REQUIRED=1
(then a missing dataset is a failure)."""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from hipparchus.protection import is_protected_name

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "demo" / "offline"
SCRIPT = ROOT / "backend" / "scripts" / "build_offline_demo.py"
C1, C2 = "hc-6f2e8ca680bf", "hc-8df9b490a668"

if not (DEMO / "DEMO_MANIFEST.json").is_file():
    if os.environ.get("HIPPARCHUS_DEMO_REQUIRED") == "1":
        pytest.fail("demo/offline is missing and HIPPARCHUS_DEMO_REQUIRED=1", pytrace=False)
    pytest.skip("demo/offline is not present in this checkout", allow_module_level=True)

MANIFEST = json.loads((DEMO / "DEMO_MANIFEST.json").read_text())


# The real app in offline mode on the demonstration data, with network connections forbidden.
@pytest.fixture
def client(monkeypatch):
    """The real application in offline mode on the demonstration data, with every network connection forbidden."""
    from hipparchus import api, archive, cutouts, serve

    # Fail the test if anything tries to open a network connection.
    def no_network(*a, **k):
        raise AssertionError("network access attempted in offline demonstration mode")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    monkeypatch.setattr(archive, "OFFLINE", True)
    monkeypatch.setattr(cutouts, "OFFLINE", True)
    monkeypatch.setattr(archive, "RUNTIME_MANIFEST_DIR", DEMO / "manifests")
    monkeypatch.setattr(cutouts, "CACHE_DIR", DEMO / "cache")
    monkeypatch.setenv("HIPPARCHUS_CACHE_DIR", str(DEMO / "cache"))
    monkeypatch.setenv("HIPPARCHUS_DEMO_DIR", "demo/offline")
    api._RESULTS.clear()
    return TestClient(serve.app)


def test_the_dataset_matches_its_manifest():
    r = subprocess.run([sys.executable, str(SCRIPT), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_the_manifest_records_provenance_and_does_not_overclaim():
    assert MANIFEST["scientific_status"] == "EXPERIMENTAL" and "validates" in MANIFEST["not_a_validation"]
    assert MANIFEST["redistribution"]["status"] == "UNVERIFIED"
    assert set(MANIFEST["provenance"]["dois"]) == {"spherex_dr1", "spherex_qr3"}
    assert len(MANIFEST["files"]) == 11 and MANIFEST["total_bytes"] < 60e6
    for f in MANIFEST["files"]:
        assert re.fullmatch(r"[0-9a-f]{64}", f["fits_sha256"]) and f["cutout_url"].startswith("https://irsa.ipac.caltech.edu/")
    assert "PROTECTED" not in json.dumps(MANIFEST) and not is_protected_name(json.dumps(MANIFEST))
    assert any("All-Sky Explorer" in u for u in MANIFEST["unavailable_offline"])


def test_the_demo_listings_keep_the_stored_observation_records_verbatim():
    for l in MANIFEST["listings"]:
        demo = json.loads((DEMO / l["file"]).read_text())
        src = json.loads((ROOT / "data" / "manifests" / Path(l["file"]).name).read_text())
        by = {(o["obs_id"], o["detector"]): o for o in src["observations"]}
        assert demo["demo_subset"]["original_n_observations"] == len(src["observations"]) == l["n_original"]
        for o in demo["observations"]:
            assert o == by[(o["obs_id"], o["detector"])], "an observation record was altered"
        assert len(demo["observations"]) == l["n_kept"]


def test_rw_aur_analysis_is_deterministic_and_equals_the_pinned_numbers(client):
    o = client.get("/api/observations", params={"ra": 76.956, "dec": 30.401}).json()
    assert o["archive_status"] == "cached" and len(o["observations"]) == 4 and o["per_detector"] == {"SPHEREx-D1": 4}
    a = client.get("/api/analyze", params={"ra": 76.956, "dec": 30.401, "detector": "SPHEREx-D1"}).json()
    assert (a["n_epochs"], a["n_usable"], len(a["comparisons"]), a["refused_pairs"]) == (4, 4, 3, {"wavelength_mismatch": 3})
    got = {(c["a"], c["b"]): c["significance"] for c in a["comparisons"]}
    expected = {("2025W36_1A_0233_2", "2026W10_2B_0591_3"): 80.26654611537782, ("2025W36_1A_0233_2", "2026W37_1A_0234_2"): 173.47512584247258,
                ("2026W10_2B_0591_4", "2026W37_1A_0234_2"): 80.26793834819547}
    assert got.keys() == expected.keys()
    for k, v in expected.items():
        assert got[k] == pytest.approx(v, rel=1e-9)
    assert {frozenset(p) for p in MANIFEST["listings"][0]["comparable_pairs"]} == {frozenset(k) for k in expected}   # orientation is by time in the API


def test_barnard_is_refused_not_compared(client):
    a = client.get("/api/analyze", params={"ra": 269.4463, "dec": 4.7667, "detector": "SPHEREx-D6"}).json()
    assert a["n_epochs"] == 2 and a["n_usable"] == 0 and a["comparisons"] == []


def test_a_position_outside_the_demo_is_an_explicit_unavailable_state(client):
    o = client.get("/api/observations", params={"ra": 133.76, "dec": -7.2424}).json()
    assert o["archive_status"] == "unavailable" and o["observations"] == [] and o["sources"] == [] and o["errors"]
    r = client.get("/api/analyze", params={"ra": 133.76, "dec": -7.2424, "detector": "SPHEREx-D6"})
    assert r.status_code == 503 and "Offline demonstration" in r.json()["detail"]


def test_queries_in_offline_mode_do_not_create_files(client, tmp_path):
    before = sorted(p.name for p in (DEMO / "manifests").iterdir()) + sorted(p.name for p in (DEMO / "cache").iterdir())
    client.get("/api/observations", params={"ra": 10.0, "dec": 10.0})
    client.get("/api/analyze", params={"ra": 133.76, "dec": -7.2424, "detector": "SPHEREx-D6"})
    after = sorted(p.name for p in (DEMO / "manifests").iterdir()) + sorted(p.name for p in (DEMO / "cache").iterdir())
    assert before == after


def test_candidate_cutouts_are_offered_only_when_stored(client):
    one = client.get(f"/api/candidates/{C1}/cutouts").json()["cutouts"]
    two = client.get(f"/api/candidates/{C2}/cutouts").json()["cutouts"]
    assert len(one) == 5 and len(two) == 3 and {c["obs_id"] for c in two} <= {c["obs_id"] for c in one}
    r = client.get(f"/api/candidates/{C1}/cutouts/{one[0]['obs_id']}")
    assert r.status_code == 200 and r.json()["provenance"]["path"].startswith("demo/offline/cache/")
    assert "/home/" not in r.text and "/tmp/" not in r.text


def test_demo_status_reports_every_file_as_verified_and_leaks_no_path(client):
    j = client.get("/api/evidence/demo").json()
    assert j["enabled"] is True and j["all_verified"] is True and len(j["files"]) == 11 and j["is_discovery"] is False and j["validated"] is False
    assert j["redistribution_status"] == "UNVERIFIED" and j["reason"] is None
    assert "/home/" not in json.dumps(j) and "/tmp/" not in json.dumps(j)
    for f in j["files"]:
        assert f["fits_sha256"] and f["check"] == "verified"


def test_demo_status_detects_a_modified_and_a_missing_file(tmp_path, monkeypatch):
    from hipparchus import evidence_api
    copy = tmp_path / "demo"
    shutil.copytree(DEMO, copy)
    monkeypatch.setenv("HIPPARCHUS_DEMO_DIR", str(copy))
    monkeypatch.setattr(evidence_api, "_DEMO_HASHES", {})
    app = __import__("fastapi").FastAPI()
    app.include_router(evidence_api.router)
    c = TestClient(app)
    assert c.get("/api/evidence/demo").json()["all_verified"] is True
    f0, f1 = MANIFEST["files"][0], MANIFEST["files"][1]
    p0 = copy / "cache" / f"{f0['cache_key']}.fits"
    b = bytearray(p0.read_bytes())
    b[len(b) // 2] ^= 0xFF          # flip one byte in the middle: same size, different content
    p0.write_bytes(bytes(b))
    (copy / "cache" / f"{f1['cache_key']}.fits").unlink()
    j = c.get("/api/evidence/demo").json()
    states = {f["obs_id"]: f["check"] for f in j["files"]}
    assert j["all_verified"] is False and "differs" in j["reason"] and states[f0["obs_id"]] == "hash_mismatch" and states[f1["obs_id"]] == "missing"


def test_demo_status_is_disabled_by_default(monkeypatch):
    from hipparchus import evidence_api
    monkeypatch.delenv("HIPPARCHUS_DEMO_DIR", raising=False)
    app = __import__("fastapi").FastAPI()
    app.include_router(evidence_api.router)
    j = TestClient(app).get("/api/evidence/demo").json()
    assert j["enabled"] is False and j["all_verified"] is None and j["files"] == []


def test_the_demo_manifest_models_match_the_typescript_types():
    import test_api_contracts as T
    from fastapi import FastAPI
    from hipparchus import evidence_api
    app = FastAPI()
    app.include_router(evidence_api.router)
    spec = app.openapi()
    assert [p for n in ("DemoFile", "DemoStatus") for p in T.compare("evidence.ts", n, n, spec)] == []


def test_a_demo_exposure_leads_to_its_candidates_and_the_stored_cutout_is_available(client):
    j = client.get("/api/evidence/exposures/2026W38_1A_0673_1").json()
    assert {c["candidate_id"] for c in j["candidates"]} == {C1, C2} and all(c["cutout_available"] for c in j["candidates"])
    assert any(f["obs_id"] == "2026W38_1A_0673_1" and f["role"] == "candidate_exposure" for f in MANIFEST["files"])
    # an RW Aurigae demo epoch is NOT related to any candidate
    k = client.get("/api/evidence/exposures/2025W36_1A_0233_2").json()
    assert k["candidates"] == [] and k["unavailable"]["reason"]
