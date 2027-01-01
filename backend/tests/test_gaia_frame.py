"""C2: Gaia DR3 sources are moved to the date of the frame and projected with that frame's WCS; a failed query is "unavailable", never "no sources"."""
from types import SimpleNamespace

import numpy as np
import pytest
from astropy.wcs import WCS

from hipparchus import archive, catalogs, gaia_frame


# A fake epoch: a blank 40 by 40 pixel image with its sky mapping and date.
def _ep(mjd):
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [269.0, 4.0]
    w.wcs.crpix = [20.5, 20.5]   # a 40-pixel frame: a source that moves 16 pixels in ten years must stay inside it (the earlier 20-pixel frame clipped it)
    w.wcs.cdelt = [-6.15 / 3600, 6.15 / 3600]
    return SimpleNamespace(image=np.zeros((40, 40)), wcs=w, mjd=mjd, obs_id="E1")


# Switch the archive to live mode and empty the catalogue cache before each test.
@pytest.fixture(autouse=True)
def _live(monkeypatch):
    monkeypatch.setattr(archive, "OFFLINE", False)
    gaia_frame._CACHE.clear()


# A catalogue answer in the shape the module expects, holding the given rows.
def _answer(rows):
    return {"status": "ok", "server": "test", "rows": rows, "empty": not rows, "errors": []}


def test_a_fast_mover_is_drawn_where_it_is_on_the_date_of_the_frame(monkeypatch):
    # 10 arcsec per year toward north, at the centre of the field in 2016.0
    row = {"source_id": "1", "ra": 269.0, "dec": 4.0, "pmra": 0.0, "pmdec": 10000.0, "g": 8.0}
    monkeypatch.setattr(catalogs, "gaia_cone", lambda *a, **k: _answer([row]))
    early = gaia_frame.build(_ep(57388.0 + 365.25 * 0))       # 2016.0
    late = gaia_frame.build(_ep(57388.0 + 365.25 * 10))       # 2026.0
    y0 = early["sources"][0]["y"]
    y1 = late["sources"][0]["y"]
    assert abs((y1 - y0) - 100.0 / 6.15) < 0.3, "ten years of 10 arcsec = 16.3 pixels north"
    assert late["sources"][0]["moves"] is True
    assert abs(late["epoch_year"] - 2026.0) < 0.01


def test_a_failed_query_is_unavailable_not_empty(monkeypatch):
    monkeypatch.setattr(catalogs, "gaia_cone", lambda *a, **k: {"status": "unreachable", "errors": ["gator: Timeout"], "rows": []})
    out = gaia_frame.build(_ep(60000.0))
    assert out["status"] == "unavailable" and out["sources"] == [] and "Gaia DR3 could not be reached" in out["reason"]


def test_offline_says_so(monkeypatch):
    monkeypatch.setattr(archive, "OFFLINE", True)
    out = gaia_frame.build(_ep(60000.0))
    assert out["status"] == "unavailable" and "outgoing" in out["reason"]


def test_sources_outside_the_frame_are_not_drawn(monkeypatch):
    far = {"source_id": "2", "ra": 269.5, "dec": 4.5, "pmra": 0.0, "pmdec": 0.0, "g": 12.0}
    monkeypatch.setattr(catalogs, "gaia_cone", lambda *a, **k: _answer([far]))
    out = gaia_frame.build(_ep(60000.0))
    assert out["status"] == "ok" and out["sources"] == [] and "no source inside" in out["reason"]
