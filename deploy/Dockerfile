# Public demo image: builds the web page, then serves it with the API from one uvicorn process. Built from the staging folder made by
# deploy/deploy_space.sh, which copies only the files listed there (the 159 preset cutouts only as verified, pinned files; no secrets).
#
# SECURE CONFIGURATION (the reasoning lives next to the settings; see also docker-compose.example.yml, nginx.conf.example, env.example):
#  * the process runs as an unprivileged user (uid 1000, no login shell) and owns only data/ (cache, saved listings, budget state);
#  * the image is built to run with a READ-ONLY root file system: everything the application writes goes to data/ (a volume) or /tmp (tmpfs).
#      docker run --read-only --tmpfs /tmp:size=64m,mode=1777 -v hipparchus-data:/app/data --cap-drop ALL --security-opt no-new-privileges ...
#  * pin the base images by digest before a real deployment (docker buildx imagetools inspect python:3.12-slim) so a rebuild cannot change them silently;
#    the digests are not written here because they must be looked up online, and this file was prepared without network access;
#  * HIPPARCHUS_PUBLIC=1 means stored-only: no outbound network, the job API refused, POST refused. Live mode is a separate, deliberate decision (env.example).
#  * uvicorn: --no-proxy-headers (the application reads X-Forwarded-For itself, under HIPPARCHUS_TRUSTED_PROXY_HOPS; two layers must not both interpret it),
#    --limit-concurrency (open requests beyond it get 503 instead of queueing), --timeout-keep-alive (idle connections are dropped). uvicorn has NO
#    limit on the size of a header line (tested with 0.54: a 10 MB header is accepted) and no time limit for a client that sends its request slowly:
#    those two limits belong to the reverse proxy in front (nginx.conf.example); the application adds its own 431 above HIPPARCHUS_MAX_HEADER_BYTES.

# First image: build the web page.
FROM node:22-slim@sha256:c88745c2d38bc82ba20d2bdfdb18423b1d2b8968dbcfc6dbae140044ed14b31e AS web
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# Final image: the Python API, which also serves the built page.
FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    MPLCONFIGDIR=/tmp/mpl HOME=/tmp \
    HIPPARCHUS_PUBLIC=1
# Spaces run the container as uid 1000; give that user the data folder (cache, saved archive listings) and nothing else.
# A small TeX (pdflatex with the basic, recommended and font-recommended packages) so the server can make the PDF report; no full TeX Live.
RUN apt-get update && apt-get install -y --no-install-recommends texlive-latex-base texlive-latex-recommended texlive-fonts-recommended lmodern && rm -rf /var/lib/apt/lists/*
RUN useradd --uid 1000 --no-create-home --shell /usr/sbin/nologin app
WORKDIR /app
COPY deploy/constraints.txt /tmp/constraints.txt
COPY backend/pyproject.toml backend/pyproject.toml
COPY backend/hipparchus backend/hipparchus
# The commit the staging script staged (the image has no .git); read by the "Reproduce this result" card.
COPY COMMI[T] /app/
RUN pip install -c /tmp/constraints.txt -e backend
COPY data/manifests data/manifests
# The evidence and prebuilt bundles: read by the reproduction and mini-report routes.
COPY submission/evidence submission/evidence
COPY submission/bundles submission/bundles
COPY --from=web /src/frontend/dist frontend/dist
# The full text the app serves at /details.html, and its pictures.
COPY docs/details.html docs/details.html
COPY docs/img docs/img
COPY report/figures report/figures
# data/cache holds the cutouts, data/runtime the runtime listings and the live budget state: the only places the application writes under /app.
# The 159 cutouts of the three presets (RW Aur 56, Barnard's Star 58, WISE 0855 45) are baked in exactly as in Dockerfile.live, so the stored-only image answers the three
# gallery cases from stored data at once and never shows "0 photos" under a card that says Changed. Every file is checked against the SHA-256 pinned in
# deploy/cutouts_manifest.json and the build stops on any difference. They come from data/baked when the operator baked them in at staging (HIPPARCHUS_BAKE_CACHE_DIR), otherwise from the public dataset evantampa129/hipparchus-cutouts at BUILD time; the running server makes no outgoing request either way.
COPY deploy/cutouts_manifest.json /tmp/cutouts_manifest.json
COPY backend/scripts/fetch_cutouts.py /tmp/fetch_cutouts.py
COPY data/baked data/cache
RUN mkdir -p data/cache data/runtime && python /tmp/fetch_cutouts.py /tmp/cutouts_manifest.json data/cache && rm /tmp/fetch_cutouts.py && chown -R app:app data
# From here on, run as the unprivileged user.
USER app
ENV PORT=7860
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ['PORT'] + '/api/health', timeout=3).close()"]
# Respect the port assigned by container hosts while keeping uvicorn as PID 1 (signals reach it; compose adds `init: true` for zombie reaping).
CMD ["sh", "-c", "exec uvicorn hipparchus.serve:app --host 0.0.0.0 --port \"$PORT\" --no-proxy-headers --limit-concurrency 64 --timeout-keep-alive 5 --no-server-header --no-access-log"]
