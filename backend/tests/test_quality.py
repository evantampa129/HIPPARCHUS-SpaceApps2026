"""Quality checks on real SPHEREx cutouts (see fixtures/fixtures_provenance.json)."""

from pathlib import Path

import numpy as np
from hipparchus import quality

# Folder with the real cutouts used as fixtures.
FX = Path(__file__).parent / "fixtures"
# RW Aur sky position (RA, Dec in degrees).
RW_AUR = (76.956, 30.401)
# Barnard's Star sky position (RA, Dec in degrees).
BARNARD = (269.4463, 4.7667)


def test_clean_epoch_is_usable_with_physical_metadata():
    ep = quality.load(str(FX / "rwaur_d1_2025.fits"), "2025W36_1A_0233_3", *RW_AUR)
    assert ep.usable, ep.issues
    assert ep.detector == 1
    # Detector 1 covers roughly 0.75-1.1 microns.
    assert 0.74 < ep.wavelength_um < 1.1
    assert 0 < ep.bandwidth_um < 0.05
    # Mid-exposure time must agree with the archive listing (early September 2025).
    assert ep.date_obs.startswith("2025-09")
    assert 60900 < ep.mjd < 60930
    # The target lands inside the cutout, and the variance is positive there.
    ny, nx = ep.image.shape
    assert 2 <= ep.x <= nx - 3 and 2 <= ep.y <= ny - 3
    assert np.all(ep.variance[int(ep.y), int(ep.x)] > 0)


def test_saturated_star_is_rejected_with_named_flags():
    ep = quality.load(str(FX / "barnard_d6.fits"), "2025W33_2C_0321_1", *BARNARD)
    assert not ep.usable
    codes = {i.code for i in ep.issues}
    assert "flagged_pixels" in codes
    # Barnard's Star is far too bright for SPHEREx: the reason must say so
    # in terms a person can check against the FLAGS header.
    assert any(k in ep.flag_counts for k in ("OVERFLOW", "BLOOM", "NONLINEAR"))


def test_plane_names_come_from_the_file_header():
    from astropy.io import fits
    with fits.open(FX / "barnard_d6.fits") as h:
        planes = quality._plane_masks(h["FLAGS"].header)
    assert planes["OVERFLOW"] == 2
    assert planes["SOURCE"] == 2097152
    assert "SOURCE" not in quality.BAD_PLANES


def test_missing_extension_is_refused_by_name(tmp_path):
    import pytest
    from astropy.io import fits
    with fits.open(FX / "rwaur_d1_2025.fits") as h:
        fits.HDUList([hdu for hdu in h if hdu.name != "VARIANCE"]).writeto(tmp_path / "novar.fits")
    with pytest.raises(ValueError, match="VARIANCE"):
        quality.load(str(tmp_path / "novar.fits"), "x", *RW_AUR)


def test_ra_wraps_around_zero():
    from astropy.wcs import WCS
    # A small TAN image centred just east of RA 0.
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [0.001, 10.0]
    w.wcs.crpix = [16, 16]
    w.wcs.cdelt = [-6.2 / 3600, 6.2 / 3600]
    # A target at RA 359.999 (also written -0.001) is 0.002 deg west of the
    # centre: about 1.1 pixel away (RA offset times cos(dec)), not 360 degrees.
    for ra in (359.999, -0.001):
        x, y = quality.target_pixel(w, ra, 10.0)
        assert abs(x - 15 - 2 * 0.001 * 3600 * 0.985 / 6.2) < 0.2 and abs(y - 15) < 0.1


def test_plane_bits_is_the_public_form_of_the_old_private_helper_and_reads_the_file_header():
    from astropy.io import fits
    hdr = fits.Header()
    hdr["MSKN0000"], hdr["MSKM0000"] = "TRANSIENT", 1
    hdr["MSKN0010"], hdr["MSKM0010"] = " HOT ", 1024            # whitespace in the name is stripped
    hdr["MSKN0020"] = "NOBIT"                                   # a name without a bit value is skipped
    assert quality.plane_bits(hdr) == {"TRANSIENT": 1, "HOT": 1024}
    assert quality._plane_masks is quality.plane_bits            # the private name is the same function
    assert quality.plane_bits(fits.Header()) == {}
