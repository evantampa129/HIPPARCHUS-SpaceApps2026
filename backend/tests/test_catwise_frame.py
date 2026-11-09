"""C2: CatWISE2020 sources are moved from their own epoch to the date of the frame; a failed query is "unavailable", never "no sources"."""
from types import SimpleNamespace

import numpy as np
import pytest
from astropy.wcs import WCS

from hipparchus import archive, catwise_frame

# Build a one-row CatWISE table in IPAC text form.
def _ipac() -> str:
    import io

    from astropy.table import Table
    t = Table({"source_name": ["J1"], "ra": [269.0], "dec": [4.0], "pmra": [0.0], "pmdec": [10.0], "w1mpro": [9.0], "meanobsmjd": [57388.0]})
    buf = io.StringIO()
    t.write(buf, format="ipac")
    return buf.getvalue()


# Make a fake epoch on a 40-pixel frame at the given date.
def _ep(mjd):
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [269.0, 4.0]
    w.wcs.crpix = [20.5, 20.5]   # a 40-pixel frame: a source that moves 16 pixels in ten years must stay inside it (the earlier 20-pixel frame clipped it)
    w.wcs.cdelt = [-6.15 / 3600, 6.15 / 3600]
    return SimpleNamespace(image=np.zeros((40, 40)), wcs=w, mjd=mjd, obs_id="E1")


# Allow live lookups and empty the frame cache for each test.
@pytest.fixture(autouse=True)
def _live(monkeypatch):
    monkeypatch.setattr(archive, "OFFLINE", False)
    catwise_frame._CACHE.clear()


# Make an "ok" catalogue answer with the given rows.
def _ok(rows):
    return {"status": "ok", "server": "test", "rows": rows, "errors": []}


def test_a_source_moves_with_its_catalogue_proper_motion(monkeypatch):
    row = {"source_id": "J1", "ra": 269.0, "dec": 4.0, "pmra": 0.0, "pmdec": 10.0, "w1": 9.0, "mjd": 57388.0}   # 10 arcsec per year north
    monkeypatch.setattr(catwise_frame, "cone", lambda *a, **k: _ok([row]))
    y0 = catwise_frame.build(_ep(57388.0))["sources"][0]["y"]
    y1 = catwise_frame.build(_ep(57388.0 + 365.25 * 10))["sources"][0]["y"]
    assert abs((y1 - y0) - 100.0 / 6.15) < 0.3


def test_a_failed_query_is_unavailable_not_empty(monkeypatch):
    monkeypatch.setattr(catwise_frame, "cone", lambda *a, **k: {"status": "unreachable", "errors": ["gator: Timeout"], "rows": []})
    out = catwise_frame.build(_ep(60000.0))
    assert out["status"] == "unavailable" and out["sources"] == [] and "CatWISE2020 could not be reached" in out["reason"]


def test_offline_says_so(monkeypatch):
    monkeypatch.setattr(archive, "OFFLINE", True)
    assert "outgoing" in catwise_frame.build(_ep(60000.0))["reason"]


def test_the_ipac_table_is_parsed():
    rows = catwise_frame._parse(_ipac())
    assert rows[0]["source_id"] == "J1" and rows[0]["w1"] == 9.0 and rows[0]["pmdec"] == 10.0
