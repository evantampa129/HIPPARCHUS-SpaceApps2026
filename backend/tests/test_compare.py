"""Comparison logic on a real pair of RW Aurigae epochs one year apart."""

from dataclasses import replace
from pathlib import Path

import numpy as np
from hipparchus import compare, quality

FX = Path(__file__).parent / "fixtures"
RW_AUR = (76.956, 30.401)


# Load the stored RW Aur pair of cutouts.
def _pair():
    a = quality.load(str(FX / "rwaur_d1_2025.fits"), "2025W36_1A_0233_3", *RW_AUR)
    b = quality.load(str(FX / "rwaur_d1_2026.fits"), "2026W37_1A_0234_3", *RW_AUR)
    return a, b


def test_real_pair_is_compatible_and_compared():
    a, b = _pair()
    v = compare.compatibility(a, b)
    assert v.comparable and v.kind == "comparison"
    r = compare.compare(a, b)
    assert 360 < r["dt_days"] < 380
    assert r["flux_a"]["flux_err"] > 0 and r["flux_b"]["flux_err"] > 0
    assert np.isfinite(r["significance"])
    # The centroid moves by less than a pixel (6.15"): same star, same place.
    assert r["centroid_shift_arcsec"]["total"] < 3.0


def test_epoch_against_itself_shows_no_change():
    a, _ = _pair()
    r = compare.compare(a, replace(a, obs_id="copy", mjd=a.mjd + 10))
    # Not exactly zero: reprojecting through the SIP distortion and back moves
    # pixels by a tiny fraction, so we allow a residual far below the noise.
    assert abs(r["significance"]) < 0.5
    assert not r["changed"]


def test_wavelength_mismatch_is_refused():
    a, b = _pair()
    b = replace(b, wavelength_um=a.wavelength_um + 0.1)
    v = compare.compatibility(a, b)
    assert not v.comparable and "wavelength_mismatch" in v.codes
    assert "spectrum" in v.reasons[0]


def test_flagged_epoch_is_refused():
    a, _ = _pair()
    bad = quality.load(str(FX / "barnard_d6.fits"), "2025W33_2C_0321_1", 269.4463, 4.7667)
    v = compare.compatibility(a, bad)
    assert not v.comparable
    assert "flagged_pixels" in v.codes and "different_detector" in v.codes


def test_same_visit_pair_is_a_null_test():
    a, _ = _pair()
    v = compare.compatibility(a, replace(a, obs_id="twin", mjd=a.mjd + 0.1))
    assert v.comparable and v.kind == "null_test"


def test_control_star_stays_constant_on_the_real_pair():
    # A neighbouring star in the same two images is the check that the method
    # and calibration are stable: it must not "change" like the target does.
    a, b = _pair()
    r = compare.compare(a, b)
    c = r["control_star"]
    assert c is not None
    assert abs(c["significance"]) < 5


# ---- reproject_epoch: one stacked reprojection must equal the three separate ones, bit for bit ----

from reproject import reproject_interp


# Run the three reprojections (image, variance, bad mask) the way the code under test does.
def _three_calls(b, a):
    i, f = reproject_interp((b.image, b.wcs), a.wcs, shape_out=a.image.shape)
    v, _ = reproject_interp((b.variance, b.wcs), a.wcs, shape_out=a.image.shape)
    m, _ = reproject_interp((b.bad.astype(float), b.wcs), a.wcs, shape_out=a.image.shape)
    return i, f, v, m


# Assert two sets of arrays have the same shapes, types and values, treating NaN as equal.
def _assert_identical(got, want):
    for g, w in zip(got, want):
        assert g.shape == w.shape and g.dtype == w.dtype
        assert np.array_equal(g, w, equal_nan=True)


def test_stacked_reprojection_is_identical_in_both_directions():
    a, b = _pair()
    _assert_identical(compare.reproject_epoch(b, a), _three_calls(b, a))
    _assert_identical(compare.reproject_epoch(a, b), _three_calls(a, b))


def test_stacked_reprojection_is_identical_with_nans_flags_and_a_shifted_footprint():
    a, b = _pair()
    img, var, bad = b.image.copy(), b.variance.copy(), b.bad.copy()
    img[3:6, 4:9] = np.nan          # unmeasured pixels
    var[10, 10] = np.nan
    bad[12:15, 12:15] = True        # flagged pixels
    w = b.wcs.deepcopy()
    w.wcs.crpix = w.wcs.crpix + np.array([9.0, -7.0])  # part of a's grid now lies outside b
    shifted = replace(b, image=img, variance=var, bad=bad, wcs=w)
    got = compare.reproject_epoch(shifted, a)
    _assert_identical(got, _three_calls(shifted, a))
    assert (got[1] == 0).any() and np.isnan(got[0]).any()  # the case is not trivial


def test_compare_numbers_are_unchanged_by_the_stacked_reprojection():
    a, b = _pair()
    r = compare.compare(a, b)
    i, f, v, m = _three_calls(b, a)
    assert np.array_equal(r["_arrays"]["b"], i, equal_nan=True)
    assert np.array_equal(r["_arrays"]["b_var"], v, equal_nan=True)
