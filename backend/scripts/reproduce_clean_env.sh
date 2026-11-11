#!/usr/bin/env bash
# Clean-environment reproduction of the main HIPPARCHUS results.
#
# We build a fresh virtual environment from the pinned lock file, install the
# backend without letting pip resolve anything else, and rerun offline checks
# whose published outputs are in the repository. Each check compares the new
# numbers with the published ones under a tolerance stated in compare_rerun_outputs.py.
# This shows the results are deterministic in a fresh environment on this machine;
# it is not a replication on other hardware or by another person.
#
# Usage: backend/scripts/reproduce_clean_env.sh [WORKDIR]   (default: a new temporary directory)
# Needs: python3.12, network access to PyPI for the install step only.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="${1:-$(mktemp -d)}"
mkdir -p "$WORK"
echo "workdir: $WORK"
python3 -m venv "$WORK/venv"
"$WORK/venv/bin/pip" install -q --upgrade pip
"$WORK/venv/bin/pip" install -q -r "$ROOT/backend/requirements-lock.txt"
"$WORK/venv/bin/pip" install -q --no-deps -e "$ROOT/backend"
PY="$WORK/venv/bin/python"
"$PY" -c "import sys, numpy, astropy, scipy, reproject; print(sys.version.split()[0], numpy.__version__, astropy.__version__, scipy.__version__, reproject.__version__)"

# 1. Benchmark statistics from the checked-in pair measurements (offline, no cache needed).
(cd "$ROOT/backend" && "$PY" scripts/benchmark_stats.py --output "$WORK/stats.json")
# 2. The cache-based diagnostics (need data/cache).
if compgen -G "$ROOT/data/cache/*.fits" > /dev/null; then
  (cd "$ROOT/backend/scripts" && "$PY" rerun_diagnostics_to.py "$WORK")
fi
# 3. Unit, integration and real-data tests.
(cd "$ROOT/backend" && "$PY" -m pytest -q -p no:cacheprovider | tail -1) | tee "$WORK/pytest.txt"
# 4. Compare with the published outputs.
"$PY" "$ROOT/backend/scripts/compare_rerun_outputs.py" "$WORK" | tee "$WORK/comparison.txt"
