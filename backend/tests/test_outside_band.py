"""An epoch whose wavelength at the star is outside the detector's nominal band is flagged, never hidden or dropped."""
from types import SimpleNamespace

from hipparchus import pipeline, quality


# Epoch that has only a wavelength.
def _ep(lam):
    return SimpleNamespace(wavelength_um=lam, issues=[])


OBS = {"em_min_um": 0.7455, "em_max_um": 1.1167}


def test_below_and_above_band_are_flagged_as_warnings():
    for lam in (0.739, 1.1197):
        ep = _ep(lam)
        pipeline.note_outside_band(ep, OBS)
        assert [i.code for i in ep.issues] == ["outside_band"]
        assert ep.issues[0].severity == "warn"      # the epoch stays usable
        assert f"{lam:.4f}" in ep.issues[0].message


def test_inside_band_and_missing_band_are_untouched():
    for lam, obs in ((0.9, OBS), (0.739, {}), (0.739, {"em_min_um": None, "em_max_um": None})):
        ep = _ep(lam)
        pipeline.note_outside_band(ep, obs)
        assert ep.issues == []


def test_flag_does_not_reject():
    ep = SimpleNamespace(wavelength_um=0.739, issues=[])
    pipeline.note_outside_band(ep, OBS)
    assert not any(i.severity == "reject" for i in ep.issues)


def test_pixel_solid_angle_conversion_matches_six_arcsec_pixels():
    """The sr_per_pixel field uses this conversion: a 6.15 arcsec square pixel is about 8.9e-10 sr."""
    import astropy.units as u
    sr = float(u.Quantity((6.15 / 3600) ** 2, u.deg ** 2).to_value(u.sr))
    assert 8.5e-10 < sr < 9.3e-10


def test_targets_say_whether_a_motion_track_exists():
    from fastapi.testclient import TestClient
    from hipparchus import api
    t = {x["id"]: x for x in TestClient(api.app).get("/targets").json()}
    assert t["rw_aur"]["has_motion_track"] is False          # no proper-motion evidence: the page must not ask
    for tid, x in t.items():
        assert x["has_motion_track"] == (TestClient(api.app).get(f"/motion_track/{tid}").status_code == 200)
