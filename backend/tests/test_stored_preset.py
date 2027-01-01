"""The stored result of a preset star (GET /explore/stored_preset/{id}/analysis): built only from the stored listing and the stored cutouts."""
import json
import pytest
from fastapi.testclient import TestClient

from hipparchus import archive, cutouts
from hipparchus.api import TARGETS, app

client = TestClient(app)


# True when every cutout file of the preset is present on this machine.
def _stored(t) -> bool:
    names = cutouts.preset_cutout_files([t])
    return bool(names) and all((cutouts.CACHE_DIR / n).is_file() for n in names)


@pytest.mark.parametrize("mode", ["public_stored_only", "live_space"])
def test_the_stored_result_of_each_preset_never_touches_the_network_in_any_server_mode(mode, monkeypatch):
    def no_network(*a, **k):
        raise AssertionError("a stored result must never query the archive or download a file")
    monkeypatch.setattr(archive.httpx, "get", no_network)
    monkeypatch.setattr(archive, "OFFLINE", mode == "public_stored_only")
    monkeypatch.setattr(archive, "PUBLIC_STORED_ONLY", mode == "public_stored_only")
    n_checked = 0
    for t in TARGETS:
        if not _stored(t):
            continue
        r = client.get(f"/explore/stored_preset/{t['id']}/analysis")
        assert r.status_code == 200, r.text
        a = r.json()
        assert a["stored_result"] == {"id": t["id"], "name": t["name"]} and a["archive_status"] == "cached" and not a["failed_downloads"]
        assert len(a["epochs"]) == len(cutouts.preset_cutout_files([t]))
        assert (a["ra"], a["dec"], a["detector"]) == (t["ra"], t["dec"], t["detector"])
        n_checked += 1
    if not n_checked:
        pytest.skip("the stored cutouts of the presets are not in this cache (they are baked into the Space image)")


def test_the_targets_list_the_same_number_of_stored_epochs_as_the_stored_result_holds():
    got = {x["id"]: x for x in client.get("/targets").json()}
    for t in TARGETS:
        if _stored(t):
            assert got[t["id"]]["stored_epochs"] == len(client.get(f"/explore/stored_preset/{t['id']}/analysis").json()["epochs"])


def test_an_unknown_preset_is_a_404_and_a_missing_cutout_is_refused_plainly(tmp_path, monkeypatch):
    assert client.get("/explore/stored_preset/not_a_star/analysis").status_code == 404
    monkeypatch.setattr(cutouts, "CACHE_DIR", tmp_path)
    r = client.get("/explore/stored_preset/barnard/analysis")
    assert r.status_code == 503 and r.json()["code"] == "stored_unavailable" and "not available on this server" in r.json()["detail"]
    assert "stored_epochs" not in {x["id"]: x for x in client.get("/targets").json()}["barnard"]


def test_the_live_presets_carry_the_verdict_of_their_frozen_stored_evidence_and_the_stored_presets_do_not():
    got = {x["id"]: x for x in client.get("/targets").json()}
    for live_id in ("eps_indi_b", "r_dra"):
        if live_id in got and got[live_id].get("live"):
            assert got[live_id]["stored_verdict"]["verdict"] == "not measurable"
    for stored_id in ("rw_aur", "barnard", "wise0855"):
        assert "stored_verdict" not in got[stored_id]


def test_external_check_endpoint_serves_rw_aur_from_the_frozen_evidence_file():
    """Batch A item 4: the stored RW Aurigae result shows the ASAS-SN check from the evidence file; any other target has none (404)."""
    from fastapi.testclient import TestClient
    from hipparchus import api
    c = TestClient(api.app)
    r = c.get("/external_check/rw_aur")
    assert r.status_code == 200
    j = r.json()
    ev = json.loads(api.RW_AUR_EXTERNAL.read_text())
    assert j["verdict"] == ev["verdict"] and j["label"] == ev["label"]
    assert [round(p["delta_mag"], 4) for p in j["pairs"]] == [round(p["delta_mag"], 4) for p in ev["primary"]["pairs"].values()]
    assert j["saturated_rows_after_mjd_60800"] == ev["saturated_rows_after_mjd_60800"]
    assert c.get("/external_check/barnard").status_code == 404
