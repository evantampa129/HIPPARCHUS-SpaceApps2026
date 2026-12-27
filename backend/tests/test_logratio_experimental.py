"""EXPERIMENTAL log-ratio floor score: antisymmetry, the S/N gate, the RW Aur headline pair and the control check."""
import json
import math
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from hipparchus import logratio_experimental as lr

EVIDENCE = Path(__file__).resolve().parents[2] / "submission" / "evidence"
flux = st.floats(min_value=1e-3, max_value=1e6)
rel = st.floats(min_value=1e-4, max_value=0.19)      # relative errors: S/N above 5
floors = st.floats(min_value=0.0, max_value=0.5)


@given(flux, rel, flux, rel, floors)
def test_swapping_the_photos_flips_the_sign_and_keeps_the_size(fa, ra, fb, rb, f):
    forward, back = lr.score(fa, fa * ra, fb, fb * rb, f), lr.score(fb, fb * rb, fa, fa * ra, f)
    assert forward is not None and back == -forward


def test_no_score_unless_both_photos_reach_the_minimum_snr():
    assert lr.score(100.0, 1.0, 4.9, 1.0, 0.02) is None and lr.score(4.9, 1.0, 100.0, 1.0, 0.02) is None
    assert lr.score(100.0, 1.0, 5.0, 1.0, 0.02) is not None
    assert lr.score(-10.0, 1.0, 100.0, 1.0, 0.02) is None and lr.score(10.0, 0.0, 100.0, 1.0, 0.02) is None


def test_rw_aur_headline_pair_with_the_conservative_floor():
    run = json.loads((EVIDENCE / "rw_aur_spherex-d1.json").read_text())
    floor = json.loads((EVIDENCE / "calibration_floor.json").read_text())
    head = max(run["comparisons"], key=lambda c: abs(c["significance"]))
    s = lr.pair_scores(head, floor)
    assert round(floor["upper_95"], 4) == 0.1003
    assert math.isclose(s["conservative"], 9.35, abs_tol=0.01)


def test_the_control_uses_its_own_error_with_the_floor_and_needs_snr():
    # a 5 % move is inside sqrt(4 %^2 + 4 %^2 + 2.34 %^2) but outside the bare 2.34 % floor
    assert lr.control_check(100.0, 4.0, 105.0, 4.0, 0.0234) == "consistent"
    assert lr.control_check(100.0, 0.1, 105.0, 0.1, 0.0234) == "differs"
    assert lr.control_check(4.0, 1.0, 4.0, 1.0, 0.0234) == "not_checkable"


def test_changed_needs_a_pair_above_the_cautious_floor_with_a_consistent_control():
    s = {"central": 9.0, "conservative": 6.0, "control": "consistent"}
    assert lr.verdict([s]) == "changed"
    assert lr.verdict([{**s, "control": "not_checkable"}]) == "likely"
    assert lr.verdict([{**s, "conservative": 4.0}]) == "likely"
    assert lr.verdict([{**s, "central": 4.0, "conservative": 1.0}]) == "notsig"
    assert lr.verdict([{"central": None, "conservative": None, "control": "consistent"}]) == "refused"
