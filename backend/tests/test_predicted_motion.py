"""Predicted motion against hand computation (no network)."""

import math
from types import SimpleNamespace

import numpy as np
import pytest
from astropy.wcs import WCS
from hipparchus import predicted_motion as pm

WISE = {"id": "wise0855", "main_id": "WISE 0855", "ra_j2000": 133.81890825, "dec_j2000": -7.247048, "pm_ra": -8123.7, "pm_dec": 673.2}


def test_mjd_to_year():
    assert pm.mjd_to_year(51544.5) == 2000.0
    assert pm.mjd_to_year(51544.5 + 365.25 * 26) == pytest.approx(2026.0)


def test_wise0855_moves_about_8_1_arcsec_in_a_year():
    # pmra = -8123.7 mas/yr is mu_alpha cos(delta): 8.1237 arcsec west and 0.6732 arcsec north per Julian year; total hypot = 8.1513 arcsec.
    s = pm.expected_shift(WISE, 60000.0, 60000.0 + 365.25)
    assert s["years"] == pytest.approx(1.0)
    assert s["east_arcsec"] == pytest.approx(-8.1237, abs=2e-3)
    assert s["north_arcsec"] == pytest.approx(0.6732, abs=2e-3)
    assert s["total_arcsec"] == pytest.approx(math.hypot(8.1237, 0.6732), abs=2e-3)
    assert 8.0 < s["total_arcsec"] < 8.3
    # half a year: half the shift (the motion is linear)
    h = pm.expected_shift(WISE, 60000.0, 60000.0 + 365.25 / 2)
    assert h["total_arcsec"] == pytest.approx(s["total_arcsec"] / 2, rel=1e-4)
    # a shift of zero days is zero
    assert pm.expected_shift(WISE, 60000.0, 60000.0)["total_arcsec"] == pytest.approx(0.0, abs=1e-9)


def test_the_stored_records_come_from_the_evidence_file_only():
    ids = {r["id"]: r for r in pm.stored_records()}
    assert {"rw_aur", "barnard", "wise0855"} <= set(ids)
    assert ids["wise0855"]["pm_ra"] == -8123.7 and ids["wise0855"]["pm_dec"] == 673.2        # SIMBAD values of catalog_match.json
    assert pm.stored_records(evidence_dir=__import__("pathlib").Path("/nonexistent")) == []


# Sky-projected coordinate system at the given centre and pixel scale.
def _wcs(ra, dec, scale_arcsec=6.15, n=29):
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [ra, dec]
    w.wcs.crpix = [(n + 1) / 2, (n + 1) / 2]
    w.wcs.cdelt = [-scale_arcsec / 3600, scale_arcsec / 3600]
    return w


# Minimal epoch with a blank image and the given coordinate system.
def _ep(obs_id, mjd, wcs, n=29):
    return SimpleNamespace(obs_id=obs_id, date_obs="x", mjd=mjd, wcs=wcs, image=np.zeros((n, n)))


def test_overlay_places_the_object_on_the_grid_and_the_track_follows_the_motion():
    # The grid is centred on where WISE 0855 is expected at the first epoch; one year later it should have moved 8.1237/6.15 = 1.32 px west
    # (RA increases to the left, so west is +x) and 0.6732/6.15 = 0.11 px north.
    t0 = 60000.0
    ra0, dec0 = pm.predict(WISE, t0)
    w = _wcs(ra0, dec0)
    e0, e1 = _ep("a", t0, w), _ep("b", t0 + 365.25, w)
    o = pm.overlay([e0, e1], e0, records=[WISE])
    assert o["label"] == "prediction from stored proper motion, not a detection" and o["reason"] is None
    p0, p1 = o["objects"][0]["positions"]
    assert p0["x"] == pytest.approx(14.0, abs=1e-3) and p0["y"] == pytest.approx(14.0, abs=1e-3)
    assert p1["x"] - p0["x"] == pytest.approx(8.1237 / 6.15, abs=2e-3)
    assert p1["y"] - p0["y"] == pytest.approx(0.6732 / 6.15, abs=2e-3)
    assert p0["in_image"] and p1["in_image"]


def test_overlay_says_why_when_nothing_is_stored_or_in_the_field():
    w = _wcs(10.0, 10.0)
    e = _ep("a", 60000.0, w)
    none = pm.overlay([e], e, records=[])
    assert none["objects"] == [] and "only for: none" in none["reason"]
    far = pm.overlay([e], e, records=[WISE])
    assert far["objects"] == [] and far["not_in_field"] == ["wise0855"] and "wise0855" not in far["reason"].split("only for:")[0]
    assert "Nothing is estimated" in far["reason"]
