"""HTTP client for the read-only candidate endpoints. Needs only httpx; nothing here computes science."""

from __future__ import annotations

import re
from typing import Any

import httpx

from hipparchus_sdk.types import (
    ID_PATTERN,
    CandidateDetail,
    CandidateList,
    ContractViolation,
    CutoutList,
)

_ID = re.compile(ID_PATTERN)


class ApiError(RuntimeError):
    def __init__(self, status: int | None, detail: str):
        super().__init__(f"{status}: {detail}" if status else detail)
        self.status, self.detail = status, detail


class NotFound(ApiError):
    pass


def check_id(candidate_id: str) -> str:
    """Refused before any request is built, so an id can never alter the URL path."""
    if not isinstance(candidate_id, str) or not _ID.match(candidate_id):
        raise ValueError(f"not a candidate id: {candidate_id!r}")
    return candidate_id


class RemoteClient:
    """`RemoteClient("http://host:8000")`, or pass `http=` any httpx.Client (a FastAPI TestClient works)."""

    def __init__(self, base_url: str = "http://127.0.0.1:8000", *, http: httpx.Client | None = None, timeout: float = 10.0):
        self._http = http or httpx.Client(base_url=base_url, timeout=timeout)
        self._own = http is None

    def close(self) -> None:
        if self._own:
            self._http.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _get(self, path: str) -> dict[str, Any]:
        try:
            r = self._http.get(path)
        except httpx.HTTPError as e:
            raise ApiError(None, f"transport error: {type(e).__name__}") from e
        if r.status_code >= 400:
            try:
                detail = str(r.json().get("detail", ""))
            except ValueError:
                detail = r.text[:200]
            raise (NotFound if r.status_code == 404 else ApiError)(r.status_code, detail)
        try:
            body = r.json()
        except ValueError as e:
            raise ContractViolation("response is not JSON") from e
        if not isinstance(body, dict):
            raise ContractViolation("response is not a JSON object")
        return body

    def list_candidates(self) -> CandidateList:
        return CandidateList.parse(self._get("/api/candidates"))

    def get_candidate(self, candidate_id: str) -> CandidateDetail:
        return CandidateDetail.parse(self._get(f"/api/candidates/{check_id(candidate_id)}"))

    def list_cutouts(self, candidate_id: str) -> CutoutList:
        return CutoutList.parse(self._get(f"/api/candidates/{check_id(candidate_id)}/cutouts"))
