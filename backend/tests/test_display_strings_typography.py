"""Item 0.2: every display string the backend sends obeys the typography rules of the rendered-text lint (frontend/e2e/renderedLint.mjs).

The offline browser pages run on a synthetic dataset, so server-sent text of the real stored evidence and of the live-only cards never reached that lint.
This guard fetches those strings from the server itself (stored evidence files in the repository and a synthetic evidence directory for the cards) and
applies the same rules. Two layers: the routes that serve stored text for display only must be clean AS SERVED; every other string must be clean AFTER typo()
(the client applies it). Machine formats (CSV, VOTable, JSON evidence) are not checked here."""
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from hipparchus import api, mover_example, target_checks
from hipparchus import target_evidence as te
from hipparchus.typography import typo, typo_deep
from target_evidence_synth import build_dir

ROOT = Path(__file__).resolve().parents[2]
EV = ROOT / "submission" / "evidence"
# The same rules as RULES in frontend/e2e/renderedLint.mjs, plus two extra strings.
RULES = [(r"(^|[\s(])x\d", "x1.5 instead of ×1.5"), (r">=", ">= instead of ≥"), (r"<=", "<= instead of ≤"), (r"\+/-", "+/- instead of ±"),
         (r"\bum\b", "um instead of µm"), (r"micron", "micron instead of µm"), (r"\bnan\b", "lowercase nan"), (r"\bsigma\b", "the word sigma instead of σ"),
         (r"\bepsilon Indi\b", "epsilon Indi instead of ε Indi"), (r"\bnan pixels\b", "nan pixels instead of pixels with no data (NaN)")]
# Named exceptions: the variable "sigma" in the one sentence that defines the floor,.
EXCEPTIONS = [("FLOOR_FORMULA", re.compile(r"and sigma = \|d"))]
SKIP_KEYS = re.compile(r"(^|\.)(analysis_id|obs_id|id|sha256|path|url|doi|file|detector)(\[|$|\.)")


# Walk a nested structure and yield the path and text of every string.
def strings(o, path=""):
    if isinstance(o, str):
        yield path, o
    elif isinstance(o, dict):
        for k, v in o.items():
            yield from strings(v, f"{path}.{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from strings(v, f"{path}[{i}]")


# Strings of an API answer that break a typography rule, skipping excepted paths and texts.
def violations(name, obj, after_typo):
    bad = []
    for p, s in strings(obj):
        if SKIP_KEYS.search(p) or len(s) > 6000 or any(e.search(s) for _, e in EXCEPTIONS):
            continue
        t = typo(s) if after_typo else s
        bad += [f"{name}{p}: {why}: {t[:110]!r}" for rx, why in RULES if re.search(rx, t, re.I if rx == r"micron" else 0)]
    return bad


# Test client for the whole API app.
@pytest.fixture(scope="module")
def client():
    return TestClient(api.app)


PRESETS = ["rw_aur", "barnard", "wise0855", "eps_indi_b", "r_dra"]
DISPLAY_ONLY = [f"/{k}/{t}" for k in ("motion_summary", "motion_track", "external_check", "optical_check") for t in PRESETS]


@pytest.mark.parametrize("route", DISPLAY_ONLY)
def test_display_only_routes_are_clean_as_served(client, route):
    r = client.get(route)
    if r.status_code == 404:                     # a target without that stored evidence: the route says so and sends no text
        assert "detail" in r.json()
        return
    assert r.status_code == 200
    assert violations(route, r.json(), after_typo=False) == []


def test_the_moving_object_example_texts_are_clean_as_served(client):
    j = client.get("/explore/mover_example").json()
    assert "5σ detections" in j["label"] and violations("mover_example", j, after_typo=False) == []


def test_every_target_check_row_is_clean_as_served():
    for name, tid in [("rw_aur_spherex-d1.json", "rw_aur"), ("barnard_spherex-d1.json", "barnard"), ("wise0855_spherex-d1.json", "wise0855")]:
        if not (EV / name).exists():
            continue
        d = target_checks.build(json.loads((EV / name).read_text()), api.robustness(tid))
        assert violations(f"checks:{tid}", d, after_typo=False) == []


def test_the_stored_evidence_cards_and_their_checks_are_clean_after_typo(tmp_path, monkeypatch, client):
    monkeypatch.setenv(te.ENV_DIR, str(build_dir(tmp_path / "evidence")))
    # Another test may leave the public-server flag set; this test reads the stored evidence on purpose.
    monkeypatch.setenv(te.ENV_ALLOW_PUBLIC, "1")
    te.reset_for_tests()
    try:
        for tid in ("eps_indi_b", "r_dra"):
            a = client.get(f"/target-evidence/{tid}/analysis")
            assert a.status_code == 200, a.text
            j = a.json()
            assert violations(f"card:{tid}", j, after_typo=True) == []
            c = client.get(f"/analysis/{j['analysis_id']}/checks")
            if c.status_code == 200:
                assert violations(f"card-checks:{tid}", c.json(), after_typo=True) == []
    finally:
        te.reset_for_tests()


def test_typo_deep_changes_only_text_and_the_new_rules_work():
    assert typo("epsilon Indi B has nan pixels, 5 sigma detections and 8.1 +/- 0.1") == "ε Indi B has pixels with no data (NaN), 5σ detections and 8.1 ± 0.1"
    o = {"a": 1.5, "b": None, "c": ["x1.5", {"d": "0.4 um"}], "e": True}
    assert typo_deep(o) == {"a": 1.5, "b": None, "c": ["×1.5", {"d": "0.4 µm"}], "e": True}
