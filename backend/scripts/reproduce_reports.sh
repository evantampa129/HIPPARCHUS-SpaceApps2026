#!/usr/bin/env bash
# Regenerate the main evidence and validation reports offline from the stored evidence.
# The reproduce scripts overwrite submission/evidence, so we run them in a scratch export of the
# repository (git checkout-index) and leave the stored evidence untouched; we then print a diff summary.
# NOTE (D-35): fails offline today because reproduce_evidence.py needs the IRSA listing; see docs/decisions/D-35.
# Skips reproduce_catalogs.py and reproduce_wavecal.py (they may download data when the cache is missing). Usage: backend/scripts/reproduce_reports.sh [scratch_dir]
set -euo pipefail
# We never open a network connection here: a missing cutout must fail, not download.
export HIPPARCHUS_OFFLINE=1
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SCRATCH="${1:-$(mktemp -d /tmp/hc-reproduce.XXXXXX)}"
git -C "$ROOT" checkout-index -a --prefix="$SCRATCH/"
# The verified cutout cache is git-ignored, so we link it into the scratch copy (offline mode only reads it).
rm -rf "$SCRATCH/data/cache"; ln -s "$ROOT/data/cache" "$SCRATCH/data/cache"
PY="$ROOT/backend/.venv/bin/python"; [ -x "$PY" ] || PY=python3
cd "$SCRATCH/backend"
for s in reproduce_evidence reproduce_validation reproduce_robustness reproduce_epsf reproduce_compat; do
  echo "== $s"
  "$PY" "scripts/$s.py"
done
echo "== files that differ from the stored evidence (timings and run stamps are expected to differ):"
diff -rq "$ROOT/submission/evidence" "$SCRATCH/submission/evidence" || true
echo "Scratch copy: $SCRATCH"
