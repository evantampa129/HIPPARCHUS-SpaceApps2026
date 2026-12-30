"""The "Make a false discovery" exercise says only what the stored evidence says. Written mostly by an AI coding assistant (Anthropic Claude)."""
import importlib.util
import json
import re
from pathlib import Path

from hipparchus import pair_check

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("make_fooled", ROOT / "backend" / "scripts" / "make_fooled.py")
make_fooled = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(make_fooled)
DATA = json.loads((ROOT / "frontend" / "public" / "fooled" / "data.json").read_text())
PAGE = (ROOT / "frontend" / "src" / "Fooled.tsx").read_text()


def test_the_shipped_numbers_are_the_stored_evidence():
    # RULE CHANGE (owner, student journey): data.json also carries the five journey pairs; both parts must still equal what the evidence gives.
    assert {**make_fooled.pairs(), "journey": make_fooled.journey()} == DATA


def test_the_refused_pair_is_refused_and_the_passing_pair_is_a_published_comparison():
    assert DATA["refused"]["reason"] == "wavelength_mismatch" and DATA["refused"]["minutes_apart"] < 24 * 60 * pair_check.SAME_VISIT_DAYS
    ev = json.loads((ROOT / "submission" / "evidence" / "rw_aur_spherex-d1.json").read_text())
    assert (DATA["passing"]["a"], DATA["passing"]["b"]) in {(c["a"], c["b"]) for c in ev["comparisons"]}


def test_the_count_shown_is_143_of_153_and_the_page_does_not_call_the_refused_changes_false():
    assert (DATA["counts"]["naive_changes"], DATA["counts"]["clean_pairs"]) == (143, 153)
    assert DATA["counts"]["naive_changes_in_refused_pairs"] + DATA["counts"]["naive_changes_in_comparison_pairs"] == DATA["counts"]["naive_changes"]
    assert not re.search(r"\b(false (change|alarm|positive)s?|fake|artefacts?|artifacts?)\b", PAGE, re.I)
    # RULE CHANGE (owner, student journey): the page's words live in journeyText.ts, and the sentence says "We can't tell" (the answer the student sees)
    # where it said "Refused". The page must still say both.
    words = PAGE + (ROOT / "frontend" / "src" / "journeyText.ts").read_text().replace("\\'", "'")
    assert "not confirmed" in words and "We can't tell does not mean the star stayed the same" in words
    assert "w.why.notSame" in PAGE


def test_the_five_pictures_are_shipped():
    for name in ("refused_a", "refused_b", "refused_diff", "passing_a", "passing_b"):
        assert (ROOT / "frontend" / "public" / "fooled" / f"{name}.png").read_bytes().startswith(b"\x89PNG")


# ---------------------------------------------------------------- the five pairs of the student journey: one test per correct answer
EV = {s: json.loads((ROOT / "submission" / "evidence" / f"{s}_spherex-{d}.json").read_text()) for s, d in (("rw_aur", "d1"), ("wise0855", "d6"), ("barnard", "d6"))}
ROWS = {r["key"]: r for r in DATA["journey"]}


def _verdict(row):
    by_id = {e["obs_id"]: e for e in EV[row["star"]]["epochs"]}
    return pair_check.check_pair(by_id[row["a"]], by_id[row["b"]]), by_id[row["a"]], by_id[row["b"]]


def _comparison(row):
    return next(c for c in EV[row["star"]]["comparisons"] if (c["a"], c["b"]) == (row["a"], row["b"]))


def test_five_pairs_the_trap_first_and_every_answer_correct_at_least_once():
    assert [r["key"] for r in DATA["journey"]] == ["trap", "noise", "change", "saturated", "flagged"]
    assert {r["answer"] for r in DATA["journey"]} == {"changed", "no_change", "cant_tell"}
    assert {r["badge"] for r in DATA["journey"]} == {"trust", "unsure", "distrust"}
    assert all(r["badge"] == make_fooled.BADGE[r["answer"]] for r in DATA["journey"])


def test_answer_1_the_trap_is_refused_for_the_wavelength_though_subtraction_shows_a_change():
    v, *_ = _verdict(ROWS["trap"])
    assert (v["kind"], v["codes"], ROWS["trap"]["answer"]) == ("refused", ["wavelength_mismatch"], "cant_tell")
    assert ROWS["trap"]["percent"] == DATA["refused"]["percent"] >= 10


# RULE CHANGE: the pair must show the star in both pictures (S/N >= 3, the app's own rule for saying "no change"); the old pair had S/N 1.0.
def test_answer_2_a_fair_pair_with_no_change_although_one_picture_reads_brighter():
    v, *_ = _verdict(ROWS["noise"])
    c = _comparison(ROWS["noise"])
    assert v["kind"] == "comparison" and c["changed"] is False and ROWS["noise"]["answer"] == "no_change"
    assert round(max(c["flux_ratio"], 1 / c["flux_ratio"]), 1) == ROWS["noise"]["times"] > 1
    assert min(c[k]["flux"] / c[k]["flux_err"] for k in ("flux_a", "flux_b")) >= 3 and abs(c["significance"]) < 3


def test_answer_3_rw_aurigae_likely_changed_not_confirmed():
    v, *_ = _verdict(ROWS["change"])
    assert v["kind"] == "comparison" and _comparison(ROWS["change"])["changed"] is True and ROWS["change"]["answer"] == "changed"
    assert ROWS["change"]["badge"] == "unsure"
    # the app's own state for this star (with the calibration floor) is "likely", never "changed"
    case = next(c for c in json.loads((ROOT / "frontend" / "src" / "homeCases.json").read_text())["cases"] if c["id"] == "rw_aur")
    assert case["kind"] == "likely"


def test_answer_4_a_saturated_star_cannot_be_compared():
    v, a, b = _verdict(ROWS["saturated"])
    assert v["kind"] == "refused" and make_fooled._saturated(a) and make_fooled._saturated(b) and ROWS["saturated"]["answer"] == "cant_tell"


def test_answer_5_flagged_pixels_without_saturation():
    v, a, b = _verdict(ROWS["flagged"])
    assert (v["kind"], v["codes"]) == ("refused", ["flagged_pixels"])
    assert not make_fooled._saturated(a) and not make_fooled._saturated(b) and ROWS["flagged"]["answer"] == "cant_tell"


def test_every_journey_picture_is_shipped():
    for r in DATA["journey"]:
        for side in "ab":
            assert (ROOT / "frontend" / "public" / "fooled" / f"{r['img']}_{side}.png").read_bytes().startswith(b"\x89PNG")
