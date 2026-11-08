"""Routes of the stored target evidence (hipparchus/target_evidence.py): which stored targets this server holds, and the analysis of one of them.

Read-only and local: nothing here opens a connection. /target-evidence/{id}/analysis answers with the same JSON as /analyze (plus the "target_evidence"
block), and the analysis id it carries works with every endpoint that reads a finished analysis (epoch images, /explore/*, /combine/*).

Pipeline stage: EXPLAIN (serves stored target evidence).
Inputs : stored target evidence files on this server.
Outputs: target list and the stored analysis JSON of one target.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from hipparchus import target_evidence

router = APIRouter(prefix="/target-evidence", tags=["target-evidence"])


# Imports the api module on first use; a top-level import would be circular.
def _api():
    # We import api lazily because api itself includes this router; a top-level import would be circular.
    from hipparchus import api
    return api


# Response shape for the evidence status of one target.
class TargetStatus(BaseModel):
    name: str
    available: bool
    reason: str | None
    n_files: int
    verified_sha256: bool


# Response shape for the evidence status of every target.
class EvidenceStatus(BaseModel):
    directory_configured: bool
    reason: str | None
    licence_note: str
    targets: dict[str, TargetStatus]


# Response shape for the glossary of quality flags.
class FlagGlossaryResponse(BaseModel):
    glossary: dict[str, str]
    nan_text: str


@router.get("/status", response_model=EvidenceStatus)
def evidence_status() -> dict:
    """Which of the two stored targets are available on this server, and why not when they are not (never the directory path)."""
    return target_evidence.status()


@router.get("/flag-glossary", response_model=FlagGlossaryResponse)
def flag_glossary() -> dict:
    """The plain-language meaning of every flag plane the quality rules name (the same words for every analysis; needs no stored evidence)."""
    return {"glossary": target_evidence.FLAG_GLOSSARY, "nan_text": target_evidence.NAN_TEXT}


@router.get("/{target_id}/analysis")
def evidence_analysis(target_id: str) -> dict:
    """The stored-evidence analysis of eps_indi_b or r_dra, every file checked against the ledger. 404: unknown id; 503: no verified evidence (the reason is the detail)."""
    # We reject unknown ids before touching the disk, so a bad id never reveals anything about the evidence directory.
    if target_id not in target_evidence.target_ids():
        raise HTTPException(404, "No such stored target.")
    try:
        full = target_evidence.get_analysis(target_id)
    except target_evidence.Unavailable as e:
        # We surface only the stated reason (503), never a path, and drop the exception chain.
        raise HTTPException(503, str(e)) from None
    # We pass the result through the shared public filter so local paths are stripped.
    return _api()._public(full)
