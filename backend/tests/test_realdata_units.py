"""Units and noise of aperture photometry on real SPHEREx surface-brightness images."""

from __future__ import annotations

import numpy as np
import pytest
from astropy import units as u
from hipparchus.compare import photometry
from hipparchus.quality import pixel_area_arcsec2
from realdata import CACHE, open_fits, sample

# Real cutouts, two per detector.
FILES = sample(n_per_detector=2)


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem[:12])
def test_declared_units(path):
    with open_fits(path) as h:
        assert u.Unit(h["IMAGE"].header["BUNIT"]) == u.MJy / u.sr
        assert u.Unit(h["ZODI"].header["BUNIT"]) == u.MJy / u.sr
        # Variance is in the square of the image unit, so err = sqrt(sum var) is in MJy/sr.
        assert u.Unit(h["VARIANCE"].header["BUNIT"]) == (u.MJy / u.sr) ** 2


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem[:12])
def test_pixel_solid_angle_from_wcs_matches_the_header(path):
    # A flux density needs the pixel solid angle. OMEGA_MEDIAN is in arcsec^2;
    # our WCS-derived area at the cutout centre must agree to within its spread.
    from astropy.wcs import WCS
    with open_fits(path) as h:
        hdr = h["IMAGE"].header
        ny, nx = h["IMAGE"].data.shape
        area = pixel_area_arcsec2(WCS(hdr), (nx - 1) / 2, (ny - 1) / 2)
        om, sd = hdr["OMEGA_MEDIAN"], hdr["OMEGA_STDDEV"]
    assert abs(area - om) < 5 * sd + 0.01 * om


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem[:12])
def test_flux_is_linear_in_the_image_and_errors_scale_with_variance(path):
    with open_fits(path) as h:
        img = h["IMAGE"].data.astype(float) - h["ZODI"].data.astype(float)
        var = h["VARIANCE"].data.astype(float)
    bad = ~np.isfinite(img) | ~np.isfinite(var)
    y, x = (s // 2 for s in img.shape)
    p1 = photometry(img, var, bad, x, y)
    if not np.isfinite(p1["flux"]):
        pytest.skip("aperture at cutout centre not clean in this file")
    p2 = photometry(2 * img, 4 * var, bad, x, y)
    assert p2["flux"] == pytest.approx(2 * p1["flux"], rel=1e-9, abs=1e-9)
    assert p2["flux_err"] == pytest.approx(2 * p1["flux_err"], rel=1e-9)
    # A constant offset added to every pixel is sky, and must not change the flux.
    p3 = photometry(img + 0.37, var, bad, x, y)
    assert p3["flux"] == pytest.approx(p1["flux"], abs=1e-9)


def test_quoted_errors_describe_blank_sky_away_from_the_target():
    # Most cutouts are 29x29 px, so any aperture there has the bright target in its
    # 4-7 px annulus; we use only the larger cutouts and stay 15 px from the target.
    # scripts/diagnose_aperture_errors.py measured a robust flux/error spread of 1.12
    # there (1.01 without catalogued sources). This is single-epoch blank sky only;
    # it says nothing about bright stars, where a calibration term is missing.
    from hipparchus.quality import BAD_PLANES, _plane_masks
    big = []
    for f in sorted(CACHE.glob("*.fits")):
        with open_fits(f) as h:
            if min(h["IMAGE"].data.shape) >= 60:
                big.append(f)
        if len(big) == 20:
            break
    if len(big) < 5:
        pytest.skip("fewer than 5 large cutouts in the cache")
    rng = np.random.default_rng(1)
    z = []
    for path in big:
        with open_fits(path) as h:
            img = h["IMAGE"].data.astype(float) - h["ZODI"].data.astype(float)
            var = h["VARIANCE"].data.astype(float)
            flags = h["FLAGS"].data.astype(np.int64)
            planes = _plane_masks(h["FLAGS"].header)
        bad = ~np.isfinite(img) | ~np.isfinite(var) | ((flags & sum(b for n, b in planes.items() if n in BAD_PLANES)) != 0)
        ny, nx = img.shape
        cx, cy = (nx - 1) / 2, (ny - 1) / 2
        for _ in range(40):
            x, y = rng.uniform(8, nx - 9), rng.uniform(8, ny - 9)
            if np.hypot(x - cx, y - cy) < 15:
                continue
            p = photometry(img, var, bad, x, y)
            if np.isfinite(p["flux"]):
                z.append(p["flux"] / p["flux_err"])
    z = np.array(z)
    assert len(z) > 200
    assert 0.8 < 1.4826 * np.median(np.abs(z - np.median(z))) < 1.5
