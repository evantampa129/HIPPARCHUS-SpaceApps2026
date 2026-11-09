"""HTTP behaviour of the stored target evidence: presets, status, analysis, the endpoints that read an analysis, the display-only refusals, the official-targets levels.
Synthetic evidence directory in tmp_path (tests/target_evidence_synth.py); a final test runs the same checks on the real 23 files when HIPPARCHUS_TARGET_EVIDENCE_DIR is set. No network."""

import os
import socket
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from hipparchus import api
from hipparchus import target_evidence as te
from target_evidence_synth import build_dir

# Folder with the operator-supplied real cutouts, if configured.
REAL = os.environ.get("HIPPARCHUS_TARGET_EVIDENCE_DIR", "")


# Block every outbound connection and clear the evidence settings around each test.
@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("network access attempted")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    for v in (te.ENV_DIR, "HIPPARCHUS_PUBLIC", te.ENV_ALLOW_PUBLIC):
        monkeypatch.delenv(v, raising=False)
    te.reset_for_tests()
    yield
    te.reset_for_tests()


@pytest.fixture
def client():
    return TestClient(api.app)


# Point the evidence module at a synthetic evidence directory.
@pytest.fixture
def ev(tmp_path, monkeypatch):
    monkeypatch.setenv(te.ENV_DIR, str(build_dir(tmp_path / "evidence")))
    te.reset_for_tests()


def _plain(targets):
    """The list without the has_motion_track field the page uses to skip a request that would 404; everything else must equal the preset table."""
    return [{k: v for k, v in t.items() if k != "has_motion_track"} for t in targets]


def test_default_targets_are_exactly_the_three_presets_and_the_stored_targets_are_refused_with_a_reason(client):
    # RULE CHANGE: without verified operator cutouts the two stored targets are listed as LIVE presets (fetched from IRSA at the click, nothing stored).
    ids = [t["id"] for t in client.get("/targets").json()]
    assert ids == ["rw_aur", "barnard", "wise0855", "eps_indi_b", "r_dra"]
    # RULE CHANGE: each preset now also carries the number of epochs this server stores (stored_epochs) and the proper motion stored in the repository (proper_motion); the rest is exactly the preset.
    stored_facts = ("stored_epochs", "proper_motion")
    assert [{k: v for k, v in t.items() if k not in stored_facts} for t in _plain([t for t in client.get("/targets").json() if not t.get("live")])] == api.TARGETS
    assert all(t["live"] and "evidence" not in t for t in client.get("/targets").json() if t["id"] in ("eps_indi_b", "r_dra"))
    r = client.get("/target-evidence/eps_indi_b/analysis")
    assert r.status_code == 503 and r.json()["detail"] == "No stored cutouts of this target are available on this server."
    assert client.get("/target-evidence/nope/analysis").status_code == 404
    assert client.get("/target-evidence/status").json()["directory_configured"] is False
    g = client.get("/target-evidence/flag-glossary").json()
    assert "saturation" in g["glossary"]["OVERFLOW"] and g["nan_text"]


def test_official_targets_default_levels_say_nothing_is_stored(client):
    by = {t["id"]: t for t in client.get("/official-targets").json()["targets"]}
    for k in ("eps_indi_b", "r_dra"):
        assert by[k]["status"] == "SEE_LEVELS" and by[k]["preset_id"] is None
        assert by[k]["levels"]["OBSERVATIONS_AVAILABLE"]["value"] is False and by[k]["levels"]["TEMPORAL_VIEW_VERIFIED"]["value"] is False
        assert by[k]["levels"]["SCIENTIFIC_MEASUREMENT_VALIDATED"]["value"] is False and "No stored cutouts of this target are available" in by[k]["levels"]["OBSERVATIONS_AVAILABLE"]["evidence"]
    assert all(by[k]["levels"] is None for k in ("barnard", "wise0855", "rw_aur"))


