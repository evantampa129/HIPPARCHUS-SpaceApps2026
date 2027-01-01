"""One process for a demo: the API under /api and the built web page at /.

Pipeline stage: EXPLAIN (serving).
Inputs : environment flags; the built frontend in frontend/dist.
Outputs: one ASGI app: API under /api and the web page at /.

Run after `npm run build` in frontend/:
    uvicorn hipparchus.serve:app --port 8080
"""

import os
import posixpath
import re
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware

from hipparchus.api import app as api_app
from hipparchus.candidates_api import router as candidates_router
from hipparchus.evidence_api import router as evidence_router
from hipparchus.guard import environment_flag
from hipparchus.repo_links import REPO
from hipparchus.repro_card import repo_commit

# Live public deployments: refuse every outbound host name except the listed ones (hipparchus/egress.py). Off unless the variable is set.
if os.environ.get("HIPPARCHUS_EGRESS_ALLOW", "").strip():
    from hipparchus import egress
    egress.install(egress.parse(os.environ["HIPPARCHUS_EGRESS_ALLOW"]))

# Runs first so unsafe settings are logged even if a later import refuses to start.
if environment_flag(os.environ, "HIPPARCHUS_PUBLIC"):
    from hipparchus import deploycheck
    deploycheck.log_findings(os.environ)

# Synthetic test cutouts need both the flag and the marker file, or we refuse to start.
from hipparchus.candidates_api import synthetic_mode

synthetic_mode()

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "frontend" / "dist"
DETAILS = ROOT / "docs" / "details.html"         # the full text; the app serves its own copy, so the page opens before it is on GitHub Pages
PAGE_PICTURES = {"/img": ROOT / "docs" / "img", "/report/figures": ROOT / "report" / "figures"}     # what its <img> tags ask for


def details_page(text: str, ref: str) -> str:
    """The page as this app serves it: a link to another file of the repository opens that file on GitHub, at the commit the app was built from."""
    def one(m: re.Match) -> str:
        url = m.group(1)
        if url.startswith(("#", "http:", "https:", "mailto:", "data:")) or url.split("#")[0] == "details.html":
            return m.group(0)
        path, mark, anchor = url.partition("#")
        return f'<a{m.group(0)[2:m.start(1) - m.start(0)]}{REPO}/blob/{ref}/{posixpath.normpath(posixpath.join("docs", path))}{mark}{anchor}"'
    return re.sub(r'<a\b[^>]*?\shref="([^"]*)"', one, text)

# Gzip saves nothing on compressed files and would break range requests for the video.
_ALREADY_COMPRESSED = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".webm", ".pdf", ".zip", ".gz", ".woff", ".woff2")
GZIP_MIN_BYTES = 1024
IMMUTABLE = "public, max-age=31536000, immutable"   # the hashed files under /assets/ (the name changes with the content)
REVALIDATE = "no-cache"                              # the pages: always asked again, answered 304 when unchanged
OTHER_STATIC = "public, max-age=3600"                # og.png, the PDFs, the video: replaced at a deploy, so only an hour


class SelectiveGZip(GZipMiddleware):
    """GZip for text answers of at least GZIP_MIN_BYTES (the page, scripts, styles and the JSON of the API); never for images, video, PDFs, zips or range requests."""

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and (scope["path"].lower().endswith(_ALREADY_COMPRESSED)
                                        or any(k == b"range" for k, _ in scope.get("headers", []))):
            return await self.app(scope, receive, send)
        return await super().__call__(scope, receive, send)


class WebFiles(StaticFiles):
    """The built page. Cache-Control: a long immutable lifetime for the hashed files under assets/, revalidation for the HTML pages, an hour for everything else."""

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
# The same /api prefix as the Vite dev proxy, so the page works unchanged in both setups.
# This router goes before the /api mount so that its routes win.
app.include_router(candidates_router)
# Read-only stored evidence, mounted before /api for the same reason.
app.include_router(evidence_router)
# The job API is opt-in and never mounted on a public deployment: it would show job ids, timings, errors and the worker
# policy to anonymous clients. We refuse at import with the reason. It goes before /api so that it wins.
if os.environ.get("HIPPARCHUS_JOBS_DB"):
    if environment_flag(os.environ, "HIPPARCHUS_PUBLIC"):
        raise RuntimeError("HIPPARCHUS_JOBS_DB is refused in public mode: the jobs API, including the read-only snapshot, would expose job metadata "
                           "(ids, names, timings, errors, policy) to anonymous clients. Unset HIPPARCHUS_JOBS_DB, or run a non-public server "
                           "with HIPPARCHUS_OPERATOR_TOKEN_FILE for operators.")
    from hipparchus.api_jobs import router_from_env
    app.include_router(router_from_env())
# Note: GET /api/analyze (mounted below) still starts archive work from a GET; only PublicGuard limits it.
app.mount("/api", api_app)
if DETAILS.is_file():
    @app.api_route("/details.html", methods=["GET", "HEAD"], include_in_schema=False)
    def details() -> HTMLResponse:
        return HTMLResponse(details_page(DETAILS.read_text(), repo_commit() or "main"), headers={"cache-control": REVALIDATE})
for at, folder in PAGE_PICTURES.items():
    if folder.is_dir():
        app.mount(at, WebFiles(directory=folder), name=at.strip("/").replace("/", "-"))
if DIST.exists():
    app.mount("/", WebFiles(directory=DIST, html=True), name="web")

# Operator token (optional, never in public mode): only the job API routes require `Authorization: Bearer <token>`. Default: nothing changes.
# A token file that is missing or has group/other permissions stops the start-up (hipparchus/operator_auth.py).
if os.environ.get("HIPPARCHUS_OPERATOR_TOKEN_FILE") and not environment_flag(os.environ, "HIPPARCHUS_PUBLIC"):
    from hipparchus.operator_auth import OperatorAuth
    app = OperatorAuth.from_env(app)

# Limits for public, no-login hosting. Opt-in, so local runs and the tests are unchanged.
if environment_flag(os.environ, "HIPPARCHUS_PUBLIC"):
    from hipparchus import api, api_explore, archive, cutouts
    from hipparchus.guard import PublicGuard

    # A daily budget for public live mode. Off unless HIPPARCHUS_LIVE_BUDGET=1.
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
        # In stored-only mode the cache IS the stored data, so the guard gets no directory it could prune.
        app, cache_dir=None if archive.PUBLIC_STORED_ONLY else cutouts.CACHE_DIR,
        manifest_dir=None if archive.PUBLIC_STORED_ONLY else archive.RUNTIME_MANIFEST_DIR,
        # The preset targets' saved listings are the fallback when IRSA is down.
        protected_manifests={archive._manifest_path(t["ra"], t["dec"]).name for t in api.TARGETS},
        results=api._RESULTS, results_lock=api._LOCK,
        stored_only=archive.PUBLIC_STORED_ONLY,
        budget=live_budget, presets=[(t["ra"], t["dec"], t["detector"]) for t in api.TARGETS],
        # In live mode the LRU pruning must spare the preset targets' cutouts (looked up at pruning time).
        protected_cutouts=lambda: cutouts.preset_cutout_files(api.TARGETS))
