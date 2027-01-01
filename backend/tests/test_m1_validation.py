"""Tests of the M1 validation workflow and the synthetic campaign generator. SYNTHETIC ONLY: not real-sky validation; no status change."""
import ast
from pathlib import Path

import numpy as np
import pytest
from hipparchus import m1_evaluation as E
from hipparchus import m1_synthetic_campaign as C
from hipparchus import m1_validation as V

ROOT = Path(V.__file__).parent


# The module names a source file imports.
def _imports(path):
    tree = ast.parse(Path(path).read_text())
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            out.add(f"{n.module}.{','.join(a.name for a in n.names)}" if n.level == 0 else "<relative>")
    return out


def test_scorer_imports_only_numpy_scipy_math_and_the_evaluation_module():
    imp = _imports(ROOT / "m1_validation.py")
    assert imp <= {"__future__.annotations", "math", "numpy", "scipy.optimize,stats", "hipparchus.m1_evaluation"}, imp


# A tiny world of two images, four truth objects and their detections, with one isolated false positive and one duplicate detection.
def tiny():
    images = [{"image_id": "i1", "block": "A", "area": 100.0, "width": 100, "height": 100, "bkg": 1.0},
              {"image_id": "i2", "block": "B", "area": 100.0, "width": 100, "height": 100, "bkg": 2.0}]
    truth = [{"truth_id": f"t{k}", "image_id": "i1" if k < 2 else "i2", "x": 20.0 + 15 * k, "y": 50.0, "snr": 6.0 + k} for k in range(4)]
    dets = [{"det_id": "d0", "image_id": "i1", "x": 20.2, "y": 50.0}, {"det_id": "d1", "image_id": "i1", "x": 35.1, "y": 50.0},
            {"det_id": "d2", "image_id": "i2", "x": 50.0, "y": 50.3},
            {"det_id": "dfp", "image_id": "i2", "x": 90.0, "y": 10.0},  # isolated false positive
            {"det_id": "dhalo", "image_id": "i1", "x": 22.3, "y": 50.0}]  # second detection of t0: duplicate / halo
    return images, truth, dets


def test_recall_precision_and_failure_kinds_on_a_hand_checked_table():
    im, tr, de = tiny()
    s = V.score_campaign(im, tr, de, unit_key="block", radius=2.5, snr_edges=[5, 7, 10], covariates=("bkg",), n_boot=50)
    assert (s["recall"]["k"], s["recall"]["n"]) == (3, 4)
    assert (s["precision"]["k"], s["precision"]["n"]) == (3, 5)
    assert s["failure_modes"]["false_positives_by_kind"] == {"duplicate_or_halo_of_a_truth": 1, "isolated_no_truth_nearby": 1}
    assert s["false_positives"]["n"] == 2 and s["false_positives"]["per_image_mean"] == 1.0
    assert s["n_blocks"] == 2 and "SYNTHETIC" in s["label"]
    assert set(s["observational_heterogeneity"]["bkg"]["cells"]) <= {"low", "mid", "high"}


def test_truth_columns_in_detections_are_refused_and_reported():
    im, tr, de = tiny()
    de[0]["injected_flux"] = 3.0
    with pytest.raises(ValueError, match="leaks"):
        V.score_campaign(im, tr, de, unit_key="block", radius=2.5, snr_edges=[5, 10])
    assert V.truth_leak_in_detections(de) == {"passes": False, "leaking_columns": ["injected_flux"]}


def test_missing_covariate_and_undeclared_unit_are_refused():
    im, tr, de = tiny()
    with pytest.raises(ValueError, match="covariate"):
        V.score_campaign(im, tr, de, unit_key="block", radius=2.5, snr_edges=[5, 10], covariates=("nope",))
    with pytest.raises(ValueError):
        V.score_campaign(im, tr, de, unit_key=None, radius=2.5, snr_edges=[5, 10])


def test_leakage_checks_detect_overlap_and_selection_on_the_test_set():
    dev = {"blocks": ["a", "b"], "seeds": [1, 2], "image_hashes": ["h1", "h2"]}
    ok = V.leakage_checks(dev, {"blocks": ["c"], "seeds": [3], "image_hashes": ["h3"], "operating_point_selected_on": ["a"]})
    assert ok["all_pass"]
    bad = V.leakage_checks(dev, {"blocks": ["b", "c"], "seeds": [2], "image_hashes": ["h2"], "operating_point_selected_on": ["c"]})
    assert not bad["all_pass"]
    assert not bad["block_ids_disjoint"]["passes"] and not bad["seeds_disjoint"]["passes"] and not bad["image_content_hashes_disjoint"]["passes"]
    assert bad["operating_point_selected_only_on_dev_blocks"]["selected_on_test_blocks"] == ["c"]


def test_logistic_fit_recovers_known_parameters_and_refuses_unconstrained_data():
    rng = np.random.default_rng(0)
    snr = rng.uniform(2, 20, 4000)
    found = rng.random(4000) < 1 / (1 + np.exp(-(snr - 8.0) / 1.2))
    s50, w = V.logistic_snr_fit(snr, found)
    assert s50 == pytest.approx(8.0, abs=0.3) and w == pytest.approx(1.2, abs=0.25)
    assert V.logistic_snr_fit(snr, np.ones(4000)) is None


def test_block_heterogeneity_statistics():
    same = V._heterogeneity({f"b{i}": [1.0, 0.0] * 10 for i in range(8)})
    assert same["icc_anova"] == pytest.approx(0.0, abs=1e-9) and same["cochran_q"]["p_value"] > 0.9
    diff = V._heterogeneity({f"b{i}": [1.0] * 18 + [0.0] * 2 if i % 2 else [1.0] * 4 + [0.0] * 16 for i in range(8)})
    assert diff["icc_anova"] > 0.3 and diff["cochran_q"]["p_value"] < 1e-6


