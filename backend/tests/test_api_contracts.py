"""API contract checks: Pydantic/OpenAPI on one side, the TypeScript types the page declares on the other.

Offline. The OpenAPI schema is built from the apps in-process; the TypeScript files are read as text.

Limits of the TypeScript side (a regex reader, not a compiler):
  * it understands `interface X [extends Y] { name[?]: type; ... }` and `type X = "a" | "b"` only;
  * a field type is reduced to: null-ness, a set of string literals, or one base kind (number, string, boolean,
    array, object); generics other than Array/Record, imports and mapped types are not followed;
  * nested object literals are compared by field name only, not field by field;
  * only the interfaces listed in PAIRS are compared, so a new interface is not checked until it is added;
  * comments are stripped with a simple rule (`//` not preceded by ':' and block comments).
A field present in the backend but not declared in TypeScript is NOT an error (the page lists only what it reads).
"""

import re
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import api_jobs, api_position, jobs, jobs_registry
from hipparchus import candidates_api as ca
from pydantic import BaseModel, TypeAdapter

SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"


# ---------- TypeScript reader ----------

# Remove block and line comments from TypeScript text.
def _strip_comments(t: str) -> str:
    t = re.sub(r"/\*.*?\*/", "", t, flags=re.DOTALL)
    return re.sub(r"(?<!:)//[^\n]*", "", t)


# Return the index of the brace that closes the one at position i.
def _match_brace(t: str, i: int) -> int:
    depth = 0
    for j in range(i, len(t)):
        depth += {"{": 1, "}": -1}.get(t[j], 0)
        if depth == 0:
            return j
    raise ValueError("unbalanced braces")


# Split text at the separators that are not inside brackets.
def _split_top(s: str, seps: str) -> list[str]:
    out, cur, depth = [], "", 0
    for ch in s:
        if ch in "{[(<":
            depth += 1
        elif ch in "}])>":
            depth -= 1
        if ch in seps and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return [p.strip() for p in out if p.strip()]


def parse_ts(text: str) -> tuple[dict[str, dict], dict[str, list[str]]]:
    """-> ({interface: {"extends": str|None, "fields": {name: (optional, type_text)}}}, {alias: [literals]})"""
    text = _strip_comments(text)
    ifaces: dict[str, dict] = {}
    for m in re.finditer(r"(?:export\s+)?interface\s+(\w+)(?:\s+extends\s+(\w+))?\s*\{", text):
        end = _match_brace(text, m.end() - 1)
        fields = {}
        for f in _split_top(text[m.end():end], ";"):
            fm = re.match(r"^(?:readonly\s+)?(\w+)(\?)?\s*:\s*(.+)$", f, re.DOTALL)
            if fm:
                fields[fm.group(1)] = (bool(fm.group(2)), " ".join(fm.group(3).split()))
        ifaces[m.group(1)] = {"extends": m.group(2), "fields": fields}
    aliases = {}
    for m in re.finditer(r"(?:export\s+)?type\s+(\w+)\s*=\s*([^;]+);", text):
        lits = re.findall(r'"([^"]*)"', m.group(2))
        if lits and all(re.fullmatch(r'\s*"[^"]*"\s*', p) for p in _split_top(m.group(2), "|")):
            aliases[m.group(1)] = lits
    return ifaces, aliases


# All fields of a TypeScript interface, including those it inherits.
def ts_fields(name: str, ifaces: dict) -> dict[str, tuple[bool, str]]:
    it = ifaces[name]
    base = ts_fields(it["extends"], ifaces) if it["extends"] else {}
    return {**base, **it["fields"]}


def ts_type(text: str, aliases: dict) -> dict:
    """-> {"null": bool, "literals": [..]|None, "kind": str|None}"""
    parts = _split_top(text, "|")
    null = "null" in parts
    parts = [p for p in parts if p not in ("null", "undefined")]
    lits = None
    if parts and all(re.fullmatch(r'"[^"]*"', p) for p in parts):
        lits = [p.strip('"') for p in parts]
    elif len(parts) == 1 and parts[0] in aliases:
        lits = aliases[parts[0]]
    kind = None
    if lits is None and len(parts) == 1:
        p = parts[0]
        if p == "number":
            kind = "number"
        elif p == "string":
            kind = "string"
        elif p == "boolean":
            kind = "boolean"
        elif p.endswith("]") or p.startswith("Array<") or p.startswith("["):
            kind = "array"
        elif p.startswith("{") or p.startswith("Record<"):
            kind = "object"
    return {"null": null, "literals": lits, "kind": kind}


