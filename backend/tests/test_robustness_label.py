"""The stability table says which run it was computed on: the stored run, with its epoch count from the stored evidence."""
import json
from pathlib import Path

from fastapi.testclient import TestClient
from hipparchus.api import app

# Folder with the stored evidence files.
EV = Path(__file__).resolve().parents[2] / "submission" / "evidence"


def test_the_stability_answer_names_the_stored_run_and_its_epochs():
    c = TestClient(app)
    for tid, fname in (("rw_aur", "rw_aur_spherex-d1.json"), ("barnard", "barnard_spherex-d6.json"), ("wise0855", "wise0855_spherex-d6.json")):
        r = c.get(f"/robustness/{tid}")
        assert r.status_code == 200
        stored = json.loads((EV / fname).read_text())
        assert r.json()["run"] == {"kind": "stored", "n_epochs": stored["n_epochs"], "n_usable": stored["n_usable"], "detector": stored["detector"], "file": fname}
    assert c.get("/robustness/rw_aur").json()["run"]["n_epochs"] == 56
