# Written by an AI coding assistant (Anthropic Claude).
"""The yearly WISE pictures behind "Go back to 2010": one real visit a year, nothing invented, an honest refusal. No network."""
import json
from datetime import date
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS
from fastapi.testclient import TestClient

from hipparchus import api, archive, cutouts, guard, wise_history

MJD_2010 = (date(2010, 5, 1) - wise_history.MJD0).days


def row(mjd, n):
    return [float(mjd), "wise/neowiser/p1bm_frm", f"{n:05d}a", n]


def test_one_visit_a_year_and_a_fuller_one_replaces_a_thin_one():
    listing = [row(MJD_2010, 1)]                                             # a thin visit: one exposure
    listing += [row(MJD_2010 + 180 + k * 0.1, 10 + k) for k in range(9)]      # the same year, a full one
    listing += [row(MJD_2010 + 4 * 365 + k * 0.1, 30 + k) for k in range(5)]
    visits = wise_history.yearly_visits(listing)
    assert len(visits) == 2
    assert [r[3] for r in visits[0]] == [10, 12, 14, 16] and len(visits[1]) == wise_history.PER_VISIT


def _file(tmp_path, ra, dec):
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval, w.wcs.crpix, w.wcs.cdelt = [ra, dec], [101, 101], [-2.75 / 3600, 2.75 / 3600]
    header = w.to_header()
    header["DATE_OBS"] = "2010-05-01T00:00:00"
    path = tmp_path / "w.fits"
    fits.writeto(path, np.random.default_rng(0).normal(10, 1, (201, 201)), header, overwrite=True)
    return path


def test_pictures_carry_their_real_year_and_a_missing_file_is_said(tmp_path, monkeypatch):
    listing = [row(MJD_2010, 1), row(MJD_2010 + 365 * 5, 2)]
    monkeypatch.setattr(wise_history, "_listing", lambda ra, dec: listing)
    path = _file(tmp_path, 150.0, 2.0)

    def fetch(url, ra, dec, **kw):
        assert url.endswith("gzip=false")
        if "00002a" in url:
            raise RuntimeError("cutout download failed")
        return {"path": str(path)}

    monkeypatch.setattr(cutouts, "fetch", fetch)
    out = wise_history.build(150.0, 2.0, 6.0)
    assert [f["date"] for f in out["frames"]] == ["2010-05-01"] and out["n_years"] == 2 and out["partial"] is True
    assert out["frames"][0]["image"].startswith("data:image/webp;base64,") and out["frames"][0]["telescope"] == "WISE"


def test_the_oldest_and_newest_year_are_made_first_and_handed_over_one_by_one(tmp_path, monkeypatch):
    listing = [row(MJD_2010 + 365 * k, k + 1) for k in range(4)]
    monkeypatch.setattr(wise_history, "_listing", lambda ra, dec: listing)
    path = _file(tmp_path, 150.0, 2.0)
    early = []

    def fetch(url, ra, dec, **kw):
        name = url.rsplit("/", 1)[1][:9]
        header = fits.getheader(path)
        header["DATE_OBS"] = f"{2010 + int(url.split('-w2-')[0][-3:]) - 1}-05-01T00:00:00"
        copy = tmp_path / name
        fits.writeto(copy, fits.getdata(path), header, overwrite=True)
        return {"path": str(copy)}

    monkeypatch.setattr(cutouts, "fetch", fetch)
    out = wise_history.build(150.0, 2.0, 6.0, ready=lambda p: early.append(p["date"][:4]))
    assert early == ["2010", "2013", "2011", "2012"]
    assert [f["date"][:4] for f in out["frames"]] == ["2010", "2011", "2012", "2013"] and out["partial"] is False


def test_progress_hands_over_only_the_pictures_the_page_does_not_have():
    from hipparchus import progress
    pid = "abcdef0123456789"
    progress.update(pid, stage="wise", n=8, checked=4)
    progress.add_picture(pid, {"date": "2010-05-01"})
    progress.add_picture(pid, {"date": "2024-05-01"})
    client = TestClient(api.app)
    assert "pictures" not in client.get(f"/progress/{pid}").json() and "_pictures" not in client.get(f"/progress/{pid}").json()
    assert client.get(f"/progress/{pid}?pictures_after=1").json()["pictures"] == [{"date": "2024-05-01"}]


def test_offline_with_nothing_kept_is_a_plain_refusal(tmp_path, monkeypatch):
    monkeypatch.setattr(archive, "DATA_DIR", tmp_path)
    monkeypatch.setattr(archive, "OFFLINE", True)
    r = TestClient(api.app).get("/sky/wise?ra=150&dec=2&fov_arcmin=6")
    assert r.status_code == 503 and r.json()["code"] in ("offline", "stored_only")


def test_a_kept_answer_is_served_offline(tmp_path, monkeypatch):
    monkeypatch.setattr(archive, "DATA_DIR", tmp_path)
    monkeypatch.setattr(archive, "OFFLINE", True)
    kept = {"ra": 150.0, "dec": 2.0, "fov_arcmin": 6.0, "orientation": "north up, east left", "frames": [], "n_years": 0, "partial": False, "credit": "c"}
    folder = tmp_path / "cache" / "wise_film"
    folder.mkdir(parents=True)
    (folder / "150.00000_+2.00000_6.json").write_text(json.dumps(kept))
    r = TestClient(api.app).get("/sky/wise?ra=150&dec=2&fov_arcmin=6")
    assert r.status_code == 200 and r.json() == kept


def test_the_public_guard_counts_it_and_refuses_other_parameters():
    assert guard.SLOW_ROUTES["/api/sky/wise"] == "analyze"
    assert guard.validate_query("wise", "ra=150&dec=2&fov_arcmin=6&progress_id=0123456789abcdef", 60)[0] is None
    assert guard.validate_query("wise", "ra=150&dec=2&detector=SPHEREx-D3", 60)[0] is not None


def test_wise_files_are_kept_apart_from_the_spherex_ones_and_count_towards_the_cap(tmp_path):
    from hipparchus import guard
    (tmp_path / "wise").mkdir()
    for f in (tmp_path / "a.fits", tmp_path / "wise" / "b.fits"):
        f.write_bytes(b"x" * 1000)
        f.with_suffix(".json").write_text("{}")
    assert guard.prune_cache(tmp_path, 1000) >= 1
    assert sum(p.stat().st_size for p in tmp_path.rglob("*.fits")) <= 800
    assert 'cache_dir=cutouts.CACHE_DIR / "wise"' in Path(wise_history.__file__).read_text()
