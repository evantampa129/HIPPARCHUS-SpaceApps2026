"""One process for a demo: the API under /api and the built web page at /.

Pipeline stage: EXPLAIN (serving).
Inputs : environment flags; the built frontend in frontend/dist.
Outputs: one ASGI app: API under /api and the web page at /.

Run after `npm run build` in frontend/:
    uvicorn hipparchus.serve:app --port 8080
"""

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware

from hipparchus.api import app as api_app
from hipparchus.candidates_api import router as candidates_router
from hipparchus.evidence_api import router as evidence_router
from hipparchus.guard import environment_flag

# Live public deployments: refuse every outbound host name except the listed ones (hipparchus/egress.py). Off unless the variable is set.
if os.environ.get("HIPPARCHUS_EGRESS_ALLOW", "").strip():
    from hipparchus import egress
    egress.install(egress.parse(os.environ["HIPPARCHUS_EGRESS_ALLOW"]))

# Public deployments: log unsafe setting combinations (never raises; see hipparchus/deploycheck.py). Runs first so the findings are logged even
# when a later import refuses to start (e.g. a jobs database without the read-only switch).
if environment_flag(os.environ, "HIPPARCHUS_PUBLIC"):
    from hipparchus import deploycheck
    deploycheck.log_findings(os.environ)

# Synthetic cutouts (test fixtures only): the flag and the marker file must agree, or we refuse to start (see candidates_api.synthetic_mode).
from hipparchus.candidates_api import synthetic_mode

synthetic_mode()

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"

# Files that are already compressed (or are fetched in ranges): sending them through gzip only costs time, and would break a range request of the video.
_ALREADY_COMPRESSED = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".webm", ".pdf", ".zip", ".gz", ".woff", ".woff2")
GZIP_MIN_BYTES = 1024
IMMUTABLE = "public, max-age=31536000, immutable"   # the hashed files under /assets/ (the name changes with the content)
REVALIDATE = "no-cache"                              # the pages: always asked again, answered 304 when unchanged
OTHER_STATIC = "public, max-age=3600"                # og.png, the PDFs, the video: replaced at a deploy, so only an hour


class SelectiveGZip(GZipMiddleware):
    """GZip for text answers of at least GZIP_MIN_BYTES (the page, scripts, styles and the JSON of the API); never for images, video, PDFs, zips or range requests."""

    # Skip compression for files that are already compressed and for range requests.
    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and (scope["path"].lower().endswith(_ALREADY_COMPRESSED)
                                        or any(k == b"range" for k, _ in scope.get("headers", []))):
            return await self.app(scope, receive, send)
        return await super().__call__(scope, receive, send)


class WebFiles(StaticFiles):
    """The built page. Cache-Control: a long immutable lifetime for the hashed files under assets/, revalidation for the HTML pages, an hour for everything else."""

    # Add the Cache-Control header that fits the kind of file that is being served.
    def file_response(self, full_path, stat_result, scope, status_code=200):
        response = super().file_response(full_path, stat_result, scope, status_code)
        path = scope.get("path", "")
        if "cache-control" not in response.headers:
            if path.startswith("/assets/"):
                response.headers["cache-control"] = IMMUTABLE
            elif str(full_path).endswith(".html"):
                response.headers["cache-control"] = REVALIDATE
            else:
                response.headers["cache-control"] = OTHER_STATIC
        return response


app = FastAPI(title="hipparchus demo")
app.add_middleware(SelectiveGZip, minimum_size=GZIP_MIN_BYTES)
# Same /api prefix the Vite dev proxy uses, so the page works unchanged in both setups.
# Read-only candidate evidence. Included before the /api mount so its routes (prefix /api/candidates) win.
app.include_router(candidates_router)
# Read-only stored scientific evidence (registry-verified artifacts). Same prefix rule as above; it computes nothing.
app.include_router(evidence_router)
# Job API (M5): opt-in only. Absent HIPPARCHUS_JOBS_DB nothing is mounted. A public deployment (stored-only or live) never mounts it, not even
# the read-only snapshot: that view lists job ids, names, timings, errors and the worker policy to ANY anonymous client (reproduced by
# tests/test_public_jobs_snapshot_finding.py), and no public page needs it. We therefore refuse at import, with the reason, instead of serving
# it silently. The snapshot stays available on a non-public server, behind the operator token (HIPPARCHUS_OPERATOR_TOKEN_FILE).
# Included before the /api mount so it wins.
if os.environ.get("HIPPARCHUS_JOBS_DB"):
    if environment_flag(os.environ, "HIPPARCHUS_PUBLIC"):
        raise RuntimeError("HIPPARCHUS_JOBS_DB is refused in public mode: the jobs API, including the read-only snapshot, would expose job metadata "
                           "(ids, names, timings, errors, policy) to anonymous clients. Unset HIPPARCHUS_JOBS_DB, or run a non-public server "
                           "with HIPPARCHUS_OPERATOR_TOKEN_FILE for operators.")
    from hipparchus.api_jobs import router_from_env
    app.include_router(router_from_env())
