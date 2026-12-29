"""Every dot of "The big picture" comes from the stored evidence. Written mostly by an AI coding assistant (Anthropic Claude)."""
import csv
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("make_bigpicture", ROOT / "backend" / "scripts" / "make_bigpicture.py")
make_bigpicture = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(make_bigpicture)
DATA = json.loads((ROOT / "frontend" / "public" / "bigpicture" / "data.json").read_text())
BASE = json.loads((ROOT / "submission" / "evidence" / "naive_baseline.json").read_text())


def test_the_shipped_dots_are_what_the_rule_gives_on_the_stored_evidence():
    assert make_bigpicture.build() == DATA


def test_the_totals_are_those_of_the_published_evidence():
    assert DATA["total"] == BASE["totals"]["pairs"]
    assert DATA["counts"]["kept"] == BASE["totals"]["admitted_by_rule"]
    assert DATA["total"] - DATA["counts"]["kept"] == BASE["totals"]["refused_by_rule"] == sum(v for k, v in DATA["counts"].items() if k != "kept")
    for s in DATA["stars"]:
        rule = BASE["targets"][s["id"]]["rule"]
        assert len(s["pairs"]) == rule["pairs"]
        assert sum(p[2] == 0 for p in s["pairs"]) == rule["pairs"] - rule["refused"]


def test_the_refused_dots_are_the_refused_pairs_of_the_evidence_table():
    rows = list(csv.DictReader((ROOT / "submission" / "evidence" / "refused_pairs.csv").open()))
    listed = {(r["target"], r["obs_id_a"], r["obs_id_b"]): r["reason_codes"].split(";") for r in rows}
    seen = set()
    for s in DATA["stars"]:
        for i, j, c in s["pairs"]:
            if c:
                key = (s["id"], s["epochs"][i][0], s["epochs"][j][0])
                codes = listed[key]
                seen.add(key)
                name = DATA["causes"][c]
                if name == "wavelength":
                    assert "wavelength_mismatch" in codes
                if name == "flagged":
                    assert "flagged_pixels" in codes and "wavelength_mismatch" not in codes
                if name == "saturation":
                    assert "flagged_pixels" in codes
    assert seen == set(listed)


def test_every_dot_has_its_two_pictures():
    for s in DATA["stars"]:
        for obs_id, *_ in s["epochs"]:
            assert (ROOT / "frontend" / "public" / "bigpicture" / f"{obs_id}_{s['id']}.png").read_bytes().startswith(b"\x89PNG")
