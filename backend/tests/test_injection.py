"""Tests of hipparchus.injection on SYNTHETIC images (no FITS files needed except the one marked real-data test)."""

import json
from pathlib import Path

import numpy as np
import pytest
from hipparchus import injection as I
from hipparchus.compare import photometry

ROOT = Path(__file__).resolve().parents[2]


# A pure-noise host image with its variance map and an empty mask.
def host(seed=0, shape=(58, 58), sigma=1.0):
    rng = np.random.default_rng(seed)
    img = rng.normal(0.0, sigma, shape)
    return img, np.full(shape, sigma ** 2), np.zeros(shape, bool)


def test_clopper_pearson_matches_known_values():
    lo, hi = I.clopper_pearson(0, 10)
    assert lo == 0.0 and hi == pytest.approx(0.30850, abs=1e-4)
    lo, hi = I.clopper_pearson(10, 10)
    assert hi == 1.0 and lo == pytest.approx(0.69150, abs=1e-4)
    lo, hi = I.clopper_pearson(5, 10)
    assert (lo, hi) == pytest.approx((0.18709, 0.81291), abs=1e-4)
    assert np.isnan(I.clopper_pearson(0, 0)[0])


def test_robust_ignores_outliers_and_nan():
    r = I.robust([0, 1, -1, 0.5, -0.5, 1e6, np.nan])
    assert r["n"] == 6 and abs(r["median"]) < 1 and r["scatter"] < 3


def test_auc_perfect_and_random():
    assert I.auc([5, 6, 7], [1, 2, 3]) == 1.0
    rng = np.random.default_rng(1)
    assert abs(I.auc(rng.normal(size=500), rng.normal(size=500)) - 0.5) < 0.06


def test_draw_positions_respects_every_rule():
    img, var, bad = host()
    bad[30, 30] = True
    real = np.array([[15.0, 15.0]])
    pos = I.draw_positions(np.random.default_rng(3), img.shape, bad, real, 6)
    assert 1 <= len(pos) <= 6
    for i, (x, y) in enumerate(pos):
        assert I.D.EDGE_PX <= x <= 57 - I.D.EDGE_PX and I.D.EDGE_PX <= y <= 57 - I.D.EDGE_PX
        assert np.hypot(x - 30, y - 30) > 3.0                       # clean aperture and rim
        assert np.hypot(x - 15, y - 15) >= I.SOURCE_CLEAR_PX
        assert all(np.hypot(x - a, y - b) >= I.MIN_SEP_PX for a, b in pos[:i])


def test_draw_positions_near_flag_range():
    img, var, bad = host()
    bad[25, 25] = bad[40, 20] = True
    pos = I.draw_positions(np.random.default_rng(4), img.shape, bad, np.empty((0, 2)), 4, bad_range=(2.0, 4.5), min_sep=1.0)
    assert pos
    for x, y in pos:
        d = min(np.hypot(x - 25, y - 25), np.hypot(x - 20, y - 40))
        assert 2.0 < d <= 4.5


def test_injection_hits_the_requested_aperture_snr_and_does_not_touch_inputs():
    img, var, bad = host()
    img0 = img.copy()
    x, y = 29.3, 28.7
    unit = I.unit_stamp("gaussian", img.shape, x, y, fwhm_px=1.5)
    assert unit.sum() == pytest.approx(1.0)
    inj = I.inject_psf(img, var, bad, x, y, unit, 8.0, 0.0, np.random.default_rng(0))
    assert np.array_equal(img, img0)
    assert inj["snr_achieved"] == pytest.approx(8.0, rel=1e-9)
    assert inj["total_flux"] > inj["aperture_flux"]               # an aperture of 2 px holds only part of the light
    tr = I.truths(inj["signal"], x, y)
    assert tr["ap"] == pytest.approx(inj["aperture_flux"]) and tr["epsf"] == pytest.approx(inj["total_flux"])


def test_shot_noise_variance_is_added_and_snr_is_matched():
    img, var, bad = host(sigma=0.5)
    x, y = 29.0, 29.0
    unit = I.unit_stamp("gaussian", img.shape, x, y, fwhm_px=1.5)
    k = 0.2
    inj = I.inject_psf(img, var, bad, x, y, unit, 10.0, k, np.random.default_rng(1))
    assert (inj["variance"] >= var).all() and inj["variance"].sum() > var.sum()
    assert inj["err_final"] > inj["err_baseline"]                  # the source's own variance raised the error
    assert inj["snr_achieved"] == pytest.approx(10.0, rel=0.02)    # and the label still matches the achieved S/N


