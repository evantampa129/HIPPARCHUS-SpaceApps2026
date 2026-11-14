"""A flux ratio measured below S/N 5 is kept as raw data and flagged, never printed as a measurement."""
import json
from pathlib import Path

from hipparchus import calibration_floor, minireport, minireport_tex

ROOT = Path(__file__).resolve().parents[2]
WISE = json.loads((ROOT / "submission/evidence/wise0855_spherex-d6.json").read_text())


def _low(p):
    return any(s is not None and abs(s) < calibration_floor.RATIO_MIN_SNR for s in (p["snr_a"], p["snr_b"]))


def test_annotate_keeps_the_raw_ratio_and_flags_it():
    pairs = minireport.annotated_pairs(WISE["comparisons"])
    assert any(_low(p) for p in pairs)
    for raw, p in zip(WISE["comparisons"], pairs):
        assert p["flux_ratio"] == raw["flux_ratio"] and p["flux_ratio_valid"] is (not _low(p))


def test_the_html_and_latex_reports_print_n_a_for_noise_dominated_ratios():
    html = minireport.render_html("wise0855")
    assert calibration_floor.RATIO_NA.replace("<", "&lt;") in html
    tex = minireport_tex.render_tex("wise0855")
    assert "n/a: S/N below 5" in tex
    low = [p for p in minireport.annotated_pairs(WISE["comparisons"]) if _low(p)]
    for p in low:
        assert f"<td>{p['flux_ratio']}</td>" not in html
