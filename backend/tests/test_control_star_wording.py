"""The comparison star is checked against the central floor, and the pages say so."""
from pathlib import Path

from hipparchus import calibration_floor

ROOT = Path(__file__).resolve().parents[2]


def test_the_rule_compares_the_comparison_star_with_the_central_floor():
    floor = {"floor": 0.023, "upper_95": 0.10}
    for ratio, word in ((1.05, "outside_floor"), (1.02, "within_floor")):
        pair = {"control_star": {"ratio": ratio}}
        calibration_floor.annotate(pair, floor)
        assert pair["control_check"] == word


def test_the_rw_aur_explanation_names_the_central_floor():
    for p in ("README.md", "report/HIPPARCHUS_AETHENOVA_FINAL.tex", "report/hipparchus_scientific_report.tex", "backend/scripts/make_judge_site.py"):
        s = (ROOT / p).read_text()
        assert "central floor" in s and "differs by 14% ± 9% (more than the 10.0%" not in s and "more than the 10.0% cautious allowance" not in s, p
