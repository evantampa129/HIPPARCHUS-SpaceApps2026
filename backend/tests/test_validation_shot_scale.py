"""estimate_shot_scale on synthetic HDULists (engineering check only, no real data)."""
import numpy as np
from astropy.io import fits

from hipparchus import validation as V


def _hdul(shape=(40, 40), k=0.5, c=2.0, seed=0, flag_all=False):
    # We build VARIANCE = c + k * IMAGE exactly, so the least-squares slope is known.
    rng = np.random.default_rng(seed)
    im = rng.uniform(1.0, 50.0, shape)
    flags = np.ones(shape, dtype=np.int32) if flag_all else np.zeros(shape, dtype=np.int32)
    return fits.HDUList([fits.PrimaryHDU(),
                         fits.ImageHDU(im, name="IMAGE"),
                         fits.ImageHDU(c + k * im, name="VARIANCE"),
                         fits.ImageHDU(flags, name="FLAGS")])


def test_recovers_known_slope_and_intercept():
    r = V.estimate_shot_scale(_hdul())
    assert abs(r["k"] - 0.5) < 1e-9 and abs(r["intercept"] - 2.0) < 1e-9
    assert r["corr"] > 0.999 and r["n"] == 1600


def test_too_few_unflagged_pixels_gives_nan():
    r = V.estimate_shot_scale(_hdul(flag_all=True))
    assert r["n"] == 0 and np.isnan(r["k"]) and np.isnan(r["corr"])


def test_path_input_is_opened_and_closed(tmp_path):
    p = tmp_path / "x.fits"
    _hdul(k=0.25).writeto(p)
    assert abs(V.estimate_shot_scale(str(p))["k"] - 0.25) < 1e-9