# ---------- OpenAPI reader ----------

# Build the OpenAPI document of the routers under test.
def build_openapi(tmp_path) -> dict:
    app = FastAPI()
    app.include_router(ca.router)
    app.include_router(api_position.router)
    app.include_router(api_jobs.build_router(api_jobs.JobService(api_jobs.JobsSettings(
        db_path=tmp_path / "j.db", input_root=tmp_path / "in", allow=frozenset({"selftest"})))))
    return app.openapi()


# Look up a model schema by name, preferring the output form.
def model(spec: dict, name: str) -> dict:
    schemas = spec["components"]["schemas"]
    return schemas.get(name + "-Output") or schemas[name]      # FastAPI splits input/output schemas when they differ


# Follow $ref links until a real schema is reached.
def _deref(spec: dict, s: dict) -> dict:
    while "$ref" in s:
        s = spec["components"]["schemas"][s["$ref"].rsplit("/", 1)[1]]
    return s


def describe(spec: dict, s: dict) -> dict:
    """-> {"null": bool, "enum": list|None, "kinds": set}"""
    s = _deref(spec, s)
    if "anyOf" in s or "oneOf" in s:
        subs = [describe(spec, x) for x in s.get("anyOf", s.get("oneOf"))]
        enum = [v for d in subs if d["enum"] for v in d["enum"]] or None
        return {"null": any(d["null"] for d in subs), "enum": enum, "kinds": set().union(*(d["kinds"] for d in subs))}
    if "allOf" in s:
        return describe(spec, s["allOf"][0])
    t = s.get("type")
    kinds = {{"integer": "number", "number": "number", "string": "string", "boolean": "boolean", "array": "array",
              "object": "object"}[t]} if t in ("integer", "number", "string", "boolean", "array", "object") else set()
    enum = s.get("enum") or ([s["const"]] if "const" in s else None)
    return {"null": t == "null", "enum": enum, "kinds": kinds - {"null"}}


# ts interface -> pydantic model, per file
PAIRS = {
    "CandidateExplorer.tsx": {"Status": "Status", "Provenance": "Provenance", "Summary": "CandidateSummary",
                              "CandidateList": "CandidateList", "Measurement": "Measurement",
                              "InvestigationEntry": "InvestigationEntry", "Detail": "CandidateDetail"},
    "CutoutInspector.tsx": {"CutoutRef": "CutoutRef", "CutoutList": "CutoutList", "FlagPlane": "FlagPlane", "Stamp": "CutoutStamp"},
    "CandidateCharts.tsx": {"ChartMeasurement": "Measurement"},
    "candidateView.ts": {"ListRow": "CandidateSummary"},
    # The position helper and the official-target panel are modelled (Pydantic), so their hand-written types are machine-checked too.
    "api.ts": {"PositionInput": "PositionInput", "Propagation": "Propagation", "CutoutGeometry": "CutoutGeometry", "NearestTarget": "NearestTarget",
               "PresetSuggestion": "PresetSuggestion", "PositionWarning": "PositionWarning", "PositionResult": "PositionResult",
               "OfficialCoordinates": "OfficialCoordinates", "DerivedConsistency": "DerivedConsistency", "UseOfficialCoordinates": "UseOfficialCoordinates",
               "OfficialTarget": "OfficialTarget", "OfficialTargets": "OfficialTargets"},
}


