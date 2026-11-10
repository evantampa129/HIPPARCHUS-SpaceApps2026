"""Offline mode: the stored evidence files, read through the very functions the API serves.

We call hipparchus.candidates_api.list_candidates / get_candidate / list_cutouts directly, so the status rule,
the size limits and the id validation are the server's own, not a copy. The only thing we add is pointing the
module's EVIDENCE_DIR at the requested directory for the duration of a call (under a lock: that module global
is the one seam the module offers).
"""

from __future__ import annotations

import threading
from pathlib import Path

from fastapi import HTTPException

from hipparchus_sdk.client import ApiError, NotFound, check_id
from hipparchus_sdk.types import CandidateDetail, CandidateList, CutoutList

_LOCK = threading.Lock()


class OfflineClient:
    def __init__(self, evidence_dir: Path | str | None = None):
        from hipparchus import (
            candidates_api,  # imported here: the HTTP client must not need the science stack
        )
        self._api = candidates_api
        self._dir = Path(evidence_dir) if evidence_dir is not None else None

    def _call(self, fn, *args):
        with _LOCK:
            old = self._api.EVIDENCE_DIR
            if self._dir is not None:
                self._api.EVIDENCE_DIR = self._dir
            try:
                return fn(*args).model_dump(mode="json")      # the JSON the endpoint would have sent
            except HTTPException as e:
                raise (NotFound if e.status_code == 404 else ApiError)(e.status_code, str(e.detail)) from None
            finally:
                self._api.EVIDENCE_DIR = old

    def list_candidates(self) -> CandidateList:
        return CandidateList.parse(self._call(self._api.list_candidates))

    def get_candidate(self, candidate_id: str) -> CandidateDetail:
        return CandidateDetail.parse(self._call(self._api.get_candidate, check_id(candidate_id)))

    def list_cutouts(self, candidate_id: str) -> CutoutList:
        return CutoutList.parse(self._call(self._api.list_cutouts, check_id(candidate_id)))
