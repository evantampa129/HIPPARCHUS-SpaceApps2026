"""R3: the cadence plan's table follows the formula of the feasibility illustration and says it is only a plan."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLAN = (ROOT / "docs" / "DENSE_CADENCE_PLAN.md").read_text()
FEAS = (ROOT / "frontend" / "src" / "feasibility.ts").read_text()


# Read one numeric constant from the feasibility source file.
def _c(name):
    return float(re.search(rf"export const {name} = ([0-9.]+);", FEAS).group(1))


def test_the_table_is_the_formula_of_the_illustration():
    k, px, cut = _c("ARCSEC_PER_DAY_AT_1AU"), _c("PIXEL_ARCSEC"), _c("CUTOUT_PIXELS")
    for row in re.findall(r"\| (\d+) AU \| ([0-9.]+) \| ([0-9.]+) \|", PLAN):
        au = float(row[0])
        rate = k / au / px
        assert f"{rate:.2f}".rstrip("0").rstrip(".") == row[1].rstrip("0").rstrip(".") or abs(rate - float(row[1])) < 0.06, row
        assert abs(cut / 2 / rate - float(row[2])) < 0.06, row


def test_the_stored_pair_counts_are_right():
    run = json.loads((ROOT / "submission" / "evidence" / "rw_aur_spherex-d1.json").read_text())
    us = [e["mjd"] for e in run["epochs"] if e["usable"]]
    gaps = [abs(a - b) for i, a in enumerate(us) for b in us[i + 1:]]
    assert len(us) == 18 and len(gaps) == 153 and sum(g <= 10 for g in gaps) == 66
    assert min(c["dt_days"] for c in run["comparisons"]) > 180
    assert "66 of the 153 pairs" in PLAN


def test_it_is_only_a_plan():
    assert "PLAN ONLY" in PLAN and "WAITING FOR OWNER" in PLAN and "never \"will find\"" in PLAN
