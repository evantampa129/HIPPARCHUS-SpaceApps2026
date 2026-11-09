"""False-colour image: ranges, stacking and stretch behave as stated, and the stored evidence matches its own ranges."""

import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
from astropy.wcs import WCS

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))

import make_false_colour as fc
from hipparchus.quality import Epoch

EVID = ROOT / "submission" / "evidence" / "false_colour.json"


# A small pixel-to-sky mapping centred on the target at 6.15 arcsec per pixel.
def _wcs():
    w = WCS(naxis=2)
    w.wcs.crpix = [15.0, 15.0]
    w.wcs.crval = [76.956, 30.401]
    w.wcs.cdelt = [-6.15 / 3600, 6.15 / 3600]
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    return w


# A fake epoch at wavelength wl, flat at the given level; an unusable one has a flagged pixel in its centre.
def _ep(i, wl, level=1.0, usable=True):
    img = np.full((29, 29), level)
    bad = np.zeros((29, 29), bool)
    if not usable:
        bad[14, 14] = True
    ep = Epoch(obs_id=f"e{i}", detector=1, mjd=60000.0 + i, date_obs="", image=img, variance=np.full((29, 29), 0.01), bad=bad, wcs=_wcs(),
               x=14.0, y=14.0, wavelength_um=wl, bandwidth_um=0.01, psf_fwhm_arcsec=9.0)
    if not usable:
        from hipparchus.quality import Issue
        ep.issues.append(Issue("flagged_pixels", "reject", "x"))
    return ep


def test_each_usable_epoch_is_in_exactly_one_range_and_the_upper_edge_is_open():
    eps = [_ep(0, 0.74), _ep(1, 0.8699), _ep(2, 0.87), _ep(3, 0.999), _ep(4, 1.0), _ep(5, 1.1299), _ep(6, 1.13), _ep(7, 0.5), _ep(8, 0.9, usable=False)]
    g = fc.assign(eps)
    assert [e.obs_id for e in g["blue"]] == ["e0", "e1"]
    assert [e.obs_id for e in g["green"]] == ["e2", "e3"]
    assert [e.obs_id for e in g["red"]] == ["e4", "e5"]
    placed = [e.obs_id for v in g.values() for e in v]
    assert len(placed) == len(set(placed)) and "e6" not in placed and "e7" not in placed and "e8" not in placed


def test_stacking_identical_epochs_returns_the_image_and_weights_by_variance():
    a, b = _ep(0, 0.8, level=2.0), _ep(1, 0.8, level=2.0)
    m = fc.stack([a, b], a)
    assert np.allclose(m[5:-5, 5:-5], 2.0)
    noisy = replace(b, image=np.full((29, 29), 5.0), variance=np.full((29, 29), 1.0))   # 100 times the variance: nearly no weight
    m2 = fc.stack([a, noisy], a)
    assert abs(m2[14, 14] - 2.0) < 0.05


def test_stretch_is_monotonic_shared_and_black_for_missing_or_faint_pixels():
    base = np.zeros((29, 29))
    rng = np.random.default_rng(1)
    chans = [base + rng.normal(0, 0.01, base.shape) for _ in range(3)]
    for k, c in enumerate(chans):
        c[20:25, 20:25] = 10.0                      # a bright block sets the shared scale, so the pixel below is not clipped
        c[10, 10] = 1.0 + 0.5 * k                   # red 1.0, green 1.5, blue 2.0
    chans[0][0, 0] = np.nan
    rgb = fc.to_rgb(chans)
    assert rgb.shape == (29, 29, 3) and rgb.dtype == np.uint8
    assert (rgb[0, 0] == 0).all()
    assert 0 < rgb[10, 10, 0] < rgb[10, 10, 1] < rgb[10, 10, 2] < 255, rgb[10, 10]
    assert (rgb[22, 22] == 255).all()
    assert rgb[5, 5].max() < 30                                            # faint noise is shown black or near black
    same = fc.to_rgb([chans[1], chans[1], chans[1]])
    assert (same[..., 0] == same[..., 1]).all() and (same[..., 1] == same[..., 2]).all()     # equal channels give grey


def test_stored_evidence_is_consistent_with_its_ranges():
    d = json.loads(EVID.read_text())
    assert "not a measurement" in d["label"]
    rng = {r["channel"]: (r["lo"], r["hi"]) for r in d["ranges_um"]}
    assert list(rng) == ["blue", "green", "red"] and rng["blue"][1] == rng["green"][0] and rng["green"][1] == rng["red"][0]
    seen = []
    for name, ch in d["channels"].items():
        lo, hi = rng[name]
        assert ch["n_epochs"] == len(ch["obs_ids"]) == len(ch["wavelength_um"]) > 0
        assert all(lo <= w < hi for w in ch["wavelength_um"])
        seen += ch["obs_ids"]
    assert len(seen) == len(set(seen)) <= d["n_usable"]
    assert d["image_shape"] == [29, 29, 3] and len(d["rgb_sha256"]) == 64
    assert "variable" in d["caveat"]


def test_the_figure_and_its_judge_mode_copy_exist_and_agree():
    a, b = ROOT / "report" / "figures" / "false_colour_rw_aur.png", ROOT / "docs" / "img" / "false_colour_rw_aur.png"
    assert a.stat().st_size > 10_000 and a.read_bytes() == b.read_bytes()