def test_spike_is_one_pixel_with_requested_aperture_snr():
    img, var, bad = host()
    s = I.inject_spike(img, var, bad, 29.4, 28.6, 6.0)
    d = s["image"] - img
    assert np.count_nonzero(d) == 1 and d[29, 29] > 0
    assert s["snr_achieved"] == pytest.approx(6.0)
    assert s["pixel_snr"] > 6.0                                    # all the flux in one pixel: pixel S/N above aperture S/N
    assert photometry(s["image"], s["variance"], bad, 29, 29)["flux"] > 0


def test_detection_of_bright_psf_and_separation_from_spike():
    img, var, bad = host(seed=5)
    rng = np.random.default_rng(7)
    rows_psf = []
    for lvl in (10, 20, 30):
        for rep in range(4):
            sub = host(seed=100 + 10 * lvl + rep)
            unit = I.unit_stamp("gaussian", sub[0].shape, 29.3, 28.6, fwhm_px=1.6)
            inj = I.inject_psf(sub[0], sub[1], sub[2], 29.3, 28.6, unit, lvl, 0.0, rng)
            dets = I.detect_pair(inj["image"], sub[2], inj["variance"])
            rows_psf.append({"level": lvl, "det_var": I._feat(I.match_nearest(dets["var"], 29.3, 28.6), 29.3, 28.6), "meas": {"v2": {"neighbour_in_aperture": False}}})
    assert all(r["det_var"]["det"] for r in rows_psf)
    assert all(abs(r["det_var"]["dx"]) < 0.5 and abs(r["det_var"]["dy"]) < 0.5 for r in rows_psf)
    rows_sp = []
    for lvl in (10, 20, 30):
        for rep in range(4):
            sub = host(seed=500 + 10 * lvl + rep)
            inj = I.inject_spike(sub[0], sub[1], sub[2], 29, 29, lvl)
            dets = I.detect_pair(inj["image"], sub[2], inj["variance"])
            rows_sp.append({"level": lvl, "det_var": I._feat(I.match_nearest(dets["var"], 29, 29), 29, 29), "meas": {"v2": {"neighbour_in_aperture": False}}})
    sep = I.separation(rows_psf, rows_sp)
    assert sep["n_psf_detected"] == 12 and sep["n_other_detected"] == 12
    assert sep["features"]["sharpness"]["auc_other_greater_than_psf"] > 0.95
    rule = I.hypothesis_rule(rows_psf, rows_sp)
    assert "HYPOTHESIS" in rule["label"] and rule["fraction_psf_above_cut"] == 0.0


def test_no_injection_gives_no_match():
    img, var, bad = host(seed=9)
    dets = I.detect_pair(img, bad, var)
    # pure noise may rarely cross 5 sigma at a given spot; we only require the call to work and an empty list to match nothing
    assert I.match_nearest(dets["var"], -50.0, -50.0) is None
    assert I.match_nearest([], 1.0, 1.0) is None


def test_summarize_level_on_run_kind_synthetic_gaussian_and_determinism():
    img, var, bad = host(seed=11)
    real = np.empty((0, 2))
    a = I.run_kind(img, var, bad, real, lambda x, y: None, 0.0, np.random.default_rng(2), kind="psf", profile="gaussian",
                   levels=(30,), k_per_image=3, fwhm_px=1.5)
    b = I.run_kind(img, var, bad, real, lambda x, y: None, 0.0, np.random.default_rng(2), kind="psf", profile="gaussian",
                   levels=(30,), k_per_image=3, fwhm_px=1.5)
    assert a and [r["x"] for r in a] == [r["x"] for r in b]
    assert [r["meas"]["ap"]["flux"] for r in a] == [r["meas"]["ap"]["flux"] for r in b]
    s = I.summarize_level(a, ["h"] * len(a))
    assert s["n_injected"] == len(a) and s["completeness_var"]["fraction"] == 1.0
    assert s["flux"]["ap"]["n_valid"] == len(a)
    # With no source variance and white noise the formal error is about right: the z scatter is of order 1.
    assert 0.3 < s["flux"]["ap"]["measured_over_formal_error"] < 3.0
    assert abs(s["flux"]["ap"]["relative_bias_robust"]["median"]) < 0.2


def test_flagged_pixel_in_aperture_makes_production_photometry_refuse():
    img, var, bad = host(seed=12)
    bad[29, 30] = True
    unit = I.unit_stamp("gaussian", img.shape, 29.0, 29.0)
    assert I.inject_psf(img, var, bad, 29.0, 29.0, unit, 8.0, 0.0, np.random.default_rng(0)) is None


