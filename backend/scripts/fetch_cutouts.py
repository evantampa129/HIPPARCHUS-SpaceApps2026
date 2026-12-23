"""Download the preset cutouts at image build time and verify every file against the manifest pinned in this repository.

    python fetch_cutouts.py MANIFEST.json DEST_DIR [BASE_URL]

BASE_URL defaults to https://huggingface.co/datasets/<dataset>/resolve/main/cutouts. Any missing file, size or SHA-256 mismatch stops the build (exit 1).
A file already present in DEST_DIR (baked into the image, register L-31) is kept when it matches the manifest and is not downloaded again; a wrong one is replaced by the download.
Each file's sidecar (<key>.json: url, sha256, bytes) is written beside it, which is what the application's cache reads."""
import hashlib
import json
import sys
import urllib.request
from pathlib import Path


# Verify or download every manifest file into dest, write each sidecar, and return the number of files.
def fetch_all(manifest_path: Path, dest: Path, base: str | None = None, opener=urllib.request.urlopen) -> int:
    m = json.loads(Path(manifest_path).read_text())
    base = (base or f"https://huggingface.co/datasets/{m['dataset']}/resolve/main/cutouts").rstrip("/")
    dest = Path(dest); dest.mkdir(parents=True, exist_ok=True)
    for name, info in sorted(m["files"].items()):
        have = dest / name
        if have.is_file() and have.stat().st_size == info["bytes"] and hashlib.sha256(have.read_bytes()).hexdigest() == info["sha256"]:
            data = None   # baked in and verified: no download
        else:
            with opener(f"{base}/{name}", timeout=120) as r:
                data = r.read()
            got = hashlib.sha256(data).hexdigest()
            if len(data) != info["bytes"] or got != info["sha256"]:
                raise SystemExit(f"{name}: checksum or size differs from the pinned manifest (got {got}, {len(data)} bytes)")
            have.write_bytes(data)
        (dest / name.replace(".fits", ".json")).write_text(json.dumps({"url": info["url"], "sha256": info["sha256"], "bytes": info["bytes"]}))
    return len(m["files"])


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit("Usage: python scripts/fetch_cutouts.py ../deploy/cutouts_manifest.json ../data/cache [BASE_URL] (from backend/)")
    n = fetch_all(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else None)
    print(f"verified {n} cutouts")
