"""Test helpers: fixture parametrisation shared by the contract test files."""
import pytest
from m3_contracts import common
from m3_contracts.contracts import VALIDATORS


def fixture_params(prefix, kind):
    out = []
    for path, wrapper in common.load_fixtures():
        if wrapper["contract"].startswith(prefix) and wrapper["kind"] == kind:
            out.append(pytest.param(path, wrapper, id=f"{path.parent.parent.name}/{path.stem}"))
    return out


def check_fixture(wrapper):
    errors = VALIDATORS[wrapper["contract"]](wrapper["document"])
    if wrapper["kind"] == "valid":
        assert errors == []
    else:
        assert errors, "an invalid fixture was accepted"
        assert wrapper["expect_error_substring"].lower() in " | ".join(errors).lower()
    return errors


def first_fixture(contract, name):
    for path, wrapper in common.load_fixtures():
        if wrapper["contract"] == contract and path.stem == name:
            return wrapper["document"]
    raise KeyError(name)