def test_real_cutout_epsf_injection_uses_the_exposures_own_epsf():
    man = ROOT / "submission" / "benchmark" / "discovery_field_manifest.json"
    if not man.exists():
        pytest.skip("manifest missing")
    m = json.loads(man.read_text())
    r = next((e for e in m["exposures"] if "path" in e and (ROOT / e["path"]).exists()), None)
    if r is None:
        pytest.skip("cutouts not cached")
    from astropy.io import fits
    from hipparchus import psf_photometry as P
    with fits.open(ROOT / r["path"]) as h:
        e = P.load_epsf(h, 29.3, 28.4)
        assert e is not None and e["ovs"] >= 1
        u = I.unit_stamp("epsf", h["IMAGE"].data.shape, 29.3, 28.4, e)
        assert u.sum() == pytest.approx(1.0, abs=0.02)
        assert np.unravel_index(np.argmax(u), u.shape) == (28, 29)


def test_injection_next_to_a_flag_with_empty_scaling_map_is_measured_as_refused():
    img, var, bad = host(seed=13)
    bad[29, 30] = True
    unit = I.unit_stamp("gaussian", img.shape, 29.0, 29.0)
    inj = I.inject_psf(img, var, bad, 29.0, 29.0, unit, 8.0, 0.0, np.random.default_rng(0), bad_for_scaling=np.zeros_like(bad))
    assert inj is not None and inj["snr_achieved"] == pytest.approx(8.0)
    # The real flags are used for the measurement: production photometry returns NaN, it does not sum bad data.
    assert not np.isfinite(I.measure(inj["image"], inj["variance"], bad, 29.0, 29.0, None)["ap"]["flux"])


# ---------------------------------------------------------------- revision 2

def test_error_decomposition_sees_a_star_in_the_annulus_and_matches_production_error():
    img, var, bad = host(seed=20)
    x, y = 29.0, 29.0
    d0 = I.error_decomposition(img, var, bad, x, y)
    err0 = photometry(img, var, bad, x, y)["flux_err"]
    assert np.sqrt(d0["var_term"] + d0["sky_term"]) == pytest.approx(err0, rel=1e-9)      # same formula as production
    img2 = img.copy()
    img2[29, 34] += 200.0                                                                    # a bright pixel in the 4-7 px annulus
    d1 = I.error_decomposition(img2, var, bad, x, y)
    assert d1["sky_term"] > 20 * d0["sky_term"]                                              # the non-robust term explodes
    assert d1["sky_term_robust"] < 2 * d0["sky_term_robust"]                                 # the robust one does not
    assert d1["var_term"] == d0["var_term"]


def test_matched_filter_snr_is_exact_for_flat_noise_and_a_single_pixel():
    img, var, bad = host(sigma=2.0)
    sig = np.zeros(img.shape)
    sig[29, 29] = 10.0
    assert I.matched_filter_snr(sig, var, bad, 29, 29) == pytest.approx(10.0 / 2.0)        # one pixel: flux / sigma
    unit = I.unit_stamp("gaussian", img.shape, 29.0, 29.0, fwhm_px=1.5)
    s = I.matched_filter_snr(unit * 20.0, var, bad, 29, 29)
    assert s == pytest.approx(20.0 * np.sqrt((unit[25:34, 25:34] ** 2).sum()) / 2.0, rel=1e-6)


def test_spike_with_variance_signature_has_inflated_variance_and_it_enters_the_label():
    img, var, bad = host(seed=21)
    a = I.inject_spike(img, var, bad, 29.0, 29.0, 8.0)
    b = I.inject_spike(img, var, bad, 29.0, 29.0, 8.0, var_factor=200.0)
    assert np.array_equal(a["variance"], var)                                               # first release behaviour, untouched
    assert b["variance"][29, 29] == pytest.approx(200.0 * var[29, 29]) and b["variance"].sum() > var.sum()
    assert b["snr_achieved"] == pytest.approx(8.0) and b["aperture_flux"] > a["aperture_flux"]
    assert b["pixel_snr"] < a["pixel_snr"]                                                  # the same label, a much weaker pixel S/N
    assert np.array_equal(var, host(seed=21)[1])                                            # input untouched


def test_variance_signature_spike_is_missed_by_the_variance_map_detector_but_not_the_other():
    found_var, found_novar = 0, 0
    for seed in range(6):
        img, var, bad = host(seed=300 + seed)
        s = I.inject_spike(img, var, bad, 29.0, 29.0, 3.0 * 2.0, var_factor=200.0)           # amplitude about 11 pixel sigma of the plain variance
        d = I.detect_pair(s["image"], bad, s["variance"])
        found_var += I.match_nearest(d["var"], 29, 29) is not None
        found_novar += I.match_nearest(d["novar"], 29, 29) is not None
    assert found_novar >= 5 and found_var == 0


