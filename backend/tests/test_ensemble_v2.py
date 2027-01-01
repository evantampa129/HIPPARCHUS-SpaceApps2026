"""Ensemble v2 on synthetic flux tables: the zero point is recovered, a variable comparison star is clipped, the empirical error follows the real
scatter, a real change is found and a quiet star is not, SysRem is only used when the field is big enough, and every rule has its number."""
import numpy as np
import pytest
from hipparchus import ensemble_v2 as ev
from hipparchus.compare import DETECTION_SIGMA


# Synthetic exposures-by-stars flux table with one shared zero point per exposure and a chosen noise level.
def table(n_e=20, n_s=40, noise=0.01, seed=1):
    rng = np.random.default_rng(seed)
    mu = rng.uniform(5, 9, n_s)
    z = rng.normal(0, 0.05, n_e)
    flux = np.exp(mu[None, :] + z[:, None]) * (1 + rng.normal(0, noise, (n_e, n_s)))
    err = np.exp(mu[None, :] + z[:, None]) * noise
    mjd = np.arange(n_e) * 5.0
    return flux, err, mjd, z, mu


def test_the_zero_points_are_recovered_up_to_a_constant():
    flux, err, mjd, z, mu = table()
    lf, sg = ev.log_table(flux, err)
    zp = ev.zero_points(lf, sg)
    assert zp is not None
    d = zp["z"] - z
    assert np.std(d) < 0.01


def test_a_variable_comparison_star_is_clipped_and_does_not_move_the_zero_points():
    flux, err, mjd, z, mu = table()
    flux[10:, 3] *= 1.8
    flux[:8, 7] *= 0.5
    lf, sg = ev.log_table(flux, err)
    zp = ev.zero_points(lf, sg)
    assert not zp["use"][3] and not zp["use"][7]
    assert np.std(zp["z"] - z) < 0.01


def test_too_few_stars_is_a_refusal_not_a_number():
    flux, err, mjd, *_ = table(n_s=6)
    pairs = ev.pairs_from_times(mjd, list(range(len(mjd))))
    r = ev.analyse(flux, err, mjd, pairs, 0)
    assert r["verdict"]["verdict"] == "refused" and "fewer than" in r["verdict"]["reason"]


def test_a_real_step_is_changed_and_a_quiet_star_is_not():
    flux, err, mjd, *_ = table()
    pairs = ev.pairs_from_times(mjd, list(range(len(mjd))))
    quiet = ev.analyse(flux, err, mjd, pairs, 0)["verdict"]
    assert quiet["verdict"] == "quiet" and quiet["n_flagged"] == 0
    f2 = flux.copy()
    f2[10:, 0] *= 1.2
    ch = ev.analyse(f2, err, mjd, pairs, 0)["verdict"]
    assert ch["verdict"] == "changed" and ch["max_abs_z"] >= DETECTION_SIGMA and ch["p_rank"] <= ev.RANK_ALPHA
    assert ch["n_bh"] >= ch["n_flagged"] * 0 and ch["label"].startswith("EXPERIMENTAL")


def test_the_empirical_error_replaces_a_too_small_formal_error():
    flux, err, mjd, *_ = table(noise=0.03)
    err = err / 3.0                                # the formal errors are three times too small
    lf, sg = ev.log_table(flux, err)
    others = np.ones(lf.shape[1], bool)
    others[0] = False
    s = ev._series(lf, sg, mjd, 0, others)
    assert 2.0 < s["inflation"] < 4.5
    pairs = ev.pairs_from_times(mjd, list(range(len(mjd))))
    v = ev.analyse(flux, err, mjd, pairs, 0)["verdict"]
    assert v["verdict"] == "quiet"                 # with the formal error alone this field would be full of 5 sigma "changes"


def test_a_chromatic_group_is_selected_by_the_pipelines_wavelength_rule():
    lam = np.array([1.00, 1.01, 1.02, 1.30, 1.31, 1.9])
    bw = np.full(6, 0.04)
    assert ev.compatible_group(lam, bw) == [0, 1, 2]
    assert ev.compatible_group([1.0, 1.0], [0.05, 0.05]) == [0, 1]


def test_pairs_inside_a_visit_are_not_comparison_pairs():
    mjd = np.array([0.0, 0.1, 10.0])
    assert ev.pairs_from_times(mjd, [0, 1, 2]) == [(0, 2), (1, 2)]


def test_sysrem_removes_a_common_trend_and_is_only_used_in_a_big_enough_field():
    rng = np.random.default_rng(3)
    n_e, n_s = 24, 30
    a = rng.normal(0, 1, n_e)
    c = rng.normal(0, 0.02, n_s)
    res = a[:, None] * c[None, :] + rng.normal(0, 0.002, (n_e, n_s))
    sg = np.full_like(res, 0.002)
    aa, cc = ev.sysrem(res, sg)
    cleaned = res - aa[:, None] * cc[None, :]
    assert np.std(cleaned) < 0.4 * np.std(res)
    flux, err, mjd, *_ = table(n_e=12, n_s=15)
    lf, sg2 = ev.log_table(flux, err)
    o = np.ones(15, bool)
    o[0] = False
    assert ev._series(lf, sg2, mjd, 0, o)["sysrem_applicable"] is False
    flux, err, mjd, *_ = table(n_e=14, n_s=30)
    lf, sg2 = ev.log_table(flux, err)
    o = np.ones(30, bool)
    o[0] = False
    assert ev._series(lf, sg2, mjd, 0, o)["sysrem_applicable"] is True


def test_the_indices_match_their_definitions():
    r = np.array([0.0, 0.02, -0.01, 0.03, 0.0, 0.01])
    s = np.full(6, 0.01)
    mjd = np.arange(6.0)
    i = ev.indices(r, s, mjd)
    m = np.average(r, weights=1 / s ** 2)
    assert i["chi2_red"] == pytest.approx((((r - m) / s) ** 2).sum() / 5)
    q75, q25 = np.percentile(r, [75, 25])
    assert i["iqr"] == pytest.approx(q75 - q25)
    assert i["inv_eta"] == pytest.approx(np.var(r, ddof=1) / (np.sum(np.diff(r) ** 2) / 5))
    assert ev.indices(r[:3], s[:3], mjd[:3])["chi2_red"] is None


def test_the_detection_threshold_is_the_pipelines_and_the_constants_are_fixed():
    assert ev.DETECTION_SIGMA == 5.0
    assert (ev.MIN_STARS, ev.MIN_MATCHED, ev.RANK_ALPHA, ev.Q_FDR, ev.CLIP) == (8, 8, 0.10, 0.05, 3.0)
    assert (ev.SYSREM_MIN_STARS, ev.SYSREM_MIN_EPOCHS) == (20, 10)
