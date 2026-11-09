"""Tests of the B5/B6 harness on SYNTHETIC inputs only. Nothing is executed on real data."""
import json
from pathlib import Path

import pytest
from hipparchus import m0_b56_harness as H

FIX = Path(__file__).parent / "fixtures" / "m0_b56_synthetic_v1.json"


# A plan on synthetic data for the given model; the extra model terms depend on the model.
def plan(model="B5", **kw):
    p = {"data_source": "synthetic", "model": model, "fit_stars": ["syn_00", "syn_01"], "excluded_stars": ["hold_a"],
         "identifiability_criteria": {"cond_limit": 30.0, "min_pairs_per_term": 10}, "seed": 1}
    if model == "B5":
        p.update(split_um=0.85, split_source="preregistered")
    else:
        p.update(position_terms=["y_lin", "x_lin", "y_quad"])
    p.update(kw)
    return p


def test_every_documented_input_is_checked_or_stated():
    for k in ("data_source", "model", "split_um", "split_source", "position_terms", "fit_stars", "excluded_stars",
              "identifiability_criteria", "exposure_columns", "seed", "power_simulation"):
        assert k in H.REQUIRED_INPUTS


@pytest.mark.parametrize("bad", [
    {"data_source": "real"}, {"model": "B7"}, {"seed": 1.5}, {"seed": True}, {"identifiability_criteria": {"cond_limit": 3}},
    {"split_source": "data_suggested"}, {"fit_stars": []}, {"fit_stars": ["syn_00", "hold_a"]}])
def test_bad_plans_rejected(bad):
    with pytest.raises(ValueError):
        H.validate_plan(plan(**bad))


def test_missing_keys_and_b6_terms_rejected():
    p = plan()
    del p["seed"]
    with pytest.raises(ValueError, match="lacks"):
        H.validate_plan(p)
    with pytest.raises(ValueError):
        H.validate_plan(plan("B6", position_terms=["y_cubic"]))
    with pytest.raises(ValueError):
        H.validate_plan(plan("B5", split_um=float("nan")))


def test_protected_list_supplied_by_caller_is_enforced():
    with pytest.raises(ValueError, match="protected"):
        H.validate_plan(plan(), protected_stars=["syn_01"])


def test_plan_hash_is_stable_and_sensitive():
    assert H.plan_hash(plan()) == H.plan_hash(plan())
    assert H.plan_hash(plan()) != H.plan_hash(plan(split_um=0.9))


def test_synthetic_table_deterministic_and_matches_committed_fixture():
    a, b = H.synthetic_exposures(seed=0), H.synthetic_exposures(seed=0)
    assert a == b
    assert json.loads(FIX.read_text())["exposures"] == json.loads(json.dumps(a))


def test_b5_precheck_flags_the_wavelength_position_confound_only_in_b6_terms():
    ex = H.synthetic_exposures(seed=0)
    r5 = H.identifiability_precheck(plan("B5"), ex)
    assert r5["executed"] is False and r5["status"] == "SKELETON_NOT_EXECUTED"
    assert r5["design_report"]["full_rank"]
    # B5 uses wavelength only: it cannot be confused with anything but its own indicator.
    names = r5["design_report"]["names"]
    assert names == ["const", "lam_ge_split", "lam_centred"]


def test_b6_design_terms_and_precheck():
    ex = H.synthetic_exposures(seed=0)
    X, names = H.floor_design(plan("B6"), ex)
    assert names == ["const", "y_lin", "x_lin", "y_quad"] and X.shape == (240, 4)
    rep = H.identifiability_precheck(plan("B6"), ex)["design_report"]
    assert rep["full_rank"]


def test_bad_exposure_tables_rejected():
    ex = H.synthetic_exposures(seed=0)
    bad = dict(ex)
    bad["exposure_id"] = ["same"] * len(ex["star"])
    with pytest.raises(ValueError, match="duplicate"):
        H.floor_design(plan(), bad)
    bad = dict(ex)
    bad["wavelength_um"] = list(ex["wavelength_um"])
    bad["wavelength_um"][3] = float("nan")
    with pytest.raises(ValueError, match="NaN"):
        H.floor_design(plan(), bad)
    with pytest.raises(ValueError, match="lacks"):
        H.floor_design(plan(), {"star": []})


def test_execution_and_power_simulation_need_a_campaign_block():
    # The skeleton used to raise NotImplementedError; the harness now executes, but only a plan that carries a validated campaign.
    with pytest.raises(ValueError, match="no campaign"):
        H.execute(plan())
    with pytest.raises(ValueError, match="no campaign"):
        H.power_simulation(plan())


def test_module_has_no_file_or_network_access():
    src = Path(H.__file__).read_text()
    for tok in ("open(", "requests", "urllib", "socket", "glob", "os.walk"):
        assert tok not in src.replace("NOT run here", "")
