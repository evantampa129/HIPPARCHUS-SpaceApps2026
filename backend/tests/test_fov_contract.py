"""The TypeScript side of the field of view (frontend/src/api.ts, urlstate.ts) against the backend: types, constants, the names of the parameters.

Reuses the reader of test_api_contracts.py (a regex reader, not a compiler; see its header for what it understands). Offline."""

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from hipparchus import api, cutouts, fov, guard
from test_api_contracts import SRC, build_openapi, compare, parse_ts


# The OpenAPI document built once for all tests in this file.
@pytest.fixture(scope="module")
def spec(tmp_path_factory):
    return build_openapi(tmp_path_factory.mktemp("oa-fov"))


def test_fov_limits_type_matches_the_openapi_model(spec):
    assert compare("api.ts", "FovLimits", "FovLimits", spec) == []


def test_the_answer_of_the_endpoint_has_exactly_the_modelled_fields():
    body = TestClient(api.app).get("/fov").json()
    ifaces, _ = parse_ts((SRC / "api.ts").read_text())
    assert set(body) == set(ifaces["FovLimits"]["fields"])


def test_optional_fields_of_the_analysis_and_the_listing_are_declared_optional_with_the_names_the_backend_sends():
    ifaces, _ = parse_ts((SRC / "api.ts").read_text())
    assert ifaces["Analysis"]["fields"]["fov_arcmin"] == (True, "number")
    assert ifaces["Observations"]["fields"]["fov"][0] is True
    block = ifaces["Observations"]["fields"]["fov"][1]
    for name in ("fov_arcmin", "cutout_size_deg", "cutouts_available", "message"):
        assert re.search(rf"\b{name}\b", block), name
    # the backend sends exactly those names (hipparchus/api.py, observations())
    src = (Path(api.__file__)).read_text()
    for name in ("fov_arcmin", "cutout_size_deg", "cutouts_available", "message"):
        assert f'"{name}"' in src
    from hipparchus import pipeline
    assert '"fov_arcmin"' in Path(pipeline.__file__).read_text()


def test_the_limits_the_page_assumes_until_the_server_answers_are_the_servers():
    text = (SRC / "urlstate.ts").read_text()
    m = re.search(r"FOV_LIMITS: FovLimitsLite = \{ default_arcmin: ([\d.]+), min_arcmin: ([\d.]+), max_arcmin: ([\d.]+), step_arcmin: ([\d.]+) \}", text)
    assert m, "FOV_LIMITS not found"
    assert tuple(float(x) for x in m.groups()) == (fov.DEFAULT_FOV_ARCMIN, fov.MIN_FOV_ARCMIN, fov.MAX_FOV_ARCMIN, fov.STEP_ARCMIN)
    assert fov.DEFAULT_FOV_ARCMIN == pytest.approx(cutouts.DEFAULT_SIZE_DEG * 60)


def test_the_parameter_the_page_sends_is_the_one_the_guard_allows_and_nothing_else_was_added():
    assert re.search(r'fov_arcmin: String\(c\.arcmin\)', (SRC / "urlstate.ts").read_text())
    assert guard.ALLOWED_PARAMS["analyze"] - {"ra", "dec", "detector", "limit", "wavelength_source", "progress_id"} == {"fov_arcmin"}
    assert guard.ALLOWED_PARAMS["search"] - {"ra", "dec"} == {"fov_arcmin"}
    # the page's own query keys (the URL contract) are never forwarded to the API: only the field of view is
    keys = set(re.search(r"const OWN_KEYS = \[(.*?)\] as const", (SRC / "urlstate.ts").read_text(), re.DOTALL).group(1).replace('"', "").replace(" ", "").split(","))
    # RULE CHANGE (owner): "star" is a new page-only key (?star=<id> opens a stored result); it is never forwarded to the API either.
    assert keys == {"ra", "dec", "detector", "fov", "epoch", "pm_ra", "pm_dec", "view", "embed", "autorun", "star"}


def test_no_link_is_built_from_the_server_s_field_of_view_message():
    # test_journey_contracts pins the general rule; here the new text of the listing and of the error card is rendered as text, never as an href.
    app = (SRC / "App.tsx").read_text()
    for needle in ("obs.fov.message", "msg"):
        assert not re.search(rf"href=\{{[^}}]*{re.escape(needle)}", app), needle
