"""Native-grid photometry against the reprojected comparison. Every image here is SIMULATED."""

import numpy as np
from astropy.wcs import WCS
from hipparchus.compare import compare, native_photometry
from hipparchus.quality import Epoch


# Sky-projected coordinate system with the given rotation and reference pixel.
def _wcs(rot_deg, crpix):
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [270.0, 66.5]
    w.wcs.crpix = crpix
    c, s = np.cos(np.radians(rot_deg)), np.sin(np.radians(rot_deg))
    w.wcs.cd = (6.15 / 3600) * np.array([[-c, s], [s, c]])
    return w


# Noise-free epoch with one Gaussian star at a fixed sky position.
def _epoch(name, rot_deg, crpix, flux=2000.0, fwhm=1.6, n=41):
    # We place one Gaussian star at the same sky position in each visit, with no noise,
    # so any difference between the two methods comes from the measurement itself.
    w = _wcs(rot_deg, crpix)
    x, y = (float(v) for v in w.world_to_pixel_values(270.0, 66.5))
    yy, xx = np.mgrid[0:n, 0:n].astype(float)
    s = fwhm / 2.3548
    img = 5.0 + flux * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * s * s)) / (2 * np.pi * s * s)
    return Epoch(name, 1, 60000.0 + rot_deg, "", img, np.full(img.shape, 1.0), np.zeros(img.shape, bool),
                 w, x, y, 1.5, 0.04, 6.0)


def test_native_photometry_removes_the_interpolation_loss():
    a = _epoch("a", 0.0, [20.3, 20.7])
    b = _epoch("b", 37.0, [21.6, 19.2])
    reproj = compare(a, b)["flux_ratio"]
    native = native_photometry(a, b)["flux_ratio"]
    swapped = native_photometry(b, a)["flux_ratio"]
    # Interpolation spreads the star, so the 2-pixel aperture on the resampled image loses flux.
    assert reproj < 0.995
    # The aperture sum on native pixels is the same in both visits up to sub-pixel phase,
    # and the swap is exactly reciprocal.
    assert abs(native - 1) < abs(reproj - 1)
    assert abs(native * swapped - 1) < 1e-12
