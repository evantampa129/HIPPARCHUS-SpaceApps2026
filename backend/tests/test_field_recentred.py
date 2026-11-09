"""Offline tests for scripts/diagnose_field_recentred.py (synthetic data; the real-data run needs the benchmark cache)."""

import sys
from pathlib import Path

import numpy as np
import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import diagnose_field_recentred as D


# A synthetic Gaussian star on a blank image, with an empty mask and optional noise.
def star(shape=(40, 40), cx=20.0, cy=20.0, amp=1000.0, sig=1.2, noise=0.0, seed=0):
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    img = amp * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * sig ** 2))
    img = img + np.random.default_rng(seed).normal(0, noise, shape) if noise else img
    return img, np.zeros(shape, bool)


def test_recentre_finds_star_offset_2p6_px():
    img, bad = star(cx=22.6, cy=20.0)
    r = D.recentre(img, bad, 20.0, 20.0)
    assert r["converged"]
    assert abs(r["x"] - 22.6) < 0.15 and abs(r["y"] - 20.0) < 0.15
    assert abs(r["offset_px"] - 2.6) < 0.15


def test_old_box_cannot_reach_but_new_box_does():
    # A star 4 px away is outside what a +-3 px box can centre on; +-5 px gets close.
    img, bad = star(cx=24.0, cy=20.0)
    old = D.centroid(img, bad, 20.0, 20.0, half=3)[0]
    new = D.recentre(img, bad, 20.0, 20.0)["x"]
    assert abs(new - 24.0) < abs(old - 24.0)


def test_recentre_not_converged_when_star_beyond_box():
    img, bad = star(cx=27.0, cy=20.0)
    assert not D.recentre(img, bad, 20.0, 20.0)["converged"]


def test_sign_test_known_values():
    assert D.sign_test_p(11, 14) == pytest.approx(0.0286865, abs=1e-6)
    assert D.sign_test_p(7, 14) == pytest.approx(0.6047, abs=1e-3)
    assert D.sign_test_p(14, 14, "two-sided") == pytest.approx(2 * 0.5 ** 14)
    assert np.isnan(D.sign_test_p(0, 0))


# One per-position result row, with the z value before and after recentring.
def _row(star, x, y, zf, zr, snr=10.0, off=1.0, nb=False):
    return {"star": star, "x": x, "y": y, "z_fixed": zf, "z_recentred": zr, "snr_a": snr,
            "offset_px": off, "converged": True, "neighbour": nb}


def test_unique_position_aggregation_collapses_repeats():
    rows = [_row("s", 1.0, 2.0, 6.0, 1.0)] * 5 + [_row("s", 3.0, 2.0, -2.0, 0.5)] * 2
    pos = D.summarise(rows)
    assert len(pos) == 2
    p = next(q for q in pos if q["x"] == 1.0)
    assert p["n_pairs"] == 5 and p["median_abs_z_fixed"] == 6.0 and p["median_abs_z_recentred"] == 1.0


def test_evaluate_supported_on_constructed_data():
    rows = []
    for i in range(12):
        bright = i >= 6
        # offset rises with fixed |z| inside each stratum; re-centring always lowers |z|
        rows.append(_row("s", float(i), 0.0, 2.0 + i % 6, 0.8, snr=100.0 if bright else 8.0, off=0.5 + (i % 6) * 0.4))
    r = D.evaluate(D.summarise(rows))
    assert r["verdict"] == "SUPPORTED", r


def test_evaluate_not_supported_when_recentring_does_not_help():
    rows = [_row("s", float(i), 0.0, 3.0, 3.5 + 0.1 * i, snr=100.0 if i >= 6 else 8.0, off=float(i % 6)) for i in range(12)]
    assert D.evaluate(D.summarise(rows))["verdict"] == "NOT SUPPORTED"


def test_evaluate_inconclusive_when_too_few_positions():
    rows = [_row("s", float(i), 0.0, 5.0, 1.0, snr=float(i + 1)) for i in range(4)]
    assert D.evaluate(D.summarise(rows))["verdict"] == "INCONCLUSIVE"


def test_neighbour_detection():
    a, bad = star(cx=15.0, cy=20.0)
    b, _ = star(cx=19.0, cy=20.0)
    var = np.ones_like(a)
    assert D.has_neighbour(a + b, var, bad, 15.0, 20.0)
    assert not D.has_neighbour(a, var, bad, 15.0, 20.0)


def test_neighbour_affected_flag_in_summary():
    rows = [_row("s", 1.0, 1.0, 3.0, 1.0, nb=True)] * 3 + [_row("s", 2.0, 1.0, 3.0, 1.0)]
    pos = {p["x"]: p for p in D.summarise(rows)}
    assert pos[1.0]["neighbour_affected"] and not pos[2.0]["neighbour_affected"]


def test_real_output_matches_registered_rule():
    out = D.OUT
    if not out.exists():
        pytest.skip("field_recentred.json not generated (run scripts/diagnose_field_recentred.py with the benchmark cache)")
    import json
    d = json.loads(out.read_text())
    assert d["label"] == "MEASURED on real SPHEREx D1 cutouts; post hoc"
    assert d["n_positions"] == len(d["positions"])
    assert d["results"]["verdict"] in {"SUPPORTED", "NOT SUPPORTED", "INCONCLUSIVE"}
