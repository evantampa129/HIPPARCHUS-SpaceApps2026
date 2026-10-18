"""One display rule for the verdict chip: the same numbers give the same chip in the Python mirror and in the app (frontend/tests/verdict.test.mjs reads the same fixture).

RULE CHANGE (owner 2026-12-17): Changed needs a pair that passes 5 sigma with the conservative floor and whose comparison star agrees.
"""
import json
from pathlib import Path

import pytest

from hipparchus.display_verdict import run_verdict

FX = json.loads((Path(__file__).resolve().parents[2] / "frontend" / "tests" / "fixtures" / "verdict_rule_cases.json").read_text())


@pytest.mark.parametrize("case", FX["cases"], ids=[c["name"][:40] for c in FX["cases"]])
def test_same_numbers_same_chip(case):
    assert run_verdict(case["pairs"]) == case["chip"]


def test_epsilon_indi_b_is_never_changed_with_those_numbers():
    c = FX["cases"][0]
    assert run_verdict(c["pairs"]) != "changed"
