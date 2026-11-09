"""D5: the one-command reproduction prints PASS/FAIL per number against docs/NUMBERS.md, and a changed number turns into a FAIL."""
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "backend" / "scripts" / "reproduce_headline.py"
# True when the stored cutouts needed for the real run are on this machine.
CACHE_OK = len(list((ROOT / "data" / "cache").glob("*.fits"))) >= 159

sys.path.insert(0, str(ROOT / "backend" / "scripts"))


# Run the headline script from the backend folder and return the finished process.
def _run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, cwd=ROOT / "backend", timeout=500)


def test_numbers_table_is_parsed():
    import reproduce_headline as r
    t = r.shown_table()
    assert t["rw_aur.flux_ratio"] == "2.56" and t["floor.conservative"] == "10.0%" and len(t) >= 30


def test_script_documented_at_top_of_reproduce_md():
    head = "\n".join((ROOT / "REPRODUCE.md").read_text().splitlines()[:25])
    assert "./reproduce.sh" in head and "Dockerfile.reproduce" in head and "docs/NUMBERS.md" in head


@pytest.mark.skipif(not CACHE_OK, reason="needs the 159 stored cutouts in data/cache (backend/scripts/fetch_cutouts.py)")
def test_pass_on_the_real_numbers_and_fail_on_a_changed_one(tmp_path):
    ok = _run()
    assert ok.returncode == 0, ok.stdout[-1500:] + ok.stderr[-1500:]
    assert len(re.findall(r"^PASS ", ok.stdout, re.M)) >= 17 and "FAIL" not in ok.stdout and "Total run time" in ok.stdout
    bad = tmp_path / "NUMBERS.md"
    bad.write_text((ROOT / "docs" / "NUMBERS.md").read_text().replace("| rw_aur.flux_ratio | 2.56 |", "| rw_aur.flux_ratio | 2.57 |"))
    r = _run("--numbers", str(bad))
    assert r.returncode == 1 and re.search(r"^FAIL +rw_aur\.flux_ratio", r.stdout, re.M)
