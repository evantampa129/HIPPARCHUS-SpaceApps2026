"""Every place that names the method names the PRIMARY one (the frozen pair check, no version), and ensemble-v2.1 only as the EXPERIMENTAL v2.1 verdict."""
import json
from pathlib import Path

from hipparchus import method_info, repro_card
from hipparchus import ensemble_v2

ROOT = Path(__file__).resolve().parents[2]


def test_the_primary_name_is_not_the_experimental_one():
    assert method_info.PRIMARY_METHOD_VERSION == "the frozen pair check"
    assert method_info.EXPERIMENTAL_METHOD_VERSION == ensemble_v2.METHOD_VERSION != method_info.PRIMARY_METHOD_VERSION
    assert repro_card.METHOD_VERSION == method_info.PRIMARY_METHOD_VERSION


def test_api_description_and_docs_name_the_primary_method():
    from hipparchus import api
    assert "the frozen pair check" in api.API_DESCRIPTION and "ensemble-v2.1" not in api.API_DESCRIPTION
    md = (ROOT / "docs" / "API.md").read_text()
    assert '"method_version": "the frozen pair check"' in md and '"method_version": "ensemble-v2.1"' not in md


def test_frontend_and_judge_template_name_the_primary_method():
    assert 'METHOD_VERSION = "the frozen pair check"' in (ROOT / "frontend/src/DownloadData.tsx").read_text()
    judge = (ROOT / "backend/scripts/make_judge_site.py").read_text()
    assert "method: the frozen pair check.</footer>" in judge and "method ensemble-v2.1.</footer>" not in judge


def test_method_page_labels_v21_experimental():
    page = json.loads((ROOT / "frontend/src/methodPage.json").read_text())
    assert any("the frozen pair check" in x for x in page["frozen"])
    assert all("EXPERIMENTAL" in x for x in page["frozen"] if "ensemble_v2.py" in x)
