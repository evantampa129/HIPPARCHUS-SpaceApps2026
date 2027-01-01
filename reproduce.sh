#!/usr/bin/env bash
# One command: regenerate the headline numbers from this repository and the stored cutouts and diff them against docs/NUMBERS.txt.
# Prints PASS or FAIL per number and the run time. Offline: nothing is downloaded. Needs the cutouts in data/cache (see docs/details.html).
#   ./reproduce.sh                      (local Python environment with the backend installed)
#   docker build -f deploy/Dockerfile.reproduce -t hipparchus-reproduce . && docker run --rm --network none -v "$PWD/data/cache:/app/data/cache:ro" hipparchus-reproduce
set -euo pipefail
cd "$(dirname "$0")/backend"
PY="${PYTHON:-}"
if [ -z "$PY" ]; then if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY=python3; fi; fi
exec "$PY" scripts/reproduce_headline.py "$@"
