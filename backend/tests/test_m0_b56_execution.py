"""Tests of the executable B5/B6 harness and simulation engine (SYNTHETIC only; small designs so each test is fast)."""
import copy
import json

import numpy as np
import pytest
from hipparchus import m0_b56_harness as H
from hipparchus import m0_b56_sim as S


# A plan with a small campaign (a null and a step scenario) on synthetic data; keyword arguments replace campaign fields.
def cplan(**camp):
    c = {"design": {"exposures_per_star": [14, 14, 14], "lambda_range_per_star": [[0.75, 1.1]] * 3},
         "scenarios": [{"name": "null", "truth": {"f": 0.015}, "n_rep": 6}, {"name": "step", "truth": {
             "step_axis": "lambda", "split_um": 0.85, "f_blue": 0.04, "f_red": 0.01}, "n_rep": 6}], "null_scenario": "null", "budget_s": 120}
    c.update(camp)
    return {"data_source": "synthetic", "model": "B5", "fit_stars": ["a", "b", "c"], "excluded_stars": ["hold"],
            "identifiability_criteria": {"cond_limit": 30.0, "min_pairs_per_term": 10}, "seed": 5, "split_um": 0.85,
            "split_source": "preregistered", "campaign": c}


def test_execute_is_deterministic_and_records_a_manifest():
    r1, r2 = H.execute(cplan()), H.execute(cplan())
    s1, s2 = r1["scenarios"], r2["scenarios"]
    assert json.dumps(s1, sort_keys=True) == json.dumps(s2, sort_keys=True)
    m = r1["manifest"]
    assert m["status"] == "EXECUTED_SYNTHETIC" and m["plan_sha256"] == H.plan_hash(cplan()) and "SYNTHETIC" in m["label"]
    assert m["n_replicates_done"] == 12 and m["environment"]["numpy"] == np.__version__


def test_different_seed_gives_different_replicates():
    p2 = cplan()
    p2["seed"] = 6
    a, b = H.execute(cplan())["scenarios"]["step"]["summary"], H.execute(p2)["scenarios"]["step"]["summary"]
    assert a["b5_lrt_median"] != b["b5_lrt_median"]


def test_a_large_floor_step_is_detected_and_a_null_is_not_inflated_wildly():
    p = cplan()
    p["campaign"]["design"] = {"exposures_per_star": [40] * 3, "lambda_range_per_star": [[0.75, 1.1]] * 3}
    p["campaign"]["scenarios"][1]["truth"].update(f_blue=0.08, f_red=0.01)
    r = H.execute(p)["scenarios"]
    assert r["step"]["summary"]["b5_reject_nominal_chi2_1"]["rate"] >= 5 / 6
    assert r["null"]["summary"]["b5_reject_nominal_chi2_1"]["rate"] <= 0.5


def test_budget_truncation_is_reported_not_hidden():
    p = cplan()
    H.validate_plan(p)
    p["campaign"]["budget_s"] = 1e-9  # below the validated minimum: set after validation to exercise the stop rule itself
    res = H._run(p, p["campaign"]["scenarios"], None, "execute")
    assert res["manifest"]["status"] == "TRUNCATED_BY_BUDGET"
    assert all(v["completed"] is False for v in res["scenarios"].values())


def test_dry_run_refuses_what_would_exceed_the_budget_and_simulates_nothing_else():
    p = cplan()
    p["campaign"]["budget_s"] = 10
    dr = H.dry_run(p, seconds_per_rep=5.0)
    assert dr["executed"] is False and dr["would_refuse"] is True and dr["resource_estimate"]["estimated_wall_s"] == pytest.approx(60.0)
    ok = H.dry_run(p, seconds_per_rep=0.01)
    assert ok["would_refuse"] is False and ok["plan_sha256"] == H.plan_hash(p)


