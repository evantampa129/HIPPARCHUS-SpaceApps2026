"""Synthetic tests of hipparchus.m1_evaluation and m1_noise_null. SYNTHETIC ONLY: not real-sky validation; no status change."""
import ast
from pathlib import Path

import numpy as np
import pytest
from hipparchus import m1_evaluation as E
from hipparchus import m1_noise_null as N

ROOT = Path(E.__file__).parent
ALLOWED_IMPORTS = {"__future__", "math", "numpy", "scipy", "hipparchus"}  # hipparchus only for m1_noise_null -> m1_evaluation


# The top-level module names a source file imports.
def _imports(path):
    tree = ast.parse(Path(path).read_text())
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            out.add((n.module or "").split(".")[0] if n.level == 0 else "<relative>")
    return out


def test_evaluation_does_not_import_the_detector_or_any_hipparchus_module():
    imp = _imports(ROOT / "m1_evaluation.py")
    assert imp <= {"__future__", "math", "numpy", "scipy"}, imp
    src = (ROOT / "m1_evaluation.py").read_text()
    for forbidden in ("discovery", "injection", "compare", "psf_photometry", "psfsub", "falsealarm", "pipeline"):
        assert f"import {forbidden}" not in src and f"hipparchus.{forbidden}" not in src.replace("hipparchus.m1", "")


