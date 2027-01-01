"""One shape for GET /sky/frames: the API model, its OpenAPI entry, the frontend types and the prepared films must agree."""

import json
import re
from pathlib import Path

import pytest

from hipparchus import api, api_sky

ROOT = Path(__file__).resolve().parents[2]
TYPES = ROOT / "frontend" / "src" / "skyFilm.ts"
FILMS = ROOT / "frontend" / "public" / "sky"
PREPARED_ONLY = {"id", "days_file"}          # fields of a prepared film that the API does not send


def _ts_fields(name: str) -> set[str]:
    """The field names at the top level of one TypeScript interface (nested object types are skipped)."""
    text = re.sub(r"//.*", "", TYPES.read_text())
    start = re.search(rf"interface {name} \{{", text).end()
    depth, top = 1, []
    for char in text[start:]:
        depth += (char == "{") - (char == "}")
        if depth == 0:
            break
        if depth == 1 and char != "}":
            top.append(char)
    return set(re.findall(r"(\w+)\??:", "".join(top)))


@pytest.mark.parametrize("ts,model,exact", [("FilmFrame", api_sky.Frame, True), ("GaiaStar", api_sky.Star, True),
                                            ("Exposure", api_sky.Exposure, True), ("Film", api_sky.Film, False)])
def test_every_field_the_frontend_reads_is_in_the_api_model(ts, model, exact):
    wanted = _ts_fields(ts) - (PREPARED_ONLY if ts == "Film" else set())
    assert wanted <= set(model.model_fields), wanted - set(model.model_fields)
    if exact:
        assert wanted == set(model.model_fields)


def test_openapi_names_the_film_model():
    ok = api.app.openapi()["paths"]["/sky/frames"]["get"]["responses"]["200"]
    assert ok["content"]["application/json"]["schema"]["$ref"].endswith("/Film")


@pytest.mark.parametrize("path", sorted(p for p in FILMS.glob("*.json") if not p.name.endswith(".days.json") and p.name != "index.json"),
                         ids=lambda p: p.stem)
def test_each_prepared_film_is_a_valid_film(path):
    film = json.loads(path.read_text())
    days = path.with_name(path.stem + ".days.json")
    if film.get("days_file") and days.exists():
        extra = json.loads(days.read_text())
        film["days"] = extra if isinstance(extra, list) else extra["days"]
    api_sky.Film.model_validate({k: v for k, v in film.items() if k not in PREPARED_ONLY})


@pytest.mark.parametrize("query", ["ra=360&dec=0", "ra=1&dec=91", "ra=1&dec=1&detector=SPHEREx-D7", "ra=1&dec=1&limit=1",
                                   "ra=1&dec=1&fov_arcmin=abc", "ra=1&dec=1&progress_id=xyz", "dec=1"])
def test_bad_input_is_refused_before_any_work(query, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setattr(api_sky, "_load", lambda *a, **k: pytest.fail("the archive was asked"))
    assert TestClient(api.app).get("/sky/frames?" + query).status_code == 422
