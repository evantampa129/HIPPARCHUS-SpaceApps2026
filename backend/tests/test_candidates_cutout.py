"""Contract tests for the candidate cutout endpoints. Offline: a real fixture FITS is copied to a tmp cache."""

import json
import shutil
from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import candidates_api as ca
from hipparchus import quality

FX = Path(__file__).parent / "fixtures"
CID = "hc-0123456789ab"
OBS = "2025W36_1A_0233_3"
OTHER = "2025W99_9Z_0001_1"   # in the manifest but not a measurement of the candidate
RA, DEC = 76.956, 30.401


# Make a measurement record for the pair of exposures a and b.
def _meas(a, b):
    return {"pair_kind": "comparison", "obs_a": a, "obs_b": b, "mjd_a": 1.0, "mjd_b": 2.0, "significance": 4.0}


# Temporary repository with a cached cutout, and the API pointed at it.
@pytest.fixture
def env(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    (root / "data" / "cache").mkdir(parents=True)
    shutil.copy(FX / "rwaur_d1_2025.fits", root / "data" / "cache" / "a.fits")
    shutil.copy(FX / "rwaur_d1_2025.fits", root / "data" / "cache" / "other.fits")
    ev = tmp_path / "evidence"
    ev.mkdir()
    cand = {"candidate_id": CID, "ra": RA, "dec": DEC, "field": "f", "state": "NEW",
            "measurements": [_meas(OBS, "2026W01_1A_0001_1"), _meas(OBS, "2026W01_1A_0002_1")]}
    (ev / ca.CANDIDATES_FILE).write_text(json.dumps({"candidates": [cand]}))
    exposures = [
        {"obs_id": OBS, "detector": "SPHEREx-D1", "mjd_mid": 60900.5, "path": "data/cache/a.fits", "sha256": "ab" * 32},
        {"obs_id": "2026W01_1A_0001_1", "detector": "SPHEREx-D1", "mjd_mid": 61000.0, "path": "data/cache/missing.fits"},
        {"obs_id": "2026W01_1A_0002_1", "detector": "SPHEREx-D1", "mjd_mid": 61001.0, "path": "../../../etc/passwd"},
        {"obs_id": OTHER, "detector": "SPHEREx-D1", "mjd_mid": 61002.0, "path": "data/cache/other.fits"},
    ]
    (ev / ca.MANIFEST_FILE).write_text(json.dumps({"exposures": exposures}))
    monkeypatch.setattr(ca, "EVIDENCE_DIR", ev)
    monkeypatch.setattr(ca, "REPO_ROOT", root)
    app = FastAPI()
    app.include_router(ca.router)
    return TestClient(app)


def test_list_only_the_candidates_own_exposures(env):
    j = env.get(f"/api/candidates/{CID}/cutouts").json()
    ids = [c["obs_id"] for c in j["cutouts"]]
    assert OTHER not in ids and OBS in ids
    assert j["max_stamp_pixels"] == ca.STAMP_MAX and j["notice"] == ca.NOTICE
    assert len(next(c for c in j["cutouts"] if c["obs_id"] == OBS)["roles"]) == 2


def test_stamp_matches_quality_load_and_names_planes(env):
    j = env.get(f"/api/candidates/{CID}/cutouts/{OBS}").json()
    ep = quality.load(str(FX / "rwaur_d1_2025.fits"), OBS, RA, DEC)
    assert j["size"] == 21 and len(j["image"]) == 21 and all(len(r) == 21 for r in j["image"])
    # pixel (x0 + i, y0 + j) of the stamp is ep.image[y0 + j, x0 + i], untouched
    x0, y0 = j["x0"], j["y0"]
    ny, nx = ep.image.shape
    for jj, ii in ((10, 10), (0, 0), (20, 20), (5, 15)):
        y, x = y0 + jj, x0 + ii
        v = j["image"][jj][ii]
        if 0 <= y < ny and 0 <= x < nx and np.isfinite(ep.image[y, x]):
            assert v == pytest.approx(float(ep.image[y, x]))
        else:
            assert v is None
    assert j["target_xy"] == pytest.approx([ep.x, ep.y])
    assert [i["code"] for i in j["quality_issues"]] == [i.code for i in ep.issues]
    with fits.open(FX / "rwaur_d1_2025.fits") as h:
        planes = quality._plane_masks(h["FLAGS"].header)
        flags = h["FLAGS"].data
    names = {p["name"]: p for p in j["flag_planes"]}
    assert set(names) == set(planes)
    assert {"TRANSIENT", "HALO", "SOURCE", "OUTLIER"} <= set(names)
    for n, p in names.items():
        assert p["bit"] == planes[n] and len(p["mask"]) == 21
        assert p["n_pixels_in_stamp"] == sum(map(sum, p["mask"]))
        assert p["pipeline_class"] == ("reject" if n in quality.BAD_PLANES else "warn" if n in quality.WARN_PLANES else "info")
    # one decoded mask against the raw array
    y, x = int(round(ep.y)), int(round(ep.x))
    p = names["SOURCE"]
    assert p["mask"][y - y0][x - x0] == int((int(flags[y, x]) & planes["SOURCE"]) != 0)
    assert "not proof of an astrophysical event" in j["flag_note"]
    assert j["provenance"]["sha256"] == "ab" * 32


def test_size_parameter_and_cap(env):
    ok = env.get(f"/api/candidates/{CID}/cutouts/{OBS}?size=5").json()
    assert ok["size"] == 5 and len(ok["image"]) == 5
    big = env.get(f"/api/candidates/{CID}/cutouts/{OBS}?size={ca.STAMP_MAX}")
    assert big.status_code == 200 and len(big.json()["image"]) == ca.STAMP_MAX
    for bad in (ca.STAMP_MAX + 2, 1000, 0, -3, 2, 20, "abc"):
        assert env.get(f"/api/candidates/{CID}/cutouts/{OBS}?size={bad}").status_code == 422, bad


def test_unknown_candidate_and_invalid_ids(env):
    assert env.get("/api/candidates/hc-ffffffffffff/cutouts").status_code == 404
    assert env.get(f"/api/candidates/hc-ffffffffffff/cutouts/{OBS}").status_code == 404
    assert env.get(f"/api/candidates/x/cutouts/{OBS}").status_code == 404


def test_obs_id_must_belong_to_the_candidate(env):
    assert env.get(f"/api/candidates/{CID}/cutouts/{OTHER}").status_code == 404  # in the manifest, not this candidate's
    assert env.get(f"/api/candidates/{CID}/cutouts/2099W01_1A_0001_1").status_code == 404


# literal ".." segments are collapsed by the HTTP client before the request is sent, so only encoded forms are meaningful here
@pytest.mark.parametrize("bad", ["%2e%2e", "..%2F..%2Fetc%2Fpasswd", "%2e%2e%2fa.fits", "data%2Fcache%2Fa.fits",
                                 "a.fits", f"{OBS}%00", f"{OBS}%2F..", "x" * 200, "..%5Cwindows", "%2Fetc%2Fpasswd"])
def test_traversal_attempts(env, bad):
    assert env.get(f"/api/candidates/{CID}/cutouts/{bad}").status_code in (404, 405)


def test_manifest_path_outside_cache_is_refused(env):
    # the manifest entry for this obs points at ../../../etc/passwd
    r = env.get(f"/api/candidates/{CID}/cutouts/2026W01_1A_0002_1")
    assert r.status_code == 404 and "passwd" not in r.text


def test_missing_local_file_is_404(env):
    assert env.get(f"/api/candidates/{CID}/cutouts/2026W01_1A_0001_1").status_code == 404


def test_cutouts_are_read_only(env):
    for m in ("post", "put", "delete", "patch"):
        assert getattr(env, m)(f"/api/candidates/{CID}/cutouts").status_code == 405
        assert getattr(env, m)(f"/api/candidates/{CID}/cutouts/{OBS}").status_code == 405


def test_stamp_near_the_edge_is_padded_with_none(env, monkeypatch):
    # a position at the corner: the stamp still has the requested shape; outside pixels are None
    ep = quality.load(str(FX / "rwaur_d1_2025.fits"), OBS, RA, DEC)
    st = ca.build_stamp(FX / "rwaur_d1_2025.fits", OBS, RA, DEC, 31)
    ny, nx = ep.image.shape
    assert len(st["image"]) == 31
    outside = [st["image"][j][i] for j in range(31) for i in range(31)
               if not (0 <= st["y0"] + j < ny and 0 <= st["x0"] + i < nx)]
    assert all(v is None for v in outside)
