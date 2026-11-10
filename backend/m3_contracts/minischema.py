"""Pure-Python validator for the JSON Schema subset used by the M3 contract schemas.

The schemas are ordinary JSON Schema (2020-12 vocabulary) so a future implementer may use any full validator;
this module exists because no schema library is installed in the shared environment. Unknown keywords raise
SchemaError instead of being ignored, so a schema can never silently be weaker than it looks.
"""
import json
import math
import re

ANNOTATIONS = {"$schema", "$id", "$comment", "$defs", "title", "description", "default", "examples"}
KEYWORDS = {
    "type", "enum", "const", "required", "properties", "additionalProperties", "items", "minItems", "maxItems",
    "uniqueItems", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "minLength", "maxLength",
    "pattern", "allOf", "anyOf", "oneOf", "not", "if", "then", "else", "$ref", "minProperties",
}


class SchemaError(Exception):
    pass


def _type_ok(value, name):
    if name == "object":
        return isinstance(value, dict)
    if name == "array":
        return isinstance(value, list)
    if name == "string":
        return isinstance(value, str)
    if name == "boolean":
        return isinstance(value, bool)
    if name == "null":
        return value is None
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    raise SchemaError(f"unknown type {name!r}")


def _resolve(ref, root):
    if ref == "#":
        return root
    if not ref.startswith("#/$defs/"):
        raise SchemaError(f"unsupported $ref {ref!r}")
    try:
        return root["$defs"][ref[len("#/$defs/"):]]
    except KeyError as exc:
        raise SchemaError(f"unresolved $ref {ref!r}") from exc


def _same(a, b):
    """JSON equality that treats 48 and 48.0 as equal but never True and 1."""
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    return a == b


def _dump(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _walk(value, schema, path, root, errors):
    if schema is True:
        return
    if schema is False:
        errors.append(f"{path}: schema is false")
        return
    for key in schema:
        if key not in KEYWORDS and key not in ANNOTATIONS and not key.startswith("x-"):
            raise SchemaError(f"unsupported keyword {key!r} at {path}")
    if "$ref" in schema:
        _walk(value, _resolve(schema["$ref"], root), path, root, errors)
    if isinstance(value, float) and not math.isfinite(value):
        errors.append(f"{path}: non-finite number")
        return
    if "type" in schema:
        names = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_type_ok(value, name) for name in names):
            errors.append(f"{path}: expected type {'|'.join(names)}, got {type(value).__name__}")
            return
    if "const" in schema and not _same(value, schema["const"]):
        errors.append(f"{path}: must equal {schema['const']!r}")
    if "enum" in schema and not any(_same(value, item) for item in schema["enum"]):
        errors.append(f"{path}: {value!r} not in enum {schema['enum']!r}")
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: shorter than {schema['minLength']}")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{path}: longer than {schema['maxLength']}")
        if "pattern" in schema and re.search(schema["pattern"], value) is None:
            errors.append(f"{path}: does not match pattern {schema['pattern']}")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: below minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: above maximum {schema['maximum']}")
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            errors.append(f"{path}: not above {schema['exclusiveMinimum']}")
        if "exclusiveMaximum" in schema and value >= schema["exclusiveMaximum"]:
            errors.append(f"{path}: not below {schema['exclusiveMaximum']}")
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: fewer than {schema['minItems']} items")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{path}: more than {schema['maxItems']} items")
        if schema.get("uniqueItems") and len({_dump(item) for item in value}) != len(value):
            errors.append(f"{path}: items are not unique")
        if "items" in schema:
            for index, item in enumerate(value):
                _walk(item, schema["items"], f"{path}[{index}]", root, errors)
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for name in schema.get("required", []):
            if name not in value:
                errors.append(f"{path}: missing required property {name!r}")
        if "minProperties" in schema and len(value) < schema["minProperties"]:
            errors.append(f"{path}: fewer than {schema['minProperties']} properties")
        for name, item in value.items():
            if name in props:
                _walk(item, props[name], f"{path}.{name}", root, errors)
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: additional property {name!r} is not allowed")
            elif isinstance(schema.get("additionalProperties"), dict):
                _walk(item, schema["additionalProperties"], f"{path}.{name}", root, errors)
    for sub in schema.get("allOf", []):
        _walk(value, sub, path, root, errors)
    if "anyOf" in schema:
        if not any(not _errs(value, sub, path, root) for sub in schema["anyOf"]):
            errors.append(f"{path}: matches none of anyOf")
    if "oneOf" in schema:
        hits = sum(not _errs(value, sub, path, root) for sub in schema["oneOf"])
        if hits != 1:
            errors.append(f"{path}: matches {hits} of oneOf (expected exactly 1)")
    if "not" in schema and not _errs(value, schema["not"], path, root):
        errors.append(f"{path}: matches a forbidden schema")
    if "if" in schema:
        if not _errs(value, schema["if"], path, root):
            if "then" in schema:
                _walk(value, schema["then"], path, root, errors)
        elif "else" in schema:
            _walk(value, schema["else"], path, root, errors)


def _errs(value, schema, path, root):
    out = []
    _walk(value, schema, path, root, out)
    return out


def validate(instance, schema):
    """Return a list of error strings (empty when the instance is valid)."""
    errors = []
    _walk(instance, schema, "$", schema, errors)
    return errors
