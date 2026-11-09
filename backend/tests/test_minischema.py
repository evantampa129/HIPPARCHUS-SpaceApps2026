import json

import pytest
from m3_contracts import common, minischema


def test_basic_keywords():
    s = {"type": "object", "required": ["a"], "additionalProperties": False,
         "properties": {"a": {"type": "integer", "minimum": 1}, "b": {"enum": ["x"]}}}
    assert minischema.validate({"a": 1}, s) == []
    assert any("required" in e for e in minischema.validate({}, s))
    assert any("additional" in e for e in minischema.validate({"a": 1, "z": 0}, s))
    assert any("minimum" in e for e in minischema.validate({"a": 0}, s))
    assert any("enum" in e for e in minischema.validate({"a": 1, "b": "y"}, s))


def test_bool_is_not_integer_or_number():
    assert minischema.validate(True, {"type": "integer"})
    assert minischema.validate(True, {"type": "number"})
    assert minischema.validate(1, {"const": True})


def test_unknown_keyword_raises_instead_of_being_ignored():
    with pytest.raises(minischema.SchemaError):
        minischema.validate(1, {"multipleOf": 2})


def test_strict_json_rejects_non_finite_constants():
    for text in ('{"a": NaN}', '[Infinity]', '{"a": -Infinity}'):
        with pytest.raises(ValueError):
            common.loads_strict(text)
    assert minischema.validate(float("inf"), {"type": "number"})


def test_if_then_and_refs():
    s = {"$defs": {"p": {"type": "string", "minLength": 2}},
         "if": {"properties": {"k": {"const": 1}}, "required": ["k"]},
         "then": {"properties": {"v": {"$ref": "#/$defs/p"}}, "required": ["v"]}}
    assert minischema.validate({"k": 1, "v": "ab"}, s) == []
    assert minischema.validate({"k": 1, "v": "a"}, s)
    assert minischema.validate({"k": 2}, s) == []


def test_all_shipped_schemas_use_only_supported_keywords():
    # Walk the schema and apply the check to every property definition.
    def walk(node, where):
        if isinstance(node, dict):
            for key, val in node.items():
                if key in ("properties", "$defs"):
                    for name, sub in val.items():
                        walk(sub, f"{where}.{name}")
                    continue
                assert (key in minischema.KEYWORDS or key in minischema.ANNOTATIONS or key.startswith("x-")
                        or where.endswith(("const", "enum"))), (where, key)
                if key in ("items", "additionalProperties", "not", "if", "then", "else"):
                    walk(val, f"{where}.{key}")
                if key in ("allOf", "anyOf", "oneOf"):
                    for i, sub in enumerate(val):
                        walk(sub, f"{where}.{key}[{i}]")
    schemas = sorted(common.SCHEMA_DIR.glob("*.schema.json"))
    assert len(schemas) == 13
    for path in schemas:
        walk(json.loads(path.read_text()), path.name)
