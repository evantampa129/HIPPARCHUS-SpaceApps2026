""""Can you fool HIPPARCHUS?": the stored answers at all six slider positions, for both pairs, and the recomputation when the cutouts are here."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import make_fool_us  # noqa: E402

OUT = ROOT / "frontend" / "public" / "foolus"
DATA = json.loads((OUT / "data.json").read_text())


def words(key):
    return [a["word"] for a in next(p for p in DATA["pairs"] if p["key"] == key)["answers"]]


def test_six_positions_for_both_pairs():
    assert DATA["times"] == [0.5, 1.0, 1.5, 2.0, 2.5, 3.0]
    assert DATA["label"] == "SIMULATED CHANGE on a real image"
    assert words("comparable") == ["Likely changed", "No clear change", "Not confirmed", "Likely changed", "Likely changed", "Likely changed"]
    assert words("refused") == ["We can't tell"] * 6
    for p in DATA["pairs"]:
        for name in [f"{p['key']}_a.png", *(f"{p['key']}_b{i}.png" for i in range(6))]:
            assert (OUT / name).read_bytes().startswith(b"\x89PNG"), name


def test_the_answers_come_from_the_frozen_method():
    if not (ROOT / "data" / "cache").is_dir():
        pytest.skip("the stored cutouts are not here")
    try:
        data, _ = make_fool_us.build()
    except KeyError:
        pytest.skip("the stored cutouts of RW Aurigae are not here")
    assert data == DATA


def test_nothing_simulated_is_in_the_evidence():
    for path in (ROOT / "submission").rglob("*.json"):
        assert "SIMULATED CHANGE on a real image" not in path.read_text(errors="replace"), path
