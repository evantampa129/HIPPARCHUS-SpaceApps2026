"""scripts/live_qa.py (the repeatable check of the public Space) must stay in step with the application: same presets, same stored files."""
import importlib.util
from pathlib import Path

from hipparchus.api import TARGETS

ROOT = Path(__file__).resolve().parents[2]


# Load the live QA script as a module.
def _load():
    spec = importlib.util.spec_from_file_location("live_qa", ROOT / "backend" / "scripts" / "live_qa.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_the_script_presets_are_the_application_presets_and_their_stored_files_exist():
    m = _load()
    by_id = {t["id"]: t for t in TARGETS}
    for tid, (fname, ra, dec, det) in m.PRESETS.items():
        assert (by_id[tid]["ra"], by_id[tid]["dec"], by_id[tid]["detector"]) == (ra, dec, det)
        assert (m.EVID / fname).exists()


def test_the_script_names_no_local_path_and_sends_no_personal_header():
    t = (ROOT / "backend" / "scripts" / "live_qa.py").read_text()
    assert "/home/" not in t and "@" not in t.replace("@@", "")
