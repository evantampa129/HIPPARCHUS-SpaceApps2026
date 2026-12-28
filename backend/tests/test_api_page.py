"""docs/API.md is the output of scripts/make_api_page.py on this machine's stored data, and links to it exist in the README and Judge Mode."""
import importlib.util
from pathlib import Path

import pytest
from removed_docs import needs  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


# Load the script that makes the API page.
def _script():
    spec = importlib.util.spec_from_file_location("make_api_page", ROOT / "backend" / "scripts" / "make_api_page.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@needs("docs/API.md")
def test_api_page_is_current():
    try:
        text = _script().build()
    except SystemExit:
        pytest.skip("the stored data is not on this machine")
    assert (ROOT / "docs" / "API.md").read_text(encoding="utf-8") == text, "run: cd backend && python scripts/make_api_page.py"


@needs("docs/API.md")
def test_api_page_starts_no_live_run():
    text = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    for bad in ("/api/analyze", "/api/jobs", "POST "):
        assert bad not in text


def test_links_to_the_api_page():
    assert "docs/API.md" in (ROOT / "backend" / "scripts" / "make_judge_site.py").read_text(encoding="utf-8")
    assert 'data-testid="foot-api"' in (ROOT / "frontend" / "src" / "App.tsx").read_text(encoding="utf-8")