def test_with_evidence_the_presets_are_appended_and_the_levels_are_separate(client, ev):
    t = client.get("/targets").json()
    assert [x["id"] for x in t] == ["rw_aur", "barnard", "wise0855", "eps_indi_b", "r_dra"] and [{k: v for k, v in x.items() if k not in ("stored_epochs", "proper_motion")} for x in _plain(t[:3])] == api.TARGETS   # RULE CHANGE: the presets also carry stored_epochs and proper_motion
    assert all(set(("id", "name", "ra", "dec", "detector", "why")) <= set(x) for x in t)
    by = {x["id"]: x for x in client.get("/official-targets").json()["targets"]}
    assert by["eps_indi_b"]["preset_id"] == "eps_indi_b" and by["eps_indi_b"]["levels"]["TEMPORAL_VIEW_VERIFIED"]["value"] is False       # a synthetic directory is not the ledger the browser suite exercised
    assert by["r_dra"]["levels"]["SPECTRAL_VIEW_VERIFIED"]["value"] is False
    # the position helper knows the new presets (stored proper motion, no "unknown" text)
    p = client.get("/position", params={"ra": 331.096644, "dec": -56.80066}).json()
    assert p["nearest_target"]["id"] == "eps_indi_b"


def test_the_analysis_is_served_by_every_endpoint_that_reads_one(client, ev):
    a = client.get("/target-evidence/eps_indi_b/analysis").json()
    aid, e0 = a["analysis_id"], a["epochs"][0]["obs_id"]
    assert a["n_epochs"] == 4 and a["n_usable"] == 3 and a["target_evidence"]["display_only"] is False
    assert client.get("/target-evidence/eps_indi_b/analysis").json()["analysis_id"] == aid, "stable id"
    assert client.get(f"/analysis/{aid}/epoch/{e0}.png").headers["content-type"] == "image/png"
    sat = next(e["obs_id"] for e in a["epochs"] if not e["usable"])
    assert client.get(f"/analysis/{aid}/epoch/{sat}.png").status_code == 200, "a flagged epoch can be displayed"
    sp = client.get(f"/explore/spectrum/{aid}").json()
    assert [p["measured"] for p in sp["points"]].count(True) == 3 and next(p for p in sp["points"] if p["obs_id"] == sat)["flux"] is None
    assert client.get(f"/explore/compat/{aid}/{e0}").status_code == 200 and client.get(f"/explore/pixels/{aid}/epoch/{e0}").status_code == 200
    assert client.get(f"/analysis/{aid}/evidence.json").json()["target_evidence"]["id"] == "eps_indi_b"
    m = client.get(f"/combine/{aid}/motion").json()
    assert [o["id"] for o in m["objects"]] == ["eps_indi_b"] and m["objects"][0]["pm_ra_masyr"] == 3981.977
    pair = a["null_tests"][0]
    assert client.get(f"/analysis/{aid}/pair/{pair['pair_id']}/diff.png").status_code == 200
    # the analysis survives a restart of the result store: it is rebuilt from the verified evidence
    api._RESULTS.clear()
    assert client.get(f"/explore/spectrum/{aid}").status_code == 200
    # an ordinary analysis still gets the default overlay (stored_records), not ours
    assert client.get("/analysis/0123456789abcdef/evidence.json").status_code == 404


def test_display_only_analysis_refuses_combination_and_coadd_but_serves_images(client, ev):
    a = client.get("/target-evidence/r_dra/analysis").json()
    aid, ids = a["analysis_id"], ",".join(e["obs_id"] for e in a["epochs"])
    assert a["n_usable"] == 0 and a["target_evidence"]["display_only"] is True
    for path in (f"/combine/{aid}?epochs={ids}&op=sum", f"/combine/{aid}/image.png?epochs={ids}&op=sum", f"/combine/{aid}/spectrum"):
        r = client.get(path)
        assert r.status_code == 409 and "Combination is disabled" in r.json()["detail"], path
    assert client.get(f"/analysis/{aid}/epoch/{a['epochs'][0]['obs_id']}.png").status_code == 200
    sp = client.get(f"/explore/spectrum/{aid}").json()
    assert not any(p["measured"] for p in sp["points"]) and sp["measurement_disabled"]
    assert client.get(f"/combine/{aid}/motion").status_code == 200