def test_noise_null_imports_only_the_evaluation_module():
    tree = ast.parse((ROOT / "m1_noise_null.py").read_text())
    mods = {(n.module, tuple(a.name for a in n.names)) for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert ("hipparchus", ("m1_evaluation",)) in mods
    assert _imports(ROOT / "m1_noise_null.py") <= {"__future__", "numpy", "hipparchus"}


# ------------------------------------------------------------------ helpers

def make_world(n_units=20, per_unit=10, snr=10.0, p_detect=0.7, seed=0, n_fp_per_image=0, radius_noise=0.2, unit_effect=0.0,
               width=100, height=100):
    """Fake detector with known recovery probability: each truth is detected with probability p (+ a unit-level shift)."""
    rng = np.random.default_rng(seed)
    images, truth, dets = [], [], []
    for u in range(n_units):
        iid = f"img{u}"
        images.append({"image_id": iid, "host": f"epoch{u}", "area": 1.0, "width": width, "height": height})
        shift = unit_effect * rng.standard_normal()
        p_u = float(np.clip(p_detect + shift, 0.0, 1.0))
        for k in range(per_unit):
            x, y = 20 + 6 * k, 20 + 6 * k  # well separated, away from the border
            truth.append({"truth_id": f"t{u}_{k}", "image_id": iid, "x": x, "y": y, "snr": snr})
            if rng.random() < p_u:
                dets.append({"det_id": f"d{u}_{k}", "image_id": iid, "x": x + radius_noise * rng.standard_normal() * 0.3,
                             "y": y + radius_noise * rng.standard_normal() * 0.3})
        for j in range(n_fp_per_image):
            dets.append({"det_id": f"fp{u}_{j}", "image_id": iid, "x": 3.0 + j * 40, "y": 95.0})
    return images, truth, dets


# Evaluate with default settings for this file; keyword arguments replace them.
def run(images, truth, dets, **kw):
    kw.setdefault("unit_key", "host")
    kw.setdefault("radius", 1.5)
    kw.setdefault("snr_edges", [0, 5, 20])
    kw.setdefault("n_boot", 300)
    return E.evaluate(images, truth, dets, **kw)


# ------------------------------------------------------------------ interval primitives

def test_clopper_pearson_known_values():
    assert E.clopper_pearson(0, 10)[0] == 0.0 and E.clopper_pearson(10, 10)[1] == 1.0
    lo, hi = E.clopper_pearson(5, 10)
    assert lo == pytest.approx(0.187086, abs=1e-5) and hi == pytest.approx(0.812914, abs=1e-5)
    assert all(np.isnan(E.clopper_pearson(0, 0)))
    with pytest.raises(ValueError):
        E.clopper_pearson(5, 3)


def test_poisson_interval_known_values():
    lo, hi = E.poisson_interval(0, 1.0)
    assert lo == 0.0 and hi == pytest.approx(3.688879, abs=1e-5)
    lo, hi = E.poisson_interval(10, 2.0)
    assert lo * 2 == pytest.approx(4.795389, abs=1e-5) and hi * 2 == pytest.approx(18.390357, abs=1e-5)


def test_design_effect_is_one_for_iid_and_large_for_clustered():
    rng = np.random.default_rng(1)
    units = np.repeat(np.arange(200), 10)
    iid = (rng.random(2000) < 0.5).astype(float)
    assert 0.7 < E.design_effect(iid, units) < 1.4
    clustered = np.repeat(rng.random(200) < 0.5, 10).astype(float)
    assert E.design_effect(clustered, units) == pytest.approx(10.0, rel=0.35)
    assert np.isnan(E.design_effect(np.ones(20), np.repeat([0, 1], 10)))  # proportion 1: undefined
    assert np.isnan(E.design_effect(iid[:10], np.zeros(10)))  # one unit


def test_cluster_bootstrap_deterministic_and_none_for_one_unit():
    d, u = np.array([1, 0, 1, 1, 0, 1.0]), np.array([0, 0, 1, 1, 2, 2])
    assert E.cluster_bootstrap_interval(d, u, 200, 5) == E.cluster_bootstrap_interval(d, u, 200, 5)
    assert E.cluster_bootstrap_interval(d, np.zeros(6), 200, 5) is None


@pytest.mark.parametrize("p,n", [(0.1, 30), (0.5, 40), (0.9, 25)])
def test_clopper_pearson_coverage_on_bernoulli_is_at_least_nominal(p, n):
    rng = np.random.default_rng(100 + n)
    reps, hit = 1500, 0
    for _ in range(reps):
        k = int((rng.random(n) < p).sum())
        lo, hi = E.clopper_pearson(k, n)
        hit += lo <= p <= hi
    assert hit / reps >= 0.95 - 0.015  # CP is conservative; allow Monte Carlo noise (se ~ 0.006)


def test_design_effect_and_bootstrap_coverage_on_clustered_bernoulli():
    # Unit-level probabilities vary: naive CP undercovers, cluster intervals should be close to nominal.
    rng = np.random.default_rng(11)
    n_units, per, reps = 25, 8, 400
    p_true = 0.5
    cover = {"cp": 0, "deff": 0, "boot": 0}
    for r in range(reps):
        pu = np.clip(p_true + 0.25 * rng.standard_normal(n_units), 0.02, 0.98)
        pu = pu + (p_true - pu.mean())  # keep the population mean fixed to p_true
        pu = np.clip(pu, 0, 1)
        d = (rng.random((n_units, per)) < pu[:, None]).astype(float).ravel()
        u = np.repeat(np.arange(n_units), per)
        k, n = int(d.sum()), d.size
        cover["cp"] += E.clopper_pearson(k, n)[0] <= p_true <= E.clopper_pearson(k, n)[1]
        lo, hi = E.effective_cp(k, n, E.design_effect(d, u))
        cover["deff"] += lo <= p_true <= hi
        bs = E.cluster_bootstrap_interval(d, u, 300, r)
        cover["boot"] += bs[0] <= p_true <= bs[1]
    frac = {k: v / reps for k, v in cover.items()}
    assert frac["boot"] >= 0.90 and frac["deff"] >= 0.90
    assert frac["deff"] >= frac["cp"] - 0.02  # the corrected interval is never worse than the naive one here


# ------------------------------------------------------------------ fake detector with known recovery

@pytest.mark.parametrize("p", [0.3, 0.7, 0.95])
def test_known_recovery_probability_is_recovered_and_covered(p):
    hit, est = 0, []
    reps = 40
    for s in range(reps):
        im, tr, de = make_world(n_units=15, per_unit=10, p_detect=p, seed=1000 + s)
        r = run(im, tr, de)
        c = r["completeness_by_snr"]["[5,20)"]
        est.append(c["fraction"])
        lo, hi = c["cp95_assuming_independence"]
        hit += lo <= p <= hi
    assert abs(np.mean(est) - p) < 0.02  # 40 x 150 truths: se of the mean ~ 0.004
    assert hit / reps >= 0.85
    assert run(*make_world(seed=5)) == run(*make_world(seed=5))  # deterministic


def test_unit_level_variation_widens_the_cluster_intervals_beyond_cp():
    im, tr, de = make_world(n_units=30, per_unit=10, p_detect=0.5, seed=3, unit_effect=0.3)
    c = run(im, tr, de)["completeness_pooled"]
    cp_w = c["cp95_assuming_independence"][1] - c["cp95_assuming_independence"][0]
    bs_w = c["cluster_bootstrap95_over_units"][1] - c["cluster_bootstrap95_over_units"][0]
    de_w = c["cp95_design_effect_corrected"][1] - c["cp95_design_effect_corrected"][0]
    assert c["design_effect"] > 2.0 and bs_w > cp_w and de_w > cp_w


def test_snr_bins_are_half_open_and_pooled_counts_add_up():
    im, tr, de = make_world(n_units=4, per_unit=5, snr=5.0)
    r = run(im, tr, de, snr_edges=[0, 5, 10])
    assert r["completeness_by_snr"]["[0,5)"]["n"] == 0 and r["completeness_by_snr"]["[5,10)"]["n"] == 20
    assert r["completeness_by_snr"]["[0,5)"]["fraction"] is None
    for t in tr:
        t["snr"] = 99.0
    assert run(im, tr, de, snr_edges=[0, 5, 10])["truth_outside_snr_axis"] == 20


# ------------------------------------------------------------------ false positives, edges, blends, ties, empties

def test_false_positive_counts_per_image_and_area():
    im, tr, de = make_world(n_units=10, per_unit=3, p_detect=1.0, n_fp_per_image=2)
    for i in im:
        i["area"] = 4.0
    r = run(im, tr, de)["false_positives"]
    assert r["n"] == 20 and r["mean_per_image"] == 2.0 and all(v == 2 for v in r["per_image"].values())
    assert r["rate_per_area"] == pytest.approx(20 / 40.0)
    lo, hi = r["rate_per_area_poisson95"]
    assert lo < 0.5 < hi


def test_matching_is_one_to_one_and_order_independent():
    im = [{"image_id": "a", "host": 0, "area": 1.0}]
    tr = [{"truth_id": "t1", "image_id": "a", "x": 10, "y": 10, "snr": 8}, {"truth_id": "t2", "image_id": "a", "x": 11.5, "y": 10, "snr": 8}]
    de = [{"det_id": "d1", "image_id": "a", "x": 10.9, "y": 10}]
    r1 = run(im, tr, de)
    r2 = run(im, tr[::-1], de)
    assert r1["matching"]["n_matched"] == 1 and r1["completeness_pooled"]["k"] == 1
    assert r1["false_positives"]["n"] == 0
    assert r1["completeness_pooled"]["fraction"] == r2["completeness_pooled"]["fraction"] == 0.5
    assert r1["strata"]["blend"]["n"] == 2 and r1["strata"]["isolated"]["n"] == 0


def test_ties_break_by_ids_not_row_order():
    im = [{"image_id": "a", "host": 0, "area": 1.0}]
    tr = [{"truth_id": "tB", "image_id": "a", "x": 11, "y": 10, "snr": 8}, {"truth_id": "tA", "image_id": "a", "x": 9, "y": 10, "snr": 8}]
    de = [{"det_id": "d", "image_id": "a", "x": 10, "y": 10}]
    m1 = E.match(E.validate_tables(im, tr, de, unit_key="host")["truth"], E.validate_tables(im, tr, de, unit_key="host")["dets"], 1.5)
    m2 = E.match(*[E.validate_tables(im, tr[::-1], de, unit_key="host")[k] for k in ("truth", "dets")], 1.5)
    assert m1 == m2 == {"tA": "d"}


def test_edge_placements_are_a_separate_stratum():
    im = [{"image_id": "a", "host": 0, "area": 1.0, "width": 100, "height": 100},
          {"image_id": "b", "host": 1, "area": 1.0, "width": 100, "height": 100}]
    tr = [{"truth_id": "e", "image_id": "a", "x": 2, "y": 50, "snr": 8}, {"truth_id": "i", "image_id": "a", "x": 50, "y": 50, "snr": 8},
          {"truth_id": "e2", "image_id": "b", "x": 99, "y": 99, "snr": 8}]
    de = [{"det_id": "d", "image_id": "a", "x": 50, "y": 50}]
    r = run(im, tr, de)
    assert r["strata"]["edge"]["n"] == 2 and r["strata"]["edge"]["k"] == 0
    assert r["strata"]["interior"]["n"] == 1 and r["strata"]["interior"]["k"] == 1


def test_flagged_truth_leaves_denominator_but_absorbs_detection():
    im = [{"image_id": "a", "host": 0, "area": 1.0}]
    tr = [{"truth_id": "m", "image_id": "a", "x": 10, "y": 10, "snr": 8, "flags": "masked"},
          {"truth_id": "k", "image_id": "a", "x": 30, "y": 30, "snr": 8}]
    de = [{"det_id": "d", "image_id": "a", "x": 10, "y": 10}]
    r = run(im, tr, de)
    assert r["completeness_pooled"]["n"] == 1 and r["excluded"]["n"] == 1 and r["false_positives"]["n"] == 0


def test_empty_tables():
    im = [{"image_id": "a", "host": 0, "area": 2.0}]
    r = run(im, [], [])
    assert r["completeness_pooled"]["n"] == 0 and r["completeness_pooled"]["fraction"] is None
    assert r["false_positives"]["n"] == 0 and r["false_positives"]["rate_per_area_poisson95"][1] > 0
    r = run(im, [{"truth_id": "t", "image_id": "a", "x": 5, "y": 5, "snr": 9}], [])
    assert r["completeness_pooled"]["k"] == 0 and r["completeness_pooled"]["fraction"] == 0.0
    assert r["completeness_pooled"]["cluster_bootstrap95_over_units"] is None
    assert "fewer than 2 units" in r["completeness_pooled"]["cluster_interval_note"]
    with pytest.raises(ValueError, match="no images"):
        run([], [], [])


# ------------------------------------------------------------------ refusals

# The smallest valid input: one image, one truth object and one detection on it.
def base():
    return ([{"image_id": "a", "host": 0, "area": 1.0}], [{"truth_id": "t", "image_id": "a", "x": 5, "y": 5, "snr": 9}],
            [{"det_id": "d", "image_id": "a", "x": 5, "y": 5}])


def test_duplicate_ids_refused():
    im, tr, de = base()
    with pytest.raises(ValueError, match="duplicate det_id"):
        run(im, tr, de + de)
    with pytest.raises(ValueError, match="duplicate truth_id"):
        run(im, tr + tr, de)
    with pytest.raises(ValueError, match="duplicate image_id"):
        run(im + im, tr, de)


@pytest.mark.parametrize("key", ["truth_id", "injected_snr", "is_injected", "true_x", "matched_truth"])
def test_truth_leaking_into_detections_refused(key):
    im, tr, de = base()
    de[0][key] = 1
    with pytest.raises(ValueError, match="leaks"):
        run(im, tr, de)


def test_unit_not_declared_refused():
    im, tr, de = base()
    with pytest.raises(ValueError, match="independent unit must be declared"):
        run(im, tr, de, unit_key=None)
    del im[0]["host"]
    with pytest.raises(ValueError, match="lacks 'host'"):
        run(im, tr, de)


def test_nonfinite_unknown_image_and_bad_arguments_refused():
    im, tr, de = base()
    de[0]["x"] = float("nan")
    with pytest.raises(ValueError, match="NaN"):
        run(im, tr, de)
    im, tr, de = base()
    de[0]["image_id"] = "zzz"
    with pytest.raises(ValueError, match="unknown image"):
        run(im, tr, de)
    im, tr, de = base()
    with pytest.raises(ValueError):
        run(im, tr, de, radius=0)
    with pytest.raises(ValueError):
        run(im, tr, de, snr_edges=[5, 5])


def test_report_is_labelled_synthetic():
    assert "not a real-sky" in run(*base())["label"]


# ------------------------------------------------------------------ white-noise null helper

def test_white_noise_images_deterministic_and_prefix_stable():
    a, b = N.white_noise_images(3, (16, 16), 2.0, seed=4), N.white_noise_images(5, (16, 16), 2.0, seed=4)
    assert all(np.array_equal(x, y) for x, y in zip(a, b[:3]))
    assert abs(np.std(np.concatenate([x.ravel() for x in b])) - 2.0) < 0.1
    with pytest.raises(ValueError):
        N.white_noise_images(0)


def test_noise_null_rate_matches_gaussian_survival_function():
    from scipy import stats
    ims = N.white_noise_images(60, (64, 64), 1.0, seed=9)
    rep = N.false_positive_diagnostics(N.pixel_threshold_detector(3.0), ims, 1.0)
    expect = stats.norm.sf(3.0)
    lo, hi = rep["rate_per_pixel_poisson95"]
    assert lo <= expect <= hi
    assert abs(rep["rate_per_pixel"] - expect) / expect < 0.15
    assert 0.5 < rep["dispersion_var_over_mean"] < 1.6  # independent pixels: Poisson-like counts
    assert rep["label"] == "white-noise null, not a real-sky false-positive rate"
    assert rep["snr_quantiles"][0.05] > 3.0


def test_noise_null_empty_detector_and_bad_images():
    ims = N.white_noise_images(5, (8, 8))
    rep = N.false_positive_diagnostics(lambda im, s: [], ims, 1.0)
    assert rep["total"] == 0 and rep["rate_per_pixel"] == 0.0 and rep["snr_quantiles"] == {}
    bad = [np.full((4, 4), np.nan)]
    with pytest.raises(ValueError, match="NaN"):
        N.false_positive_diagnostics(lambda im, s: [], bad, 1.0)
