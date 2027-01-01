"""Shift-and-stack on real cutouts (ADV-17): the stacking code on synthetic frames, and the stored evidence file."""
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from astropy.wcs import WCS

from hipparchus import pair_check
from hipparchus import shift_stack_real as S

ROOT = Path(__file__).resolve().parents[2]
# Folder with the stored evidence files.
EVID = ROOT / "submission" / "evidence"


# A small tangent-plane WCS around RW Aur, shifted and rotated as requested.
def make_wcs(shift=(0.0, 0.0), angle_deg=0.0):
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    scale = 6.15 / 3600.0
    a = np.radians(angle_deg)
    w.wcs.cd = np.array([[-scale * np.cos(a), scale * np.sin(a)], [scale * np.sin(a), scale * np.cos(a)]])
    w.wcs.crpix = [15.0 + shift[0], 15.0 + shift[1]]
    w.wcs.crval = [76.956, 30.401]
    return w


# A fake epoch of Gaussian noise that carries the given time and WCS.
def fake_epoch(i, mjd, rng, wcs, shape=(29, 29), sigma=1.0):
    return SimpleNamespace(obs_id=f"fake_{i}", mjd=mjd, image=rng.normal(0, sigma, shape), variance=np.full(shape, sigma ** 2),
                           bad=np.zeros(shape, bool), wcs=wcs)


# Build n noise epochs over a span of days, each shifted (and optionally rotated) a little more than the last.
def make_frames(n=8, span=2.0, rotate=False, seed=0):
    rng = np.random.default_rng(seed)
    eps = []
    for i in range(n):
        w = make_wcs(shift=(0.4 * i, -0.3 * i), angle_deg=(3.0 * i if rotate else 0.0))
        eps.append(fake_epoch(i, 61000.0 + span * i / (n - 1), rng, w))
    frames = [S.Frame(e, eps[0]) for e in eps]
    dts = [e.mjd - np.mean([x.mjd for x in eps]) for e in eps]
    return eps, frames, dts


# Run the shift-and-stack search over the velocity grid and return its result.
def run_search(frames, dts, images=None, vmax=1.6):
    base = max(dts) - min(dts)
    vg = S.velocity_grid(base, vmax)
    fine = [x[:3] for x in S.prepare(frames, images=images)]
    return S.search(fine, dts, vg, frames[0].shape)


@pytest.mark.parametrize("rotate", [False, True])
def test_a_simulated_mover_in_noise_is_recovered_with_its_velocity(rotate):
    _, frames, dts = make_frames(rotate=rotate)
    p0, v = (11.0, 14.0), (0.9, -0.4)
    unit = S.flux_unit(frames, p0, v, dts)
    imgs = S.inject(frames, [f.image for f in frames], p0, v, dts, 6.0 * unit)
    best = run_search(frames, dts, images=imgs)
    assert S.recovered(best, p0, v, dts)
    assert best[0] > S.DETECT_SNR
    base = max(dts) - min(dts)
    assert abs(best[3] - v[0]) * base < S.TOL_PX and abs(best[4] - v[1]) * base < S.TOL_PX


def test_the_same_frames_with_shuffled_times_do_not_recover_it():
    _, frames, dts = make_frames(n=10, span=8.0)
    p0, v = (10.0, 12.0), (1.2, 0.5)
    unit = S.flux_unit(frames, p0, v, dts)
    imgs = S.inject(frames, [f.image for f in frames], p0, v, dts, 6.0 * unit)
    fine = [x[:3] for x in S.prepare(frames, images=imgs)]
    vg = S.velocity_grid(max(dts) - min(dts), 1.6)
    rng = np.random.default_rng(3)
    hits = 0
    for _ in range(6):
        perm = rng.permutation(len(dts))
        if (perm == np.arange(len(dts))).all():
            continue
        best = S.search(fine, [dts[i] for i in perm], vg, frames[0].shape)
        hits += S.recovered(best, p0, v, dts)
    assert hits == 0


def test_noise_only_searches_stay_below_the_threshold():
    _, frames, dts = make_frames(n=6, span=2.0, seed=5)
    vg = S.velocity_grid(max(dts) - min(dts), 1.6)
    peaks = []
    for seed in range(8):
        rng = np.random.default_rng(100 + seed)
        imgs = [rng.normal(0, np.sqrt(f.variance * f.lam)) for f in frames]
        fine = [x[:3] for x in S.prepare(frames, images=imgs)]
        peaks.append(S.search(fine, dts, vg, frames[0].shape)[0])
    assert max(peaks) < S.DETECT_SNR
    assert np.median(peaks) > 2.0           # a search over many positions and velocities does reach a few sigma on noise alone


def test_flagged_pixels_carry_no_weight():
    _, frames, _ = make_frames(n=3)
    f = frames[0]
    f.invalid[10:14, 10:14] = True
    n1, d1 = S.weights(f)
    wild = f.image.copy()
    wild[10:14, 10:14] += 1e6                       # a huge value on flagged pixels must change nothing
    n2, d2 = S.weights(f, image=wild)
    assert np.allclose(n1[:6, :6], n2[:6, :6]) and np.allclose(n1, n2, atol=1e-6)
    assert np.allclose(d1, d2)
    assert d1[11, 11] < d1[3, 3]                    # masked pixels lose weight around them


def test_velocity_grid_step_keeps_the_track_end_within_a_quarter_pixel():
    for baseline in (2.6, 6.1, 371.0):
        g = S.velocity_grid(baseline, 1.0 if baseline < 10 else 0.04)
        ax = np.unique(np.round(g[:, 0], 12))
        step = np.min(np.diff(ax))
        assert step * baseline / 2 <= 0.25 + 1e-9
        assert np.hypot(g[:, 0], g[:, 1]).max() <= (1.0 if baseline < 10 else 0.04) + 1e-9


