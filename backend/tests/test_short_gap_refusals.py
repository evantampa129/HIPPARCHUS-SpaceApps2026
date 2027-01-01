"""R3 step 1: the stored result follows the criterion fixed in the plan, and the plan reports it."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import make_short_gap_refusals as msg  # noqa: E402
from removed_docs import needs  # noqa: E402

# Stored result of the short-gap refusal study.
EV = json.loads((ROOT / "submission" / "evidence" / "short_gap_refusals.json").read_text())
# Text of the dense-cadence plan, which must report the same result.
PLAN_FILE = ROOT / "docs" / "DENSE_CADENCE_PLAN.txt"
PLAN = PLAN_FILE.read_text() if PLAN_FILE.exists() else ""


def test_every_pair_is_accounted_for_once():
    assert EV["n_pairs"] == len(EV["pairs"]) == 66
    assert EV["n_refused"] + EV["n_valid_or_null"] == 66
    assert len({(p["a"], p["b"]) for p in EV["pairs"]}) == 66
    assert all(p["gap_days"] <= EV["max_gap_days"] for p in EV["pairs"])


def test_the_decision_follows_the_pre_registered_criterion():
    assert EV["two_ways_agree_for_all"] == all(p["agree"] for p in EV["pairs"])
    assert EV["criterion_met"] == (EV["n_pairs"] == 66 and EV["two_ways_agree_for_all"])
    assert EV["no_download"] is True and EV["rules_changed"] is False and EV["label"] == "EXPERIMENTAL"


def test_counts_match_the_pairs():
    from collections import Counter
    c = Counter(code for p in EV["pairs"] for code in p["codes_rule"])
    assert EV["per_code_any"] == dict(c)
    assert sum(EV["per_exact_code_set"].values()) == 66


@needs("docs/DENSE_CADENCE_PLAN.txt")
def test_the_plan_reports_the_result():
    assert "Step 1: result" in PLAN
    n = EV["per_code_any"].get("wavelength_mismatch", 0)
    assert f"{n} of 66" in PLAN
    assert f"{EV['wavelength_shift_over_limit']['median']:.1f}" in PLAN


def test_the_counts_can_be_reproduced_from_the_cache(monkeypatch):
    from hipparchus import cutouts
    cached = list((ROOT / "data" / "cache").glob("*.fits"))
    if len(cached) < 100:
        pytest.skip("the local cutout cache is not present")
    monkeypatch.setattr(cutouts, "OFFLINE", True)   # restored after the test
    out = msg.build()
    assert out["pairs"] == EV["pairs"] and out["per_exact_code_set"] == EV["per_exact_code_set"]
