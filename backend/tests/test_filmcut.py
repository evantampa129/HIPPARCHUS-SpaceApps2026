# Written mostly by an AI coding assistant (Anthropic Claude); see docs/SKY_FILM.md.
"""The film's short download (hipparchus.filmcut). No network: a stored real cutout, with a stand-in EPSF cube put where the archive has it."""

import hashlib
import io
import json
from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits

from hipparchus import cutouts, filmcut, quality

FIX = Path(__file__).parent / "fixtures" / "rwaur_d1_2025.fits"
STAR = (76.956, 30.401)
URL = "https://irsa.example/ibe/data/spherex/dr1/level2/2025W36_1A/l2b-v27-2026-232/1/level2_2025W36_1A_{n}_1D1_spx_l2b-v27-2026-232.fits"


def _whole() -> bytes:
    """The fixture (image planes and wavelength table) with a large EPSF HDU between them, the order of a file from the archive."""
    plain = FIX.read_bytes()
    cube = io.BytesIO()
    fits.HDUList([fits.PrimaryHDU(), fits.ImageHDU(np.zeros((40, 101, 101), "float32"), name="EPSF")]).writeto(cube)
    end = filmcut.planes_end(plain)
    return plain[:end] + cube.getvalue()[filmcut.BLOCK:] + plain[end:]


class Archive:
    """Stands in for httpx.stream and counts what was actually taken from the connection."""

    def __init__(self, data: bytes):
        self.data, self.requests, self.sent = data, 0, 0

    def __call__(self, method, url, **kw):
        archive = self

        class Response:
            request = type("Q", (), {"url": url + "?cutout"})

            def __enter__(self):
                archive.requests += 1
                return self

            def __exit__(self, *a):
                return False

            def raise_for_status(self):
                pass

            def iter_bytes(self):
                for i in range(0, len(archive.data), 4096):
                    archive.sent += len(archive.data[i:i + 4096])
                    yield archive.data[i:i + 4096]

        return Response()


@pytest.fixture
def archive(monkeypatch):
    a = Archive(_whole())
    monkeypatch.setattr(filmcut.httpx, "stream", a)
    monkeypatch.setattr(filmcut.time, "sleep", lambda s: None)
    return a


def _get(tmp_path, url, **kw):
    return filmcut.fetch(url, *STAR, 0.1, offline=False, cache_dir=tmp_path, **kw)


def test_the_second_cutout_stops_after_the_image_planes_and_reads_the_same(tmp_path, archive):
    first = _get(tmp_path, URL.format(n="0001"))
    assert first["prefix_bytes"] is None and archive.sent == len(archive.data)          # no table yet: the whole file, kept as usual
    assert cutouts.is_cached(URL.format(n="0001"), *STAR, 0.1, cache_dir=tmp_path)
    archive.sent = 0
    second = _get(tmp_path, URL.format(n="0002"))
    assert second["prefix_bytes"] < len(archive.data) / 5 and archive.sent < len(archive.data) / 5
    assert second["sha256"] == hashlib.sha256(archive.data[:second["prefix_bytes"]]).hexdigest()
    assert second["wavelength_table_url"] == first["url"]
    assert second["wavelength_table_sha256"] == hashlib.sha256(filmcut.table_bytes(archive.data)).hexdigest()
    a = quality.load(first["path"], "a", *STAR)
    b = quality.load(second["path"], "b", *STAR)
    assert np.array_equal(a.image, b.image, equal_nan=True) and np.array_equal(a.variance, b.variance, equal_nan=True)
    assert np.array_equal(a.bad, b.bad) and (a.wavelength_um, a.bandwidth_um, a.wavelength_source) == (b.wavelength_um, b.bandwidth_um, b.wavelength_source)


def test_the_table_of_a_full_cutout_already_stored_is_used(tmp_path, archive):
    cutouts.atomic_write(tmp_path / "k.fits", archive.data)
    record = {"url": URL.format(n="0009"), "sha256": hashlib.sha256(archive.data).hexdigest()}
    cutouts.atomic_write(tmp_path / "k.json", json.dumps(record).encode())
    assert _get(tmp_path, URL.format(n="0001"))["prefix_bytes"] and archive.sent < len(archive.data) / 5


def test_a_short_file_is_never_taken_for_a_full_cutout(tmp_path, archive):
    _get(tmp_path, URL.format(n="0001"))
    short = _get(tmp_path, URL.format(n="0002"))
    assert not cutouts.is_cached(URL.format(n="0002"), *STAR, 0.1, cache_dir=tmp_path)
    with pytest.raises(FileNotFoundError):
        cutouts.fetch(URL.format(n="0002"), *STAR, 0.1, offline=True, cache_dir=tmp_path)
    before = archive.requests
    again = _get(tmp_path, URL.format(n="0002"))
    assert again["cached"] and again["sha256"] == short["sha256"] and archive.requests == before


def test_a_damaged_short_file_or_table_is_downloaded_again(tmp_path, archive):
    _get(tmp_path, URL.format(n="0001"))
    short = _get(tmp_path, URL.format(n="0002"))
    Path(short["path"]).write_bytes(b"SIMPLE damaged")
    assert _get(tmp_path, URL.format(n="0002"))["cached"] is False
    table = next((tmp_path / "film").glob("wave-*.hdu"))
    table.write_bytes(b"damaged")
    for stored in tmp_path.glob("*.fits"):                 # no full cutout left to take the table from again
        stored.unlink()
    archive.sent = 0
    assert _get(tmp_path, URL.format(n="0003"))["prefix_bytes"] is None and archive.sent == len(archive.data)


@pytest.mark.parametrize("url", [URL.replace("_1D1_", "_1D2_"), URL.replace("l2b-v27", "l2b-v28"), URL.replace("-2026-232", "-2026-241"), "https://irsa.example/other.fits"])
def test_another_detector_version_or_address_is_not_given_this_table(tmp_path, archive, url):
    _get(tmp_path, URL.format(n="0001"))
    archive.sent = 0
    assert _get(tmp_path, url.format(n="0002"))["prefix_bytes"] is None and archive.sent == len(archive.data)


def test_offline_opens_no_connection(tmp_path, archive):
    with pytest.raises(FileNotFoundError):
        filmcut.fetch(URL.format(n="0001"), *STAR, 0.1, offline=True, cache_dir=tmp_path)
    assert archive.requests == 0


@pytest.mark.parametrize("data", [b"<html>error</html>", _whole()[:30000], _whole()[:filmcut.planes_end(_whole())]])
def test_an_error_page_or_a_cut_connection_is_not_stored(tmp_path, monkeypatch, data):
    monkeypatch.setattr(filmcut.httpx, "stream", Archive(data))
    monkeypatch.setattr(filmcut.time, "sleep", lambda s: None)
    with pytest.raises(RuntimeError):
        _get(tmp_path, URL.format(n="0001"))
    assert not list(tmp_path.glob("**/*.fits"))


def test_the_download_budget_is_charged_the_bytes_received(tmp_path, archive, monkeypatch):
    settled = []
    gate = type("Gate", (), {"reserve": lambda self, *a: 1, "settle": lambda self, token, n: settled.append(n)})()
    monkeypatch.setattr(cutouts, "DOWNLOAD_GATE", gate)
    _get(tmp_path, URL.format(n="0001"))
    short = _get(tmp_path, URL.format(n="0002"))
    assert settled[0] == len(archive.data) and short["prefix_bytes"] <= settled[1] < settled[0] / 5
