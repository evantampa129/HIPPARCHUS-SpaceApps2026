"""Offline checks of spectral_cal.download and load error paths (SIMULATED bytes, no network)."""

import hashlib
from contextlib import contextmanager

import numpy as np
import pytest
from astropy.io import fits
from hipparchus import spectral_cal as S


# A fake streamed HTTP response that yields the given bytes.
class _Resp:
    def __init__(self, data):
        self._d = data

    def raise_for_status(self):
        pass

    def iter_bytes(self):
        yield self._d


# Build a replacement for the HTTP stream call that returns the given bytes.
def _fake_stream(data):
    @contextmanager
    def stream(*a, **k):
        yield _Resp(data)
    return stream


def test_download_existing_file_is_returned_without_request(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "CAL_DIR", tmp_path)
    p = S.cal_path(3)
    p.write_bytes(b"x")
    monkeypatch.setattr(S.httpx, "stream", lambda *a, **k: pytest.fail("network used"))
    assert S.download(3) == p


def test_download_rejects_non_fits_and_bad_hash(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "CAL_DIR", tmp_path / "c")
    monkeypatch.setattr(S.httpx, "stream", _fake_stream(b"<html>"))
    with pytest.raises(ValueError, match="FITS"):
        S.download(2)
    monkeypatch.setattr(S.httpx, "stream", _fake_stream(b"SIMPLE  = T"))
    with pytest.raises(ValueError, match="SHA-256"):
        S.download(2)
    assert not S.cal_path(2).exists()


def test_download_accepts_matching_hash_and_writes_atomically(tmp_path, monkeypatch):
    data = b"SIMPLE  = T simulated"
    monkeypatch.setattr(S, "CAL_DIR", tmp_path / "c")
    monkeypatch.setitem(S.SHA256, 2, hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(S.httpx, "stream", _fake_stream(data))
    p = S.download(2)
    assert p.read_bytes() == data and not p.with_suffix(".part").exists()


def test_load_missing_and_broken_file_return_none(tmp_path):
    S.load.cache_clear()
    assert S.load(1, path=str(tmp_path / "absent.fits")) is None
    bad = tmp_path / "bad.fits"
    bad.write_bytes(b"not a fits file")
    assert S.load(1, path=str(bad)) is None


def test_load_rejects_wrong_shape(tmp_path):
    S.load.cache_clear()
    p = tmp_path / "small.fits"
    fits.HDUList([fits.PrimaryHDU(),
                  fits.ImageHDU(np.zeros((4, 4)), name="CWAVE"),
                  fits.ImageHDU(np.zeros((4, 4)), name="CBAND")]).writeto(p)
    assert S.load(1, path=str(p)) is None


def test_parent_pixel_refuses_scaled_alternate_wcs():
    with pytest.raises(ValueError, match="unit pixel shift"):
        S.parent_pixel({"CDELT1A": 2, "CRPIX1A": 1, "CRPIX2A": 1}, 0, 0)
