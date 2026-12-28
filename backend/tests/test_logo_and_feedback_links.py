"""Logo home link and feedback links (owner 2026-12-14).

The app stores nothing. The feedback address and the two entry ids live in frontend/src/feedbackConfig.json; while the address is empty every feedback link is
hidden (no dead link), in the app and in Judge Mode.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = json.loads((ROOT / "frontend" / "src" / "feedbackConfig.json").read_text())
SRC = ROOT / "frontend" / "src"
INDEX = (ROOT / "docs" / "index.html").read_text()
ON = CONFIG["FEEDBACK_FORM_URL"].strip().startswith("https://")


def test_config_has_the_address_and_the_two_entry_ids():
    for k in ("FEEDBACK_FORM_URL", "entry_star", "entry_answer"):
        assert k in CONFIG
    if CONFIG["FEEDBACK_FORM_URL"].strip():
        assert ON, "a non-empty form address must be https"


def test_the_app_logo_is_one_link_home_named_hipparchus_home():
    app = (SRC / "App.tsx").read_text()
    m = re.search(r'<a className="brand-home"[^>]*>', app)
    assert m, "the logo is not a link"
    # RULE CHANGE (owner): the accessible name now contains the visible text ("AI-generated HIPPARCHUS by AETHENOVA") and still says "home".
    assert 'aria-label="AI-generated HIPPARCHUS by AETHENOVA, home"' in m.group(0) and "onClick={goHome}" in m.group(0)
    go = app[app.index("const goHome"):app.index("const clearResult")]
    assert "e.preventDefault()" in go and "location.reload" not in go and "window.location.href" not in go, "going home must not reload the page"
    for needed in ("setJudgeTour(false)", 'setMode("explore")', 'setView("analysis")', "cancelRequest()"):
        assert needed in go


def test_judge_mode_logo_goes_to_the_top_of_the_page():
    assert "<header id='top'>" in INDEX
    # RULE CHANGE: the accessible name starts with the visible text (WCAG 2.5.3), the same name as the app's logo link.
    assert re.search(r"<a class='brand' href='#top' aria-label='AI-generated HIPPARCHUS by AETHENOVA, home'>", INDEX)
    # RULE CHANGE (owner): the logo is the first thing in the page header, at the top left, before the hero (it used to sit inside the hero text column).
    assert re.search(r"<header id='top'>\s*<a class='brand' href='#top'", INDEX)
    assert INDEX.index("<a class='brand' href='#top'") < INDEX.index("<div class='hero'")


def test_feedback_links_are_hidden_when_the_address_is_empty_and_present_when_set():
    judge_has = "Give feedback (2 min)" in INDEX
    assert judge_has == ON, "Judge Mode shows the feedback link exactly when the address is set"
    if ON:
        assert CONFIG["FEEDBACK_FORM_URL"].strip() in INDEX
    fb = (SRC / "Feedback.tsx").read_text()
    assert "if (!href) return null" in fb and "if (!yes || !no) return null" in fb
    assert "Opens a Google Form. Optional; no data is stored by this app." in fb
    assert "Was this answer clear?" in fb and 'target="_blank"' in fb and "noopener noreferrer" in fb


def test_feedback_is_offered_in_the_footer_the_end_of_the_tour_and_under_every_result():
    assert 'testid="foot-feedback"' in (SRC / "App.tsx").read_text()
    assert 'testid="tour-feedback"' in (SRC / "JudgeTour.tsx").read_text()
    assert "<ResultFeedback" in (SRC / "ResultView.tsx").read_text()


def test_the_app_sends_nothing_to_the_form_itself():
    for f in SRC.glob("*.ts*"):
        t = f.read_text()
        if f.name in ("Feedback.tsx", "feedback.ts"):
            assert "fetch(" not in t and "sendBeacon" not in t and "XMLHttpRequest" not in t


def test_every_internal_anchor_of_judge_mode_has_a_matching_id_and_no_entity_is_shown_as_text():
    ids = set(re.findall(r"\bid=['\"]([^'\"]+)['\"]", INDEX))
    anchors = set(re.findall(r"href=['\"]#([^'\"]+)['\"]", INDEX)) - {""}
    missing = sorted(a for a in anchors if a not in ids)
    assert not missing, f"internal links with no matching id: {missing}"
    visible = re.sub(r"<(script|style)\b.*?</\1>", "", INDEX, flags=re.S)
    text = re.sub(r"<[^>]+>", "", visible)
    import html as _html
    shown = re.findall(r"&(?:#x?[0-9a-fA-F]+|[a-zA-Z]+);", _html.unescape(text))
    assert not shown, f"an HTML entity is shown as literal text: {shown[:5]}"
