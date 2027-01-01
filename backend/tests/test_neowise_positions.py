"""The WISE position check: stored result, the criterion it copies, and the selection rules."""

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("neowise_positions", ROOT / "backend" / "scripts" / "neowise_positions.py")
nw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nw)


def row(mjd, ra, dec, **over):
    base = {"ra": str(ra), "dec": str(dec), "sigra": "0.3", "sigdec": "0.3", "mjd": str(mjd), "w2mpro": "14.0", "cc_flags": "0000",
            "moon_masked": "00", "nb": "1", "qual_frame": "10", "saa_sep": "20"}
    return {**base, **{k: str(v) for k, v in over.items()}}


def test_constants_copy_the_criterion():
    text = (nw.OUT / "PREREGISTRATION.txt").read_text(encoding="utf-8")
    for part in ("133.780984", "-7.243932", "57633.39", "-8123.7", "673.2", "439.0", "within 3 arcsec", "at least 8 counted visits",
                 "at least 3 detections", "shifted 30 arcsec", "10 percent", "w1mpro < 8.0", "w2mpro < 7.0", "within 8 arcsec"):
        assert part in text
    assert (nw.MATCH_ARCSEC, nw.MIN_VISITS, nw.MIN_PER_VISIT, nw.CONTROL_SHIFT_ARCSEC, nw.CONTROL_MAX_FRACTION) == (3.0, 8, 3, 30.0, 0.10)


@pytest.mark.parametrize("over", [{"qual_frame": 0}, {"saa_sep": -1}, {"cc_flags": "0D00"}, {"moon_masked": "01"}, {"nb": 2}, {"w2mpro": ""}])
def test_each_quality_cut_rejects(over):
    assert nw.clean(row(57000, 133.78, -7.24))
    assert not nw.clean(row(57000, 133.78, -7.24, **over))


def test_w1_flags_do_not_reject_a_w2_position():
    assert nw.clean(row(57000, 133.78, -7.24, cc_flags="D000", moon_masked="10"))


def test_matching_follows_the_track_and_the_shift():
    mjd = np.array([57000.0, 59000.0])
    ra, dec = nw.predicted(mjd)
    rows = [row(m, a, d) for m, a, d in zip(mjd, ra, dec)]
    assert len(nw.matches(rows)) == 2
    assert nw.matches(rows, 30.0, 0.0) == []
    assert nw.matches([row(59000.0, ra[0], dec[0])]) == []


def test_a_visit_needs_three_detections():
    rows = [row(57000 + i * 0.1, 133.78, -7.24) for i in range(3)] + [row(57200, 133.78, -7.24), row(57200.1, 133.78, -7.24)]
    out = nw.visits(rows)
    assert [v["n"] for v in out] == [3]
    assert out[0]["sx_px"] == pytest.approx(0.3 / 3 ** 0.5)


def test_saturated_or_blended_star_is_not_usable():
    bright = {"ra": "269.45", "dec": "4.72", "w1mpro": "4.4", "w2mpro": "3.7"}
    assert nw.barnard_check([bright])["saturated"]
    faint = {**bright, "w1mpro": "9.0", "w2mpro": "9.0"}
    assert nw.barnard_check([faint])["usable"]
    neighbour = {"ra": "269.451", "dec": "4.72", "w1mpro": "12.0", "w2mpro": "12.0"}
    assert nw.barnard_check([faint, neighbour])["blended"]


def test_stored_rows_give_the_stored_result():
    stored = json.loads((nw.OUT / "result.json").read_text(encoding="utf-8"))
    again = nw.evaluate(nw.read("allwise_barnard.csv"), nw.read("neowise_wise0855.csv"))
    assert again["verdict"] == stored["verdict"] == "pass"
    for key in ("detections_on_track", "control_detections", "counted_visits", "rows_after_quality_cuts"):
        assert again[key] == stored[key]
    for key in ("mu_E_arcsec_yr", "mu_N_arcsec_yr", "mu_E_err", "mu_N_err"):
        assert again["fit"][key] == pytest.approx(stored["fit"][key], rel=1e-6)
