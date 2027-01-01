"""The shift-and-stack summary route reads the frozen study and states the false-alarm rates on the real stored cutouts, labelled EXPERIMENTAL and SIMULATED."""
import json

from fastapi.testclient import TestClient

from hipparchus import api
from hipparchus.shift_stack_summary import summarize

EVIDENCE = api.SHIFT_STACK_EVIDENCE


def test_route_returns_the_labelled_summary():
    r = TestClient(api.app).get("/shift_stack_summary")
    assert r.status_code == 200
    j = r.json()
    assert j["label"] == "EXPERIMENTAL" and j["movers"] == "SIMULATED" and j["threshold_snr"] == 6.0
    assert [s["id"] for s in j["sets"]] == ["G", "U1", "U2"]


def test_false_alarm_numbers_equal_the_stored_file():
    ev = json.loads(EVIDENCE.read_text())
    out = summarize(ev)
    for s in out["sets"]:
        stored = ev["sets"][s["id"]]["false_positive_controls"]
        for name, key in (("real_no_injection", "real"), ("noise_only", "noise"), ("time_shuffled", "shuffled")):
            if stored.get(key) is None:
                assert s[name] is None
            else:
                hits, ci = stored[key]["false_positives"]["6.0"]
                assert s[name]["false_alarms"] == hits and s[name]["n_searches"] == stored[key]["n_searches"] and s[name]["ci95"] == ci


def test_real_frames_without_an_injection_do_raise_false_alarms():
    # The panel's headline depends on this: if the stored study stopped showing it, the headline would be wrong.
    out = summarize(json.loads(EVIDENCE.read_text()))
    assert any(s["real_no_injection"] and s["real_no_injection"]["false_alarms"] > 0 for s in out["sets"])


def test_route_is_a_404_without_the_stored_study(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "SHIFT_STACK_EVIDENCE", tmp_path / "missing.json")
    assert TestClient(api.app).get("/shift_stack_summary").status_code == 404
