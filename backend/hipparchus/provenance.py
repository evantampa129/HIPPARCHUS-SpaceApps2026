"""Provenance chain for evidence JSON (ADV-03).

Purpose : Build the chain exposure -> cutout -> header -> QC -> measurement that new evidence JSON files carry.
Inputs  : Plain values (identifiers, file hashes, header keys, QC flags, measurement label); no file access, no network.
Outputs : A JSON-safe dict with a SHA-256 over its canonical content, so a later edit is detectable.
Limits  : It records where a number came from; it does not make the number scientifically valid.
"""
from __future__ import annotations

import hashlib
import json
import re

_SHA = re.compile(r"^[0-9a-f]{64}$")
STAGES = ("exposure", "cutout", "header", "qc", "measurement")


# Stable JSON bytes of an object, so the same content always has the same hash.
def _canonical(obj: object) -> bytes:
    # We serialise with sorted keys and no spaces so the same content always hashes the same.
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def build_chain(*, exposure_id: str, cutout_file: str, cutout_sha256: str, header_keys: dict[str, object],
                qc_flags: list[str], measurement: str, source: str) -> dict:
    """Return the provenance chain. Raises ValueError on a missing id, a malformed hash or an empty measurement label."""
    if not exposure_id or not cutout_file or not measurement or not source:
        raise ValueError("exposure_id, cutout_file, measurement and source are required")
    if not _SHA.match(cutout_sha256):
        raise ValueError("cutout_sha256 must be 64 lowercase hex characters")
    body = {
        "stages": list(STAGES),
        "exposure": {"id": exposure_id, "source": source},
        "cutout": {"file": cutout_file, "sha256": cutout_sha256},
        "header": {k: header_keys[k] for k in sorted(header_keys)},
        "qc": {"flags": sorted(qc_flags)},
        "measurement": {"label": measurement},
    }
    return {**body, "chain_sha256": hashlib.sha256(_canonical(body)).hexdigest()}


def verify_chain(chain: dict) -> bool:
    """True when the chain has every stage and its hash matches its content."""
    try:
        body = {k: v for k, v in chain.items() if k != "chain_sha256"}
        return (tuple(body["stages"]) == STAGES and all(s in body for s in STAGES if s != "qc") and "qc" in body
                and hashlib.sha256(_canonical(body)).hexdigest() == chain["chain_sha256"])
    except (KeyError, TypeError, ValueError):
        return False


def attach(evidence: dict, chain: dict) -> dict:
    """Return a copy of an evidence dict with the chain under 'provenance_chain' (never overwrites an existing one)."""
    if "provenance_chain" in evidence:
        raise ValueError("evidence already carries a provenance_chain")
    return {**evidence, "provenance_chain": chain}