# List the differences between a TypeScript interface and the matching Python model.
def compare(file: str, ts_name: str, py_name: str, spec: dict) -> list[str]:
    ifaces, aliases = parse_ts((SRC / file).read_text())
    props = model(spec, py_name)
    required = set(props.get("required", []))
    out = []
    for fname, (optional, ttext) in ts_fields(ts_name, ifaces).items():
        where = f"{file}:{ts_name}.{fname} vs {py_name}"
        if fname not in props["properties"]:
            out.append(f"{where}: field missing in the backend model")
            continue
        t, d = ts_type(ttext, aliases), describe(spec, props["properties"][fname])
        if not optional and fname not in required:
            out.append(f"{where}: required in TypeScript, optional in OpenAPI")
        if not t["null"] and d["null"]:
            out.append(f"{where}: backend may send null, TypeScript type has no null")
        if t["literals"] is not None and d["enum"] is not None and set(t["literals"]) != set(d["enum"]):
            out.append(f"{where}: enum differs, TS {sorted(t['literals'])} vs API {sorted(d['enum'])}")
        if t["literals"] is not None and d["enum"] is None:
            out.append(f"{where}: TypeScript declares literals {sorted(t['literals'])}, the API schema has no enum")
        if t["kind"] and d["kinds"] and t["kind"] not in d["kinds"]:
            out.append(f"{where}: kind differs, TS {t['kind']} vs API {sorted(d['kinds'])}")
    return out


# ---------- tests ----------

# OpenAPI document shared by the tests of this file.
@pytest.fixture(scope="module")
def spec(tmp_path_factory):
    return build_openapi(tmp_path_factory.mktemp("oa"))


def test_ts_reader_on_a_known_snippet():
    ifaces, aliases = parse_ts('type S = "A" | "B";\ninterface X extends Y { a: S; b?: number | null; // c\n c: { d: string; e: number }[]; }\n'
                               'interface Y { z: "p" | "q"; }')
    assert aliases == {"S": ["A", "B"]}
    f = ts_fields("X", ifaces)
    assert set(f) == {"z", "a", "b", "c"} and f["b"] == (True, "number | null")
    assert ts_type("S", aliases)["literals"] == ["A", "B"] and ts_type("number | null", aliases) == {"null": True, "literals": None, "kind": "number"}
    assert ts_type("{ d: string; e: number }[]", aliases)["kind"] == "array"


# Real mismatches that live in frontend/src (not edited by this task). The test pins them: a NEW mismatch fails,
# and so does a fixed one until its line is removed here.
KNOWN_FRONTEND_FINDINGS = {
    "CandidateExplorer.tsx:Detail.n_measurements vs CandidateDetail: field missing in the backend model",
    "CandidateExplorer.tsx:Detail.max_abs_nominal_significance vs CandidateDetail: field missing in the backend model",
    "CandidateExplorer.tsx:Detail.headline_limitation vs CandidateDetail: field missing in the backend model",
}


@pytest.mark.parametrize("file", sorted(PAIRS))
def test_typescript_types_match_the_openapi_models(spec, file):
    problems = {p for ts, py in PAIRS[file].items() for p in compare(file, ts, py, spec)}
    known = {k for k in KNOWN_FRONTEND_FINDINGS if k.startswith(file)}
    assert problems == known, f"new: {sorted(problems - known)}\nfixed (remove from KNOWN_FRONTEND_FINDINGS): {sorted(known - problems)}"


def test_every_paired_interface_still_exists_in_the_frontend():
    for file, pairs in PAIRS.items():
        ifaces, _ = parse_ts((SRC / file).read_text())
        assert set(pairs) <= set(ifaces), f"{file}: interface renamed or removed: {set(pairs) - set(ifaces)}"


def test_scientific_status_enum_is_one_set_everywhere(spec):
    ifaces, aliases = parse_ts((SRC / "CandidateExplorer.tsx").read_text())
    api_enum = set(describe(spec, model(spec, "Status")["properties"]["scientific_status"])["enum"])
    assert set(aliases["ScientificStatus"]) == api_enum == set(ca.STATUSES)
    assert ca.derive_status({})["is_discovery"] is False and ca.derive_status({"reliability": {"category": "SUPPORTED_CANDIDATE"}})["is_discovery"] is False


