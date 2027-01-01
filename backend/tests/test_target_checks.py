"""The per-target "Why not?" checklist: built only from existing outputs, never counts a check that could not run as passed."""
import copy
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from hipparchus import api, target_checks

ROOT = Path(__file__).resolve().parents[2]
# Folder with the stored evidence files.
EV = ROOT / "submission" / "evidence"
# The eight checks, in the order the table shows them.
IDS = ["quality", "wavelength", "pairs", "null", "significance", "floors", "control", "stability"]


# Load a stored evidence file by name.
def _ev(name):
    return json.loads((EV / name).read_text())


# Build the checks table for a stored analysis and the robustness record of a target.
def _build(name, tid):
    return target_checks.build(_ev(name), api.robustness(tid))


# Index the rows of a checks table by their id.
def _by(d):
    return {r["id"]: r for r in d["rows"]}


def test_rows_are_the_eight_checks_in_order_with_the_documented_fields():
    d = _build("rw_aur_spherex-d1.json", "rw_aur")
    assert [r["id"] for r in d["rows"]] == IDS
    for r in d["rows"]:
        assert set(r) == {"id", "title", "state", "fraction", "value", "why", "source"}
        assert r["state"] in {"passed", "refused", "caution", "na"}
        assert r["value"].strip() and r["why"].strip() and r["source"].strip()
        assert r["fraction"] is None or 0.0 <= r["fraction"] <= 1.0
    assert "EXPERIMENTAL" in d["label"]


def test_rw_aur_values_are_the_stored_numbers():
    ev = _ev("rw_aur_spherex-d1.json")
    r = _by(_build("rw_aur_spherex-d1.json", "rw_aur"))
    assert r["quality"]["value"] == f"{ev['n_usable']} of {ev['n_epochs']} exposures usable"
    assert r["pairs"]["value"] == f"{len(ev['comparisons'])} of {ev['n_epochs'] * (ev['n_epochs'] - 1) // 2:,} pairs comparable"
    assert r["wavelength"]["value"].startswith(f"{ev['refused_pairs']['wavelength_mismatch']:,} of ")
    best = max(abs(c["significance"]) for c in ev["comparisons"])
    assert f"{best:.1f}σ statistical" in r["floors"]["value"]
    assert "25.7σ with 2.3%" in r["floors"]["value"] and "6.1σ with 10.0%" in r["floors"]["value"]
    assert r["floors"]["state"] == "passed" and r["stability"]["value"] == "25 of 25 analysis settings hold"
    assert r["null"]["state"] == "na"      # "not possible" is never a pass


def test_barnard_is_refused_and_the_checks_that_need_a_pair_say_not_available():
    d = _build("barnard_spherex-d6.json", "barnard")
    r = _by(d)
    assert r["pairs"]["state"] == "refused" and r["quality"]["state"] == "refused"
    for k in ("significance", "floors", "control"):
        assert r[k]["state"] == "na", k
    assert "no change is claimed" in d["headline"]


def test_wise_has_no_change_and_the_floor_check_has_nothing_to_test():
    d = _build("wise0855_spherex-d6.json", "wise0855")
    r = _by(d)
    assert r["significance"]["state"] == "refused" and "below 5σ" in r["significance"]["value"]
    assert r["floors"]["state"] == "na" and r["stability"]["state"] == "passed"
    assert "none changes by 5σ" in d["headline"]


def test_no_check_is_called_passed_when_there_is_nothing_to_test():
    a = _ev("barnard_spherex-d6.json")
    for stripped in (a, {**a, "comparisons": [], "refused_pairs": {}}, {**a, "n_epochs": 0, "n_usable": 0, "epochs": [], "comparisons": []}):
        r = _by(target_checks.build(stripped, None))
        assert r["stability"]["state"] == "na"
        assert all(r[k]["state"] in {"na", "refused"} for k in ("significance", "floors", "control"))


