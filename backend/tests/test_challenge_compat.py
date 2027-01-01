"""Epoch-compatibility endpoint used by the challenge views: it must be the production rule, offline."""

from dataclasses import replace
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import api, api_explore, archive, compare, quality

FX = Path(__file__).parent / "fixtures"
RW_AUR = (76.956, 30.401)
app = FastAPI()
app.include_router(api_explore.router)
client = TestClient(app)
AID = "0123456789abcdee"


# Analysis of the stored RW Aur pair plus fake neighbours, used by the compatibility tests.
@pytest.fixture
def analysis():
    a = quality.load(str(FX / "rwaur_d1_2025.fits"), "2025W36_1A_0233_3", *RW_AUR)
    b = quality.load(str(FX / "rwaur_d1_2026.fits"), "2026W37_1A_0234_3", *RW_AUR)
    c = compare.compare(a, b)
    # Two synthetic neighbours of epoch a: one far in wavelength, one on another detector.
    far = replace(a, obs_id="far_in_lambda", wavelength_um=a.wavelength_um + 0.3)
    other = replace(a, obs_id="other_detector", detector=a.detector + 1)
    full = {"_epochs": [a, b, far, other], "comparisons": [c], "null_tests": [], "refused_pairs": {}}
    with api._LOCK:
        api._RESULTS[AID] = {"full": full, "public": {}}
    yield a, b
    with api._LOCK:
        api._RESULTS.pop(AID, None)


def test_compat_marks_the_measured_pair_and_refuses_the_others(analysis):
    a, b = analysis
    d = client.get(f"/explore/compat/{AID}/{a.obs_id}").json()
    rows = {r["obs_id"]: r for r in d["others"]}
    assert set(rows) == {b.obs_id, "far_in_lambda", "other_detector"}
    ok = rows[b.obs_id]
    assert ok["comparable"] and ok["kind"] == "comparison" and ok["pair_id"] == 0
    assert ok["dlambda_um"] <= ok["limit_um"]
    far = rows["far_in_lambda"]
    assert not far["comparable"] and "wavelength_mismatch" in far["codes"] and far["pair_id"] is None
    assert far["dlambda_um"] == pytest.approx(0.3, abs=1e-3) and far["limit_um"] < far["dlambda_um"]
    assert "different_detector" in rows["other_detector"]["codes"]
    # Same verdict as production, not a copy of the rule.
    assert compare.compatibility(a, b).comparable is True


def test_compat_inputs(analysis):
    assert client.get(f"/explore/compat/{AID}/nope").status_code == 404
    assert client.get(f"/explore/compat/{AID}/a;b").status_code == 422
    assert client.get("/explore/compat/zz/x").status_code == 422


def test_meta_carries_the_release_dois():
    d = client.get("/explore/meta").json()
    assert d["release_dois"] == archive.RELEASE_DOI and d["release_dois"]["spherex_dr1"].startswith("10.26131/")


def test_trust_map_classifies_every_pair_with_the_production_rule(analysis):
    a, b = analysis
    d = client.get(f"/explore/trust_map/{AID}").json()
    assert d["n_epochs"] == 4 and len(d["cells"]) == 6 and sum(d["counts"].values()) == 6
    order = [e["obs_id"] for e in d["epochs"]]
    assert order == sorted(order, key=lambda o: {e["obs_id"]: e["mjd"] for e in d["epochs"]}[o])
    kinds = {frozenset((order[c["i"]], order[c["j"]])): c for c in d["cells"]}
    ok = kinds[frozenset((a.obs_id, b.obs_id))]
    assert ok["kind"] == "comparison" and ok["codes"] == []
    far = kinds[frozenset((a.obs_id, "far_in_lambda"))]
    assert far["kind"] == "refused" and "wavelength_mismatch" in far["codes"] and far["reasons"]
    assert "different_detector" in kinds[frozenset((a.obs_id, "other_detector"))]["codes"]
    assert d["counts"]["comparison"] == 1


def test_trust_map_inputs():
    assert client.get("/explore/trust_map/zz").status_code == 422