def test_design_effect_and_effective_interval():
    rng = np.random.default_rng(0)
    hosts = np.repeat(np.arange(20), 10)
    p_host = rng.uniform(0.0, 1.0, 20)
    d = (rng.uniform(size=200) < np.repeat(p_host, 10)).astype(float)                       # strongly clustered successes
    de = I.design_effect(d, hosts)
    assert de > 2.0
    lo, hi = I.effective_cp(int(d.sum()), 200, de)
    lo0, hi0 = I.clopper_pearson(int(d.sum()), 200)
    assert (hi - lo) > (hi0 - lo0)
    d2 = (rng.uniform(size=200) < 0.5).astype(float)                                        # independent: design effect near 1
    assert 0.4 < I.design_effect(d2, hosts) < 2.0
    assert np.isnan(I.design_effect(np.ones(20), np.arange(20)))                             # no variation: undefined


# Fake injection results over three brightness levels, with a made-up detected flag.
def _fake_rows(n=60, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        lvl = [3, 5, 8][i % 3]
        mf = lvl * rng.uniform(1.5, 4.0)
        det = bool(mf > 12)
        rows.append({"level": lvl, "host": f"h{i % 5}", "mf_snr_base": mf, "det_var": {"det": det, "sharpness": 0.4, "n_pix": 9, "n_nb": 0},
                     "det_novar": {"det": det, "sharpness": 0.4, "n_pix": 9, "n_nb": 0}, "phase_dist": float(rng.uniform(0, 0.7)),
                     "sharp_free": 0.5, "ap": [1.0 + rng.normal(0, 0.2), 0.2, 1.0, None], "null": {"ap": [rng.normal(0, 0.2), 0.2]}})
    return rows


def test_completeness_vs_matched_filter_and_label_quartiles_on_fake_rows():
    rows = _fake_rows()
    t = I.completeness_vs_mf(rows)
    assert sum(v["var"]["n"] for v in t.values()) == len(rows)
    assert all(v["var"]["fraction"] == 0.0 for k, v in t.items() if k in ("0-5", "5-7", "7-10") and v["var"]["n"])
    assert all(v["var"]["fraction"] == 1.0 for k, v in t.items() if k in ("16-20", "20-25", "25-30", "30-40", "40-60") and v["var"]["n"])
    q = I.label_ratio_quartiles(rows, (3, 5, 8))
    assert q["3"]["top_quartile"] >= q["3"]["lowest_quartile"]
    assert I.mf_snr({"mf_snr_base": 7.0}) == 7.0 and I.mf_snr({"mf_snr_base": 7.0, "epsf": [1.0, 10.0, 50.0, 1.0]}) == 5.0


def test_stratified_error_ratio_additive_offset_and_phase_bins():
    rows = _fake_rows(90)
    for r in rows:
        r["level"] = 8
    e = I.error_ratio_strata(rows, "ap")
    assert e["pooled"]["n"] == 90 and "0-1.7" in e["strata_mf_over_label"]
    assert 0.5 < e["pooled"]["scatter"] < 1.6
    o = I.additive_offset(rows, "ap")
    assert set(o) == {"8", "pooled"} and abs(o["pooled"]["median_z_injected"]) < 0.6
    s = I.sharpness_by_phase(rows, "det_var", min_level=5)
    n_det = sum(r["det_var"]["det"] for r in rows)
    assert s["n"] == n_det and sum(b["n"] for b in s["bins"].values()) == n_det


def test_placement_fraction_and_noise_null_and_free_sharpness():
    img, var, bad = host()
    f0 = I.placement_fraction(img.shape, bad, np.empty((0, 2)))
    assert f0["fraction_both"] == pytest.approx(1.0)
    f1 = I.placement_fraction(img.shape, bad, np.array([[29.0, 29.0]]))
    assert 0.0 < f1["fraction_source_rule"] < 1.0 and f1["fraction_both"] <= f1["fraction_source_rule"]
    n = I.noise_null(var, bad, np.random.default_rng(1), 3, nsigmas=(5.0, 2.0))
    assert n["n_sim"] == 3 and n["detections"]["5.0"]["var"] <= n["detections"]["2.0"]["var"]
    sp = np.zeros((9, 9)); sp[4, 4] = 3.0
    assert I.free_sharpness(sp, 4, 4) == 1.0


def test_measure_records_a_singular_fit_as_a_refusal(monkeypatch):
    # We make the forced fit raise the error that stopped the first revision-2 run and check that the row is kept as a refusal.
    def boom(*a, **k):
        raise np.linalg.LinAlgError("Singular matrix")
    monkeypatch.setattr(I.P, "fit", boom)
    img = np.random.default_rng(0).normal(size=(30, 30))
    m = I.measure(img, np.ones((30, 30)), np.zeros((30, 30), bool), 15.0, 15.0, {"psf": np.ones((5, 5)), "ovs": 1})
    assert m["epsf"]["ok"] is False and "singular" in m["epsf"]["reason"]