@pytest.mark.parametrize("edit,msg", [
    (lambda c: c["design"].update(exposures_per_star=[14, 14], lambda_range_per_star=[[0.75, 1.1]] * 2), "exactly the fit_stars"),
    (lambda c: c["design"].update(exposures_per_star=[1, 14, 14]), "ints >= 2"),
    (lambda c: c["scenarios"].append(copy.deepcopy(c["scenarios"][0])), "unique"),
    (lambda c: c["scenarios"][0]["truth"].update(bogus=1), "unknown keys"),
    (lambda c: c["scenarios"][0].update(n_rep=1), "n_rep"),
    (lambda c: c.update(budget_s=99999), "budget_s"),
    (lambda c: c.update(null_scenario="nope"), "null_scenario"),
    (lambda c: c["scenarios"][0]["truth"].update(f=float("nan")), "outside"),
    (lambda c: c["scenarios"][0]["truth"].update(step_axis="lambda"), "needs f_blue"),
])
def test_bad_campaigns_are_refused_before_anything_runs(edit, msg):
    p = cplan()
    edit(p["campaign"])
    with pytest.raises(ValueError, match=msg):
        H.validate_plan(p)


def test_protected_overlap_still_refused_with_a_campaign():
    p = cplan()
    p["excluded_stars"] = ["a"]
    with pytest.raises(ValueError, match="overlap"):
        H.validate_plan(p)


def test_step_on_y_and_step_on_lambda_are_the_same_world_up_to_the_discordant_exposures():
    cfg = {"exposures_per_star": [60] * 4, "lambda_range_per_star": [[0.75, 1.1]] * 4}
    d = S.make_design(cfg, np.random.default_rng(0))
    ta = dict(step_axis="lambda", split_um=0.85, f_blue=0.04, f_red=0.01)
    tb = dict(ta, step_axis="y")
    ya, yb = S.simulate_y(d, ta, np.random.default_rng(3)), S.simulate_y(d, tb, np.random.default_rng(3))
    assert np.mean(ya == yb) > 0.97  # identical noise draws, floors differ only on the discordant rows


def test_design_reproduces_the_stored_lambda_y_correlation():
    d = S.make_design({"exposures_per_star": [200] * 3, "lambda_range_per_star": [[0.735, 1.12]] * 3}, np.random.default_rng(1))
    assert -0.9995 < np.corrcoef(d["lam"], d["y"])[0, 1] < -0.995  # stored value -0.9981


def test_reml_objective_gradient_matches_finite_differences():
    cfg = {"exposures_per_star": [30] * 3, "lambda_range_per_star": [[0.75, 1.1]] * 3}
    d = S.make_design(cfg, np.random.default_rng(2))
    y = S.simulate_y(d, {"f": 0.02}, np.random.default_rng(3))
    F = S.Fitter(d)
    mk = lambda x: F.e2 + x[0] * S.C_SCALE
    dv = lambda x: (np.ones(len(F.e2)) * S.C_SCALE)[None, :]
    x0 = np.array([0.8])
    _, g = F._nll_grad(y, mk, dv, x0)
    h = 1e-5
    num = (F._nll_grad(y, mk, dv, x0 + h)[0] - F._nll_grad(y, mk, dv, x0 - h)[0]) / (2 * h)
    assert g[0] == pytest.approx(num, rel=1e-5)


def test_singleton_groups_carry_no_restricted_likelihood():
    d = {"star": np.array(["a", "a", "b"]), "lam": np.array([0.8, 0.9, 1.0]), "x": np.zeros(3), "y": np.zeros(3), "e_rel": np.full(3, 0.01)}
    F = S.Fitter(d, bin_um=0.0225)
    y = np.array([0.0, 0.0, 5.0])
    v = np.full(3, 1e-4)
    assert F.ll(y, v)[0] == pytest.approx(F.ll(np.array([0.0, 0.0, -5.0]), v)[0])


def test_harness_source_has_no_file_or_network_access_after_the_campaign_block_was_added():
    from pathlib import Path
    for mod in (H, S):
        src = Path(mod.__file__).read_text()
        for tok in ("open(", "requests", "urllib", "socket", "glob", "os.walk", "pathlib", "subprocess"):
            assert tok not in src
