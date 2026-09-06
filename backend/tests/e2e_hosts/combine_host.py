"""Test host for the browser suite of the combination views: the demo app of serve.py plus the api_combine router under /api.

api.py does not include that router yet (the integrator does), so the suite starts the guarded backend with
    uvicorn --app-dir backend/tests/e2e_hosts combine_host:app
Routes of this wrapper are matched first; everything else (the /api mount with /analyze, the page at /) is serve.app unchanged, in the same process,
so both see the same finished analyses. Nothing here touches the network.
"""

from fastapi import FastAPI
from hipparchus import api_combine, serve

app = FastAPI(title="hipparchus combine test host")
app.include_router(api_combine.router, prefix="/api")
app.mount("/", serve.app)
