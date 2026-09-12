"""Helper that turns a candidate answer into a reproducibility manifest (hipparchus.manifest)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from hipparchus import manifest as mf

from hipparchus_sdk.types import CandidateDetail


class ProvenanceMismatch(RuntimeError):
    """The local file differs from the hash the server reported for it."""


def candidate_manifest(detail: CandidateDetail, *, exit_status: int | None, root: Path | None = None,
                       parameters: dict[str, Any] | None = None, modules: tuple[str, ...] = ("hipparchus.candidates_api",),
                       **kw) -> dict[str, Any]:
    """Manifest of the evidence files behind `detail`, hashed on disk under `root` (default: the repository).

    We then compare each local hash with the sha256 the API reported for the same file and refuse to continue on
    a difference: a manifest that quietly describes other data than the answer was computed from would be worse
    than none. `exit_status` has no default; say what you observed, or None.
    """
    root = root or mf.REPO_ROOT
    man = mf.build_manifest(inputs=[p.path for p in detail.provenance], modules=modules, root=root, exit_status=exit_status,
                            parameters={"candidate_id": detail.candidate_id, **(parameters or {})}, job_type="sdk.candidate", **kw)
    local = {e["path"]: e["sha256"] for e in man["inputs"]}
    bad = sorted(p.path for p in detail.provenance if local.get(p.path) != p.sha256)
    if bad:
        raise ProvenanceMismatch("local evidence differs from what the API reported: " + ", ".join(bad))
    return man
