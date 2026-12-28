"""Stable, machine-readable error codes next to the human sentence.

Pipeline stage: EXPLAIN (HTTP error contract; nothing here changes a result).
Inputs : an HTTP status, a stable code and the sentence the page may show.
Outputs: {"detail": <sentence>, "code": <code>} with the same status and headers FastAPI's HTTPException would send.

`detail` is unchanged for every existing client; `code` is new, so the page can choose its own wording by cause instead of by parsing sentences.
Codes (HTTP status): name_lookup_disabled (503), name_service_down (502/504), name_lookup_budget (503), not_found (404, no object of that name),
bad_name (422), stored_only (503), offline (503), fov_unavailable (503), example_unavailable (503), stored_unavailable (503), archive_down (503), download_failed (503), rate_limited (429), request_running (429),
server_busy (503), cancelled (409, the visitor stopped their own run), daily_limit (503), analysis_timeout (504), bad_request (422), read_only (405), query_too_long (414), headers_too_large (431),
no_such_class (404), classes_full (503), class_full (409), classroom_off (404), body_not_accepted (413) (classroom mode).
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

CODES = frozenset({
    "name_lookup_disabled", "name_service_down", "name_lookup_budget", "not_found", "bad_name", "stored_only", "offline", "fov_unavailable", "example_unavailable", "stored_unavailable",
    "archive_down", "download_failed", "rate_limited", "request_running", "server_busy", "daily_limit", "analysis_timeout", "bad_request", "read_only",
    "query_too_long", "headers_too_large", "cancelled", "no_such_class", "classes_full", "class_full", "classroom_off", "body_not_accepted",
})


# An HTTP error that also carries a short machine-readable code.
class CodedHTTPException(HTTPException):
    def __init__(self, status_code: int, code: str, detail: str, headers: dict[str, str] | None = None):
        assert code in CODES, code
        super().__init__(status_code, detail, headers=headers)
        self.code = code


# Turns a coded error into a JSON answer with its code.
async def _coded_handler(_request: Request, exc: CodedHTTPException) -> JSONResponse:
    return JSONResponse({"detail": exc.detail, "code": exc.code}, status_code=exc.status_code, headers=exc.headers)


# Registers the coded-error handler on the app.
def install(app: FastAPI) -> None:
    app.add_exception_handler(CodedHTTPException, _coded_handler)
