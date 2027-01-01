"""Blind discovery core: detection, measurement equivalence with compare(), wavelength at source, sky clustering."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from hipparchus import compare, quality
from hipparchus import discovery as D

FX = Path(__file__).parent / "fixtures"
RW_AUR = (76.956, 30.401)


# Load the stored RW Aur pair of cutouts.
def _pair():
    a = quality.load(str(FX / "rwaur_d1_2025.fits"), "2025W36_1A_0233_3", *RW_AUR)
    b = quality.load(str(FX / "rwaur_d1_2026.fits"), "2026W37_1A_0234_3", *RW_AUR)
    return a, b


def _field(n=80, stars=((20.3, 25.1, 60.0), (55.6, 40.2, 40.0), (30.0, 60.7, 25.0)), noise=1.0, seed=3):
    """Gaussian stars (x, y, peak in noise units) on Gaussian noise."""
    rng = np.random.default_rng(seed)
    img = rng.normal(0.0, noise, (n, n))
    yy, xx = np.mgrid[0:n, 0:n]
    for x, y, peak in stars:
        img += peak * noise * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 1.1 ** 2))
    return img


# ---- detection ---------------------------------------------------------------------------------

def test_detect_finds_the_injected_stars_at_their_positions_and_nothing_else():
    img = _field()
    found = D.detect_sources(img, np.zeros(img.shape, bool))
    truth = [(20.3, 25.1), (55.6, 40.2), (30.0, 60.7)]
    assert len(found) == 3
    for tx, ty in truth:
        d = min(np.hypot(f["x"] - tx, f["y"] - ty) for f in found)
        assert d < 0.35
    assert found[0]["peak_snr"] >= found[-1]["peak_snr"]


def test_pure_noise_gives_no_five_sigma_detection_for_fixed_seeds():
    for seed in range(10):
        img = np.random.default_rng(seed).normal(0, 1, (80, 80))
        assert D.detect_sources(img, np.zeros(img.shape, bool)) == []


def test_sources_near_the_border_or_on_bad_pixels_are_not_returned():
    img = _field(stars=((4.0, 40.0, 60.0), (40.0, 40.0, 60.0)))
    bad = np.zeros(img.shape, bool)
    assert [round(s["x"]) for s in D.detect_sources(img, bad)] == [40]      # the first is inside the 9 px border
    bad[38:43, 38:43] = True                                                 # flagged pixels on the second
    assert D.detect_sources(img, bad) == []


def test_detector_agrees_with_the_simple_local_maximum_reference():
    img = _field(stars=((20, 25, 30.0), (55, 40, 20.0), (30, 60, 15.0), (60, 20, 12.0)), seed=5)
    bad = np.zeros(img.shape, bool)
    a, b = D.detect_sources(img, bad), D.detect_peaks_reference(img, bad)
    matched, only_a, only_b = D.match_detections(a, b, 1.5)
    assert matched == len(a) == 4 and only_a == 0 and only_b == 0


# ---- wavelength at the source ------------------------------------------------------------------

def test_wavelength_rule_matches_the_pair_rule_at_the_limit():
    # The limit is half the narrower channel (0.01 um here). We test on both sides of it, not on it, because a
    # difference of exactly 0.01 is a floating-point coin toss that compare.compatibility() shares.
    assert D.source_wavelength_ok(0.90, 0.02, 0.9099, 0.02)
    assert not D.source_wavelength_ok(0.90, 0.02, 0.9101, 0.02)
    assert D.source_wavelength_ok(0.90, 0.02, 0.9099, 0.04)         # the narrower channel (0.02) sets the limit
    assert not D.source_wavelength_ok(0.90, 0.04, 0.9101, 0.02)     # ... in either order
    assert not D.source_wavelength_ok(0.90, 0.02, float("nan"), 0.02)


def test_wavelength_map_agrees_with_quality_load_at_the_target():
    a, _ = _pair()
    wm = D.WavelengthMap(str(FX / "rwaur_d1_2025.fits"))
    try:
        lam, dlam = wm.at(a.x, a.y)
        far_lam, _ = wm.at(a.x + 10, a.y - 8)
    finally:
        wm.close()
    assert lam == pytest.approx(a.wavelength_um) and dlam == pytest.approx(a.bandwidth_um)
    assert far_lam != pytest.approx(lam)                              # it really changes across the detector


# ---- measurement equals compare() --------------------------------------------------------------

def test_measure_pair_gives_the_same_numbers_as_compare_at_other_positions():
    a, b = _pair()
    sources = [{"x": a.x, "y": a.y}, {"x": 11.5, "y": 17.2}, {"x": 17.0, "y": 11.0}]
    rows = D.measure_pair(a, b, sources)
    assert len(rows) == 3 and all(r["pair_kind"] == "comparison" for r in rows)
    checked = 0
    for s, r in zip(sources, rows):
        ref = compare.compare(replace(a, x=s["x"], y=s["y"]), b)
        if "significance" not in ref:
            assert r["reason"] == "aperture_invalid"
            continue
        checked += 1
        assert r["significance"] == pytest.approx(ref["significance"], rel=1e-12, abs=1e-12)
        assert r["delta_flux"] == pytest.approx(ref["delta_flux"], rel=1e-12) and r["delta_flux_err"] == pytest.approx(ref["delta_flux_err"], rel=1e-12)
        assert r["flux_a"] == pytest.approx(ref["flux_a"]["flux"]) and r["flux_b"] == pytest.approx(ref["flux_b"]["flux"])
    assert checked >= 1


def test_measure_pair_refuses_incompatible_pairs_and_marks_a_source_whose_wavelength_differs():
    a, b = _pair()
    assert D.measure_pair(replace(a, wavelength_um=a.wavelength_um + 0.5), b, [{"x": a.x, "y": a.y}]) == []

    class Fake:                                                         # a map that puts the source at a different wavelength in b
        def __init__(self, lam):
            self.lam = lam

        def at(self, x, y):
            return self.lam, 0.02

    rows = D.measure_pair(a, b, [{"x": a.x, "y": a.y}], Fake(0.90), Fake(0.95))
    assert rows[0]["reason"] == "wavelength_mismatch_at_source" and "significance" not in rows[0]
    ok = D.measure_pair(a, b, [{"x": a.x, "y": a.y}], Fake(0.90), Fake(0.905))
    assert ok[0]["reason"] is None and "significance" in ok[0]


# ---- sky clustering ----------------------------------------------------------------------------

# Turn a list of cluster labels into a set of index sets, so the label numbers do not matter.
def _partition(labels):
    out = {}
    for i, l in enumerate(labels):
        out.setdefault(int(l), set()).add(i)
    return {frozenset(v) for v in out.values()}


def test_cluster_sky_equals_brute_force_including_wrap_poles_and_duplicates():
    rng = np.random.default_rng(11)
    ra = np.concatenate([rng.uniform(359.9, 360.0, 6), rng.uniform(0.0, 0.1, 6), rng.uniform(0, 360, 20), [10.0, 10.0, 10.0],
                         rng.uniform(0, 360, 6), rng.uniform(0, 360, 6)])
    dec = np.concatenate([rng.uniform(-0.02, 0.02, 12), rng.uniform(-60, 60, 20), [20.0, 20.0, 20.0 + 1 / 3600],
                          rng.uniform(89.9990, 89.9999, 6), rng.uniform(-89.9999, -89.9990, 6)])
    for tol in (2.0, 9.0, 40.0, 400.0):
        assert _partition(D.cluster_sky(ra, dec, tol)) == _partition(D.cluster_sky_bruteforce(ra, dec, tol)), tol


def test_cluster_sky_links_across_ra_zero_and_over_the_pole_and_not_by_raw_ra_difference():
    lab = D.cluster_sky([359.9999, 0.0001], [0.0, 0.0], 5.0)         # 0.72 arcsec apart across RA = 0
    assert lab[0] == lab[1]
    lab = D.cluster_sky([10.0, 190.0], [89.9997, 89.9997], 5.0)      # opposite RA, both within 1.1 arcsec of the pole
    assert lab[0] == lab[1]
    lab = D.cluster_sky([10.0, 10.5], [0.0, 0.0], 5.0)               # raw RA difference 0.5 deg is far on the sky
    assert lab[0] != lab[1]
    assert list(D.cluster_sky([5.0], [5.0], 5.0)) == [0] and len(D.cluster_sky([], [], 5.0)) == 0


# ---- records -----------------------------------------------------------------------------------

# Make measurement rows from significances and exposure pairs.
def _rows(sigs, pairs):
    return [{"significance": s, "obs_a": a, "obs_b": b, "ra": 10.0, "dec": 5.0} for s, (a, b) in zip(sigs, pairs)]


def test_independent_pairs_counts_only_measurements_that_share_no_exposure():
    rows = _rows([6.0, 7.0, 5.5], [("a", "b"), ("a", "c"), ("d", "e")])
    assert D.independent_pairs(rows) == 2                                  # ("a","c") (7.0) then ("d","e"); ("a","b") shares "a"
    assert D.independent_pairs([]) == 0


def test_candidate_record_has_a_new_state_the_uncalibrated_label_and_no_confirmed_state():
    rows = _rows([6.0, -2.0, 5.5], [("a", "b"), ("a", "c"), ("d", "e")])
    rec = D.candidate_record(rows, "field0", n_tests=100)
    assert rec["state"] == "NEW" and rec["candidate_id"].startswith("hc-") and rec["n_tests_in_run"] == 100
    assert rec["statistic"]["n_flagged"] == 2 and rec["statistic"]["n_independent_flagged"] == 2
    assert rec["statistic"]["sign_consistent"] is True and "uncalibrated" in rec["statistic"]["name"]
    assert any("not a detection or a discovery" in s for s in rec["limitations"])
    assert not any("CONFIRM" in s.upper() for s in D.STATES) and set(D.STATES) == {"NEW", "QUALITY_CHECKED", "NEEDS_REVIEW", "REJECTED", "FOLLOW_UP_REQUIRED"}
    assert D.candidate_record(rows, "field0", n_tests=100)["candidate_id"] == rec["candidate_id"]       # stable
    assert D.candidate_record(rows, "field1", n_tests=100)["candidate_id"] != rec["candidate_id"]
    mixed = D.candidate_record(_rows([6.0, -6.0], [("a", "b"), ("c", "d")]), "f", n_tests=1)
    assert mixed["statistic"]["sign_consistent"] is False
