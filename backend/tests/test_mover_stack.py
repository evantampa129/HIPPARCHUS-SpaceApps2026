"""mover_stack on SIMULATED frames: a faint mover, a bright static star, noise only, and the frame mask."""
import numpy as np
from astropy.wcs import WCS

from hipparchus import motion as M
from hipparchus import mover_stack as MS

FWHM, SCALE = 9.0, 6.15
RA0, DEC0, T0 = 150.0, 12.0, 61000.0
# Three visits of two exposures, hours apart.
HOURS = [0.0, 0.05, 5.0, 5.05, 11.0, 11.05]


def _wcs():
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [RA0, DEC0]
    w.wcs.crpix = [15.0, 15.0]
    w.wcs.cdelt = [-SCALE / 3600, SCALE / 3600]
    return w


def _frames(seed=1, mover_snr=None, star_snr=None, rate=(6.0, 3.0), offset=(0.0, 0.0)):
    rng = np.random.default_rng(seed)
    out = []
    for n, h in enumerate(HOURS):
        w = _wcs()
        w.wcs.crval = [RA0 + rng.uniform(-3, 3) / 3600, DEC0 + rng.uniform(-3, 3) / 3600]   # dithers
        var = np.ones((29, 29))
        bad = np.zeros((29, 29), bool)
        img = rng.normal(0, 1, (29, 29))
        for snr, ra, dec in ((mover_snr, *M.from_plane(offset[0] + rate[0] * (h - 5), offset[1] + rate[1] * (h - 5), RA0, DEC0)),
                             (star_snr, *M.from_plane(-30.0, 25.0, RA0, DEC0))):
            if snr:
                x, y = (float(v) for v in w.world_to_pixel_values(ra, dec))
                amp = M.amplitude_for_snr(var, bad, w, x, y, snr, FWHM)
                img = M.inject_point_source(img, w, float(ra), float(dec), amp, FWHM)
        out.append(MS.Frame(f"f{n}", T0 + h / 24, img, var, bad, w, FWHM))
    return out


def test_faint_mover_below_the_single_frame_threshold_is_found():
    res = MS.search(_frames(mover_snr=4.5))
    assert res["tracks"], res["reason"]
    t = res["tracks"][0]
    assert t["n_visits"] == 3
    assert abs(t["speed_arcsec_per_hour"] - np.hypot(6, 3)) < 1.0


def test_bright_static_star_and_noise_give_no_track():
    for seed in (2, 3):
        assert MS.search(_frames(seed=seed, star_snr=200))["tracks"] == []
        assert MS.search(_frames(seed=seed))["tracks"] == []


def test_two_visits_are_refused():
    assert MS.search(_frames(mover_snr=20)[:4])["status"] == "too_few_frames"


def test_flagged_field_centre_does_not_drop_a_frame():
    frames = _frames(mover_snr=12, offset=(0.0, 45.0))   # passes above the flagged centre
    for f in frames:
        f.bad[12:17, 12:17] = True
        f.image[12:17, 12:17] = 1e6
    res = MS.search(frames)
    assert res["n_frames"] == len(HOURS)
    assert res["tracks"] and abs(res["tracks"][0]["speed_arcsec_per_hour"] - np.hypot(6, 3)) < 1.5


def test_outlier_plane_is_not_masked():
    assert "OUTLIER" not in MS.BAD_PLANES
