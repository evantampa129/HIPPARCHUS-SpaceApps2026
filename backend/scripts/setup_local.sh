#!/usr/bin/env bash
# One-command local setup and verification of HIPPARCHUS from a fresh clone (nothing is installed outside the repository).
#
#   backend/scripts/setup_local.sh --check     only look at the prerequisites and print the plan (no network, no changes)
#   backend/scripts/setup_local.sh             create backend/.venv, install the pinned dependencies, build the frontend, run the backend tests
#   backend/scripts/setup_local.sh --run       as above, then start the application on http://127.0.0.1:8000
#
# Needs: python3 3.12 or newer, node 22 or newer with npm, and (for the install steps only) network access to PyPI and npm.
# The install uses deploy/constraints.txt, the versions the test suite passed with, so a fresh environment matches the verified one.
# Real SPHEREx cutouts are NOT downloaded here: tests that need data/cache skip with a stated reason.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
MODE="${1:-install}"
fail() { echo "setup_local: $*" >&2; exit 1; }

PY="${PYTHON:-python3}"
command -v "$PY" >/dev/null || fail "no $PY on PATH"
"$PY" - <<'PYCHECK' || fail "Python 3.12 or newer is required (two scripts use f-string syntax from 3.12)"
import sys
sys.exit(0 if sys.version_info >= (3, 12) else 1)
PYCHECK
command -v node >/dev/null || fail "node is required (22 or newer)"
NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
[ "$NODE_MAJOR" -ge 22 ] || fail "node 22 or newer is required, found $(node -v)"
command -v npm >/dev/null || fail "npm is required"
[ -f "$ROOT/deploy/constraints.txt" ] || fail "deploy/constraints.txt is missing: is this a complete clone?"

echo "python:  $("$PY" -V)    node: $(node -v)    repository: $ROOT"
echo "plan:    1) $ROOT/backend/.venv from deploy/constraints.txt  2) npm ci and build in frontend  3) backend tests (python -m pytest -q backend/tests)"
if [ "$MODE" = "--check" ]; then echo "check only: nothing was installed or changed"; exit 0; fi

[ -x "$ROOT/backend/.venv/bin/python" ] || "$PY" -m venv "$ROOT/backend/.venv"
VENV="$ROOT/backend/.venv/bin/python"
"$VENV" -m pip install -q --upgrade pip
"$VENV" -m pip install -q -c "$ROOT/deploy/constraints.txt" -e "$ROOT/backend[dev]"
(cd "$ROOT/frontend" && npm ci --no-audit --no-fund && npm run build)
(cd "$ROOT" && "$VENV" -m pytest -q -p no:cacheprovider backend/tests)
echo "setup_local: backend tests and the frontend build finished (see the pytest summary above for skips and their reasons)"
if [ "$MODE" = "--run" ]; then
  echo "starting on http://127.0.0.1:8000 (stop with Ctrl-C)"
  cd "$ROOT/backend" && exec "$VENV" -m uvicorn hipparchus.serve:app --host 127.0.0.1 --port 8000
fi
