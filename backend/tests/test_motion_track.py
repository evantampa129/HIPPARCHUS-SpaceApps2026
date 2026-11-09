"""GET /motion_track/{id}: the stored proper-motion evidence as display data; 404 when there is nothing to draw."""

import json

import pytest
from fastapi.testclient import TestClient

from hipparchus import api


# App client with a stored proper-motion result in a temporary folder.
@pytest.fixture()
def client(tmp_path, monkeypatch):
    f = tmp_path / "proper_motion.json"
    epoch = {"obs_id": "A", "detector": 1, "mjd": 60000.0, "fit": True, "selected": True, "ra": 1.0, "dec": 2.0, "sx_px": 0.1, "sy_px": 0.1,
             "pix_arcsec": 6.1, "amp": 1.0, "chi2_red": 1.0}
    f.write_text(json.dumps({"label": "EXPERIMENTAL", "targets": {
        "barnard": {"name": "Barnard's Star", "fit": {"status": "measured", "n_selected": 2}, "published": {"source": "x"},
                    "epochs": [epoch, {**epoch, "obs_id": "B", "selected": False}, {"obs_id": "C", "fit": False, "selected": False}]},
        "wise0855": {"name": "WISE", "fit": {"status": "not measurable", "reason": "r"}, "epochs": []},
    }}))
    monkeypatch.setattr(api, "PROPER_MOTION", f)
    return TestClient(api.app)


def test_a_measured_target_returns_its_epochs_and_fit(client):
    r = client.get("/motion_track/barnard")
    assert r.status_code == 200
    d = r.json()
    assert d["label"] == "EXPERIMENTAL" and d["fit"]["status"] == "measured" and d["published"] == {"source": "x"}
    assert [e["obs_id"] for e in d["epochs"]] == ["A", "B"]          # only epochs that were fitted; the page draws the selected ones
    assert set(d["epochs"][0]) == {"obs_id", "mjd", "ra", "dec", "sx_px", "sy_px", "pix_arcsec", "selected"}


@pytest.mark.parametrize("target", ["wise0855", "rw_aur", "eps_ind_b", "../x"])
def test_no_evidence_or_no_measurement_is_404(client, target):
    assert client.get(f"/motion_track/{target}").status_code == 404


def test_missing_file_is_404(client, monkeypatch, tmp_path):
    monkeypatch.setattr(api, "PROPER_MOTION", tmp_path / "none.json")
    assert client.get("/motion_track/barnard").status_code == 404


def test_the_stored_file_serves_the_three_measured_targets():
    c = TestClient(api.app)
    for tid in ("wise0855", "barnard", "eps_ind_b"):
        r = c.get(f"/motion_track/{tid}")
        assert r.status_code == 200 and len([e for e in r.json()["epochs"] if e["selected"]]) >= 4
