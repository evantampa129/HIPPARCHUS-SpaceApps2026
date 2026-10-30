"""Why a "likely" chip is not "changed": the same words for the same numbers in the Python mirror and in the app (frontend/tests/verdictBecause.test.mjs reads the same fixture)."""
import json
from pathlib import Path

import pytest

from hipparchus.display_verdict import likely_because, run_verdict

FX = json.loads((Path(__file__).resolve().parents[2] / "frontend" / "tests" / "fixtures" / "verdict_rule_cases.json").read_text())
LIKELY = [c for c in FX["cases"] if c["chip"] == "likely"]


def test_the_fixture_has_the_cautious_case_and_a_control_case():
    assert {c["because"] for c in LIKELY} == {"cautious", "control"}


@pytest.mark.parametrize("case", LIKELY, ids=[c["name"][:40] for c in LIKELY])
def test_same_numbers_same_reason(case):
    assert run_verdict(case["pairs"]) == "likely"
    assert likely_because(case["pairs"]) == case["because"]
