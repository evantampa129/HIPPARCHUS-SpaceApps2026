"""Contract validators for the offline adapter's request/output records, q-schedule and design counts.

Source: pre-pilot/OFFLINE_ADAPTER.md (+ LIMITS_AND_GATES.md caps, plan.json profile/grids, harness.py for the gap
panel family). VALIDATES records only: there is no adapter, no engine call and no file/network access here.
The executable "no network / no protected data" proofs live in the tests, against a stub adapter that is NOT part
of this package.
"""
import math
from fractions import Fraction

from hipparchus.protection import is_protected

from . import common
from .constants import (
    ENGINE_PROFILE,
    FAMILIES,
    GAP_CADENCES,
    GAP_FAMILY_BY_CADENCE,
    GAP_VARIANTS,
    GRIDS,
    INJECTION_BRIGHTNESS,
    INJECTION_CLASSES,
    KNOWN_OBJECT_TOKENS,
    NULL_DESIGN,
    PLAN_CAPS,
    PROTECTED_PATH_TOKENS,
    RESOURCE_LIMIT_MAX,
)

FORBIDDEN_REQUEST_KEY_TOKENS = ("truth", "known_object", "known-object", "mover_id", "horizons", "credential",
                                "kleopatra", "tamriko", "eros", "primary_checkout", "fits")


def full_grid(spec):
    lo = 1 / Fraction(spec["d_max_au"])
    hi = 1 / Fraction(spec["d_min_au"])
    step = Fraction(spec["max_step_inverse_au"])
    if not 0 < lo < hi or step <= 0:
        raise ValueError("invalid grid range")
    count = 1 + math.ceil((hi - lo) / step)
    if count != spec["count"]:
        raise ValueError(f"grid count {count} differs from the declared {spec['count']}")
    return [lo + (hi - lo) * i / (count - 1) for i in range(count)]