def test_naive_interval_undercovers_and_block_bootstrap_covers_when_blocks_differ():
    rng = np.random.default_rng(1)
    p_true, cover_naive, cover_boot, n_world = 0.6, 0, 0, 80
    for w in range(n_world):
        p_b = np.clip(rng.normal(p_true, 0.2, 12), 0.02, 0.98)
        d = np.concatenate([rng.random(15) < p for p in p_b]).astype(float)
        u = np.repeat(np.arange(12), 15)
        k, n = int(d.sum()), len(d)
        lo, hi = E.clopper_pearson(k, n)
        cover_naive += lo <= p_true <= hi
        b = E.cluster_bootstrap_interval(d, u, 300, w)
        cover_boot += b[0] <= p_true <= b[1]
    assert cover_boot / n_world > cover_naive / n_world + 0.03
    assert cover_boot / n_world > 0.85


def test_object_level_scores_never_count_non_evaluable_objects():
    rows = [{"id": "a", "label": "positive", "flagged": True}, {"id": "b", "label": "positive", "flagged": False},
            {"id": "c", "label": "positive", "flagged": None}, {"id": "d", "label": "negative", "flagged": True},
            {"id": "e", "label": "negative", "flagged": False}]
    s = V.object_level_scores(rows)
    assert s["n_not_evaluable"] == 1 and s["recall"]["n"] == 2 and s["recall"]["k"] == 1
    assert s["false_positive_rate"]["k"] == 1 and s["precision"]["n"] == 2


def test_pair_level_false_positive_resamples_objects_and_reports_the_gaussian_expectation():
    z = {"a": [0.1] * 50 + [5.5], "b": [0.2] * 60, "c": [-5.2, 0.3] + [0.0] * 40}
    r = V.pair_level_false_positive(z, 5.0, n_boot=500)
    assert (r["k"], r["n"]) == (2, 153) and r["per_object"]["c"] == [1, 42]
    assert r["object_bootstrap95"] is not None and r["gaussian_expected_rate_at_threshold"] < 1e-6


# ------------------------------------------------------------------ generator and detectors

def test_blocks_are_deterministic_and_seeds_matter():
    a = C.make_block("x", np.random.SeedSequence([1, 0]), C.STANDARD)
    b = C.make_block("x", np.random.SeedSequence([1, 0]), C.STANDARD)
    c = C.make_block("x", np.random.SeedSequence([2, 0]), C.STANDARD)
    assert a["sha256"] == b["sha256"] != c["sha256"]
    assert a["truth"] == b["truth"]


def test_missing_epochs_and_heterogeneity_are_present_in_a_stress_campaign():
    c = C.make_campaign("s", 5, 12, C.STRESS)
    n_ep = [sum(1 for i in c["images"] if i["block"] == b["block"]) for b in c["blocks"]]
    assert min(n_ep) < C.STRESS["n_epochs"] and len(set(round(i["bkg_level"]) for i in c["images"])) > 5
    assert any("masked" in t["flags"] for t in c["truth"])


def test_reference_detector_finds_bright_sources_and_the_whole_chain_scores(tmp_path):
    c = C.make_campaign("t", 9, 3, C.STANDARD)
    det = C.run_detector(c, C.detector_reference, 5.0)
    s = C.score(c, det, n_boot=50)
    assert s["recall"]["n"] > 50 and s["recall"]["fraction"] > 0.2
    bright = s["base"]["completeness_by_snr"]["[15,30)"]
    assert bright["fraction"] is None or bright["fraction"] > 0.6
    assert all(set(d) == {"det_id", "image_id", "x", "y"} for d in det)  # the detector hands over nothing but positions


def test_production_detector_adapter_runs_and_null_campaign_scores_without_truth():
    c = C.make_campaign("n", 4, 2, C.NULL_STANDARD)
    assert c["truth"] == []
    det = C.run_detector(c, C.detector_production, 5.0)
    s = V.score_campaign(c["images"], [], det, unit_key="block", radius=2.5, snr_edges=C.SNR_EDGES, n_boot=50)
    assert s["recall"]["n"] == 0 and s["false_positives"]["n"] == len(det)


def test_operating_point_rule_is_declared_and_says_none_when_nothing_qualifies():
    sw = [{"nsigma": 4.0, "fp_per_image": 1.0}, {"nsigma": 5.0, "fp_per_image": 0.3}, {"nsigma": 6.0, "fp_per_image": 0.2}]
    assert C.select_operating_point(sw) == 6.0 and C.select_operating_point(sw, 0.01) is None


def test_scorer_gives_chance_for_random_detections_and_one_for_a_truth_copy():
    c = C.make_campaign("k", 7, 3, C.STANDARD)
    perfect = [{"det_id": f"p{i}", "image_id": t["image_id"], "x": t["x"], "y": t["y"]} for i, t in enumerate(c["truth"])]
    s = C.score(c, perfect, n_boot=50)
    assert s["recall"]["fraction"] == 1.0 and s["precision"]["fraction"] == 1.0
    rng = np.random.default_rng(0)
    rnd = [{"det_id": f"r{i}", "image_id": c["images"][i % len(c["images"])]["image_id"], "x": float(rng.uniform(0, 128)), "y": float(rng.uniform(0, 128))} for i in range(100)]
    assert C.score(c, rnd, n_boot=50)["recall"]["fraction"] < 0.25
