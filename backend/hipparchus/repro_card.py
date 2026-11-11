"""The "Reproduce this result" card of a stored star: the method version, the repository commit when this server knows it, the SHA-256 of every stored input file the
result was built from, and the exact local commands. Read-only: nothing is computed, requested or downloaded. The commands are the ones the README gives."""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

from hipparchus import cutouts, manifest
from hipparchus.method_info import PRIMARY_METHOD_VERSION as METHOD_VERSION

# Each command is copied from the README ("Reproduce the results"); a test checks that every one of them is written there.
COMMANDS = ["./reproduce.sh", "cd backend", "python scripts/reproduce_evidence.py"]


# SHA-256 hex digest of a file, read in chunks.
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def repo_commit() -> str | None:
    """The commit this server was built from: the environment value set at build, else the git work tree, else None (then the card says it is not recorded)."""
    env = os.environ.get("HIPPARCHUS_COMMIT", "").strip()
    if env:
        return env
    # The staging script (deploy/deploy_space.sh) writes the commit it staged into a COMMIT file at the root of the image; the image has no .git.
    try:
        txt = (Path(__file__).resolve().parents[2] / "COMMIT").read_text().strip()
        if re.fullmatch(r"[0-9a-f]{7,40}", txt):
            return txt
    except OSError:
        pass
    try:
        return manifest.git_commit()
    except Exception:  # noqa: BLE001 - no git on the server is normal
        return None


# Reproducibility card of one target: method version, code commit and the hash of every cutout used.
def build(target: dict) -> dict:
    names = sorted(cutouts.preset_cutout_files([target]))
    inputs = [{"file": n, "sha256": sha256_file(cutouts.CACHE_DIR / n), "bytes": (cutouts.CACHE_DIR / n).stat().st_size} for n in names if (cutouts.CACHE_DIR / n).is_file()]
    return {"id": target["id"], "name": target["name"], "method_version": METHOD_VERSION, "repo_commit": repo_commit(), "inputs": inputs, "commands": list(COMMANDS)}
