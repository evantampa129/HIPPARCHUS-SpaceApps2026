"""D5: the one-command reproduction prints PASS/FAIL per number against scripts/headline_expected.json, and a changed number turns into a FAIL."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from public_docs import section
from removed_docs import needs  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "backend" / "scripts" / "reproduce_headline.py"
# True when the stored cutouts needed for the real run are on this machine.
CACHE_OK = len(list((ROOT / "data" / "cache").glob("*.fits"))) >= 159

sys.path.insert(0, str(ROOT / "backend" / "scripts"))


# Run the headline script from the backend folder and return the finished process.
def _run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, cwd=ROOT / "backend", timeout=500)


def test_expected_values_are_loaded():
    import reproduce_headline as r
    t = r.shown_table()
    assert t["rw_aur.flux_ratio"] == "2.56" and t["floor.conservative"] == "10.0%" and len(t) >= 30


def test_every_expected_value_matches_the_stored_evidence():
    import reproduce_headline as r

    from hipparchus import claims
    want = r.shown_table()
    got = {cid: fmt(get(claims._load(fname))) for cid, _status, fname, get, fmt, *_ in claims.SPEC}
    assert want == got


def test_empty_cache_stops_early_and_names_the_fetch_script(tmp_path):
    out = _run("--cache", str(tmp_path))
    assert out.returncode != 0 and "scripts/fetch_cutouts.py" in out.stderr and "re-ran" not in out.stdout


@needs("docs/DETAILS.md")
def test_script_documented_at_top_of_reproduce_md():
    head = "\n".join(section("reproduce").splitlines()[:25])
    assert "./reproduce.sh" in head and "Dockerfile.reproduce" in head and "docs/NUMBERS.txt" in head


@pytest.mark.skipif(not CACHE_OK, reason="needs the 159 stored cutouts in data/cache (backend/scripts/fetch_cutouts.py)")
def test_pass_on_the_real_numbers_and_fail_on_a_changed_one(tmp_path):
    ok = _run()
    assert ok.returncode == 0, ok.stdout[-1500:] + ok.stderr[-1500:]
    assert len(re.findall(r"^PASS ", ok.stdout, re.M)) >= 17 and "FAIL" not in ok.stdout and "Total run time" in ok.stdout
    data = json.loads((ROOT / "backend" / "scripts" / "headline_expected.json").read_text())
    data["shown"]["rw_aur.flux_ratio"] = "2.57"
    bad = tmp_path / "expected.json"
    bad.write_text(json.dumps(data))
    r = _run("--expected", str(bad))
    assert r.returncode == 1 and re.search(r"^FAIL +rw_aur\.flux_ratio", r.stdout, re.M)
