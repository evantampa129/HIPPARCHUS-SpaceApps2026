"""One word per target everywhere, and no wording that turns a likely change or a same-pixel check into a confirmation."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ["README.md", "docs/EXPERT_PACK.md", "submission/portal_texts.md", "report/HIPPARCHUS_AETHENOVA_FINAL.tex", "report/hipparchus_scientific_report.tex", "docs/index.html", "docs/DETAILS.md"]


def test_stored_verdicts_are_the_display_rule_words():
    t = {x["id"]: x["verdict"] for x in json.loads((ROOT / "submission/evidence/target_verdicts.json").read_text())["targets"]}
    assert t["rw_aur"] == "Likely changed, not confirmed" and t["wise0855"] == "No clear change" and t["barnard"] == "We can't tell"


def test_no_old_verdict_words_or_overclaims():
    for p in DOCS:
        s = (ROOT / p).read_text()
        for bad in ("no significant change", "SUPPORTED VARIABILITY", "the robust result", "show the real change", "SUPPORTED as likely"):
            assert bad.lower() not in s.lower(), (p, bad)


def test_no_text_calls_the_conversation_with_astronomers_a_review():
    for p in DOCS:
        assert "reviewed the tool" not in (ROOT / p).read_text(), p


def test_judge_mode_cards_use_the_three_verdict_words():
    page = (ROOT / "docs" / "index.html").read_text()
    words = [w.split("<")[0] for w in page.split("class='verdict'>")[1:]]
    assert words == ["LIKELY CHANGE, NOT CONFIRMED", "WE CAN&#x27;T TELL", "NO CLEAR CHANGE"], words
