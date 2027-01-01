#!/usr/bin/env bash
# Independent replication of the headline numbers: needs git and Docker, nothing else. See "Replicate" in docs/details.html.
#   ./deploy/replicate.sh [CUTOUT_FOLDER]      (default: data/cache; missing files are downloaded and every file is checked)
# Writes replication_result.md, a result form with the run's output already in it. Nothing is sent anywhere.
set -euo pipefail
cd "$(dirname "$0")/.."
CACHE="$(mkdir -p "${1:-data/cache}" && cd "${1:-data/cache}" && pwd)"
IMAGE=hipparchus-reproduce
LOG="$(mktemp)"
trap 'rm -f "$LOG"' EXIT
start=$(date +%s)
echo "1/3 building the container"
docker build -q -f deploy/Dockerfile.reproduce -t "$IMAGE" . >/dev/null
echo "2/3 fetching and checking the image cutouts (about 660 MB the first time)"
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/deploy/cutouts_manifest.json:/tmp/manifest.json:ro" -v "$CACHE:/app/data/cache" \
  -v "$PWD/backend/scripts/fetch_cutouts.py:/app/backend/scripts/fetch_cutouts.py:ro" \
  --entrypoint python "$IMAGE" scripts/fetch_cutouts.py /tmp/manifest.json /app/data/cache
echo "3/3 recomputing with no network"
status=0
docker run --rm --network none -v "$CACHE:/app/data/cache:ro" "$IMAGE" 2>&1 | tee "$LOG" || status=$?
{
  echo "# HIPPARCHUS replication result"
  echo
  echo "Fill in the four blank lines. Change nothing else: a FAIL line is as useful as a PASS."
  echo
  echo "- Who ran it (optional):"
  echo "- Connection to the project (none, friend, classmate, teacher, other):"
  echo "- Did you change any file before running (yes or no, and what):"
  echo "- Anything that went wrong or was unclear:"
  echo
  echo "## Filled in by the script"
  echo
  echo "- Commit: $(git rev-parse HEAD 2>/dev/null || echo unknown)"
  echo "- Files changed against the commit: $(git status --porcelain 2>/dev/null | grep -cv replication_result.md || true)"
  echo "- Date (UTC): $(date -u +%Y-%m-%d)"
  echo "- System: $(uname -s) $(uname -m), Docker $(docker version --format '{{.Server.Version}}')"
  echo "- Seconds: $(( $(date +%s) - start ))"
  echo "- Exit code of the recomputation: $status"
  echo
  echo '```'
  cat "$LOG"
  echo '```'
} > replication_result.md
echo "Result form written to replication_result.md (exit code $status)."
exit "$status"
