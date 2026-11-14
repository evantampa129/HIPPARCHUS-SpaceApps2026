"""Owner 2026-12-15, item 2 (claim audit): the drift test of the claims registry covers the quoted_in channels. This one covers the app's own statements that it does not:
the three home cards, the plain sentences, the floors the app shows, the refusal sentence and the conditions a plain sentence has to state (one infrared colour, SIMULATED)."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REG = {c["id"]: c["display"] for c in json.loads((ROOT / "submission" / "FINAL_CLAIMS_AND_ASSETS.json").read_text())["claims"]}
CASES = json.loads((ROOT / "frontend" / "src" / "homeCases.json").read_text())
SRC = lambda n: (ROOT / "frontend" / "src" / n).read_text()


def _case(i):
    return next(c for c in CASES["cases"] if c["id"] == i)


def test_the_plain_sentences_carry_the_registry_numbers_and_their_condition():
    # RULE CHANGE (owner, 2026-12-15, audit C1): the RW Aur sentence is now the "likely, not confirmed" sentence: the ratio to one decimal
    # and the control-star change from the registry. A plain changed-result sentence (any other star) still says its condition.
    assert f"{float(REG['rw_aur.flux_ratio']):.1f} times brighter" in CASES["plain"]["rw_aur"]
    assert f"differs by {REG['rw_aur.control_deviation']} ± {REG['rw_aur.control_error']}" in CASES["plain"]["rw_aur"]
    # RULE CHANGE (owner 2026-12-16, audit): the sentence is kept within the 25-word cap, so "we do not call it confirmed" became "not confirmed".
    assert "not confirmed" in CASES["plain"]["rw_aur"]
    assert _case("rw_aur")["kind"] == "likely" and _case("rw_aur")["label"] == "LIKELY CHANGED"
    assert "at one infrared colour" in SRC("plain.ts"), "the answer of every changed result says it too"
    assert "no clear change" in CASES["plain"]["wise0855"].lower() or "clear change" in CASES["plain"]["wise0855"].lower()


def test_the_home_cards_match_the_registry():
    rw, ws, ba = _case("rw_aur"), _case("wise0855"), _case("barnard")
    assert REG["rw_aur.flux_ratio"] in rw["key"] or REG["rw_aur.flux_ratio"] in rw["detail"] or REG["rw_aur.flux_ratio"] in CASES["plain"]["rw_aur"]
    for k in ("floor.pairs_central", "floor.pairs_conservative", "floor.pairs_stat"):
        n, m = REG[k].split(" of ")
        assert f"{n}/{m}" in rw["detail"], k
    assert REG["wise0855.max_sigma"] in ws["detail"]
    assert f"0/{REG['barnard.epochs']}" in ba["key"] and f"all {REG['barnard.epochs']} epochs" in ba["detail"]
    n = int(REG["barnard.epochs"])
    assert f"{n * (n - 1) // 2:,}" in ba["detail"], "the number of possible pairs follows from the number of epochs"


def test_the_floors_the_app_shows_are_the_registry_floors():
    f = CASES["floor"]
    assert f"{100 * f['central']:.1f}%" == REG["floor.central"]
    assert f"{100 * f['conservative']:.1f}%" == REG["floor.conservative"]
    assert f["rule_sigma"] == 5.0
    assert f"N={f['n_control_ratios']}" == REG["floor.n_control"]


def test_the_refusal_sentence_states_what_was_flagged_and_never_more():
    t = SRC("ResultView.tsx")
    s = t[t.index("export function refusalSentence"):]
    s = s[:s.index("function NoStage")]
    assert "flagged as unusable" in s and "measure the camera, not the star" in s
    assert "saturated" not in s, "only the flags are claimed, not their cause"


def test_simulated_values_are_labelled_where_the_app_shows_them():
    for n in ("App.tsx",):
        assert "Simulated values are labelled SIMULATED" in SRC(n)
    assert re.search(r"EXPERIMENTAL", SRC("App.tsx")), "the experimental floor and motion fits carry their label"
