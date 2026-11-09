"""More checks of the experimental joint ePSF code (jointpsf.py). Every image here is SIMULATED."""

import math

import numpy as np
import pytest
from hipparchus import jointpsf as J
from hipparchus import psf_photometry as P


# A normalised oversampled Gaussian ePSF with its oversampling factor.
def _gauss_epsf(fwhm_px=1.4, ovs=5, n=33):
    s = fwhm_px / 2.3548 * ovs
    y, x = np.mgrid[0:n, 0:n] - (n - 1) / 2
    g = np.exp(-(x ** 2 + y ** 2) / (2 * s ** 2))
    return {"psf": g / g.sum(), "ovs": ovs}


# A simulated 29 by 29 image of point sources on a flat sky with noise, its variance map and the ePSF.
def _image(rng, comps, fluxes, sky=3.0, sigma=0.5, size=29):
    e = _gauss_epsf()
    yy, xx = np.mgrid[0:size, 0:size].astype(float)
    img = sky + sum(f * P.render(e["psf"], 5, x, y, xx, yy) for (x, y), f in zip(comps, fluxes))
    return img + rng.normal(0, sigma, img.shape), np.full(img.shape, sigma ** 2), e


# The fit box of a simulated epoch centred on pixel 14, 14; the assumed positions default to the true ones.
def _epoch(rng, comps, fluxes, assumed=None, **kw):
    img, var, e = _image(rng, comps, fluxes, **kw)
    return J.epoch_box(img, var, np.zeros(img.shape, bool), 14.0, 14.0, e, assumed or comps)


def test_epoch_box_returns_none_near_the_edge_or_with_a_flagged_core():
    rng = np.random.default_rng(10)
    img, var, e = _image(rng, [(14.0, 14.0)], [200.0])
    bad = np.zeros(img.shape, bool)
    assert J.epoch_box(img, var, bad, 1.0, 14.0, e, [(1.0, 14.0)]) is None          # box leaves the image
    bad[14, 14] = True
    assert J.epoch_box(img, var, bad, 14.0, 14.0, e, [(14.0, 14.0)]) is None       # core pixel flagged
    bad[:] = False
    bad[14, 17] = True                                                              # flagged far from the core
    box = J.epoch_box(img, var, bad, 14.0, 14.0, e, [(14.0, 14.0)])
    assert box is not None and not box["good"].all() and box["good"].sum() == box["good"].size - 1


def test_epoch_box_keeps_only_neighbours_that_reach_the_box():
    rng = np.random.default_rng(11)
    img, var, e = _image(rng, [(14.0, 14.0)], [200.0])
    box = J.epoch_box(img, var, np.zeros(img.shape, bool), 14.0, 14.0, e, [(14.0, 14.0)],
                      neigh=[(16.0, 14.0), (28.0, 28.0)])
    assert box["neigh"] == [(16.0, 14.0)]       # the far one adds under 3% of its flux inside the box
    assert box["comps"] == [(14.0, 14.0)]


def test_single_source_fit_recovers_flux_and_the_shift_bound_holds():
    rng = np.random.default_rng(12)
    e = _epoch(rng, [(14.3, 13.8)], [400.0], assumed=[(14.0, 14.0)])
    f = J.fit_epoch(e, "single")
    tot, err = J.total_flux(f)
    assert abs(tot - 400.0) < 4 * err
    assert math.hypot(*f["shift_px"]) <= J.MAX_SHIFT_PX + 1e-6
    assert f["k_nonlinear"] == 2 and f["k_linear"] == len(f["beta"])
    fixed = J.fit_epoch(e, "single", free_shift=False)
    assert fixed["shift_px"] == [0.0, 0.0] and fixed["k_nonlinear"] == 0
    assert fixed["chi2"] >= f["chi2"] - 1e-6    # freeing the shift cannot make the fit worse