def test_recovered_needs_both_the_threshold_and_the_right_track():
    dts = [-1.0, 1.0]
    good = (7.0, 10.0, 10.0, 0.5, 0.0)
    assert S.recovered(good, (10.0, 10.0), (0.5, 0.0), dts)
    assert not S.recovered((5.0, 10.0, 10.0, 0.5, 0.0), (10.0, 10.0), (0.5, 0.0), dts)
    assert not S.recovered((9.0, 20.0, 10.0, 0.5, 0.0), (10.0, 10.0), (0.5, 0.0), dts)


# ---- the stored evidence file -------------------------------------------------------------------

# The stored real-data study.
@pytest.fixture(scope="module")
def ev():
    return json.loads((EVID / "shift_stack_real.json").read_text())


def test_evidence_is_labelled_experimental_and_simulated(ev):
    assert ev["label"] == "EXPERIMENTAL" and ev["movers"] == "SIMULATED"
    assert ev["design"]["detect_snr_fixed_before_running"] == S.DETECT_SNR
    assert ev["design"]["quick_run"] is False


def test_the_gate_numbers_match_the_pair_check_on_the_stored_rw_aur_evidence(ev):
    rw = json.loads((EVID / "rw_aur_spherex-d1.json").read_text())
    counts = pair_check.pair_counts(rw)
    gate = ev["pair_check_gate"]
    assert gate["accepted_pairs"] == counts["comparisons"] == 8
    assert gate["largest_mutually_accepted_group"] == 2
    mjd = {e["obs_id"]: e["mjd"] for e in rw["epochs"]}
    sets = ev["sets"]["G"]["obs_ids"]
    baselines = sorted(round(abs(mjd[a] - mjd[b]), 1) for a, b in sets)
    assert baselines == sorted(gate["pair_baselines_days"])
    shortest = min(gate["pair_baselines_days"])
    lo, hi = gate["displacement_over_shortest_accepted_baseline_px"]
    assert lo == pytest.approx(0.6 * shortest, abs=0.06) and hi == pytest.approx(1.4 * shortest, abs=0.06)
    assert lo > gate["cutout_size_px"]


def test_recovery_rises_with_flux_and_false_positives_are_reported_for_every_set(ev):
    for g, v in ev["sets"].items():
        for sp, r in v["recovery_by_speed_px_per_day"].items():
            fr = [r["by_flux"][k]["fraction"] for k in map(str, ev["design"]["flux_levels"])]
            assert fr[0] <= fr[-1] and fr[-1] >= 0.9, (g, sp)
        fp = v["false_positive_controls"]
        assert fp["noise"]["n_searches"] >= 90 and fp["real"]["n_searches"] >= 1
        if g != "G":
            assert fp["shuffled"]["n_searches"] >= 90
            ref = v["single_frame_reference"]
            assert ref["n_tracks"] >= 30
            # Stacking must not need more flux than one frame alone. k50 is None when the 50 percent level is not reached by the top flux level.
            if ref["k50"] is not None:
                assert min(r["k50"] for r in v["recovery_by_speed_px_per_day"].values()) < ref["k50"]
            else:
                assert max(ref["recovered_fraction_by_flux"].values()) < 0.5


def test_planet_x_rates_are_only_tested_where_the_pair_check_does_not_accept_the_frames(ev):
    assert set(ev["sets"]["U1"]["recovery_by_speed_px_per_day"]) >= {"0.6", "1.0", "1.4"}
    assert set(ev["sets"]["G"]["recovery_by_speed_px_per_day"]) <= {"0.005", "0.02", "0.04"}


def test_the_stored_cutout_checksums_match_the_local_cache_when_it_exists(ev):
    import hashlib
    cache = ROOT / "data" / "cache"
    checked = 0
    for obs_id, sha in ev["inputs"]["cutout_sha256"].items():
        assert len(sha) == 64
    for meta in cache.glob("*.json"):
        try:
            m = json.loads(meta.read_text())
        except ValueError:
            continue
        if isinstance(m, dict) and m.get("sha256") in set(ev["inputs"]["cutout_sha256"].values()) and meta.with_suffix(".fits").exists():
            assert hashlib.sha256(meta.with_suffix(".fits").read_bytes()).hexdigest() == m["sha256"]
            checked += 1
    assert checked == 0 or checked >= 10


def test_exploratory_block_is_labelled_and_shows_the_static_residual_of_the_star(ev):
    ex = ev["exploratory_added_after_the_first_full_run"]
    assert "EXPLORATORY" in ex["why"] and "not a pre-specified test" in ex["why"]
    assert ex["radii_px"] == [0.0, 4.0, 6.0, 8.0]
    for g in ("U1", "U2"):
        none = ex["by_set"][g]["0.0"]["shuffled"]
        full = ev["sets"][g]["false_positive_controls"]["shuffled"]
        assert none["max_snr_median"] == full["max_snr_median"]                 # radius 0 reproduces the main controls
        assert none["false_positives_at_6"][0] == full["false_positives"]["6.0"][0]
        assert none["best_peak_within_6px_of_centre"] >= 0.9 * none["n_searches"]  # the peak is the star, not chance
    # the false-positive count falls as the star is excluded, but it is not zero for U1 at 8 px
    u1 = [ex["by_set"]["U1"][r]["shuffled"]["false_positives_at_6"][0] for r in ("0.0", "4.0", "6.0", "8.0")]
    assert u1[0] >= u1[-1] and u1[-1] > 0
