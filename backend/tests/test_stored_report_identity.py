"""A report of a preset target names it and says "stored result" only for stored data; every report carries both published floors and the EXPERIMENTAL 3.1%."""
import json
from pathlib import Path

import pytest

from hipparchus import api, floor_text, minireport, minireport_tex

EVIDENCE = Path(__file__).resolve().parents[2] / "submission" / "evidence"
PRESETS = {t["id"]: t for t in api.TARGETS + api.LIVE_PRESETS}


def _pub(t, **extra):
    return {"ra": t["ra"], "dec": t["dec"], "detector": t["detector"], "failed_downloads": [], **extra}


@pytest.mark.parametrize("tid", ["rw_aur", "barnard", "wise0855"])
def test_a_stored_preset_is_named_and_called_stored(tid, monkeypatch):
    monkeypatch.setattr(api, "_stored_preset", lambda *a: True)
    t = PRESETS[tid]
    out = api._report_identity({"archive_status": "cached"}, _pub(t))
    assert out["target_evidence"] == {"name": t["name"]}
    assert out["target"] == {"name": t["name"], "ra": t["ra"], "dec": t["dec"], "why": f"Stored result of the preset target {t['name']}."}


def test_a_live_run_of_a_preset_is_named_but_not_called_stored(monkeypatch):
    monkeypatch.setattr(api, "_stored_preset", lambda *a: True)
    out = api._report_identity({"archive_status": "live"}, _pub(PRESETS["r_dra"]))
    assert "target_evidence" not in out and out["target"]["why"].startswith("Live analysis of the preset target R Draconis")


def test_any_other_position_is_left_as_it_is():
    pub = {"ra": 10.0, "dec": 10.0, "detector": "SPHEREx-D1"}
    assert api._report_identity({"archive_status": "cached"}, pub) == pub


@pytest.mark.parametrize("case, strongest", [("rw_aur", ("25.7", "6.1")), ("barnard", None), ("wise0855", ("1.9", "1.9"))])
def test_every_stored_case_shows_both_floors_in_html_and_latex(case, strongest):
    from hipparchus.bundle import CASES
    ev = json.loads((EVIDENCE / CASES[case]["evidence"]).read_text())
    sentence = floor_text.pair_sentence(ev["comparisons"])
    assert "2.3% central and 10.0% conservative" in sentence
    if strongest:
        assert f"{strongest[0]}σ with the central floor and {strongest[1]}σ with the conservative floor" in sentence
    else:
        assert "No valid pair" in sentence
    html_report = minireport.render_html(case)
    tex = minireport_tex.render_tex(case)
    for text in (html_report, tex):
        assert "3.1" in text and "3.0 to 3.3" in text and "EXPERIMENTAL" in text
        assert "re-centroiding" not in text
    assert "stored result" in tex.lower() and "position chosen by the user" not in tex
