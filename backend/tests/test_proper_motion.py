"""Proper-motion measurement (EXPERIMENTAL): the estimator recovers a known synthetic motion, and the stored evidence is consistent with its own inputs."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest
from astropy.wcs import WCS

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))

import proper_motion as pm
from hipparchus.quality import Epoch

STORED = ROOT / "submission" / "evidence" / "proper_motion.json"


# Synthetic epoch with a blank image and small constant variance.
def _epoch(i, mjd, wcs, n=29):
    var = np.full((n, n), 0.0004)
    return Epoch(obs_id=f"syn_{i}", detector=1, mjd=mjd, date_obs="", image=np.zeros((n, n)), variance=var, bad=np.zeros((n, n), bool),
                 wcs=wcs, x=14.0, y=14.0, wavelength_um=1.0, bandwidth_um=0.01, psf_fwhm_arcsec=9.0)


# Sky-projected coordinate system with the target at the stamp centre.
def _wcs(ra=150.0, dec=-20.0, n=29):
    w = WCS(naxis=2)
    w.wcs.crpix = [14.0 + 1, 14.0 + 1]
    w.wcs.crval = [ra, dec]
    w.wcs.cdelt = [-6.15 / 3600, 6.15 / 3600]
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    return w


# Synthetic epochs and fit rows for a source moving with proper motion `mu`.
def _synthetic(mu, seed):
    w = _wcs()
    epochs = [_epoch(i, 60800.0 + 25.0 * i, w) for i in range(14)]
    rows = [{"fit": True, "amp": 0.3} for _ in epochs]
    ref = {"ref_ra_deg": 150.0, "ref_dec_deg": -20.0, "t0_mjd": float(np.mean([e.mjd for e in epochs]))}
    return pm.synthetic_epochs(epochs, rows, ref, mu, np.random.default_rng(seed))


def test_recovers_a_known_motion():
    mu = (-3.0, 5.0)
    fits = [pm.fit_motion(pm.measure(_synthetic(mu, s))) for s in range(8)]
    assert all(f["status"] == "measured" for f in fits)
    e = np.array([f["mu_E_arcsec_yr"] for f in fits])
    n = np.array([f["mu_N_arcsec_yr"] for f in fits])
    assert abs(e.mean() - mu[0]) < 0.3 and abs(n.mean() - mu[1]) < 0.3
    assert np.median([f["mu_E_err"] for f in fits]) < 0.5


def test_no_motion_is_not_called_motion():
    f = pm.fit_motion(pm.measure(_synthetic((0.0, 0.0), 3)))
    assert abs(f["mu_E_arcsec_yr"]) < 4 * f["mu_E_err"] and abs(f["mu_N_arcsec_yr"]) < 4 * f["mu_N_err"]


def test_too_few_epochs_is_reported_not_forced():
    f = pm.fit_motion(pm.measure(_synthetic((1.0, 1.0), 1)[:3]))
    assert f["status"] == "not measurable"


def test_fit_line_recovers_slope_and_adds_jitter_for_scatter():
    rng = np.random.default_rng(0)
    t = np.linspace(-0.5, 0.5, 20)
    y = 2.0 * t + rng.normal(0, 0.5, 20)
    a, b, err, jit, chi, keep = pm.fit_line(t, y, np.full(20, 0.05))
    assert abs(b - 2.0) < 4 * err and jit > 0.3 and chi > 1 and keep.all()


@pytest.mark.skipif(not STORED.exists(), reason="evidence file not generated yet")
def test_stored_evidence_is_consistent():
    d = json.loads(STORED.read_text())
    assert d["label"] == "EXPERIMENTAL"
    assert set(d["targets"]) == {"wise0855", "barnard", "eps_ind_b"}
    for key, t in d["targets"].items():
        f = t["fit"]
        assert f["status"] in {"measured", "not measurable"}
        if f["status"] != "measured":
            assert f["reason"]
            continue
        assert t["n_selected"] >= 4 and f["baseline_days"] >= 30
        assert t["n_selected"] == sum(1 for r in t["epochs"] if r["selected"])
        # The comparison is recomputed from the stored fit and the reference values in the script.
        assert t["published"] == json.loads(json.dumps(pm.compare_published(key, f)))
        inj = t["injection"]
        assert inj["trials"] >= 100 and inj["zero_motion"]["n_recovered"] > 0 and inj["known_motion"]["n_recovered"] > 0


def test_references_carry_a_source():
    for ref in pm.REFERENCES.values():
        assert "Gaia DR3" in ref["source"] or "doi:" in ref["source"]
