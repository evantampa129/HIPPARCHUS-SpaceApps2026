#!/usr/bin/env bash
# Deploy-parity check: builds the Space image from what an upload would contain, not from the staging directory itself.
#   deploy/parity_check.sh [stored|live]      (needs docker; the live build downloads the pinned cutouts, about 630 MB)
# git and Hugging Face upload FILES only: an empty directory in the staged tree exists locally but is missing in the Space build ("COPY ...: not found").
# So the staged tree is reduced to its files, copied into a fresh directory, and THAT directory is built and started.
set -euo pipefail
# stored or live; the live image is the default.
MODE="${1:-live}"
# The repository root, found from the location of this script.
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# A scratch folder for the staged tree and the upload copy.
WORK="$(mktemp -d)"
# A unique name for the test image and container.
TAG="hipparchus-parity-$$"
# Always remove the container, the image and the scratch folder on exit.
trap 'docker rm -f "$TAG" >/dev/null 2>&1 || true; docker rmi -f "$TAG" >/dev/null 2>&1 || true; rm -rf "$WORK"' EXIT
# Stage the same tree that a deploy would stage.
HIPPARCHUS_SPACE_MODE="$MODE" "$ROOT/deploy/deploy_space.sh" --stage "$WORK/staged" >/dev/null
mkdir "$WORK/upload"
# Copy files only, as git and the Hugging Face upload would.
( cd "$WORK/staged" && find . -type f -print0 | cpio --null -pdm "$WORK/upload" 2>/dev/null )
if [ "$(find "$WORK/upload" -type f | wc -l)" -ne "$(find "$WORK/staged" -type f | wc -l)" ]; then echo "file copy differs from the staged tree" >&2; exit 1; fi
echo "building from $(find "$WORK/upload" -type f | wc -l) files, no empty directories"
docker build -q -t "$TAG" "$WORK/upload" >/dev/null
docker run -d --name "$TAG" -p 127.0.0.1:0:7860 "$TAG" >/dev/null
# The host port Docker chose for the container.
PORT="$(docker port "$TAG" 7860/tcp | head -1 | sed 's/.*://')"
# Wait up to two minutes for the health route, then check the security headers and run the smoke test.
for i in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1; then
    HDR="$(curl -fsS -D - -o /dev/null "http://127.0.0.1:$PORT/api/health" | tr -d '\r')"
    echo "$HDR" | grep -qix "content-security-policy: frame-ancestors 'self' https://huggingface.co https://\*.hf.space" || { echo "frame-ancestors header missing or different:" >&2; echo "$HDR" >&2; exit 1; }
    echo "$HDR" | grep -qi "^x-frame-options:" && { echo "X-Frame-Options must not be sent (it blocks the Hugging Face page)" >&2; exit 1; }
    echo "$HDR" | grep -qix "x-content-type-options: nosniff" && echo "$HDR" | grep -qix "referrer-policy: no-referrer" || { echo "nosniff / referrer-policy header missing" >&2; exit 1; }
    docker exec "$TAG" python -m hipparchus.smoke_mocked >/dev/null || { echo "the mocked IRSA/Sesame smoke test failed inside the image" >&2; docker exec "$TAG" python -m hipparchus.smoke_mocked >&2 || true; exit 1; }
    echo "parity ok ($MODE): image built from files only and /api/health answers; mocked IRSA/Sesame smoke test (56 listed, cap 30 of 56, preset 56/18/8) passed inside the image"; exit 0; fi
  sleep 2
done
docker logs "$TAG" 2>&1 | tail -20 >&2
echo "the image built but /api/health never answered" >&2; exit 1