def expected_q_schedule(family, arm, grids=GRIDS):
    """Exact rational q = 1/D strings (au^-1). observed -> []; grid_1 = central index (tie -> lower q); grid_3 adds ends."""
    if arm == "observed":
        return []
    full = full_grid(grids[family])
    n = len(full)
    mid = full[(n - 1) // 2]
    pick = {"grid_1": [mid], "grid_3": [full[0], mid, full[-1]], "grid_full": full}[arm]
    return [str(q) for q in pick]


def q_to_float(text):
    """Single conversion to float; raises on non-finite or non-positive."""
    value = float(Fraction(text))
    if not (math.isfinite(value) and value > 0):
        raise ValueError(f"q {text!r} is not finite and positive")
    return value


def validate_q_list(strings):
    errors = []
    try:
        floats = [q_to_float(s) for s in strings]
    except (ValueError, ZeroDivisionError) as exc:
        return [f"AC-08 {exc}"]
    if len(set(strings)) != len(strings) or len(set(floats)) != len(floats):
        errors.append("AC-08 q values must be unique")
    if any(b <= a for a, b in zip(floats, floats[1:])):
        errors.append("AC-08 q values must be strictly ascending after float conversion")
    return errors


def _forbidden_keys(value, path="$"):
    out = []
    if isinstance(value, dict):
        for key, item in value.items():
            if any(tok in key.lower() for tok in FORBIDDEN_REQUEST_KEY_TOKENS):
                out.append(f"{path}.{key}")
            out += _forbidden_keys(item, f"{path}.{key}")
    elif isinstance(value, list):
        for i, item in enumerate(value):
            out += _forbidden_keys(item, f"{path}[{i}]")
    return out


def path_policy_errors(rel):
    """Static string policy for a requested relative path (symlink/hard-link checks need the filesystem: see tests)."""
    errors = []
    if "://" in rel or rel.lower().startswith(("file:", "http:", "https:", "ftp:")):
        errors.append("AC-01 URI input is rejected")
    if rel.startswith("/") or "\\" in rel or ".." in rel.split("/"):
        errors.append("AC-01 absolute path or traversal is rejected")
    low = rel.lower()
    for token in PROTECTED_PATH_TOKENS + KNOWN_OBJECT_TOKENS:
        if token.lower() in low:
            errors.append(f"AC-02 path contains protected/known-object token {token!r}")
    if is_protected(rel):
        errors.append("AC-02 path contains a protected holdout name")
    return errors


def validate_request(doc):
    errors = [f"AC-06 truth/known-object/credential-bearing key {key}" for key in _forbidden_keys(doc)]
    errors += [f"schema: {e}" for e in common.schema_errors("adapter.request", doc)]
    if errors:
        return errors
    arm, family = doc["arm"], doc["family"]
    if arm == "observed":
        if family != "none" or doc["q_inverse_au_exact"] != []:
            errors.append("AC-09 the observed arm has family 'none' and an empty q list")
    else:
        if family not in FAMILIES:
            errors.append("AC-07 grid arms need a grid family")
        else:
            errors += validate_q_list(doc["q_inverse_au_exact"])
            if doc["q_inverse_au_exact"] != expected_q_schedule(family, arm):
                errors.append("AC-07 q list differs from the frozen schedule for this family/arm")
    params = doc["link_params"]
    expected = {k: v for k, v in ENGINE_PROFILE.items() if k not in ("observed_systematic_arcsec",
                                                                   "grid_systematic_arcsec")}
    expected["systematic_arcsec"] = (ENGINE_PROFILE["observed_systematic_arcsec"] if arm == "observed"
                                     else ENGINE_PROFILE["grid_systematic_arcsec"])
    for key, value in expected.items():
        if params.get(key) != value:
            errors.append(f"AC-11 link_params.{key} must equal the frozen profile value {value!r}")
    blob = doc["detections_blob"]
    errors += path_policy_errors(blob["relative_path"])
    if blob["bytes"] > RESOURCE_LIMIT_MAX["max_input_bytes"]:
        errors.append("AC-17 canonical input exceeds 256 KiB")
    if blob["n_detections"] > PLAN_CAPS["input_detections_per_field"]:
        errors.append("AC-17 more than 180 detections")
    if blob["n_detections"] == 0 and not doc["generator_manifest"].get("explicit_zero_input"):
        errors.append("AC-20 a zero-detection input needs an explicit generator manifest declaration")
    for name, cap in RESOURCE_LIMIT_MAX.items():
        if doc["resource_limits"][name] > cap:
            errors.append(f"AC-17 resource_limits.{name} exceeds the frozen cap {cap}")
    return errors


def validate_output(doc, request=None):
    errors = [f"schema: {e}" for e in common.schema_errors("adapter.output", doc)]
    if errors:
        return errors
    if doc["status"] == "OK":
        if doc["output_sha256"] is None:
            errors.append("AC-12 an OK output needs its output hash")
    else:
        if doc["output_sha256"] is not None:
            errors.append("AC-13 a non-OK job must not publish an output hash")
        if doc["partial_tracklets"]["available_for_evaluation"]:
            errors.append("AC-13 partial tracklets are debugging counts outside evaluation")
    if doc["hypothesis_terminal_lines"] != doc["expected_hypotheses"]:
        errors.append("AC-14 every expected hypothesis needs exactly one terminal line (NOT_RUN included)")
    if request is not None:
        for key in ("run_id", "job_id", "attempt_id"):
            if doc[key] != request[key]:
                errors.append(f"AC-12 {key} differs from the request")
        want = max(1, len(request["q_inverse_au_exact"]))
        if doc["expected_hypotheses"] != want:
            errors.append(f"AC-14 expected_hypotheses {doc['expected_hypotheses']} != {want}")
    return errors


def expected_design_counts(grids=GRIDS, gap_family=GAP_FAMILY_BY_CADENCE):
    """Jobs/calls/scenarios/blocks implied by PROTOCOL.md section 4 + plan.json (+ harness.py gap family)."""
    size = {arm: {fam: len(expected_q_schedule(fam, arm, grids)) for fam in FAMILIES}
            for arm in ("grid_1", "grid_3", "grid_full")}
    per_family_calls = {fam: sum(size[a][fam] for a in size) for fam in FAMILIES}
    keys, calls, blocks = [], 0, set()

    def add(block, scenario, families):
        nonlocal calls
        blocks.add(block)
        keys.append((block, scenario, "none", "observed"))
        calls += 1
        for fam in families:
            for arm in ("grid_1", "grid_3", "grid_full"):
                keys.append((block, scenario, fam, arm))
            calls += per_family_calls[fam]

    scenarios = 0
    for density in NULL_DESIGN["density"]:
        for clutter in NULL_DESIGN["clutter"]:
            for rep in range(NULL_DESIGN["replicates"]):
                scenarios += 1
                add(f"null/{density}/{clutter}/{rep}", f"null/{density}/{clutter}/{rep}/no_mover", sorted(FAMILIES))
    for family, grid in sorted(INJECTION_CLASSES.items()):
        for brightness in INJECTION_BRIGHTNESS:
            scenarios += 1
            add(f"injection/{family}", f"injection/{family}/{brightness}", [grid])
    for cadence in GAP_CADENCES:
        for variant in GAP_VARIANTS:
            scenarios += 1
            add(f"gap/{cadence}", f"gap/{cadence}/{variant}", [gap_family[cadence]])
    return {"scenarios": scenarios, "blocks": len(blocks), "jobs": len(keys), "hypothesis_calls": calls,
            "job_keys": keys}


def validate_terminal_ledger(keys, expected_keys):
    """Exactly one terminal record per planned job key (no missing, duplicate or unplanned)."""
    errors = []
    seen = {}
    for key in keys:
        seen[tuple(key)] = seen.get(tuple(key), 0) + 1
    planned = {tuple(k) for k in expected_keys}
    for key, n in seen.items():
        if key not in planned:
            errors.append(f"AC-14 unplanned terminal record {key}")
        if n > 1:
            errors.append(f"AC-14 duplicate terminal record {key}")
    for key in sorted(planned - set(seen)):
        errors.append(f"AC-14 missing terminal record {key}")
    return errors