def test_job_status_enums_match_the_engine_and_the_registry(spec):
    js = model(spec, "JobStatus")["properties"]
    assert set(describe(spec, js["state"])["enum"]) == set(jobs.STATES)
    assert set(describe(spec, js["scientific_status"])["enum"]) == set(jobs_registry.SCIENTIFIC_STATUSES)
    assert jobs_registry.DEFAULT_SCIENTIFIC_STATUS == "NOT_CALIBRATED"
    for name in ("JobStatus", "SubmitResponse", "JobList", "JobResult", "JobManifest", "CancelResponse"):
        m = model(spec, name)
        assert {"scientific_status", "is_discovery", "validated", "statistical_validity", "notice"} <= set(m["required"]), name
        assert describe(spec, m["properties"]["validated"])["enum"] == [False]
        assert describe(spec, m["properties"]["is_discovery"])["enum"] == [False]


def test_candidate_responses_carry_provenance_and_status(spec):
    assert {"notice", "candidates", "provenance"} <= set(model(spec, "CandidateList")["required"])
    for name in ("CandidateSummary", "CandidateDetail"):
        assert "status" in model(spec, name)["required"]
    assert {"notice", "status", "provenance", "limitations", "measurements", "statistic"} <= set(model(spec, "CandidateDetail")["required"])
    assert {"notice", "flag_note", "provenance"} <= set(model(spec, "CutoutStamp")["required"])
    assert {"path", "sha256", "size_bytes"} <= set(model(spec, "Provenance")["required"])
    assert {"scientific_status", "is_discovery", "statistical_validity", "status_reasons"} <= set(model(spec, "Status")["required"])


# numbers that cannot be null on the page: each one must reject NaN/inf at the model, so a bad value is a
# server error and never an invalid-JSON response (starlette serialises with allow_nan=False).
FINITE_BY_MODEL = {("CutoutStamp", "mjd"), ("CutoutStamp", "wavelength_um"), ("CutoutStamp", "target_xy")}


def _non_nullable_floats(spec: dict, s: dict, path: str, nullable: bool = False):
    """Paths of `number` (float) schemas that cannot be null. Integers are fine: they cannot be NaN."""
    s = _deref(spec, s)
    for k in ("anyOf", "oneOf"):
        if k in s:
            null = any(_deref(spec, x).get("type") == "null" for x in s[k])
            for sub in s[k]:
                yield from _non_nullable_floats(spec, sub, path, null)
            return
    if s.get("type") == "number" and not nullable:
        yield path
    for i, it in enumerate(s.get("prefixItems", [])):
        yield from _non_nullable_floats(spec, it, f"{path}[{i}]")
    if "items" in s:
        yield from _non_nullable_floats(spec, s["items"], f"{path}[]")
    for pname, ps in (s.get("properties") or {}).items():
        yield from _non_nullable_floats(spec, ps, f"{path}.{pname}")


def test_no_nan_capable_number_without_nullable_or_finite_guard(spec, tmp_path):
    names = {n.removesuffix("-Output") for n in spec["components"]["schemas"]}
    offenders = set()
    for n in sorted(names):
        sch = model(spec, n)
        for pname, ps in (sch.get("properties") or {}).items():
            for hit in _non_nullable_floats(spec, ps, pname):
                top = hit.split("[")[0].split(".")[0]
                offenders.add((n, top))
    # The position models (hipparchus/api_position.py) guard every float with allow_inf_nan=False; the loop below proves each one rejects NaN.
    position_models = {n: c for n, c in vars(api_position).items() if isinstance(c, type) and issubclass(c, BaseModel) and c is not BaseModel}
    allowed = FINITE_BY_MODEL | {o for o in offenders if o[0] in position_models}
    unguarded = sorted(offenders - allowed)
    # Request models carry bounded numbers (ge/le) that reject NaN by comparison; they are not responses.
    request_models = {"SubmitRequest"}
    unguarded = [o for o in unguarded if o[0] not in request_models]
    assert unguarded == [], f"non-nullable numbers that can carry NaN/inf: {unguarded}"
    # And the allowlisted ones really do reject non-finite input.
    classes = {"CutoutStamp": ca.CutoutStamp, **position_models}
    for mname, fname in allowed:
        info = classes[mname].model_fields[fname]
        ad = TypeAdapter(info.rebuild_annotation())
        bad = (float("nan"), float("inf")) if fname == "target_xy" else float("nan")
        with pytest.raises(Exception):
            ad.validate_python(bad)


