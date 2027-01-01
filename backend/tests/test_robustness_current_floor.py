"""NF-01: the robustness panel shows the CURRENT floors; the retired 12.5% field-star floor is history only."""
import json
import re
from pathlib import Path

from fastapi.testclient import TestClient

from hipparchus import api

ROOT = Path(__file__).resolve().parents[2]
# Folder with the stored evidence files.
EV = ROOT / "submission" / "evidence"
# The stability run that uses the current floors.
CUR = json.loads((EV / "robustness_current_floor.json").read_text())
# The earlier stability run, which must stay untouched.
FROZEN = json.loads((EV / "robustness.json").read_text())
# The stored calibration floor.
FLOOR = json.loads((EV / "calibration_floor.json").read_text())


def test_new_file_uses_the_current_floors_and_the_frozen_file_is_untouched():
    assert CUR["floors"]["central"] == FLOOR["floor"] and CUR["floors"]["conservative"] == FLOOR["upper_95"]
    assert round(100 * CUR["floors"]["central"], 1) == 2.3 and round(100 * CUR["floors"]["conservative"], 1) == 10.0
    assert abs(FROZEN["targets"]["rw_aur"]["systematic_floor"] - 0.12517501805145284) < 1e-12  # frozen: still the retired value
    assert "systematic_floor" not in CUR["targets"]["rw_aur"]
    assert "historical_note" in CUR and "retired" in CUR["historical_note"]


def test_same_verdicts_and_same_settings_grid_as_the_frozen_run():
    for tid in ("rw_aur", "wise0855"):
        assert [c["verdict"] for c in CUR["targets"][tid]["claims"]] == [c["verdict"] for c in FROZEN["targets"][tid]["claims"]]
        assert CUR["targets"][tid]["stability"] == FROZEN["targets"][tid]["stability"]
    assert [c["n_holding"] for c in CUR["targets"]["rw_aur"]["claims"]] == [25, 19]
    for c in CUR["targets"]["rw_aur"]["claims"]:
        assert set(c["with_current_floors"]) == {"central", "conservative"}


def test_the_robustness_route_serves_the_current_floors_not_the_retired_one():
    r = TestClient(api.app).get("/robustness/rw_aur").json()
    assert {k: r["floors"][k] for k in ("central", "conservative")} == {k: CUR["floors"][k] for k in ("central", "conservative")} and "systematic_floor" not in r
    assert "0.125" not in json.dumps(r) and "12.5" not in json.dumps(r)


def test_no_app_or_judge_mode_text_shows_12_5_percent_as_a_current_value():
    """Every 12.5% in the app source and in Judge Mode sits in a sentence that calls it retired or historical."""
    for f in ("frontend/src/App.tsx", "docs/index.html", "frontend/src/homeCases.json"):
        text = re.sub(r"<[^>]+>", " ", (ROOT / f).read_text())
        for m in re.finditer(r"12\.5\s?%", text):
            around = text[max(0, m.start() - 260): m.end() + 260].lower()
            assert "retired" in around or "historical" in around, (f, around)
    panel = (ROOT / "frontend" / "src" / "App.tsx").read_text()
    assert "stability-floors" in panel and "systematic_floor" not in panel
