# Written by an AI coding assistant (Anthropic Claude).
"""What the home page says beside each film agrees with the stored evidence: one sentence and two lines for each of the five targets."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "submission" / "evidence"
SOURCE = (ROOT / "frontend" / "src" / "filmTargets.ts").read_text(encoding="utf-8")


def words(target: str) -> dict[str, str]:
    block = re.search(rf"\n  {target}: \{{(.*?)\n  \}},", SOURCE, re.S).group(1)
    return {k: v for k, v in re.findall(r'\b(see|motion|brightness|label): "([^"]*)"', block)}


def test_the_five_challenge_targets_each_have_their_words():
    ids = re.findall(r'\{ id: "(\w+)"', (ROOT / "frontend" / "src" / "skyFilm.ts").read_text(encoding="utf-8"))
    assert ids == ["barnard", "eps_indi_b", "wise0855", "rw_aur", "r_dra"]
    for target in ids:
        assert {"see", "motion", "brightness"} <= set(words(target))


def test_motion_is_called_measured_only_where_the_evidence_holds_a_measurement():
    fitted = json.loads((EVIDENCE / "proper_motion_parallax.json").read_text(encoding="utf-8"))["targets"]
    # The evidence files call Epsilon Indi B "eps_ind_b"; the film calls it "eps_indi_b".
    measured = {t.replace("eps_ind_b", "eps_indi_b") for t, v in fitted.items() if v["new_fit_with_parallax"]["status"] == "measured"}
    for target in ("barnard", "eps_indi_b", "wise0855", "rw_aur", "r_dra"):
        assert (words(target)["motion"] == "measured (EXPERIMENTAL)") == (target in measured), target


def test_barnard_quotes_gaia_and_our_own_measurement():
    barnard = json.loads((EVIDENCE / "proper_motion_parallax.json").read_text(encoding="utf-8"))["targets"]["barnard"]
    gaia = barnard["comparisons"][0]["new_fit"]["catalogue_total_arcsec_yr"]
    ours = barnard["new_fit_with_parallax"]
    assert f"Gaia measures it moving {gaia:.1f} arcseconds a year, toward the {ours['compass']}" in words("barnard")["see"]
    assert words("barnard")["label"] == f"Our own measurement: {ours['mu_total_arcsec_yr']:.1f} ± {ours['mu_total_err']:.1f}″/yr"  # RULE CHANGE: the label now says its unit


def test_brightness_lines_follow_the_stored_verdicts():
    stored = {t["id"].replace("eps_ind_b", "eps_indi_b"): t["verdict"]
              for t in json.loads((EVIDENCE / "target_verdicts.json").read_text(encoding="utf-8"))["targets"]}
    starts = {"Likely changed, not confirmed": "likely changed, not confirmed", "No clear change": "no clear change",
              "We can't tell": "cannot be measured", "not measurable": "cannot be measured"}
    for target, verdict in stored.items():
        assert words(target)["brightness"].startswith(starts[verdict]), target
