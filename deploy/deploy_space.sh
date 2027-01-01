#!/usr/bin/env bash
# Stage the public demo and (optionally) push it to a Hugging Face Docker Space.
#
#   deploy/deploy_space.sh                 # stage only, into deploy/.space
#   deploy/deploy_space.sh --build         # stage and build/run-test the image locally
#   deploy/deploy_space.sh --push [USER/SPACE]   # default: evantampa129/hipparchus (the public Space), or $HIPPARCHUS_SPACE
#   deploy to the staging Space first: deploy/deploy_space.sh --push evantampa129/hipparchus-staging
#   HIPPARCHUS_PREVIEW=1 writes "Preview, not the submitted version" on every page and on the Space card; it refuses the public Space.
#
# --push needs the `hf` CLI logged in (`hf auth login`, a write token). Since November 2026 Hugging Face
# answers 402 for Docker Spaces without a PRO plan, even on cpu-basic, so we only build and run locally.
# Only an explicit allowlist is copied: no cutout cache, no slides, no report,
# no video, no .env, and nothing that is not already in the public repository. The evidence
# and the prebuilt bundles are copied whole: the reproduction and mini-report routes read them.
set -euo pipefail
# The repository root, found from the location of this script.
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# The first argument: --stage DIR, --build or --push. Empty stages into deploy/.space only.
MODE="${1:-}"
# --stage DIR stages into an empty directory chosen by the caller (tests and the parity check use it); otherwise deploy/.space is rebuilt.
if [[ "$MODE" == --stage ]]; then
  OUT="${2:?usage: --stage EMPTY_DIRECTORY}"
  if [[ -e "$OUT" && ( ! -d "$OUT" || -n "$(ls -A -- "$OUT")" ) ]]; then
    echo "choose an empty staging directory" >&2; exit 1
  fi
  mkdir -p -- "$OUT"
else
  OUT="$ROOT/deploy/.space"
  rm -rf "$OUT" && mkdir -p "$OUT"
fi

# Copy one path of the repository into the staging directory, keeping its folder.
copy() { mkdir -p "$OUT/$(dirname "$1")" && cp -r "$ROOT/$1" "$OUT/$1"; }
# The allowlist of paths that go into the public image.
for f in LICENSE backend/pyproject.toml backend/hipparchus data/manifests \
                  frontend/index.html frontend/combine-host.html frontend/package.json frontend/package-lock.json \
         frontend/tsconfig.json frontend/vite.config.ts frontend/src frontend/public \
         deploy/constraints.txt deploy/cutouts_manifest.json backend/scripts/fetch_cutouts.py \
         docs/details.html docs/img report/figures; do
  copy "$f"
