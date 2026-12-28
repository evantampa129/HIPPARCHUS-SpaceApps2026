"""V7 step 1: the stored star count follows the rule fixed in the plan, and the plan says it stopped."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import make_ensemble_star_count as mes  # noqa: E402
from removed_docs import needs  # noqa: E402

EV = json.loads((ROOT / "submission" / "evidence" / "ensemble_star_count.json").read_text())
PLAN_FILE = ROOT / "docs" / "ENSEMBLE_PHOTOMETRY_PLAN.txt"
PLAN = PLAN_FILE.read_text() if PLAN_FILE.exists() else ""


def test_the_decision_follows_the_rule_fixed_in_the_plan():
    n_ok = sum(p["n_stars"] >= EV["criteria"]["min_stars"] for p in EV["pairs"])
    assert EV["n_pairs_with_enough"] == n_ok and EV["n_pairs"] == len(EV["pairs"]) == 8
    assert EV["continue"] == (n_ok * 2 >= EV["n_pairs"])
    assert EV["no_download"] is True and EV["label"] == "EXPERIMENTAL"


def test_the_pairs_are_the_valid_rw_aur_pairs():
    run = json.loads((ROOT / "submission" / "evidence" / "rw_aur_spherex-d1.json").read_text())
    assert [(p["a"], p["b"]) for p in EV["pairs"]] == [(c["a"], c["b"]) for c in run["comparisons"]]


@needs("docs/ENSEMBLE_PHOTOMETRY_PLAN.txt")
def test_the_plan_reports_the_outcome_and_that_it_stopped():
    assert "Step 1 was run" in PLAN and ("stops here" in PLAN or "stopped" in PLAN)
    assert str(EV["n_pairs_with_enough"]) in PLAN and f"{max(p['n_stars'] for p in EV['pairs'])}" in PLAN


def test_the_count_can_be_reproduced_from_the_cache(monkeypatch):
    from hipparchus import cutouts
    cached = [c for c in (ROOT / "data" / "cache").glob("*.fits")]
    if len(cached) < 100:
        pytest.skip("the local cutout cache is not present")
    monkeypatch.setattr(cutouts, "OFFLINE", True)   # restored after the test, so it cannot leak into other test files in the same worker
    assert mes.build()["pairs"] == EV["pairs"]
