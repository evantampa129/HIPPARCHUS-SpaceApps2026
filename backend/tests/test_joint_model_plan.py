"""C3: the joint-model plan says it is only a plan, fixes its validation in advance, and quotes the stored pair counts correctly."""
import json
from pathlib import Path
from removed_docs import skip_module  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
skip_module("docs/JOINT_MODEL_PLAN.txt")
PLAN = (ROOT / "docs" / "JOINT_MODEL_PLAN.txt").read_text()
RUN = json.loads((ROOT / "submission" / "evidence" / "rw_aur_spherex-d1.json").read_text())


def test_it_says_it_is_a_plan_and_changes_no_rule():
    assert "PLAN ONLY" in PLAN and "Nothing here has been run" in PLAN
    assert "EXPERIMENTAL" in PLAN and "5 sigma rule" in PLAN


def test_the_stored_pair_counts_are_right():
    n = RUN["n_epochs"]
    assert f"{len(RUN['comparisons'])} of {n * (n - 1) // 2:,} pairs" in PLAN


def test_the_validation_is_fixed_in_advance_and_has_a_null():
    for word in ("Injected signal", "Null", "Real data", "No change to the rules"):
        assert word in PLAN
    assert "at least 90%" in PLAN and "WAITING FOR OWNER" in PLAN