done
# Exclude held-back inputs before reading or writing any submission data. An
# interrupted staging run must never leave those inputs in a partial context.
exclusions=()
while IFS= read -r pattern; do
  case "${pattern#/}" in
    submission/*) exclusions+=("--exclude=${pattern#/}") ;;
  esac
done < "$ROOT/.gitignore"
tar -C "$ROOT" "${exclusions[@]}" -cf - submission/evidence submission/bundles submission/benchmark |
  tar -C "$OUT" -xf -
# data/targets is read through HIPPARCHUS_TARGET_EVIDENCE_DIR (Dockerfile.live). It is always created and always holds a .keep file, so the image builds either way, and it holds the
# stored cutouts of Epsilon Indi B and R Draconis only when the operator names the directory that holds them (retrieval_ledger.json, MANIFEST.sha256,
# cutouts/*.fits, obs_*.json). Baking them in is the operator's decision (their redistribution terms); nothing is copied by default.
# The image has no .git: the staged commit goes into a COMMIT file (an empty file when git cannot say), read by the "Reproduce this result" card.
{ git -C "$ROOT" rev-parse HEAD 2>/dev/null || true; } > "$OUT/COMMIT"
mkdir -p "$OUT/data/targets"
# An empty directory is not uploaded by git or by Hugging Face, so "COPY data/targets data/targets" would fail in the Space build ("not found") although it
# passes locally. The placeholder file makes the directory part of every upload.
: > "$OUT/data/targets/.keep"
if [[ -n "${HIPPARCHUS_BAKE_TARGET_DIR:-}" ]]; then
  [[ -f "$HIPPARCHUS_BAKE_TARGET_DIR/retrieval_ledger.json" ]] || { echo "HIPPARCHUS_BAKE_TARGET_DIR has no retrieval_ledger.json" >&2; exit 1; }
  cp -r "$HIPPARCHUS_BAKE_TARGET_DIR"/. "$OUT/data/targets/"
fi
# The 159 stored cutouts of the three presets (RW Aur, Barnard's Star, WISE 0855) and the 7 of the Kleopatra example of "Find moving objects" are baked into the image only when the operator names a directory that holds them
# (HIPPARCHUS_BAKE_CACHE_DIR, e.g. data/cache; approved by the owner). Only the files named in deploy/cutouts_manifest.json are copied, each checked against its SHA-256.
# Without it data/baked holds only .keep and the image build downloads the pinned files instead.
mkdir -p "$OUT/data/baked"
: > "$OUT/data/baked/.keep"
if [[ -n "${HIPPARCHUS_BAKE_CACHE_DIR:-}" ]]; then
  python3 - "${HIPPARCHUS_CUTOUTS_MANIFEST:-$ROOT/deploy/cutouts_manifest.json}" "$HIPPARCHUS_BAKE_CACHE_DIR" "$OUT/data/baked" <<'PY'
import hashlib, json, shutil, sys
from pathlib import Path
m = json.loads(Path(sys.argv[1]).read_text()); src, dst = Path(sys.argv[2]), Path(sys.argv[3])
for name, info in m["files"].items():
    data = (src / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != info["sha256"] or len(data) != info["bytes"]:
        sys.exit(f"baking refused: {name} differs from the pinned manifest")
    shutil.copyfile(src / name, dst / name)
print(f"baked {len(m['files'])} preset cutouts")
PY
  cp "$ROOT/deploy/CUTOUTS_ACKNOWLEDGEMENTS.txt" "$OUT/data/baked/ACKNOWLEDGEMENTS.txt"
fi
# HIPPARCHUS_SPACE_MODE=live stages the live variant (Dockerfile.live: bounded live access to IRSA); the default stays stored-only.
if [[ "${HIPPARCHUS_SPACE_MODE:-stored}" == live ]]; then
  cp "$ROOT/deploy/Dockerfile.live" "$OUT/Dockerfile"
  cp "$ROOT/deploy/space_README_live.txt" "$OUT/README.md"
else
  cp "$ROOT/deploy/Dockerfile" "$OUT/Dockerfile"
  cp "$ROOT/deploy/space_README.txt" "$OUT/README.md"
fi
cp "$ROOT/deploy/.dockerignore" "$OUT/.dockerignore"
# A preview copy says so on every page. Only the staged files are written, never the repository.
if [[ "${HIPPARCHUS_PREVIEW:-}" == 1 ]]; then
  sed -i 's|</body>|<style>body { padding-bottom: 34px; }</style><div data-testid="preview-banner" style="position:fixed;left:0;right:0;bottom:0;z-index:90;padding:6px;text-align:center;font:600 14px/1.4 sans-serif;background:#ffd166;color:#141824;pointer-events:none">Preview, not the submitted version</div></body>|' "$OUT/frontend/index.html"
  sed -i 's|^title: HIPPARCHUS$|title: HIPPARCHUS preview|; s|^short_description: .*|short_description: Preview, not the submitted version.|' "$OUT/README.md"
  sed -i '0,/^!\[/s//**Preview, not the submitted version.**\n\n![/' "$OUT/README.md"
fi
# Drop compiled Python caches.
find "$OUT" -name __pycache__ -prune -exec rm -rf {} +
# Last check: nothing secret-looking or large slipped in.
if find "$OUT" \( -name '.env*' -o -name '*.pem' -o -name '*.key' \) -o \( -name '*.fits' -not -path "$OUT/data/targets/*" -not -path "$OUT/data/baked/*" \) | grep -q .; then
  echo "refusing: secret-like or FITS file in staging" >&2; exit 1
fi
echo "staged $(find "$OUT" -type f | wc -l) files, $(du -sh "$OUT" | cut -f1) in $OUT"

# After staging: build the image locally, or push the staged folder to the Space.
case "$MODE" in
  --build)
    docker build -t hipparchus-space "$OUT"
    echo "run: docker run --rm -p 7860:7860 hipparchus-space   then open http://localhost:7860" ;;
  --push)
    REPO="${2:-${HIPPARCHUS_SPACE:-evantampa129/hipparchus}}"
    if [[ "${HIPPARCHUS_PREVIEW:-}" == 1 && "$REPO" == evantampa129/hipparchus ]]; then echo "refusing: a preview never goes to the public Space" >&2; exit 1; fi
    if [[ "${HIPPARCHUS_DRY_RUN:-}" == 1 ]]; then echo "would push to $REPO"; exit 0; fi
    # cpu-basic is the smallest hardware; never pass a bigger --flavor here.
    hf repos create "$REPO" --type space --sdk docker --public --exist-ok
    hf upload "$REPO" "$OUT" . --repo-type space --commit-message "Deploy public demo"
    echo "https://huggingface.co/spaces/$REPO" ;;
esac
