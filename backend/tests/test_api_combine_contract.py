"""Contract: the Pydantic response models of api_combine.py against the TypeScript interfaces of frontend/src/combine.ts.

Uses the same regex reader and OpenAPI reader as test_api_contracts.py (their limits are listed there). Stricter than that file in one respect: combine.ts is
a full mirror, so every backend field must be declared in TypeScript as well, not only the other way round. The router is mounted on a test app here.
"""

import re
from pathlib import Path

import pytest
from fastapi import FastAPI
from hipparchus import api_combine
from test_api_contracts import SRC, compare, describe, model, parse_ts, ts_fields

FILE = "combine.ts"
PAIRS = {  # TypeScript interface -> Pydantic model
    "EpochFact": "EpochFact", "PairFact": "PairFact", "CompatFacts": "CompatFacts", "ExcludedPixels": "ExcludedPixels", "Stats": "Stats",
    "Display": "Display", "Pixels": "Pixels", "MotionPosition": "MotionPosition", "MotionShift": "MotionShift", "MotionObject": "MotionObject",
    "Motion": "Motion", "CombineResponse": "CombineResponse", "TimeWindow": "TimeWindow", "SpectrumBin": "SpectrumBin", "Excluded": "Excluded",
    "SpectrumCoadd": "SpectrumCoadd",
}


# OpenAPI document of the combine router.
@pytest.fixture(scope="module")
def spec():
    app = FastAPI()
    app.include_router(api_combine.router)
    return app.openapi()


def test_every_typescript_field_matches_its_model(spec):
    problems = [p for ts, py in PAIRS.items() for p in compare(FILE, ts, py, spec)]
    assert problems == []


def test_the_mirror_is_complete_in_both_directions(spec):
    ifaces, _ = parse_ts((SRC / FILE).read_text())
    assert set(PAIRS) <= set(ifaces), f"interface renamed or removed: {set(PAIRS) - set(ifaces)}"
    for ts, py in PAIRS.items():
        assert set(ts_fields(ts, ifaces)) == set(model(spec, py)["properties"]), f"{ts} vs {py}: the field sets differ"


def test_every_response_model_of_the_router_is_paired(spec):
    names = {n.removesuffix("-Output") for n in spec["components"]["schemas"] if n not in ("HTTPValidationError", "ValidationError")}
    assert names == set(PAIRS.values()), f"models without a TypeScript interface: {names - set(PAIRS.values())}; stale pairs: {set(PAIRS.values()) - names}"


def test_nothing_in_the_response_is_ever_a_measurement_or_a_snapshot(spec):
    # The page and the backend agree on the literal flags that keep these views exploratory.
    assert describe(spec, model(spec, "CombineResponse")["properties"]["is_measurement"])["enum"] == [False]
    assert describe(spec, model(spec, "SpectrumCoadd")["properties"]["is_snapshot"])["enum"] == [False]
    ifaces, _ = parse_ts((SRC / FILE).read_text())
    assert ts_fields("CombineResponse", ifaces)["is_measurement"] == (False, "false")
    assert ts_fields("SpectrumCoadd", ifaces)["is_snapshot"] == (False, "false")


def test_url_builders_name_real_routes(spec):
    paths = set(spec["paths"])
    text = (SRC / FILE).read_text()
    assert 'COMBINE_BASE = "/api/combine"' in text
    for suffix in ("", "/image.png", "/motion", "/spectrum"):
        assert f"/combine/{{aid}}{suffix}" in paths
    for fn, tail in (("combineUrl", "}?"), ("combineImageUrl", "/image.png?"), ("motionUrl", "/motion?"), ("spectrumUrl", "/spectrum?")):
        assert re.search(rf"export const {fn} =.{{0,400}}?{re.escape(tail)}", text, re.DOTALL), fn
    # the query parameters the page sends exist on the endpoints
    q = {p["name"] for p in spec["paths"]["/combine/{aid}"]["get"]["parameters"]}
    assert {"epochs", "op", "weights", "background", "ref", "include_pixels", "common_scale"} <= q
    q = {p["name"] for p in spec["paths"]["/combine/{aid}/spectrum"]["get"]["parameters"]}
    assert {"bin_um", "mjd_min", "mjd_max", "gap_days", "extra"} <= q


def test_limits_stated_by_the_page_equal_the_backend_limits():
    text = (Path(SRC) / "combine.ts").read_text()
    assert f"max = {api_combine.MAX_EPOCHS}" in text
