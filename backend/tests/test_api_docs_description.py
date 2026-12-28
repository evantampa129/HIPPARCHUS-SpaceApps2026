"""Round A8, item 7: /api/docs has a description (with the method version and the link to the example calls in docs/DETAILS.md) and each of the three documented routes has a one-line description and an example
that matches the stored data."""
import pytest
from fastapi.testclient import TestClient

from hipparchus.serve import app

c = TestClient(app)
ROUTES = ("/targets", "/explore/stored_preset/{target_id}/analysis", "/explore/stored_preset/{target_id}/reproduce")


# Fetch the OpenAPI document from the app.
def _spec():
    return c.get("/api/openapi.json").json()


def test_the_api_has_a_description_with_method_version_and_link():
    d = _spec()["info"]["description"]
    assert "the frozen pair check" in d and "docs/DETAILS.md#api-example-calls" in d and "not NASA" in d


def test_each_documented_route_has_a_description_and_an_example():
    paths = _spec()["paths"]
    for r in ROUTES:
        op = paths[r]["get"]
        assert op["summary"] and op["description"].strip() and not op["description"].startswith("One-line description"), r
        assert "example" in op["responses"]["200"]["content"]["application/json"], r


def test_the_examples_match_the_stored_data():
    ex = lambda r: _spec()["paths"][r]["get"]["responses"]["200"]["content"]["application/json"]["example"]  # noqa: E731
    targets = c.get("/api/targets").json()
    t0 = next(t for t in targets if t['id'] == 'rw_aur')
    # Runs everywhere: every field of the example that /targets returns on this machine equals it (without the stored cutouts /targets has no stored_epochs).
    shared = [k for k in ex(ROUTES[0])[0] if k in t0]
    assert {"id", "name", "ra", "dec"} <= set(shared) and all(ex(ROUTES[0])[0][k] == t0[k] for k in shared)
    a = c.get("/api/explore/stored_preset/barnard/analysis").json()
    if "analysis_id" not in a:   # no stored cutouts on this machine (CI): only the stored-data part is skipped
        pytest.skip("stored files of this preset are not on this machine")
    assert all(ex(ROUTES[0])[0][k] == t0[k] for k in ex(ROUTES[0])[0])
    for k in ("detector", "n_epochs", "n_usable", "stored_result"):
        assert ex(ROUTES[1])[k] == a[k], k
    r = c.get("/api/explore/stored_preset/barnard/reproduce").json()
    e = ex(ROUTES[2])
    assert e["method_version"] == r["method_version"] and e["inputs"][0] in r["inputs"]
