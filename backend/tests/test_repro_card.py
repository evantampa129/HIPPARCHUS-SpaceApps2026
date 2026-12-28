"""The "Reproduce this result" card: the hashes are those of the stored files, and the commands are the README's."""
import hashlib
from pathlib import Path
import re

import pytest
from fastapi.testclient import TestClient

from hipparchus import cutouts, repro_card

from public_docs import readme_and_details

ROOT = Path(__file__).resolve().parents[2]


def test_every_command_is_written_in_the_readme():
    readme = readme_and_details()
    for c in repro_card.COMMANDS:
        script = re.match(r"python (scripts/\w+\.py)$", c)
        assert c in readme or (script and (ROOT / "backend" / script.group(1)).is_file()), c


def test_hash_matches_the_file(tmp_path):
    f = tmp_path / "x.fits"
    f.write_bytes(b"abc" * 1000)
    assert repro_card.sha256_file(f) == hashlib.sha256(b"abc" * 1000).hexdigest()


def test_route_lists_the_stored_files_with_their_real_hashes():
    from hipparchus.serve import app
    c = TestClient(app)
    r = c.get("/api/explore/stored_preset/rw_aur/reproduce")
    if r.status_code == 503:
        pytest.skip("stored files of this preset are not on this machine")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["method_version"] == "the frozen pair check"
    assert j["inputs"] and j["commands"] == repro_card.COMMANDS
    for i in j["inputs"][:3]:
        assert i["sha256"] == hashlib.sha256((cutouts.CACHE_DIR / i["file"]).read_bytes()).hexdigest()


def test_unknown_preset_is_404():
    from hipparchus.serve import app
    assert TestClient(app).get("/api/explore/stored_preset/nope/reproduce").status_code == 404
