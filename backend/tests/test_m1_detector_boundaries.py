"""Known-answer synthetic pixels, without a catalogue or detector-tuned truth."""
import numpy as np
from astropy.wcs import WCS
from hipparchus import motion


def test_zero_edge_width_preserves_an_interior_detection():
    wcs = WCS(naxis=2)
    wcs.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    wcs.wcs.crval = [100, 0]
    wcs.wcs.crpix = [17, 17]
    wcs.wcs.cdelt = [-6.15 / 3600, 6.15 / 3600]
    y, x = np.mgrid[:33, :33]
    sigma = 9.0 / 6.15 * motion.FWHM_TO_SIGMA
    image = 35 * np.exp(-((x - 16) ** 2 + (y - 16) ** 2) / (2 * sigma ** 2))
    variance = np.ones(image.shape)
    bad = np.zeros(image.shape, dtype=bool)
    default = motion.detect(image, variance, bad, wcs, 61000)
    assert len(default) == 1
    assert motion.detect(image, variance, bad, wcs, 61000, edge_px=0) == default


def test_centroid_requires_eight_pixels_with_finite_positive_variance():
    y, x = np.mgrid[:7, :7]
    image = 20 * np.exp(-((x - 3) ** 2 + (y - 3) ** 2) / 2)
    variance = np.zeros(image.shape)
    variance[2:5, 2:5] = 1
    variance[2, 2] = np.inf
    bad = np.zeros(image.shape, dtype=bool)
    accepted = motion.fit_centroid(image, variance, bad, 3, 3, 1)
    assert accepted is not None and np.allclose(accepted[:2], [3, 3])
    variance[4, 4] = np.inf
    assert motion.fit_centroid(image, variance, bad, 3, 3, 1) is None
