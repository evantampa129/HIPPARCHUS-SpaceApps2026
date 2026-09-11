"""Gate-state contract: the only gate statuses this package may carry, and a scanner for gate-passed claims."""
import re

from . import common

EXPECTED_GATES = {"G1": "UNVERIFIED", "G2": "NOT AUTHORIZED", "G3": "BLOCKED"}
EXPECTED_OUT_OF_SCOPE = {"G4": "BLOCKED", "G5": "PENDING"}
_POSITIVE = re.compile(
    r"(?<![A-Za-z_])(NOT[ _]|UN|NON[ _-])?(PASSED|PASS|DONE|APPROVED|AUTHORIZED|AUTHORISED|VERIFIED|ACCEPTED|"
    r"CLEARED|GRANTED|COMPLETED|OPEN|OPENED|SIGNED|SATISFIED|MET)\b", re.IGNORECASE)
_GATE = re.compile(r"\bG[0-5]\b")


def load_gate_state():
    return common.load_json(common.PKG_DIR / "gate_state.json")


def validate_gate_state(doc):
    errors = [f"schema: {e}" for e in common.schema_errors("gates.state", doc)]
    if errors:
        return errors
    for gate, status in EXPECTED_GATES.items():
        if doc["gates"].get(gate, {}).get("status") != status:
            errors.append(f"GS gate {gate} must be {status!r}")
    for gate, status in EXPECTED_OUT_OF_SCOPE.items():
        if doc["out_of_scope_gates"].get(gate, {}).get("status") != status:
            errors.append(f"GS gate {gate} must be {status!r}")
    if set(doc["gates"]) != set(EXPECTED_GATES):
        errors.append("GS unexpected gate keys")
    return errors


def gate_claims(text):
    """Return fragments where a gate id is followed (same line, <=60 chars) by an un-negated positive status word."""
    hits = []
    for line in text.splitlines():
        for m in _GATE.finditer(line):
            window = line[m.end(): m.end() + 60]
            for p in _POSITIVE.finditer(window):
                if p.group(1) is None:
                    hits.append(line[m.start(): m.end() + p.end()].strip())
    return hits