def test_unmodelled_legacy_endpoints_are_pinned():
    """api.py / api_explore.py / api_repro.py return plain dicts: they have NO response model, so their shape
    (declared by hand in frontend/src/api.ts) is not machine-checked. This inventory fails when a route is added
    or modelled, so the change gets a deliberate look."""
    from hipparchus import api
    unmodelled = []
    for path, ops in api.app.openapi()["paths"].items():
        for method, op in ops.items():
            sch = op["responses"].get("200", {}).get("content", {}).get("application/json", {}).get("schema", {})
            body = sch.get("items", sch)             # a list of free-form dicts is just as unmodelled
            if not body or (body.get("type") == "object" and body.get("additionalProperties") is True and "properties" not in body):
                unmodelled.append(f"{method.upper()} {path}")
    assert sorted(unmodelled) == sorted(UNMODELLED), set(unmodelled) ^ set(UNMODELLED)


UNMODELLED = [
    "GET /health", "GET /progress/{pid}", "GET /targets", "GET /robustness/{target_id}", "GET /observations", "GET /analyze",
    "GET /analysis/{aid}/epoch/{obs_id}.png", "GET /analysis/{aid}/animation.{fmt}", "GET /analysis/{aid}/pair/{pid}/{kind}.png", "GET /analysis/{aid}/evidence.json", "GET /analysis/{aid}/checks", "GET /analysis/{aid}/report.tex.zip",
    "GET /explore/meta", "GET /explore/hips", "GET /explore/resolve", "GET /explore/neossat", "GET /explore/cached", "GET /explore/mover_example", "GET /explore/mover_example/analysis", "GET /explore/stored_preset/{target_id}/analysis", "GET /explore/movers/{aid}", "GET /explore/stored", "GET /explore/spectrum/{aid}",   # /explore/stored: the stored analyses (final fix round, item 2)
    "GET /explore/compat/{aid}/{ref}", "GET /explore/pixels/{aid}/epoch/{obs_id}", "GET /explore/frame_geometry/{aid}", "GET /explore/pixels/{aid}/pair/{pid}",
    "GET /reproduce", "GET /reproduce/{case}.zip", "GET /report/{case}.html",
    "GET /target-evidence/{target_id}/analysis",    # stored target evidence (free-form like /analyze); /status and /flag-glossary are modelled
    "GET /explore/pixels/{aid}/epoch/{obs_id}/gaia", "GET /explore/pixels/{aid}/epoch/{obs_id}/catwise",   # RULE CHANGE: Gaia DR3 positions at the frame's date, a plain dict
    "GET /optical_check/{target_id}", "GET /external_check/{target_id}",  # RULE CHANGE: the independent ASAS-SN check of RW Aurigae, a plain dict read from the stored evidence file; its shape is declared by hand in frontend/src/externalCheck.ts
    "POST /cancel/{pid}",  # RULE CHANGE: the visitor stops their own running live job by its progress id; a small status dict
    "GET /motion_summary/{target_id}",  # RULE CHANGE: the motion-first summary of a mover, a plain dict read from the stored evidence file
    "GET /combine/{aid}/detector_coadd.png", "GET /combine/{aid}/detector_coadds",  # RULE CHANGE: the median image per detector and its list
    "GET /combine/{aid}/image.png",     # a PNG image, like the epoch and pair images above; the JSON routes of /combine are modelled
]


def test_offline_legacy_responses_have_the_keys_the_page_declares():
    """The two legacy endpoints that need no network: /targets and /explore/meta against api.ts."""
    from hipparchus import api
    ifaces, aliases = parse_ts((SRC / "api.ts").read_text())
    c = TestClient(api.app)
    targets = c.get("/targets").json()
    meta = c.get("/explore/meta").json()
    for iname, payload in (("Target", targets[0]), ("ExploreMeta", meta)):
        for fname, (optional, ttext) in ts_fields(iname, ifaces).items():
            if optional:
                continue
            assert fname in payload, f"api.ts {iname}.{fname} is not in the response"
            t = ts_type(ttext, aliases)
            if payload[fname] is None:
                assert t["null"], f"api.ts {iname}.{fname} gets null but is not typed nullable"
    assert all({k for k, (optional, _) in ts_fields("Target", ifaces).items() if not optional} <= set(t) for t in targets)     # optional fields (evidence) exist only on the stored-evidence presets
