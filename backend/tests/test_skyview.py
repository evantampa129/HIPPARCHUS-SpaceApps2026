# Written mostly by an AI coding assistant (Anthropic Claude); see "The sky film" in docs/details.html.
"""The sky film (hipparchus.skyview): north-up display of exposures taken with the detector turned differently. No network; synthetic pixels."""

import base64
import io
from types import SimpleNamespace

import numpy as np
import pytest
from astropy.wcs import WCS
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from hipparchus import skyview
from hipparchus.guard import PublicGuard, Settings

RA, DEC = 133.795, -7.245
PIX = skyview.NATIVE_PIXEL_ARCSEC / 3600.0
# A star 40 arcsec north and 20 arcsec east of the centre: not symmetric, so a flip or a turn cannot hide.
STAR_EAST, STAR_NORTH = 20.0, 40.0


def _wcs(angle_deg: float, n: int = 101) -> WCS:
    a = np.radians(angle_deg)
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [RA, DEC]
    w.wcs.crpix = [(n + 1) / 2, (n + 1) / 2]
    w.wcs.cdelt = [-PIX, PIX]
    w.wcs.pc = [[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]
    return w


def _epoch(obs_id: str, mjd: float, angle: float, *, flagged: bool = False, level: float = 0.0, n: int = 101):
    w = _wcs(angle, n)
    star_ra = RA + STAR_EAST / 3600.0 / np.cos(np.radians(DEC))
    x0, y0 = w.all_world2pix(star_ra, DEC + STAR_NORTH / 3600.0, 0)
    y, x = np.mgrid[0:n, 0:n]
    r2 = (x - x0) ** 2 + (y - y0) ** 2
    image = level + 100.0 * np.exp(-r2 / 2.0)
    bad = (r2 < 9) if flagged else np.zeros_like(image, dtype=bool)
    return SimpleNamespace(obs_id=obs_id, mjd=mjd, date_obs=f"2025-{1 + int((mjd - 60700) // 31):02d}-01T00:00:00", wavelength_um=1.8,
                           image=image, bad=bad, wcs=w)


def _peak_offset_arcsec(png_uri: str) -> tuple[float, float]:
    """(east, north) of the brightest pixel of a rendered frame, read from the PNG as the viewer sees it: row 0 is north, column 0 is east."""
    img = np.asarray(Image.open(io.BytesIO(base64.b64decode(png_uri.split(",", 1)[1]))).convert("RGB"), dtype=float)
    grey = img[..., 0]
    weight = np.where(grey >= grey.max() - 25, grey, 0)
    rows, cols = np.nonzero(weight)
    row = np.average(rows, weights=weight[rows, cols])
    col = np.average(cols, weights=weight[rows, cols])
    half = (grey.shape[0] - 1) / 2
    return (half - col) * skyview.GRID_PIXEL_ARCSEC, (half - row) * skyview.GRID_PIXEL_ARCSEC


@pytest.mark.parametrize("angle", [0.0, 37.0, 90.0, 180.0, 271.0])
def test_a_star_stays_at_its_sky_position_whatever_the_detector_angle(angle):
    film = skyview.build([_epoch("a", 60700.0, angle)], RA, DEC, 6.0)
    east, north = _peak_offset_arcsec(film["visits"][0]["png"])
    assert abs(east - STAR_EAST) < 3.5 and abs(north - STAR_NORTH) < 3.5      # about half a native pixel


def test_visits_and_days_are_grouped_by_time_gaps():
    epochs = [_epoch("a", 60700.0, 0), _epoch("b", 60700.1, 0), _epoch("c", 60701.0, 0), _epoch("d", 60890.0, 180)]
    film = skyview.build(epochs, RA, DEC, 6.0)
    assert [f["n_exposures"] for f in film["visits"]] == [3, 1]
    assert [f["n_exposures"] for f in film["days"]] == [2, 1, 1]
    assert film["n_exposures"] == 4 and film["is_measurement"] is False and film["orientation"] == "north up, east left"


def test_a_star_flagged_in_every_exposure_is_still_shown():
    film = skyview.build([_epoch("a", 60700.0, 0, flagged=True), _epoch("b", 60700.1, 180, flagged=True)], RA, DEC, 6.0)
    east, north = _peak_offset_arcsec(film["visits"][0]["png"])
    assert abs(east - STAR_EAST) < 3.5 and abs(north - STAR_NORTH) < 3.5


def test_a_different_sky_level_does_not_look_like_change():
    film = skyview.build([_epoch("a", 60700.0, 0, level=1.0), _epoch("d", 60890.0, 0, level=30.0)], RA, DEC, 6.0)
    change = np.asarray(Image.open(io.BytesIO(base64.b64decode(film["visits"][1]["change_png"].split(",", 1)[1]))), dtype=int)
    assert np.percentile(change.sum(axis=-1), 99) < 20


def test_exposures_that_miss_the_grid_add_no_frame():
    far = _epoch("z", 60890.0, 0)
    far.wcs = _wcs(0.0)
    far.wcs.wcs.crval = [RA + 2.0, DEC]
    film = skyview.build([far], RA, DEC, 6.0)
    assert film["visits"] == [] and film["days"] == [] and film["n_exposures"] == 0


def test_the_public_guard_charges_the_film_like_an_analysis():
    """The film downloads cutouts, so a preset position or a cached analysis must not make it free of the rate limit."""
    inner = FastAPI()

    @inner.get("/api/sky/frames")
    def frames():
        return {"ok": True}

    s = Settings()
    s.rates = {**s.rates, "analyze": (2, 3600)}
    client = TestClient(PublicGuard(inner, s))
    url = "/api/sky/frames?ra=76.956&dec=30.401&detector=SPHEREx-D1"
    codes = [client.get(url).status_code for _ in range(8)]
    assert codes[0] == 200 and 429 in codes, codes


@pytest.mark.parametrize(("offline", "code"), [(True, "offline"), (False, "archive_down")])
def test_no_listing_is_a_refusal_not_an_empty_film(monkeypatch, offline, code):
    from hipparchus import api_sky, archive, pipeline
    monkeypatch.setattr(archive, "OFFLINE", offline)
    monkeypatch.setattr(archive, "PUBLIC_STORED_ONLY", False)
    monkeypatch.setattr(pipeline, "load_epochs", lambda *a, **k: {"manifest": {"archive_status": "unavailable", "observations": []},
                                                                  "epochs": [], "provenance": {}, "failed": [], "n_available": 0})
    with pytest.raises(api_sky.CodedHTTPException) as e:
        api_sky.sky_frames(ra=10.0, dec=20.0, detector="SPHEREx-D6", limit=None, fov_arcmin=None, progress_id=None)
    assert e.value.status_code == 503 and e.value.code == code


def _guarded_frames(**settings):
    inner = FastAPI()
    seen: list[str] = []

    @inner.get("/api/sky/frames")
    def frames(limit: int):
        seen.append(str(limit))
        return {"ok": True}

    s = Settings()
    for k, v in settings.items():
        setattr(s, k, v)
    return inner, seen, s


def test_a_film_over_the_cap_is_made_with_the_cap():
    inner, seen, s = _guarded_frames(max_epochs=30)
    assert TestClient(PublicGuard(inner, s)).get("/api/sky/frames?ra=1&dec=1&detector=SPHEREx-D1&limit=60").status_code == 200
    assert seen == ["30"]


def test_a_film_already_in_memory_is_not_counted(monkeypatch):
    from hipparchus import api_sky
    monkeypatch.setattr(api_sky, "_DONE", {(1.0, 1.0, "SPHEREx-D1", 6.0, 12): {}})
    inner, _, s = _guarded_frames()
    s.rates = {**s.rates, "analyze": (1, 3600)}
    client = TestClient(PublicGuard(inner, s))
    url = "/api/sky/frames?ra=1&dec=1&detector=SPHEREx-D1&fov_arcmin=6&limit=12"
    assert [client.get(url).status_code for _ in range(4)] == [200] * 4


def test_stop_prevents_the_downloads_not_yet_started(monkeypatch):
    from hipparchus import api_sky, archive, cutouts, pipeline, progress
    monkeypatch.setattr(archive, "OFFLINE", False)
    fetched: list[str] = []
    monkeypatch.setattr(cutouts, "fetch", lambda url, *a: fetched.append(url))
    monkeypatch.setattr(pipeline, "load_epochs", lambda *a, fetch_cutout=None, **k: fetch_cutout("u", 1.0, 1.0, 0.1))
    pid = "0123456789abcdef"
    tracker = progress.Tracker(pid)
    tracker.stage("download")
    assert progress.request_cancel(pid)
    with pytest.raises(progress.Cancelled):
        api_sky._load(1.0, 1.0, "SPHEREx-D1", 12, 0.1, pid, tracker)
    assert fetched == []


def test_gaia_overlay_never_turns_a_failure_into_no_stars(monkeypatch):
    from hipparchus import api_sky, archive, catalogs
    calls = []
    monkeypatch.setattr(archive, "OFFLINE", True)
    monkeypatch.setattr(catalogs, "gaia_cone", lambda *a, **k: calls.append(a))
    assert api_sky._gaia(10.0, 10.0, 6.0) == {"status": "unavailable", "sources": []} and not calls
    monkeypatch.setattr(archive, "OFFLINE", False)
    monkeypatch.setattr(catalogs, "gaia_cone", lambda *a, **k: {"status": "unreachable", "rows": []})
    assert api_sky._gaia(10.0, 10.0, 6.0)["status"] == "unavailable"
    rows = [{"source_id": 2, "ra": 1.0, "dec": 2.0, "pmra": None, "pmdec": None, "phot_g_mean_mag": 15.0},
            {"source_id": 1, "ra": 1.0, "dec": 2.0, "pmra": 5.0, "pmdec": 6.0, "g": 9.0}]
    monkeypatch.setattr(catalogs, "gaia_cone", lambda *a, **k: {"status": "ok", "rows": rows, "server": "x"})
    got = api_sky._gaia(10.0, 10.0, 6.0)
    assert got["status"] == "ok" and [s["id"] for s in got["sources"]] == ["1", "2"]


def test_a_saturated_centre_is_reported_and_a_normal_one_is_not():
    grid, n = skyview.sky_grid(RA, DEC, 3.0)
    def epoch(hole):
        img = np.zeros((101, 101))
        if hole:
            img[47:54, 47:54] = np.nan
        return SimpleNamespace(obs_id="a", image=img, bad=np.zeros((101, 101), bool), wcs=_wcs(0.0), mjd=60900.0, date_obs="2025-08-01T00:00:00", wavelength_um=1.0)
    assert skyview.build([epoch(False)], RA, DEC, 3.0)["centre_no_data"] is False
    assert skyview.build([epoch(True)], RA, DEC, 3.0)["centre_no_data"] is True


def test_a_film_whose_downloads_all_failed_is_refused_not_shown_as_empty_sky(monkeypatch):
    from fastapi.testclient import TestClient
    from hipparchus import api, api_sky

    loaded = {"manifest": {"archive_status": "live", "observations": []}, "epochs": [], "failed": [{"obs_id": "a"}], "n_available": 1, "provenance": {}}
    monkeypatch.setattr(api_sky, "_load", lambda *a, **k: loaded)
    r = TestClient(api.app).get("/sky/frames", params={"ra": 10.0, "dec": 10.0})
    assert r.status_code == 503 and r.json()["code"] == "download_failed"


def test_a_kept_film_asks_again_for_a_star_list_that_failed(monkeypatch):
    from hipparchus import api_sky, archive

    monkeypatch.setattr(archive, "OFFLINE", False)
    monkeypatch.setattr(api_sky, "_gaia", lambda *a: {"status": "ok", "sources": []})
    film = {"ra": 1.0, "dec": 2.0, "fov_arcmin": 6.0, "gaia": {"status": "unavailable", "sources": []}}
    key = ("test-gaia-retry",)
    api_sky._GAIA_TRIED.pop(key, None)
    assert api_sky._with_stars(key, film)["gaia"]["status"] == "ok"
    assert api_sky._with_stars(key, film)["gaia"]["status"] == "unavailable"      # not asked again within the interval
