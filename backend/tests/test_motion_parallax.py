"""Proper motion with a fixed catalogue parallax (backend/hipparchus/motion_parallax.py, evidence submission/evidence/proper_motion_parallax.json)."""
import json
import math
from pathlib import Path

import pytest

from hipparchus import motion_parallax as mp

ROOT = Path(__file__).resolve().parents[2]
OLD = json.loads((ROOT / "submission/evidence/proper_motion.json").read_text())["targets"]
NEW = json.loads((ROOT / "submission/evidence/proper_motion_parallax.json").read_text())["targets"]


@pytest.mark.parametrize("tid", ["barnard", "eps_ind_b", "wise0855"])
def test_with_zero_parallax_the_old_fit_is_reproduced_exactly(tid):
    fit = mp.fit_motion(OLD[tid]["epochs"], 0.0)
    for k in ("mu_E_arcsec_yr", "mu_E_err", "mu_N_arcsec_yr", "mu_N_err", "mu_total_arcsec_yr"):
        assert fit[k] == pytest.approx(OLD[tid]["fit"][k], rel=1e-9, abs=1e-12), k


def test_parallax_offset_points_the_way_the_formula_says():
    # Star at RA 90 deg, Dec 0: with the Earth at +X (1 au) the apparent offset is minus the Earth's position across the line of sight, i.e. east by 1 per arcsec of parallax.
    fe, fn = mp.parallax_factors([60000.0], 90.0, 0.0)
    assert abs(fe[0]) <= 1.01 and abs(fn[0]) <= 1.01
    # Over a year the offset traces an ellipse of semi-major axis 1 (arcsec per arcsec of parallax): the largest factor is about 1.
    import numpy as np
    mjd = np.arange(60000.0, 60365.0, 5.0)
    fe, fn = mp.parallax_factors(mjd, 90.0, 0.0)
    assert max(abs(fe)) == pytest.approx(1.0, abs=0.03)
    assert max(abs(fn)) < 0.5            # on the ecliptic plane the north offset is the small axis (about sin 23.4 deg of the full circle)


def test_direction_and_compass_names():
    assert mp.bearing_deg(0, 1) == pytest.approx(0)
    assert mp.bearing_deg(1, 0) == pytest.approx(90)
    assert mp.compass(mp.bearing_deg(-8.1, 1.2)) == "west"
    assert mp.compass(mp.bearing_deg(-0.69, 10.27)) == "north"
    assert mp.compass(mp.bearing_deg(3.93, -2.55)) == "east-south-east"
    assert mp.compass(22.5) == "north-north-east"


@pytest.mark.parametrize("tid", ["barnard", "eps_ind_b", "wise0855"])
def test_every_value_in_the_evidence_file_carries_its_source(tid):
    e = NEW[tid]
    assert e["parallax"]["source"] and e["parallax"]["value_mas"] > 0 and e["parallax"]["err_mas"] > 0
    assert e["comparisons"], "at least one catalogue comparison"
    for c in e["comparisons"]:
        assert c["catalogue"]["source"] and c["catalogue"]["label"]


def test_the_new_fit_is_recomputed_from_the_stored_epochs_and_matches_the_file():
    for tid, e in NEW.items():
        again = mp.fit_motion(OLD[tid]["epochs"], e["parallax"]["value_mas"] / 1000.0)
        assert again["mu_total_arcsec_yr"] == pytest.approx(e["new_fit_with_parallax"]["mu_total_arcsec_yr"], rel=1e-9)


def test_the_three_movers_agree_with_their_catalogue_once_parallax_is_removed():
    # The old fit differed from the catalogue by 3.1 sigma (epsilon Indi B) and 1.9 sigma (WISE 0855 total): parallax explains it.
    for tid in ("barnard", "eps_ind_b", "wise0855"):
        for c in NEW[tid]["comparisons"]:
            assert c["new_fit"]["agrees_within_3_sigma"], (tid, c["catalogue"]["label"])
    assert NEW["wise0855"]["new_fit_with_parallax"]["mu_total_arcsec_yr"] == pytest.approx(8.234, abs=0.01)
    assert NEW["wise0855"]["old_fit_stored"]["mu_total_arcsec_yr"] == pytest.approx(10.166, abs=0.01)
    assert NEW["eps_ind_b"]["comparisons"][0]["old_fit"]["diff_E_sigma"] < -3.0
    assert abs(NEW["eps_ind_b"]["comparisons"][0]["new_fit"]["diff_E_sigma"]) < 1.0


def test_wise0855_has_no_gaia_entry_and_the_file_says_so():
    assert "no astrometric solution" in NEW["wise0855"]["gaia_note"]
    assert all("Gaia" not in c["catalogue"]["label"] for c in NEW["wise0855"]["comparisons"])


def test_the_epsilon_indi_b_gaia_row_is_flagged_unreliable_and_the_parallax_comes_from_the_primary():
    e = NEW["eps_ind_b"]
    assert e["comparisons"][0]["catalogue"]["reliable"] is False and "4.30" in e["comparisons"][0]["catalogue"]["label"]
    assert "epsilon Indi A" in e["parallax"]["source"]
    assert math.isclose(e["parallax"]["value_mas"], 274.843, abs_tol=0.001)
