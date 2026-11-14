"""D3: the Planet X sensitivity map is SIMULATED, equals the stored shift-and-stack run, and states what it does not claim."""
import json
from pathlib import Path

from public_docs import readme_and_details

ROOT = Path(__file__).resolve().parents[2]
MAP = json.loads((ROOT / "submission" / "evidence" / "planetx_sensitivity_map.json").read_text())
SRC = json.loads((ROOT / "submission" / "evidence" / "shift_stack_real.json").read_text())


def test_everything_is_labelled_simulated_and_the_limits_are_stated():
    assert MAP["label"] == "SIMULATED" and "SIMULATED" in MAP["label_note"]
    text = " ".join(MAP["does_not_claim"])
    for must in ("magnitude", "detection", "false-alarm", "one star field", "not found Planet X"):
        assert must.lower() in text.lower() or must.replace("-", " ") in text.lower(), must
    assert "SIMULATED" in MAP["what_it_is"]


def test_the_map_equals_the_stored_run_cell_by_cell():
    from hashlib import sha256
    assert MAP["source"]["sha256"] == sha256((ROOT / "submission/evidence/shift_stack_real.json").read_bytes()).hexdigest()
    for s in ("U1", "U2"):
        for sp, row in MAP["sets"][s]["recovered_fraction_by_speed"].items():
            by = SRC["sets"][s]["recovery_by_speed_px_per_day"][sp]["by_flux"]
            assert row == [by[f"{f:g}"]["fraction"] for f in MAP["sets"][s]["flux_levels"]]


def test_the_blind_spot_numbers_come_from_the_stored_geometry():
    b, g = MAP["blind_spots"], SRC["pair_check_gate"]
    assert b["days_to_cross_cutout_at_0.6_to_1.4_px_per_day"] == g["days_to_cross_cutout_at_those_rates"] == [20.7, 48.3]
    assert b["accepted_pair_baselines_days"] == [min(g["pair_baselines_days"]), max(g["pair_baselines_days"])] == [181.6, 371.2]
    assert b["cutout_size_px"] == 29


def test_the_figure_the_app_and_the_readme_use_exist():
    for rel in ("report/figures/planetx_sensitivity_map.png", "docs/img/planetx_sensitivity_map.webp", "frontend/src/assets/planetx_sensitivity_map.webp"):
        assert (ROOT / rel).stat().st_size > 10_000, rel
    assert "planetx_sensitivity_map.webp" in readme_and_details()
