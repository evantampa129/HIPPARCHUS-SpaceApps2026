"""Binned co-add of per-exposure photometry, against hand computation."""

import math

import pytest
from hipparchus import spectrum_coadd as sc


# Build one per-exposure photometry point; an unusable point carries a flagged-pixels reason.
def pt(obs, lam, f, e, mjd=60000.0, det="SPHEREx-D1", bw=0.02, n_pix=13, usable=True, measured=True, sr=1e-11):
    return {"obs_id": obs, "detector": det, "mjd": mjd, "wavelength_um": lam, "bandwidth_um": bw, "usable": usable, "measured": measured,
            "reasons": [] if usable else ["flagged_pixels"], "flux": f, "flux_err": e, "n_pix": n_pix,
            "flux_mjy": f * sr * 1e9 if f is not None else None, "flux_err_mjy": e * sr * 1e9 if e is not None else None}


def test_inverse_variance_weights_by_hand():
    # one bin [1.10, 1.12): fluxes 10 (err 1) and 14 (err 2): w = 1, .25 -> F = (10 + 3.5) / 1.25 = 10.8, E = 1/sqrt(1.25) = 0.894427
    out = sc.coadd([pt("a", 1.101, 10.0, 1.0), pt("b", 1.105, 14.0, 2.0)], bin_um=0.02)
    (b,) = out["bins"]
    assert b["n"] == 2 and b["flux"] == pytest.approx(10.8) and b["flux_err"] == pytest.approx(1 / math.sqrt(1.25))
    assert b["lambda_um"] == pytest.approx((1.101 + 0.25 * 1.105) / 1.25)
    # chi2_red = (1 * (10 - 10.8)^2 + .25 * (14 - 10.8)^2) / 1 = 0.64 + 2.56 = 3.2
    assert b["chi2_red"] == pytest.approx(3.2)
    # the converted flux is the native one times sr * 1e9 here (one solid angle), so unit handling is consistent
    assert b["flux_mjy"] == pytest.approx(10.8 * 1e-11 * 1e9) and b["flux_err_mjy"] == pytest.approx(b["flux_err"] * 1e-2)


def test_single_point_keeps_its_own_error_and_has_no_chi2():
    (b,) = sc.coadd([pt("a", 1.2, 5.0, 0.5)], bin_um=0.05)["bins"]
    assert b["n"] == 1 and b["flux"] == 5.0 and b["flux_err"] == 0.5 and b["chi2_red"] is None


def test_empty_bins_are_counted_not_invented():
    out = sc.coadd([pt("a", 1.01, 1, 1), pt("b", 1.31, 1, 1)], bin_um=0.1)
    assert len(out["bins"]) == 2 and out["n_empty_bins"] == 2           # bins 10 and 13: bins 11 and 12 hold nothing
    assert sc.coadd([], bin_um=0.1)["bins"] == []


def test_masked_and_unmeasured_exposures_are_excluded_with_a_reason():
    pts = [pt("ok", 1.1, 1.0, 1.0), pt("rej", 1.1, 9.0, 1.0, usable=False), pt("nom", 1.1, None, None, measured=False),
           pt("zero", 1.1, 3.0, 0.0), pt("nan", 1.1, float("nan"), 1.0)]
    out = sc.coadd(pts, bin_um=0.1)
    assert out["n_used"] == 1 and out["n_input"] == 5 and out["bins"][0]["obs_ids"] == ["ok"]
    why = {e["obs_id"]: e["reason"] for e in out["excluded"]}
    assert why["rej"].startswith("rejected by the quality checks") and "flagged_pixels" in why["rej"]
    assert "no photometry" in why["nom"] and "not positive" in why["zero"] and "not positive" in why["nan"]


def test_time_window_and_date_range():
    pts = [pt("a", 1.1, 1.0, 1.0, mjd=60000.0), pt("b", 1.1, 2.0, 1.0, mjd=60100.0), pt("c", 1.1, 3.0, 1.0, mjd=60300.0)]
    out = sc.coadd(pts, bin_um=0.1, mjd_min=60050.0, mjd_max=60200.0)
    assert out["bins"][0]["obs_ids"] == ["b"] and out["date_min"] == out["date_max"]
    assert [e["reason"] for e in out["excluded"]] == ["outside the time window"] * 2
    full = sc.coadd(pts, bin_um=0.1)
    assert full["mjd_min"] == 60000.0 and full["mjd_max"] == 60300.0 and full["date_min"] == "2023-02-25"       # MJD 60000 = 2023-02-25
    w = sc.time_windows(pts, gap_days=150.0)
    assert [(x["n"], x["mjd_min"], x["mjd_max"]) for x in w] == [(2, 60000.0, 60100.0), (1, 60300.0, 60300.0)]


def test_detectors_are_never_mixed_and_bins_are_per_detector():
    out = sc.coadd([pt("a", 1.0, 1, 1, det="SPHEREx-D1"), pt("b", 1.0, 1, 1, det="SPHEREx-D2")], bin_um=0.1)
    assert sorted(b["detector"] for b in out["bins"]) == ["SPHEREx-D1", "SPHEREx-D2"] and all(b["n"] == 1 for b in out["bins"])


def test_different_aperture_pixel_counts_block_the_native_sum_only():
    (b,) = sc.coadd([pt("a", 1.1, 1.0, 1.0, n_pix=13), pt("b", 1.1, 1.0, 1.0, n_pix=11)], bin_um=0.1)["bins"]
    assert b["flux"] is None and b["native_note"] and b["flux_mjy"] is not None


def test_default_bin_is_the_median_channel_width_and_bad_arguments_are_refused():
    out = sc.coadd([pt("a", 1.101, 1, 1, bw=0.02), pt("b", 1.119, 1, 1, bw=0.02), pt("c", 1.121, 1, 1, bw=0.02)])
    assert [b["n"] for b in out["bins"]] == [2, 1]
    for bad in (0, -1.0, float("nan")):
        with pytest.raises(ValueError):
            sc.coadd([], bin_um=bad)
    with pytest.raises(ValueError):
        sc.coadd([pt("a", 1, 1, 1)] * (sc.MAX_POINTS + 1))


def test_deterministic():
    pts = [pt("a", 1.1, 1.0, 1.0), pt("b", 1.11, 2.0, 0.5)]
    assert sc.coadd(pts, 0.05) == sc.coadd(pts, 0.05)
