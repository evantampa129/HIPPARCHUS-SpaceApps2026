"""The multiplicity analysis uses existing calibration tables only; its numbers are the ones the README, the report, LIMITATIONS and Judge Mode quote."""
import json
import re
from pathlib import Path

from public_docs import readme_and_details

ROOT = Path(__file__).resolve().parents[2]
EV = json.loads((ROOT / "submission" / "evidence" / "multiplicity_by_pairs.json").read_text())


def test_rate_rises_with_the_number_of_pairs_and_the_bh_variants_are_ordered():
    sub = EV["subsampled_deep_fields"]
    ks = sorted(int(k) for k in sub)
    assert ks[0] == 3 and ks[-1] == 12
    rates = [sub[str(k)]["any_pair_rate"] for k in ks]
    assert rates == sorted(rates), "the false-change rate does not fall as pairs are added"
    for k in ks:   # the 5-sigma-level Benjamini-Hochberg step cannot flag more than the q = 0.05 step
        assert sub[str(k)]["bh_5sigma_level_rate"] <= sub[str(k)]["bh_rate"]
    assert sub["12"]["bh_rate"] > sub["12"]["any_pair_rate"], "q = 0.05 is more liberal than the 5-sigma rule: this is why it is reported, not adopted, as a correction"


def test_as_measured_groups_match_the_validation_evidence():
    m = EV["as_measured"]
    assert m["66"]["stars"] == 32 and m["66"]["any_pair_flagged"] == 5      # = deep.central_false, "5 of 32"
    assert m["10"]["stars"] + m["6"]["stars"] == 85                         # the baseline stars with a valid pair (claim "2 of 85")
    assert m["10"]["any_pair_flagged"] + m["6"]["any_pair_flagged"] == 2


def test_the_three_cases_have_8_0_and_27_pairs():
    ft = json.loads((ROOT / "submission" / "evidence" / "floor_pair_table.json").read_text())
    assert ft["n_pairs"] == 8                                               # RW Aur valid pairs
    numbers = (ROOT / "docs" / "NUMBERS.md").read_text()
    assert "0 of 1,653 possible pairs can be compared" in numbers           # Barnard's Star
    assert "27 valid pairs" in numbers                                      # WISE 0855


def test_the_note_is_in_limitations_readme_report_and_judge_mode():
    for f in ("docs/LIMITATIONS.md", "README.md", "report/HIPPARCHUS_AETHENOVA_FINAL.tex", "docs/index.html"):
        t = (readme_and_details() if f == "README.md" else (ROOT / f).read_text())
        assert re.search(r"multiplicity correction", t), f
        assert re.search(r"8 valid pairs|8, 0 and 27|has 8 valid pairs", t), f
