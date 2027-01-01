"""The slides state the single floor definition and no retired number (the deck is rebuilt from the evidence by presentation/build_deck.py)."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
pptx = pytest.importorskip("pptx")


# RULE CHANGE (owner): the slides in use are the new seven short ones (test_new_deck.py). These rules are about the submitted slides, kept byte for byte.
# All text of the submitted deck, checked to have seven slides.
def _text() -> str:
    prs = pptx.Presentation(str(ROOT / "submission" / "original" / "HIPPARCHUS_AETHENOVA_FINAL.pptx"))
    assert len(prs.slides) == 7
    return "\n".join(sh.text_frame.text for s in prs.slides for sh in s.shapes if sh.has_text_frame)


def test_slides_use_the_single_floor_definition():
    t = _text()
    ft = json.loads((ROOT / "submission" / "evidence" / "floor_pair_table.json").read_text())
    n, c = ft["n_pairs"], ft["n_at_or_above_rule"]
    assert f"{c['stat']}/{n} statistical" in t
    assert f"{c['central']}/{n} with the central floor ({100 * ft['floor_central']:.1f}%)" in t
    assert f"{c['conservative']}/{n} with the conservative floor ({100 * ft['floor_conservative']:.1f}%)" in t
    assert (c["stat"], c["central"], c["conservative"], round(100 * ft["floor_central"], 1), round(100 * ft["floor_conservative"], 1)) == (8, 7, 2, 2.3, 10.0)
    assert "12.5%" not in t and "175σ formal" not in t and "→ 12σ" not in t


def test_slide_counts_come_from_the_evidence():
    t = _text()
    rw = json.loads((ROOT / "submission" / "evidence" / "rw_aur_spherex-d1.json").read_text())
    n = rw["n_epochs"]
    assert f"{len(rw['comparisons'])} of {n * (n - 1) // 2:,} pairs pass" in t
    refused = sum(1 for _ in (ROOT / "submission" / "evidence" / "refused_pairs.csv").open()) - 1
    assert f"Download all {refused:,} refused pairs" in t


def test_slides_show_the_later_control_floor_and_the_current_verdicts():
    t = _text()
    c = json.loads((ROOT / "submission" / "evidence" / "control_floor.json").read_text())["pooled_estimate"]
    lo, hi = c["interval_68"]
    assert f"EXPERIMENTAL: 24 later control stars give {100 * c['floor']:.1f}% (68%: {100 * lo:.1f} to {100 * hi:.1f}%)" in t
    verdicts = {x["id"]: x for x in json.loads((ROOT / "submission" / "evidence" / "target_verdicts.json").read_text())["targets"]}
    assert f"{verdicts['wise0855']['name']}: {verdicts['wise0855']['verdict']}" in t
    assert "no significant change" not in t.lower() and "reviewed" not in t.lower()
