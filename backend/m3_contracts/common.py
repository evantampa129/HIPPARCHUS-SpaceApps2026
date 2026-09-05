"""Shared helpers: canonical JSON/hash, strict JSON loading, schema/fixture/spec-source access, import audit."""
import ast
import hashlib
import json
import os
import re
from pathlib import Path

from . import minischema

PKG_DIR = Path(__file__).resolve().parent
SCHEMA_DIR = PKG_DIR / "schemas"
FIXTURE_DIR = PKG_DIR / "fixtures"
# Frozen methodology package (read-only input). Override with M3_FROZEN_ROOT; absent => hash/quote tests SKIP.
FROZEN_ROOT = Path(os.environ.get("M3_FROZEN_ROOT", "/nonexistent-m3-frozen-root"))
HEX64 = re.compile(r"^[0-9a-f]{64}$")

# Names that must never be used by the generator, adapter, scorer or this contract package (circularity guard).
ENGINE_PRIMITIVES = frozenset({
    "two_body_track", "synthetic_field", "geocentric_to_observer", "observer_to_geocentric",
    "score_against_truth", "brute_force_tracklets",
})
ENGINE_ENTRY_POINTS = frozenset({"make_detections", "LinkParams", "link_detections", "link_distance_grid"})
# Leaf module names of the engine / harness / historical drivers (the frozen specs do not name the engine import path).
ENGINE_MODULE_LEAVES = frozenset({"motion", "linking", "harness", "null_ledger", "m5_registry", "benchmark"})
NETWORK_MODULES = frozenset({
    "socket", "ssl", "http", "urllib", "urllib2", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib",
    "telnetlib", "xmlrpc", "websockets", "websocket", "socketserver", "imaplib", "poplib", "paramiko", "grpc",
    "boto3", "botocore", "asyncio", "selectors", "wsgiref", "webbrowser",
})


def _no_constant(name):
    raise ValueError(f"non-finite JSON constant {name!r} is not allowed")


def loads_strict(text):
    return json.loads(text, parse_constant=_no_constant)


def load_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return loads_strict(handle.read())


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def canonical_bytes(value):
    return canonical_json(value).encode("utf-8")


def canonical_sha256(value):
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


_SCHEMAS = {}


def load_schema(name):
    if name not in _SCHEMAS:
        _SCHEMAS[name] = load_json(SCHEMA_DIR / f"{name}.schema.json")
    return _SCHEMAS[name]


def schema_errors(name, document):
    return minischema.validate(document, load_schema(name))


def frozen_available(root=None):
    root = Path(root) if root else FROZEN_ROOT
    return root.is_dir() and os.access(root, os.R_OK)


def recompute_spec_hash(rel, root=None):
    """sha256 of a frozen spec file, or None when it is not readable."""
    path = (Path(root) if root else FROZEN_ROOT) / rel
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def spec_drift(recorded, root=None):
    """Compare {rel: sha256} against the frozen files. Returns (mismatches, unreadable)."""
    bad, missing = {}, []
    for rel, digest in sorted(recorded.items()):
        actual = recompute_spec_hash(rel, root)
        if actual is None:
            missing.append(rel)
        elif actual != digest:
            bad[rel] = {"recorded": digest, "actual": actual}
    return bad, missing


def audit_source(source, forbidden_names=ENGINE_PRIMITIVES, forbidden_modules=ENGINE_MODULE_LEAVES | NETWORK_MODULES):
    """AST audit: returns findings for forbidden imports (any dotted component) and forbidden name/attribute use."""
    findings = []
    tree = ast.parse(source)
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""] + [alias.name for alias in node.names]
        for name in names:
            parts = name.split(".")
            if any(part in forbidden_modules for part in parts):
                findings.append(f"import of {name!r}")
            if any(part in forbidden_names for part in parts):
                findings.append(f"import of forbidden primitive {name!r}")
        if isinstance(node, ast.Name) and node.id in forbidden_names:
            findings.append(f"use of forbidden primitive {node.id!r}")
        if isinstance(node, ast.Attribute) and node.attr in forbidden_names:
            findings.append(f"use of forbidden primitive {node.attr!r}")
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") in {"__import__", "import_module"}:
            findings.append("dynamic import")
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "import_module":
            findings.append("dynamic import")
    return findings


def load_fixtures(area=None):
    """Yield (path, wrapper) for every fixture file."""
    base = FIXTURE_DIR / area if area else FIXTURE_DIR
    for path in sorted(base.rglob("*.json")):
        yield path, load_json(path)
