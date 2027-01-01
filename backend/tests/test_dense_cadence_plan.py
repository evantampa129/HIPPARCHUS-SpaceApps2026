"""R3: the cadence plan's table follows the formula of the feasibility illustration and says it is only a plan."""
import json
import re
from pathlib import Path

from hipparchus import distant_displacement as dd
from removed_docs import needs  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PLAN_FILE = ROOT / "docs" / "DENSE_CADENCE_PLAN.txt"
PLAN = PLAN_FILE.read_text() if PLAN_FILE.exists() else ""
FEAS = (ROOT / "frontend" / "src" / "feasibility.ts").read_text()


# Read one numeric constant from the feasibility source file.
def _c(name):
    return float(re.search(rf"export const {name} = ([0-9.]+);", FEAS).group(1))


@needs("docs/DENSE_CADENCE_PLAN.txt")
def test_the_table_is_the_motion_module():
    rows = re.findall(r"\| (\d+) AU \| ([0-9.]+) \| (\d+) \|", PLAN)
    assert len(rows) == 5
    for au, rate, gap in rows:
        assert rate == f"{dd.max_pixels(int(au), 1):.2f}"
        assert int(gap) == dd.days_to_exceed(int(au), _c("CUTOUT_PIXELS") / 2) - 1
    assert dd.motion_sentence() in PLAN


def test_the_stored_pair_counts_are_right():
    run = json.loads((ROOT / "submission" / "evidence" / "rw_aur_spherex-d1.json").read_text())
    us = [e["mjd"] for e in run["epochs"] if e["usable"]]
    gaps = [abs(a - b) for i, a in enumerate(us) for b in us[i + 1:]]
    assert len(us) == 18 and len(gaps) == 153 and sum(g <= 10 for g in gaps) == 66
    assert min(c["dt_days"] for c in run["comparisons"]) > 180


@needs("docs/DENSE_CADENCE_PLAN.txt")
def test_it_is_only_a_plan():
    assert "PLAN ONLY" in PLAN and "WAITING FOR OWNER" in PLAN and "never \"will find\"" in PLAN
