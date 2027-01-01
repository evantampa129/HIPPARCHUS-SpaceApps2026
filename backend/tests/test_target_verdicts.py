"""The five target verdicts are derived from the stored evidence and match the numbers quoted in the README."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))

import make_target_verdicts as mtv

# Stored verdicts file that the script must reproduce.
STORED = ROOT / "submission" / "evidence" / "target_verdicts.json"


def test_stored_file_is_what_the_script_builds():
    assert json.loads(STORED.read_text()) == json.loads(json.dumps(mtv.build()))


def test_verdicts_and_numbers():
    t = {x["id"]: x for x in json.loads(STORED.read_text())["targets"]}
    assert list(t) == ["rw_aur", "wise0855", "barnard", "eps_ind_b", "r_dra"]
    assert {x["verdict"] for x in t.values()} <= set(mtv.build()["verdict_labels"])
    assert t["rw_aur"]["verdict"] == "Likely changed, not confirmed" and t["rw_aur"]["numbers"]["n_changed"] == 8
    assert round(t["rw_aur"]["numbers"]["max_flux_ratio"], 2) == 2.56
    assert t["wise0855"]["verdict"] == "No clear change"
    assert t["wise0855"]["numbers"]["n_comparisons"] == 27 and t["wise0855"]["numbers"]["max_abs_significance"] < 2
    assert t["barnard"]["verdict"] == "We can't tell" and t["barnard"]["numbers"]["n_usable"] == 0
    assert t["barnard"]["numbers"]["n_epochs"] == 58
    assert t["eps_ind_b"]["label"] == t["r_dra"]["label"] == "EXPERIMENTAL"
    assert t["r_dra"]["numbers"]["forced_photometry_usable"] == 0


def test_every_target_names_existing_evidence():
    for x in json.loads(STORED.read_text())["targets"]:
        assert x["reasons"] and x["evidence"]
        for f in x["evidence"]:
            assert (ROOT / "submission" / "evidence" / f).exists()
