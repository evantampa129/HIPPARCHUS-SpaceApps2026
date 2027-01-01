"""Spectral WCS on real cutouts: where the wavelength at the star comes from."""

from __future__ import annotations

import warnings

import numpy as np
import pytest
from astropy.wcs import WCS, FITSFixedWarning
from hipparchus import quality, spectral_cal
from realdata import open_fits, sample

# A small sample of the real cutouts found on this machine.
FILES = sample()


# Pixel coordinates of the centre of the image.
def _centre(h):
    ny, nx = h["IMAGE"].data.shape
    return (nx - 1) / 2, (ny - 1) / 2


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem[:12])
def test_wcs_without_sip_equals_the_documented_table_read(path):
    with open_fits(path) as h:
        x, y = _centre(h)
        lam_w, dlam_w = spectral_cal.wcs_wave_table(h, x, y)
        lam_n, dlam_n, used, _ = quality.wavelength_at(h, x, y, "wcs_nosip")
    assert used == "wcs_nosip"
    assert lam_n == pytest.approx(lam_w, abs=1e-9) and dlam_n == pytest.approx(dlam_w, abs=1e-9)


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem[:12])
def test_wavelength_changes_across_the_cutout(path):
    # SPHEREx has linear variable filters: a star a few pixels away is seen at
    # another wavelength. A constant table would mean we read the wrong extension.
    with open_fits(path) as h:
        ny, nx = h["IMAGE"].data.shape
        lam = [spectral_cal.wcs_wave_table(h, x, y)[0] for x, y in ((1, 1), (nx - 2, 1), (1, ny - 2), (nx - 2, ny - 2))]
    lam = np.array(lam)
    assert np.all(np.isfinite(lam))
    assert 0.7 < lam.min() and lam.max() < 5.1          # SPHEREx covers 0.75-5.0 um
    assert np.ptp(lam) > 1e-4


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem[:12])
def test_calibrated_cwave_agrees_with_the_cutout_table(path):
    with open_fits(path) as h:
        x, y = _centre(h)
        r = spectral_cal.at_target(h, x, y)
    if r["source"] != "cwave/cband":
        pytest.skip(r.get("note", "no calibration map on disk"))
    assert r["cal_verified"], "calibration file failed its checksum"
    # The cutout's WCS-WAVE grid is a sampled version of the same calibration; we
    # documented agreement to within a few nm (submission/evidence/wavecal_check.json).
    assert abs(r["wavelength_um"] - r["wcs_wave_table_um"]) < 0.005
    assert r["bandwidth_um"] > 0


def test_the_legacy_sip_read_is_distinct_and_kept_on_purpose():
    # The production default ("wcs") lets astropy apply the celestial SIP to the
    # lookup table. We keep it for reproducibility; this test records that it can
    # differ from the documented read, so nobody mistakes it for the same thing.
    diffs = []
    for path in FILES:
        with open_fits(path) as h, warnings.catch_warnings():
            warnings.simplefilter("ignore", FITSFixedWarning)
            x, y = _centre(h)
            legacy = float(WCS(h["IMAGE"].header, fobj=h, key="W").pixel_to_world_values(x, y)[0])
            diffs.append(abs(legacy - spectral_cal.wcs_wave_table(h, x, y)[0]))
    assert max(diffs) > 0
    assert max(diffs) < 0.03   # at most ~18 nm was measured on D6
