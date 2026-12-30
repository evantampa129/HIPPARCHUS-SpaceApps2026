"""The "Make a false discovery" exercise says only what the stored evidence says. Written mostly by an AI coding assistant (Anthropic Claude)."""
import base64
import importlib.util
import io
import itertools
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image

from hipparchus import calibration_floor, display_verdict, pair_check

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


def test_the_first_pictures_are_shipped():
    for name in ("refused_a", "refused_b", "refused_diff", "passing_a", "passing_b"):
        assert (ROOT / "frontend" / "public" / "fooled" / f"{name}.png").read_bytes().startswith(b"\x89PNG")


# ---------------------------------------------------------------- the four pairs of the student journey: the answers come from the evidence
EV = {s: json.loads((ROOT / "submission" / "evidence" / f"{s}_spherex-{d}.json").read_text()) for s, d in (("rw_aur", "d1"), ("wise0855", "d6"), ("barnard", "d6"))}
ROWS = {r["key"]: r for r in DATA["journey"]}
SHOWN = ROOT / "frontend" / "public" / "fooled"


def _verdict(row):
    by_id = {e["obs_id"]: e for e in EV[row["star"]]["epochs"]}
    return pair_check.check_pair(by_id[row["a"]], by_id[row["b"]]), by_id[row["a"]], by_id[row["b"]]


def _comparison(row):
    return json.loads(json.dumps(next(c for c in EV[row["star"]]["comparisons"] if (c["a"], c["b"]) == (row["a"], row["b"]))))


# RULE CHANGE (owner): every star must be seen clearly by eye, so the WISE 0855 pairs (no clear change, broken pixels) were replaced; four pairs, not five.
def test_four_pairs_the_trap_first_and_every_answer_correct_at_least_once():
    assert [r["key"] for r in DATA["journey"]] == ["trap", "steady", "change", "saturated"]
    assert {r["answer"] for r in DATA["journey"]} == {"changed", "no_change", "cant_tell"}
    assert {r["badge"] for r in DATA["journey"]} == {"trust", "unsure", "distrust"}
    assert all(r["badge"] == make_fooled.BADGE[r["answer"]] for r in DATA["journey"])


def test_answer_1_the_trap_is_refused_for_the_wavelength_though_subtraction_shows_a_change():
    v, *_ = _verdict(ROWS["trap"])
    assert (v["kind"], v["codes"], ROWS["trap"]["answer"]) == ("refused", ["wavelength_mismatch"], "cant_tell")
    assert ROWS["trap"]["percent"] == DATA["refused"]["percent"] >= 10
    assert (ROWS["trap"]["date_a"], ROWS["trap"]["minutes_apart"]) == (ROWS["trap"]["date_b"], 2) and ROWS["trap"]["time_a"] != ROWS["trap"]["time_b"]


# RULE CHANGE: the answer is the app's own state with the calibration floor (compare, floor, chip word); without the floor the stored comparison says "changed".
def test_answer_2_a_fair_pair_that_the_frozen_method_reads_as_no_clear_change():
    v, *_ = _verdict(ROWS["steady"])
    c = _comparison(ROWS["steady"])
    calibration_floor.annotate(c, calibration_floor.load())
    assert v["kind"] == "comparison" and display_verdict.chip_word([c]) == "No clear change" and ROWS["steady"]["answer"] == "no_change"
    assert round(100 * abs(c["flux_ratio"] - 1)) == ROWS["steady"]["percent"]
    assert min(c[k]["flux"] / c[k]["flux_err"] for k in ("flux_a", "flux_b")) >= 3
    stored = json.loads((ROOT / "frontend" / "public" / "foolus" / "data.json").read_text())["pairs"][0]
    assert (stored["a"], stored["b"]) == (ROWS["steady"]["a"], ROWS["steady"]["b"]) and stored["answers"][1]["word"] == "No clear change"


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


# Why there is no broken-pixel pair: of the stored evidence, only WISE 0855, too faint to see, has a pair refused for flagged pixels alone.
def test_no_pair_of_a_bright_star_is_refused_for_broken_pixels_alone():
    for star in ("rw_aur", "barnard"):
        for a, b in itertools.combinations(EV[star]["epochs"], 2):
            v = pair_check.check_pair(a, b)
            if v["kind"] == "refused" and v["codes"] == ["flagged_pixels"]:
                assert make_fooled._saturated(a) or make_fooled._saturated(b), (a["obs_id"], b["obs_id"])


def test_every_journey_picture_is_shipped_with_and_without_the_red_marks():
    for r in DATA["journey"]:
        for name in (f"{r['img']}_{side}{mark}.png" for side in "ab" for mark in ("", "_marked")):
            assert (SHOWN / name).read_bytes().startswith(b"\x89PNG"), name


def test_the_red_marks_are_only_on_the_marked_copies():
    red = lambda name: int((np.asarray(Image.open(SHOWN / name).convert("RGB")) == make_fooled.IGNORED_RGB).all(axis=2).sum())
    for r in DATA["journey"]:
        for side in "ab":
            assert red(f"{r['img']}_{side}.png") == 0
    assert red("saturated_a_marked.png") > 0 and red("saturated_b_marked.png") > 0


def _star_height(png) -> float:
    """Brightness-weighted row of the star in a shipped north-up picture (row 0 is the north edge); the circle's colour is not grey and is left out."""
    rgb = np.asarray(Image.open(png).convert("RGB"), dtype=float)
    grey = np.where((rgb[..., 0] == rgb[..., 1]) & (rgb[..., 1] == rgb[..., 2]), rgb[..., 0], 0.0)
    n = grey.shape[0]
    core = grey[n // 5: 4 * n // 5, n // 5: 4 * n // 5]
    weight = np.where(core >= 0.5 * core.max(), core, 0.0)
    return float((weight.sum(axis=1) * np.arange(core.shape[0])).sum() / weight.sum()) / n


def test_barnards_star_moves_north_which_is_up_in_the_pair_and_in_the_film():
    r = ROWS["saturated"]
    assert r["date_b"] > r["date_a"]
    assert _star_height(SHOWN / "saturated_b.png") < _star_height(SHOWN / "saturated_a.png") - 0.05
    film = json.loads((ROOT / "frontend" / "public" / "sky" / "barnard.json").read_text())
    assert film["orientation"] == "north up, east left" and max(film["gaia"]["sources"], key=lambda g: abs(g["pmdec"]))["pmdec"] > 0
    frames = [io.BytesIO(base64.b64decode(v["png"].split(",")[1])) for v in (film["visits"][0], film["visits"][-1])]
    assert film["visits"][0]["first_date"] < film["visits"][-1]["first_date"]
    assert _star_height(frames[1]) < _star_height(frames[0])
    words = (ROOT / "frontend" / "src" / "journeyText.ts").read_text()
    # RULE CHANGE (owner, final order 7): the LOOK step, which said "move up", was removed. The answer's words must still say which way.
    assert "higher than the circle" in words and "lower" not in words and "look:" not in words


def test_the_big_picture_line_names_the_main_reason_the_counts_show():
    big = json.loads((ROOT / "frontend" / "public" / "bigpicture" / "data.json").read_text())
    removed = {c: n for c, n in big["counts"].items() if c != "kept"}
    assert max(removed, key=removed.get) == "saturation" and removed["saturation"] > sum(removed.values()) / 2
    assert "Main reason: a star too bright for the camera." in (ROOT / "frontend" / "src" / "journeyText.ts").read_text()
