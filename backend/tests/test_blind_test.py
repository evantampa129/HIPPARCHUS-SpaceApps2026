"""The new pre-registered blind test: the registration came first, the list was hashed before any download, the numbers are recomputed here from the per-target rows,
and a refusal is never counted as a success or a miss. Not the protected held-out set."""
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PREREG = ROOT / "docs" / "BLIND_TEST_PREREGISTRATION.md"
TARGETS = ROOT / "submission" / "blind_test" / "targets.json"
EVID = ROOT / "submission" / "evidence" / "blind_test.json"


# Load the blind-test runner script as a module.
def _script():
    sys.path.insert(0, str(ROOT / "backend" / "scripts"))
    spec = importlib.util.spec_from_file_location("run_blind_test_under_test", ROOT / "backend" / "scripts" / "run_blind_test.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_the_registration_has_every_required_part():
    t = PREREG.read_text()
    for h in ("## Selection rule", "## Prediction per class", "## Success criteria", "## Code and settings that are frozen", "## Limits fixed in advance", "## What this test cannot show"):
        assert h in t, h
    assert "not** the protected held-out calibration set" in t and "DETECTION_SIGMA = 5.0" in t
    assert "2.3%" in t and "10.0%" in t and "at most 3.0 GB" in t and "6 hours" in t


def test_the_script_uses_the_registered_numbers():
    s, t = _script(), PREREG.read_text()
    assert (s.AMPLITUDE_MIN, s.RP_RANGE, s.B_MIN, s.RUWE_MAX) == (1.0, (9.0, 13.0), 10.0, 1.4)
    assert (s.MIN_EXPOSURES, s.ISOLATION_ARCSEC, s.ISOLATION_DELTA_G, s.EXCLUDE_DEG, s.MATCH_MAG) == (20, 18.0, 2.5, 0.15, 0.5)
    assert (s.QUOTA, s.MAX_EVALUATED, s.EPOCH_CAP, s.MAX_TARGETS_DOWNLOADED, s.MAX_BYTES, s.MAX_DOWNLOAD_S) == (10, 300, 30, 24, 3.0e9, 6 * 3600)
    assert (s.S1_MIN, s.S2_MAX, s.MIN_CLASS_N) == (0.70, 0.25, 5)
    for needle in ("at least 70%", "at most 25%", "fewer than 5 targets", "at least 20 exposures", "300 candidates", "0.15 degrees", "18 arcseconds", "2.5", "At most 30 exposures"):
        assert needle in t, needle
    from hipparchus import compare
    assert compare.DETECTION_SIGMA == 5.0


def test_the_list_was_hashed_and_drawn_under_this_registration():
    d = json.loads(TARGETS.read_text())
    sha = (TARGETS.parent / "targets.sha256").read_text().split()[0]
    assert sha == hashlib.sha256(TARGETS.read_bytes()).hexdigest()
    assert d["prereg_sha256"] == hashlib.sha256(PREREG.read_bytes()).hexdigest(), "the registration must not change after the list is drawn"
    ids = [t["gaia_source_id"] for t in d["targets"] if t.get("gaia_source_id")]
    assert len(ids) == len(set(ids))
    var = [t for t in d["targets"] if t["class"] == "known_variable"]
    assert [t["gaia_source_id"] for t in var] == sorted(t["gaia_source_id"] for t in var), "variables are taken in source_id order"
    for t in d["targets"]:
        if t.get("gaia_source_id"):
            assert t["n_exposures_listed"] >= 20 and 9.0 <= t["phot_rp_mean_mag"] <= 13.0 and abs(t["b_deg"]) >= 10.0
    for t in d["targets"]:
        if t["class"] == "known_variable":
            assert t["gaia_amplitude_mag"] >= 1.0
        elif t.get("matched_to_variable"):
            v = next(x for x in var if x["gaia_source_id"] == t["matched_to_variable"])
            assert abs(t["phot_rp_mean_mag"] - v["phot_rp_mean_mag"]) <= 0.5


def test_no_name_or_position_of_the_protected_set_is_in_the_files():
    from hipparchus.protection import contains_protected
    for p in (PREREG, TARGETS, EVID, ROOT / "backend" / "scripts" / "run_blind_test.py"):
        if p.exists():
            assert not contains_protected(p.read_text()), p.name


def test_the_script_does_not_read_or_print_the_private_list():
    t = (ROOT / "backend" / "scripts" / "run_blind_test.py").read_text()
    assert "calibration_coverage_v3" not in t and "proposed_split" not in t


# Make one result row with a class and an outcome.
def _row(cls, outcome):
    return {"class": cls, "outcome": outcome}


@pytest.mark.parametrize("det,quiet,expect", [(7, 3, "met"), (6, 4, "not met"), (2, 2, "inconclusive")])
def test_s1_rule(det, quiet, expect):
    s = _script()
    n = det + quiet
    assert (("inconclusive" if n < s.MIN_CLASS_N else ("met" if det / n >= s.S1_MIN else "not met"))) == expect


def test_a_refusal_is_not_a_hit_or_a_miss():
    s = _script()
    assert s.outcome({"status": "measured", "n_valid_pairs": 0}) == "refused"
    assert s.outcome({"status": "measured", "n_valid_pairs": 2, "pairs": [{"changed": False}, {"changed": True}]}) == "detected"
    assert s.outcome({"status": "measured", "n_valid_pairs": 2, "pairs": [{"changed": False}, {"changed": False}]}) == "quiet"
    assert s.outcome({"status": "blocked"}) == "blocked"
    assert s.floor_outcome({"status": "measured", "n_valid_pairs": 0}, "sig_central") is None


def test_propagation_and_separation_helpers():
    s = _script()
    ra, dec = s.propagate({"ra": "10.0", "dec": "0.0", "pmra": "3600000", "pmdec": "0"})   # 1 arcsec/yr... 3.6e6 mas/yr is 3600 arcsec/yr
    assert abs(ra - (10.0 + 10.0 * 1.0)) < 1e-6 and dec == 0.0
    assert abs(s.sep_deg(10, 0, 10, 1) - 1.0) < 1e-9
    assert s.sep_deg(0, 89.99, 180, 89.99) < 0.03


# Read the stored blind-test evidence file.
def _evidence():
    return json.loads(EVID.read_text())


def test_the_evidence_numbers_are_recomputed_from_the_rows():
    e = _evidence()
    tg = {t["gaia_source_id"] for t in json.loads(TARGETS.read_text())["targets"] if t.get("gaia_source_id")}
    rows = [r for r in e["targets"] if r["outcome"] != "no_target"]
    assert {r["gaia_source_id"] for r in rows} == tg, "every target of the list is reported, none is added"
    assert e["target_list"]["sha256"] == hashlib.sha256(TARGETS.read_bytes()).hexdigest()
    assert e["preregistration"]["sha256"] == hashlib.sha256(PREREG.read_bytes()).hexdigest()
    for cls, key in (("known_variable", "S1_variables_detected"), ("stable_control", "S2_stable_flagged")):
        r = [x for x in rows if x["class"] == cls]
        det = sum(x["outcome"] == "detected" for x in r)
        quiet = sum(x["outcome"] == "quiet" for x in r)
        assert (e["score"][key]["k"], e["score"][key]["n"]) == (det, det + quiet)
        assert e["counts"][cls]["refused"] == sum(x["outcome"] == "refused" for x in r)
        for x in r:   # a refusal has no valid pair; a valid pair is never reported as refused
            assert (x["outcome"] == "refused") == (x["n_valid_pairs"] == 0) or x["outcome"] in {"blocked", "not_run"}
    s1, s2 = e["score"]["S1_variables_detected"], e["score"]["S2_stable_flagged"]
    s = _script()
    v1 = "inconclusive" if s1["n"] < 5 else ("met" if s1["k"] / s1["n"] >= 0.70 else "not met")
    v2 = "inconclusive" if s2["n"] < 5 else ("met" if s2["k"] / s2["n"] <= 0.25 else "not met")
    assert (s1["verdict"], s2["verdict"]) == (v1, v2)
    assert e["score"]["overall"] == ("passed" if (v1, v2) == ("met", "met") else ("failed" if "not met" in (v1, v2) else "inconclusive"))
    assert "NOT the protected held-out set" in e["label"]


def test_the_evidence_was_measured_with_the_code_it_was_drawn_with():
    e = _evidence()
    d = json.loads(TARGETS.read_text())
    assert e["code"]["pipeline_sha256"] == d["code"]["pipeline_sha256"]
    run = e["run"]["code_at_run"]
    assert run["pipeline_sha256"] == d["code"]["pipeline_sha256"]
    drawn = e["run"]["pipeline_file_hashes_at_run"]
    for name in ("backend/hipparchus/compare.py", "backend/hipparchus/pipeline.py", "backend/hipparchus/quality.py", "backend/hipparchus/pair_check.py"):
        assert drawn[name] == hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), f"{name} changed after the run"