def test_a_corrupted_file_is_a_503_that_names_the_file_and_the_others_still_work(client, ev):
    d = Path(os.environ[te.ENV_DIR]) / "cutouts" / "synthetic00.fits"
    raw = bytearray(d.read_bytes()); raw[-3] ^= 0xFF; d.write_bytes(bytes(raw))
    te.reset_for_tests()
    r = client.get("/target-evidence/eps_indi_b/analysis")
    assert r.status_code == 503 and "synthetic00.fits" in r.json()["detail"] and "SHA-256" in r.json()["detail"]
    assert client.get("/target-evidence/r_dra/analysis").status_code == 200
    ts = {t["id"]: t for t in client.get("/targets").json()}
    assert "evidence" in ts["r_dra"] and not ts["r_dra"].get("live"), "the verified stored target keeps its stored preset"
    assert ts["eps_indi_b"].get("live") is True and "evidence" not in ts["eps_indi_b"], "RULE CHANGE (owner, challenge round): the refused one is offered as a live preset"
    by = {x["id"]: x for x in client.get("/official-targets").json()["targets"]}
    assert by["eps_indi_b"]["levels"]["OBSERVATIONS_AVAILABLE"]["value"] is False and "SHA-256" in by["eps_indi_b"]["levels"]["OBSERVATIONS_AVAILABLE"]["evidence"]


def test_the_ordinary_listing_route_is_not_taken_over_for_other_positions(ev):
    # /observations answers from a stored listing only at a stored target's own position (2 arcsec); everything else goes the ordinary way
    for ra, dec in ((76.956, 30.401), (269.4463, 4.7667), (331.04414659, -56.7828442)):
        assert te.stored_listing(ra, dec) is None
    assert te.match_position(*te.preset_position("eps_indi_b")) == "eps_indi_b"


@pytest.mark.skipif(not REAL or not (Path(REAL) / "retrieval_ledger.json").is_file(), reason="HIPPARCHUS_TARGET_EVIDENCE_DIR is not set: the real cutouts are operator-supplied")
def test_real_directory_through_http(client, monkeypatch):
    monkeypatch.setenv(te.ENV_DIR, REAL)
    te.reset_for_tests()
    e = client.get("/target-evidence/eps_indi_b/analysis").json()
    d = client.get("/target-evidence/r_dra/analysis").json()
    assert (e["n_epochs"], e["n_usable"], d["n_epochs"], d["n_usable"]) == (12, 8, 11, 0)
    o = client.get("/observations", params={"ra": 331.096644, "dec": -56.80066}).json()
    assert len(o["observations"]) == 495 and o["archive_status"] == "cached" and o["target_evidence"]["n_exposures"] == 258
    assert client.get(f"/combine/{d['analysis_id']}/spectrum").status_code == 409
    assert client.get(f"/analysis/{e['analysis_id']}/epoch/{e['epochs'][0]['obs_id']}.png").status_code == 200
    by = {x["id"]: x for x in client.get("/official-targets").json()["targets"]}
    assert by["eps_indi_b"]["levels"]["TEMPORAL_VIEW_VERIFIED"]["value"] is True and by["r_dra"]["levels"]["SPECTRAL_VIEW_VERIFIED"]["value"] is False


def test_a_misconfigured_directory_never_breaks_the_other_routes(client, tmp_path, monkeypatch):
    (tmp_path / "retrieval_ledger.json").write_text('{"files": [{"bytes": "x"}]}')
    monkeypatch.setenv(te.ENV_DIR, str(tmp_path))
    te.reset_for_tests()
    assert [t["id"] for t in client.get("/targets").json()] == ["rw_aur", "barnard", "wise0855", "eps_indi_b", "r_dra"]   # RULE CHANGE: live presets
    assert client.get("/target-evidence/eps_indi_b/analysis").status_code == 503
    assert client.get("/analysis/0123456789abcdef/evidence.json").status_code == 404
    assert client.get("/official-targets").status_code == 200 and client.get("/position", params={"ra": 10, "dec": 10}).status_code == 200
    st = client.get("/target-evidence/status").json()
    assert st["directory_configured"] is True and "not a valid ledger" in st["targets"]["r_dra"]["reason"] and str(tmp_path) not in str(st)
