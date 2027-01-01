"""Epsilon Indi B and R Draconis are public presets that are run live from IRSA; no cutout is stored or served for them by this path."""
from fastapi.testclient import TestClient

import json
from pathlib import Path

from hipparchus import api, target_evidence

client = TestClient(api.app)
CATALOG = json.loads((Path(api.__file__).parent / "target_catalog.json").read_text())["targets"]


def test_live_presets_use_the_catalogue_positions_and_say_they_are_live():
    live = {t["id"]: t for t in api.LIVE_PRESETS}
    assert set(live) == {"eps_indi_b", "r_dra"}
    for tid, t in live.items():
        assert (t["ra"], t["dec"]) == (CATALOG[tid]["preset_ra"], CATALOG[tid]["preset_dec"]), "same position as the stored-evidence preset"
        assert t["live"] is True and "live" in t["why"]
        assert t["detector"].startswith("SPHEREx-D")


def test_a_live_preset_is_not_offered_when_the_stored_one_is_available():
    stored = [{"id": "eps_indi_b"}, {"id": "r_dra"}]
    assert api._live_presets(stored) == []
    assert [t["id"] for t in api._live_presets([{"id": "r_dra"}])] == ["eps_indi_b"]


def test_nothing_is_baked_for_the_live_presets():
    deploy = json.loads((Path(api.__file__).parents[2] / "deploy" / "cutouts_manifest.json").read_text())
    text = json.dumps(deploy).lower()
    assert "eps_ind" not in text and "r_dra" not in text and "draconis" not in text