# Note: GET /api/analyze (mounted below) still starts archive work from a GET; only PublicGuard limits it.
app.mount("/api", api_app)
if DIST.exists():
    app.mount("/", WebFiles(directory=DIST, html=True), name="web")

# Operator token (optional, never in public mode): only the job API routes require `Authorization: Bearer <token>`. Default: nothing changes.
# A token file that is missing or has group/other permissions stops the start-up (hipparchus/operator_auth.py).
if os.environ.get("HIPPARCHUS_OPERATOR_TOKEN_FILE") and not environment_flag(os.environ, "HIPPARCHUS_PUBLIC"):
    from hipparchus.operator_auth import OperatorAuth
    app = OperatorAuth.from_env(app)

# Public, no-login hosting (e.g. a free Docker Space): rate limits, a cap on
# concurrent analyses, timeouts, input checks and cache eviction. Opt-in, so
# local runs and the tests are unchanged. See hipparchus/guard.py.
if environment_flag(os.environ, "HIPPARCHUS_PUBLIC"):
    from hipparchus import api, api_explore, archive, cutouts
    from hipparchus.guard import PublicGuard

    # Bounded live (opt-in, public live mode only): a global daily budget of analyses, searches and downloaded bytes, a small epoch limit for positions
    # that are not stored targets, and no eviction of the presets' cutouts (hipparchus/budget.py). Off unless HIPPARCHUS_LIVE_BUDGET=1.
    live_budget = None
    archive.LISTING_GATE = None
    api_explore.FETCH_GATE = None
    cutouts.DOWNLOAD_GATE = None   # re-derived on every import of this module, so a reload cannot leak a previous gate
    if not archive.PUBLIC_STORED_ONLY and environment_flag(os.environ, "HIPPARCHUS_LIVE_BUDGET"):
        from hipparchus.budget import DownloadGate, LiveBudget, fetch_gate, listing_gate
        live_budget = LiveBudget.from_env(os.environ, archive.RUNTIME_MANIFEST_DIR.parent)
        stored = [(t["ra"], t["dec"], t["detector"]) for t in api.TARGETS]
        cutouts.DOWNLOAD_GATE = DownloadGate(live_budget, stored)
        archive.LISTING_GATE = listing_gate(live_budget, stored)
        api_explore.FETCH_GATE = fetch_gate(live_budget)

    app = PublicGuard(
        # In stored-only mode the cache and the listings ARE the stored data: the guard must never prune them (its LRU pruning would delete stored
        # cutouts of a large cache after any request), so we hand it no directory to prune.
        app, cache_dir=None if archive.PUBLIC_STORED_ONLY else cutouts.CACHE_DIR,
        manifest_dir=None if archive.PUBLIC_STORED_ONLY else archive.RUNTIME_MANIFEST_DIR,
        # The preset targets' saved listings are the fallback when IRSA is down.
        protected_manifests={archive._manifest_path(t["ra"], t["dec"]).name for t in api.TARGETS},
        results=api._RESULTS, results_lock=api._LOCK,
        stored_only=archive.PUBLIC_STORED_ONLY,
        budget=live_budget, presets=[(t["ra"], t["dec"], t["detector"]) for t in api.TARGETS],
        # In live mode the LRU pruning must spare the preset targets' cutouts (looked up at pruning time).
        protected_cutouts=lambda: cutouts.preset_cutout_files(api.TARGETS))
