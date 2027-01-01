"""The five scripts behind the v1.0 evidence on epsilon Indi B and R Draconis: no local paths, no protected names, a clear
failure without data, and (only when the data folder is available) a rerun that reproduces the stored evidence file."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "backend" / "scripts"
sys.path.insert(0, str(ROOT / "backend"))
from hipparchus import protection  # noqa: E402

PAIRS = {  # script -> (evidence file, key of its log inside "data")
    "eps_ind_bayes.py": ("eps_ind_b_bayes_factor", "eps_ind_bayes"),
    "forced_phot_gaia.py": ("forced_photometry_gaia", "forced_phot_gaia"),
    "injection_real.py": ("injection_recovery_real_cutouts", "injection_real"),
    "registration_diag_wide.py": ("registration_diagnostic_wide", "registration_diag_wide"),
    "eps_ind_systematics.py": ("eps_ind_b_systematics", "eps_ind_systematics"),
}
# The scripts that are checked for local paths and protected names.
FILES = list(PAIRS) + ["v1_inputs.py"]


@pytest.mark.parametrize("name", FILES)
def test_no_local_path_and_no_protected_name(name):
    text = (SCRIPTS / name).read_text()
    assert "/home/" not in text and "Path.home()" not in text and "HIPPARCHUS-ACCEPTANCE" not in text
    assert "workspaces" not in text and "cand-check" not in text
    assert not protection.contains_protected(text)


@pytest.mark.parametrize("name", list(PAIRS))
def test_each_script_names_an_existing_evidence_file(name):
    ev, key = PAIRS[name]
    doc = json.loads((ROOT / "submission" / "evidence" / f"{ev}.json").read_text())
    assert doc["script"] == f"scripts/{name}"
    assert key in doc["data"] and f"{key}.json" in doc["log_sha256"]


@pytest.mark.parametrize("name", list(PAIRS))
def test_without_data_the_script_stops_with_a_message(name):
    env = {k: v for k, v in os.environ.items() if k != "HIPPARCHUS_V1_DATA"}
    r = subprocess.run([sys.executable, str(SCRIPTS / name)], capture_output=True, text=True, env=env, cwd=ROOT)
    assert r.returncode == 2 and "--data" in r.stderr


def test_compare_with_stored_reports_a_difference(tmp_path, capsys):
    sys.path.insert(0, str(SCRIPTS))
    import v1_inputs
    ev, key = PAIRS["injection_real.py"]
    stored = json.loads((ROOT / "submission" / "evidence" / f"{ev}.json").read_text())
    log = tmp_path / f"{key}.json"
    log.write_text(json.dumps(stored["data"][key], indent=1))
    assert v1_inputs.compare_with_stored(ev, key, log) == 0          # same values
    changed = json.loads(log.read_text())
    first = next(iter(changed))
    changed[first]["median_ratio"] += 0.01
    log.write_text(json.dumps(changed, indent=1))
    assert v1_inputs.compare_with_stored(ev, key, log) == 1
    assert "median_ratio" in capsys.readouterr().out


# Folder with the v1.0 cutouts, if the operator has set it.
V1 = os.environ.get("HIPPARCHUS_V1_DATA")


@pytest.mark.skipif(not V1 or not Path(V1).expanduser().is_dir(), reason="set HIPPARCHUS_V1_DATA to the folder with the v1.0 cutouts")
@pytest.mark.parametrize("name", list(PAIRS))
def test_rerun_reproduces_the_stored_evidence(name, tmp_path):
    r = subprocess.run([sys.executable, str(SCRIPTS / name), "--check", "--out", str(tmp_path)],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-800:]
    assert "CHECK" in r.stdout
