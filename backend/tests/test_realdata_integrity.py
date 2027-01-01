"""Integrity of the real SPHEREx Level-2 cutouts we measure (DR1 and QR3)."""

from __future__ import annotations

import re

import numpy as np
import pytest
from astropy.io import fits
from hipparchus import quality
from hipparchus.compare import photometry
from realdata import open_fits, sample, sha256, sidecar

# A small sample of the real cutouts found on this machine.
FILES = sample()
# Flag planes that a file may leave out.
OPTIONAL_PLANES = {"SNOWBALL"}
# Extensions every real cutout must contain, in order.
EXPECTED_HDUS = ["PRIMARY", "IMAGE", "FLAGS", "VARIANCE", "ZODI", "EPSF", "WCS-WAVE"]


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem[:12])
def test_checksum_matches_the_recorded_download(path):
    # We recorded SHA-256 and size at download; a mismatch means the cache was altered.
    meta = sidecar(path)
    assert path.stat().st_size == meta["bytes"]
    assert sha256(path) == meta["sha256"]


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem[:12])
def test_extension_layout_and_shapes(path):
    with open_fits(path) as h:
        assert [x.name for x in h] == EXPECTED_HDUS
        shape = h["IMAGE"].data.shape
        for name in ("FLAGS", "VARIANCE", "ZODI"):
            assert h[name].data.shape == shape, name
        assert h["FLAGS"].header.get("EXTTYPE", "").strip() == "MASK"
        assert np.issubdtype(h["FLAGS"].data.dtype, np.integer)
        assert {"CWAVE", "CBAND", "EPSF", "XCENTER", "YCENTER"} <= set(h["EPSF"].columns.names)


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem[:12])
def test_release_and_pipeline_version_are_identifiable(path):
    # Each file must say which release and processing version it came from, so
    # DR1 and QR3 products are never silently treated as the same thing.
    url = sidecar(path)["url"]
    m = re.search(r"/spherex/(dr1|qr3)/level2/\w+/(l2b(?:_retry)?-v(\d+)-\d{4}-\d{3})/", url)
    assert m, url
    assert int(m.group(3)) == 27   # every cached product is pipeline major version 27
    with open_fits(path) as h:
        assert h["IMAGE"].header.get("MJD-AVG") and h["IMAGE"].header.get("DATE-OBS")


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem[:12])
def test_flag_planes_are_self_consistent_and_known(path):
    with open_fits(path) as h:
        planes = quality._plane_masks(h["FLAGS"].header)
        hdr = h["FLAGS"].header
        for key in hdr:
            if key.startswith("MSKN"):
                n = int(key[4:])
                assert hdr[f"MSKM{key[4:]}"] == 1 << n   # documented: bitmask = 1 << n
        # Every plane we reject or warn on must exist under that name, or a renamed
        # plane would silently stop being masked.
        missing = (quality.BAD_PLANES | quality.WARN_PLANES) - set(planes)
        # SNOWBALL is absent from 36 of the 1238 cached products (32 DR1, 4 QR3);
        # those files cannot mark snowballs at all. Any other absence is new and must fail.
        assert missing <= OPTIONAL_PLANES, f"flag planes not defined in this product: {sorted(missing)}"
        used = np.bitwise_or.reduce(h["FLAGS"].data.ravel().astype(np.int64))
        assert used & ~sum(planes.values()) == 0, "pixels carry bits with no plane definition"


def test_missing_extension_is_refused(tmp_path):
    src = FILES[0]
    with open_fits(src) as h:
        hdus = fits.HDUList([x.copy() for x in h if x.name != "ZODI"])
        hdus.writeto(tmp_path / "nozodi.fits")
    with pytest.raises(ValueError, match="ZODI"):
        quality.load(str(tmp_path / "nozodi.fits"), "x", 0.0, 0.0)


def test_truncated_file_is_not_silently_read(tmp_path):
    src = FILES[0]
    bad = tmp_path / "trunc.fits"
    bad.write_bytes(src.read_bytes()[: src.stat().st_size // 3])
    with pytest.raises(Exception):
        quality.load(str(bad), "x", 0.0, 0.0)


def test_a_flagged_aperture_pixel_makes_the_flux_nan():
    # We take a real image and flag one pixel inside the aperture: the flux must refuse.
    with open_fits(FILES[0]) as h:
        img = h["IMAGE"].data.astype(float) - h["ZODI"].data.astype(float)
        var = h["VARIANCE"].data.astype(float)
    y, x = (s // 2 for s in img.shape)
    bad = np.zeros(img.shape, bool)
    assert np.isfinite(photometry(img, var, bad, x, y)["flux"])
    bad[y, x + 1] = True
    p = photometry(img, var, bad, x, y)
    assert np.isnan(p["flux"]) and p["n_bad"] == 1


def test_real_flags_reach_the_bad_mask():
    # A pixel with a rejecting plane set in the real FLAGS array must be bad after load().
    for path in FILES:
        with open_fits(path) as h:
            planes = quality._plane_masks(h["FLAGS"].header)
            bits = sum(b for n, b in planes.items() if n in quality.BAD_PLANES)
            flagged = (h["FLAGS"].data.astype(np.int64) & bits) != 0
            wcs_ra, wcs_dec = h["IMAGE"].header["CRVAL1"], h["IMAGE"].header["CRVAL2"]
        if flagged.any():
            ep = quality.load(str(path), "x", wcs_ra, wcs_dec, wavelength_source="wcs_nosip")
            assert np.array_equal(ep.bad, flagged)
            return
    pytest.skip("no sampled file has a rejecting flag set")
