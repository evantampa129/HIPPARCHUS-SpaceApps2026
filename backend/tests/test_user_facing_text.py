"""No developer wording reaches a visitor: environment-variable names, 'coordinator', 'in this task', 'no network'.

The text a visitor reads comes from two places: the page (frontend/src, and frontend/dist when it is built) and the JSON the API sends to the page.
"""
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from hipparchus.serve import app

ROOT = Path(__file__).resolve().parents[2]
# Developer wording (setting names and internal terms) that must not reach a visitor.
FORBIDDEN = re.compile(r"HIPPARCHUS_[A-Z][A-Z_]{2,}|(?i:\bcoordinator\b|in this task|no network|\benvironment variable\b|\benv var\b)")
# Routes whose answer text is scanned.
ROUTES = ["/api/health", "/api/targets", "/api/target-evidence/status", "/api/official-targets", "/api/candidates", "/api/evidence", "/api/robustness/rw_aur",
          "/api/motion_track/wise0855", "/api/explore/meta", "/api/position?ra=76.956&dec=30.401", "/api/reproduce", "/api/target-evidence/eps_indi_b/analysis",
          "/api/observations?ra=76.956&dec=30.401"]


# Yield every string in a nested answer together with its path.
def _strings(o, path=""):
    if isinstance(o, str):
        yield path, o
    elif isinstance(o, dict):
        for k, v in o.items():
            yield from _strings(v, f"{path}.{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from _strings(v, f"{path}[{i}]")


@pytest.mark.parametrize("route", ROUTES)
def test_api_texts_have_no_developer_wording(route):
    r = TestClient(app).get(route)
    try:
        body = r.json()
    except ValueError:
        pytest.skip("not JSON")
    hits = [(p, s[:120]) for p, s in _strings(body) if FORBIDDEN.search(s)]
    assert not hits, hits


def test_the_page_source_has_no_developer_wording():
    hits = []
    for f in sorted((ROOT / "frontend" / "src").rglob("*.ts*")):
        for n, line in enumerate(f.read_text().splitlines(), 1):
            if FORBIDDEN.search(line):
                hits.append(f"{f.relative_to(ROOT)}:{n}: {line.strip()[:100]}")
    assert not hits, hits


def test_the_built_page_has_no_developer_wording_when_it_is_built():
    dist = ROOT / "frontend" / "dist"
    files = sorted(dist.rglob("*.js")) + sorted(dist.rglob("*.html")) if dist.is_dir() else []
    if not files:
        pytest.skip("frontend/dist is not built")
    hits = []
    for f in files:
        for m in FORBIDDEN.finditer(f.read_text(errors="ignore")):
            hits.append(f"{f.name}: {m.group(0)}")
    assert not hits, hits[:10]


def test_the_texts_the_server_builds_for_the_page_have_no_developer_wording():
    """The sentences of the stored-target evidence are built in code; they reach the page only when a directory is configured, so we read them here."""
    src = (ROOT / "backend" / "hipparchus" / "target_evidence.py").read_text()
    for needle in ("coordinator", "in this task", "no network"):
        assert not re.search(rf'["\'][^"\'\n]*{needle}[^"\'\n]*["\']', src, re.I), needle
    assert "is not set (the default)" not in src and "is ignored in public mode" not in src
