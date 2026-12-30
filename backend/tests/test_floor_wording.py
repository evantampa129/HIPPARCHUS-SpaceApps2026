"""Wherever a public file states the calibration floor, it states the three counts and the N=6 limit beside it.

The counts come from submission/evidence/floor_pair_table.json (never typed here): RW Aur has 8 valid pairs; 8 reach the 5 sigma rule on the
statistical error, 7 with the central floor, 2 with the conservative floor; the floor rests on N=6 control ratios, all from one field.
"""
import json
import re
from pathlib import Path

import pytest

from public_docs import exists, read

ROOT = Path(__file__).resolve().parents[2]
T = json.loads((ROOT / "submission" / "evidence" / "floor_pair_table.json").read_text())
N = T["n_pairs"]
COUNTS = {"statistical": T["n_at_or_above_rule"]["stat"], "central": T["n_at_or_above_rule"]["central"], "conservative": T["n_at_or_above_rule"]["conservative"]}
CENTRAL, CONSERVATIVE = f"{T['floor_central'] * 100:.1f}%", f"{T['floor_conservative'] * 100:.1f}%"

# Files that quote the floor as a number (the percentages). Each must carry all three counts and the N=6 sentence somewhere in the same file.
PUBLIC = ["README.md", "docs/EXPERT_PACK.txt", "docs/TESTER_KIT.txt", "docs/DETAILS.md", "docs/index.html", "docs/GLOSSARY.md",
          "report/HIPPARCHUS_AETHENOVA_FINAL.tex", "report/hipparchus_scientific_report.tex", "report/hipparchus_live_qa_report.tex"]


# Read a public file as plain text (HTML tags removed); skip the test when the file does not exist.
def _text(rel):
    if not exists(rel):
        pytest.skip(f"{rel} does not exist")
    t = read(rel)
    return re.sub(r"<[^>]+>", " ", t) if rel.endswith(".html") else t


# Collapse spacing and drop typesetting marks so numbers can be matched in plain text.
def _norm(t):
    return re.sub(r"\s+", " ", t.replace(chr(160), " ").replace("~", " ").replace("$", "").replace("\\%", "%"))


@pytest.mark.parametrize("rel", PUBLIC)
def test_a_file_that_quotes_the_floor_percentages_carries_the_three_counts_and_the_n6_limit(rel):
    t = _norm(_text(rel))
    if not (CONSERVATIVE in t or CENTRAL in t or "10.0 %" in t):
        pytest.skip("this file does not quote the floor")
    for kind, n in COUNTS.items():
        assert re.search(rf"\b{n} of {N}\b|\b{n}/{N}\b", t), f"{rel}: the count for {kind} ({n} of {N}) is missing"
    assert re.search(r"N ?= ?6\b|six control ratios|six ratios", t), f"{rel}: the N=6 control ratios sentence is missing"
    assert re.search(r"poorly constrained", t), f"{rel}: the 'poorly constrained' limit is missing"


def test_the_counts_in_the_text_are_the_ones_in_the_table():
    assert (COUNTS["statistical"], COUNTS["central"], COUNTS["conservative"]) == (8, 7, 2) and N == 8 and T["n_control_ratios"] == 6
