"""The motion-first summary endpoint serves the stored parallax-corrected fit, the catalogue values with their sources and the old fit; nothing is measured there."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from hipparchus.api import PROPER_MOTION_PARALLAX, app

client = TestClient(app)
EVIDENCE = json.loads(Path(PROPER_MOTION_PARALLAX).read_text())["targets"]


@pytest.mark.parametrize("tid", ["barnard", "eps_ind_b", "wise0855"])
def test_summary_matches_the_stored_evidence(tid):
    r = client.get(f"/motion_summary/{tid}")
    assert r.status_code == 200
    d, t = r.json(), EVIDENCE[tid]
    assert d["speed_arcsec_yr"] == t["new_fit_with_parallax"]["mu_total_arcsec_yr"]
    assert d["old_speed_arcsec_yr"] == t["old_fit_stored"]["mu_total_arcsec_yr"]
    assert d["label"] == "EXPERIMENTAL"
    assert d["catalogues"] and all(c["source"] for c in d["catalogues"]), "every catalogue value carries its source"
    assert d["parallax_source"]


def test_wise0855_says_gaia_has_no_solution_and_epsilon_indi_b_flags_the_gaia_row():
    assert "no astrometric solution" in client.get("/motion_summary/wise0855").json()["gaia_note"]
    cats = client.get("/motion_summary/eps_ind_b").json()["catalogues"]
    assert any(not c["reliable"] and "Gaia DR3" in c["label"] for c in cats)


def test_unknown_target_is_a_404():
    assert client.get("/motion_summary/rw_aur").status_code == 404
