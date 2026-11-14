"""Epsilon Indi B against Gaia DR3: the parallax correction is geometrically right and the stored comparison says what it measured."""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import eps_ind_systematics as E  # noqa: E402

EV = json.loads((ROOT / "submission/evidence/eps_ind_b_systematics.json").read_text())["data"]["eps_ind_systematics"]
PM = json.loads((ROOT / "submission/evidence/proper_motion.json").read_text())["targets"]["eps_ind_b"]
RA, DEC = 330.8, -56.78            # epsilon Indi, deg
AU_PER_PC = 206264.80624709636


def _exact_shift(mjd, plx_mas):
    """The same displacement from first principles: the star's barycentric position minus the Earth's, direction compared with the barycentric one."""
    from astropy.coordinates import get_body_barycentric
    from astropy.time import Time
    import astropy.units as u
    a, d = math.radians(RA), math.radians(DEC)
    n = np.array([math.cos(d) * math.cos(a), math.cos(d) * math.sin(a), math.sin(d)])
    star = n * (1000.0 / plx_mas) * AU_PER_PC                              # AU
    earth = get_body_barycentric("earth", Time(mjd, format="mjd", scale="tdb")).xyz.to(u.AU).value
    topo = star - earth
    topo /= np.linalg.norm(topo)
    e_east = np.array([-math.sin(a), math.cos(a), 0.0])
    e_north = np.array([-math.cos(a) * math.sin(d), -math.sin(a) * math.sin(d), math.cos(d)])
    return math.degrees((topo - n) @ e_east) * 3600, math.degrees((topo - n) @ e_north) * 3600


@pytest.mark.parametrize("mjd", [60800.0, 60920.0, 61100.0, 61300.0])
def test_parallax_shift_matches_the_exact_geometry(mjd):
    got = E.parallax_shift(mjd, RA, DEC, E.PLX_MAS)
    want = _exact_shift(mjd, E.PLX_MAS)
    assert got[0] == pytest.approx(want[0], abs=2e-3) and got[1] == pytest.approx(want[1], abs=2e-3)   # 2 mas


def test_parallax_amplitude_stays_within_the_parallax_times_the_orbit_eccentricity_and_flips_sign_over_half_a_year():
    a = np.array(E.parallax_shift(60800.0, RA, DEC)); b = np.array(E.parallax_shift(60800.0 + 182.6, RA, DEC))
    assert np.linalg.norm(a) <= E.PLX_MAS / 1000 * 1.02 and np.linalg.norm(b) <= E.PLX_MAS / 1000 * 1.02
    assert float(a @ b) < 0


def test_stored_uncorrected_fit_is_the_frozen_proper_motion_fit():
    fit, pub = PM["fit"], PM["published"]
    st = EV["fits"]["stored"]
    assert st["mu_E"] == pytest.approx(fit["mu_E_arcsec_yr"], abs=6e-3) and st["mu_N"] == pytest.approx(fit["mu_N_arcsec_yr"], abs=6e-3)
    assert st["diff_E_sigma"] == pytest.approx(pub["diff_E_sigma"], abs=0.1) and st["diff_N_sigma"] == pytest.approx(pub["diff_N_sigma"], abs=0.1)


def test_parallax_explains_most_of_the_offset_and_the_label_says_experimental():
    f = EV["fits"]
    assert EV["label"] == "EXPERIMENTAL"
    assert abs(f["stored"]["diff_E_sigma"]) > 2.5 and abs(f["stored"]["diff_N_sigma"]) > 2.5
    assert abs(f["parallax"]["diff_E_sigma"]) < 1.0 and abs(f["parallax"]["diff_N_sigma"]) < 1.0
    assert f["parallax"]["n_used"] == f["stored"]["n_used"] == 10


def test_wcs_offsets_use_the_four_epochs_that_have_them_and_do_not_replace_the_parallax_result():
    f = EV["fits"]
    assert f["stored_subset"]["n_used"] == f["parallax_subset"]["n_used"] == 4
    assert abs(f["stored_subset"]["diff_E_sigma"]) > 2.5            # the subset alone is still off before any correction
    s = EV["field_star_offsets_summary"]
    assert s["n_cutouts_with_offset"] == 6 and s["n_cutouts_total"] == 10