def test_pair_model_with_identical_positions_does_not_blow_up():
    # at zero separation the A and B columns are identical; solve uses a pseudo-inverse on purpose
    rng = np.random.default_rng(13)
    e = _epoch(rng, [(14.0, 14.0)], [300.0], assumed=[(14.0, 14.0), (14.0, 14.0)])
    beta, cov, chi2, n, nc = J.solve(e, np.zeros(2), "pair")
    assert nc == 2 and np.isfinite(beta).all() and np.isfinite(cov).all() and chi2 > 0
    assert abs(beta[0] + beta[1] - 300.0) < 25.0      # only the sum is determined


def test_summary_per_epoch_pools_dof_and_chi2():
    rng = np.random.default_rng(14)
    fits = [J.fit_epoch(_epoch(rng, [(14.0, 14.0)], [300.0]), "single") for _ in range(3)]
    s = J.summary_per_epoch(fits)
    assert s["dof"] == sum(f["n"] - f["k_linear"] - f["k_nonlinear"] for f in fits)
    assert s["chi2"] == pytest.approx(sum(f["chi2"] for f in fits))
    assert len(s["chi2_red_each"]) == 3 and 0.5 < s["chi2_red"] < 1.6


def test_fit_joint_fixed_shift_keeps_zero_offset_and_full_dof():
    rng = np.random.default_rng(15)
    E = [_epoch(rng, [(14.0, 14.0)], [300.0]) for _ in range(2)]
    jf = J.fit_joint(E, "single", free=False)
    assert jf["offset_arcsec"] == [0.0, 0.0]
    assert jf["dof"] == sum(p["n"] - p["k_linear"] for p in jf["epochs"])    # no shift parameters subtracted


def test_fisher_joint_reports_one_row_per_epoch_and_a_finite_offset_error():
    rng = np.random.default_rng(16)
    comps = [(13.0, 14.0), (15.0, 14.0)]
    E = [_epoch(rng, comps, [300.0, 150.0]) for _ in range(2)]
    jf = J.fit_joint(E, "pair")
    fj = J.fisher_joint(E, jf)
    assert len(fj["per_epoch"]) == 2 and len(fj["offset_err_arcsec"]) == 2
    assert all(math.isfinite(x) and x > 0 for x in fj["offset_err_arcsec"])
    assert fj["cond"] >= 1.0
    for row in fj["per_epoch"]:
        assert -1.0 <= row["corr_AB"] <= 1.0 and abs(row["fB"] - 1 / 3) < 0.1 and row["fB_err"] > 0


def test_profile_fraction_with_a_fixed_shift_has_its_minimum_near_the_truth():
    rng = np.random.default_rng(17)
    comps = [(13.0, 14.0), (15.0, 14.0)]
    e = _epoch(rng, comps, [300.0, 150.0])
    grid = np.linspace(0, 1, 11)
    chi2, shifts = J.profile_fraction(e, grid, free_shift=False)
    assert len(chi2) == len(shifts) == len(grid) and all(s == [0.0, 0.0] for s in shifts)
    assert abs(grid[int(np.argmin(chi2))] - 1 / 3) <= 0.11


def test_profile_separation_prefers_the_true_separation():
    rng = np.random.default_rng(18)
    comps = [(13.0, 14.0), (15.0, 14.0)]
    e = _epoch(rng, comps, [300.0, 200.0])
    rho = np.array([1.0, 2.0, 3.0])
    chi2, fb = J.profile_separation(e, rho, (1.0, 0.0), free_shift=False)
    assert int(np.argmin(chi2)) == 1 and len(fb) == 3
    assert abs(fb[1] - 0.4) < 0.05


def test_interval_edges():
    grid = np.linspace(0, 1, 11)
    chi2 = (grid - 0.5) ** 2 / 0.01                 # minimum 0 at 0.5, chi2 = 1 at +-0.1
    lo, hi = J.interval(grid, chi2, delta=1.001)     # small margin: chi2 = 1 sits on the grid edge
    assert lo == pytest.approx(0.4) and hi == pytest.approx(0.6)
    lo2, hi2 = J.interval(grid, chi2, scale=4.0, delta=1.001)    # a larger scale widens the interval
    assert lo2 < lo and hi2 > hi
    assert J.interval(grid, np.zeros(11)) == [0.0, 1.0]
