"""The Home cards read their numbers from the stored evidence: the committed frontend/src/homeCases.json must equal what scripts/make_home_cases.py produces."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import make_home_cases as mhc  # noqa: E402


def test_the_committed_cards_equal_the_generator_output():
    assert json.loads(mhc.OUT.read_text()) == mhc.build()


def test_the_check_mode_passes_and_every_number_is_in_the_evidence():
    r = subprocess.run([sys.executable, str(ROOT / "backend" / "scripts" / "make_home_cases.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    d = mhc.build()
    ev = json.loads((mhc.EVID / "target_verdicts.json").read_text())
    nums = {t["id"]: t["numbers"] for t in ev["targets"]}
    assert f"{nums['rw_aur']['max_flux_ratio']:.2f}" in d["cases"][0]["key"]
    assert str(nums["barnard"]["n_epochs"]) in d["cases"][1]["key"]
    assert str(nums["wise0855"]["n_comparisons"]) in d["cases"][2]["key"]
    assert d["floor"]["n_control_ratios"] == json.loads((mhc.EVID / "floor_pair_table.json").read_text())["n_control_ratios"]
