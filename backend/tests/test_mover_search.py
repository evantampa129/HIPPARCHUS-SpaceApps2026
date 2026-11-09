"""R4: the blind mover search reuses hipparchus.motion (detect, flag_static, link); a synthetic mover is found, a static star is not, a known body is named only when the identification service says so."""
import numpy as np
import pytest
from astropy.wcs import WCS

from hipparchus import archive, mover_search, quality

N = 41
RA0, DEC0 = 120.0, 10.0
SCALE = 6.15


# Small sky-projected coordinate system for the simulated frames.
def _wcs():
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [RA0, DEC0]
    w.wcs.crpix = [(N + 1) / 2, (N + 1) / 2]
    w.wcs.cdelt = [-SCALE / 3600, SCALE / 3600]
    return w


# One simulated epoch: noise, one fixed star and, optionally, the mover at the given position.
def _epoch(k, mjd, mover_xy, rng):
    yy, xx = np.mgrid[0:N, 0:N]
    img = rng.normal(0.0, 1.0, (N, N))
    for (cx, cy, amp) in [(8.0, 30.0, 60.0)] + ([(*mover_xy, 60.0)] if mover_xy else []):
        img += amp * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * 1.7 ** 2))
    return quality.Epoch(obs_id=f"E{k}", detector=1, mjd=mjd, date_obs="2026-01-01T00:00:00", image=img, variance=np.ones((N, N)), bad=np.zeros((N, N), bool),
                         wcs=_wcs(), x=(N - 1) / 2, y=(N - 1) / 2, wavelength_um=1.1, bandwidth_um=0.04, psf_fwhm_arcsec=12.0, issues=[])


# Six epochs in three visits, with or without the mover.
def _frames(with_mover=True):
    rng = np.random.default_rng(7)
    out = []
    # three visits two hours apart, two exposures each; the mover goes 1 pixel per 0.3 hour (about 20 arcsec per hour) from x=8 to x=32
    for k, h in enumerate([0.0, 0.1, 2.0, 2.1, 4.0, 4.1]):
        out.append(_epoch(k, 60000.0 + h / 24.0, (8.0 + h / 0.3, 12.0) if with_mover else None, rng))
    return out


# Turn the archive switch on, clear the search cache and stub the catalogue lookup.
@pytest.fixture(autouse=True)
def _live(monkeypatch):
    monkeypatch.setattr(archive, "OFFLINE", False)
    mover_search._CACHE.clear()
    monkeypatch.setattr(mover_search, "sb_ident", lambda *a, **k: {"ok": True, "objects": []})


def test_a_synthetic_mover_is_found_and_the_static_star_is_not():
    out = mover_search.search(_frames())
    assert out["status"] == "ok" and len(out["tracks"]) == 1
    t = out["tracks"][0]
    assert 15.0 < t["speed_arcsec_per_hour"] < 25.0 and t["n_visits"] == 3 and t["match"]["status"] == "no_match"
    assert all(f["x"] is not None for f in t["frames"].values())


def test_no_mover_means_no_track_and_says_so():
    out = mover_search.search(_frames(with_mover=False))
    assert out["tracks"] == [] and "No moving track" in out["reason"]


def test_too_few_frames_is_said_plainly():
    assert mover_search.search(_frames()[:2])["status"] == "too_few_frames"


def test_a_known_body_is_named_only_when_the_service_lists_one_at_the_fitted_position(monkeypatch):
    # an identification row exactly where the track is at its middle time is a match; the name comes from the service, never from us
    frames = _frames()
    base = mover_search.search(frames)["tracks"][0]
    ra, dec = RA0, DEC0
    monkeypatch.setattr(mover_search, "_sep_arcsec", lambda *a: 3.0)
    monkeypatch.setattr(mover_search, "sb_ident", lambda *a, **k: {"ok": True, "objects": [{"Object name": "216 Kleopatra", "Astrometric RA (hh:mm:ss)": "08:00:00.0", "Astrometric Dec (dd mm ss)": "+10 00 00"}]})
    m = mover_search._known_match(ra, dec, 60000.1)
    assert base["id"] == 1 and m["status"] == "matched" and m["name"] == "216 Kleopatra" and "not a discovery" in m["note"]


def test_an_unreachable_identification_service_is_unavailable_not_no_match(monkeypatch):
    monkeypatch.setattr(mover_search, "sb_ident", lambda *a, **k: {"ok": False, "error": "ReadTimeout", "objects": []})
    assert mover_search._known_match(1.0, 1.0, 60000.0)["status"] == "unavailable"