def test_the_analysis_is_not_modified_and_floors_come_from_the_same_function_as_the_app():
    a = _ev("rw_aur_spherex-d1.json")
    before = copy.deepcopy(a)
    target_checks.build(a, None)
    assert a == before
    from hipparchus import calibration_floor
    c = copy.deepcopy(max(a["comparisons"], key=lambda c: abs(c["significance"])))
    calibration_floor.annotate(c, calibration_floor.load())
    row = _by(target_checks.build(a, None))["floors"]["value"]
    assert f"{abs(c['significance_with_floor']):.1f}σ with" in row and f"{abs(c['significance_with_floor_conservative']):.1f}σ with" in row


def test_a_floor_that_fails_is_reported_as_partly_or_refused():
    a = _ev("rw_aur_spherex-d1.json")
    a = copy.deepcopy(a)
    for c in a["comparisons"]:                     # a weaker change that the conservative floor removes
        c["significance"] = 6.0
        c["flux_ratio"], c["delta_flux_err"] = 1.1, 0.1 * c["flux_a"]["flux"] / 6.0 * 0.5
        c.pop("significance_with_floor", None)
    st = _by(target_checks.build(a, None))["floors"]["state"]
    assert st in {"caution", "refused"}


@pytest.fixture
def client():
    return TestClient(api.app)


def test_the_endpoint_serves_the_same_rows_and_404s_an_unknown_analysis(client):
    ev = _ev("rw_aur_spherex-d1.json")
    api._RESULTS["checks-test"] = {"full": ev, "public": {}}
    try:
        r = client.get("/analysis/checks-test/checks", params={"target": "rw_aur"})
        assert r.status_code == 200
        assert r.json() == json.loads(json.dumps(target_checks.build(ev, api.robustness("rw_aur"))))
        no_rob = client.get("/analysis/checks-test/checks", params={"target": "not_a_target"}).json()
        assert _by(no_rob)["stability"]["state"] == "na"
    finally:
        api._RESULTS.pop("checks-test", None)
    assert client.get("/analysis/does-not-exist/checks").status_code == 404


def test_rw_aur_null_row_says_136_same_visit_pairs_exist_but_none_is_comparable():
    # The row said "none exists here" although 136 pairs were taken within 0.5 days; they exist, none can be compared.
    rows = _by(_build("rw_aur_spherex-d1.json", "rw_aur"))
    row = rows["null"]
    assert row["state"] == "na" and "136 same-visit pairs, none comparable" in row["value"]
    assert "none exists" not in row["why"] and "not a pass" in row["why"]


def test_the_25_checks_are_broken_down_so_they_agree_with_the_12_cell_table():
    # "25 of 25" next to a table of 12 cells: 12 cells + 8 leave-one-pair-out + 2 floors + 3 wavelength rules = 25.
    row = _by(_build("rw_aur_spherex-d1.json", "rw_aur"))["stability"]
    assert "The 25 checks are the 12 aperture × annulus cells" in row["why"] and "8 leave-one-pair-out" in row["why"]  # RULE CHANGE: owner-approved typography
    assert "2 calibration floors" in row["why"] and "3 wavelength rules" in row["why"]
    assert 12 + 8 + 2 + 3 == 25


def test_a_stored_analysis_finds_its_stored_stability_run_without_being_told_the_target():
    # The app said "NOT AVAILABLE: no stored stability run" for RW Aur while Judge Mode said 25 of 25 passed. The page named the
    # target only when the form held the preset's exact text; the endpoint now infers it from the analysis position and detector.
    from hipparchus import api
    assert api.infer_stored_target({"ra": 76.956, "dec": 30.401, "detector": "SPHEREx-D1"}) == "rw_aur"
    assert api.infer_stored_target({"ra": 76.95652603, "dec": 30.40143817, "detector": "SPHEREx-D1"}) == "rw_aur"   # the SIMBAD position moved to 2026
    assert api.infer_stored_target({"ra": 76.956, "dec": 30.401, "detector": "SPHEREx-D2"}) is None
    assert api.infer_stored_target({"ra": 10.0, "dec": 10.0, "detector": "SPHEREx-D1"}) is None
    rob = api.robustness("rw_aur")
    assert rob["claims"] and rob["claims"][0]["n_checks"] == 25 and rob["claims"][0]["n_holding"] == 25
