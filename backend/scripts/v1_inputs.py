"""Shared input and output handling for the four scripts that wrote the v1.0 evidence files on epsilon Indi B and R Draconis
(eps_ind_bayes.py, forced_phot_gaia.py, injection_real.py, registration_diag_wide.py).

The cutouts (about 90 MB), the retrieval ledgers and the Gaia cone files are not in this repository. Point the scripts at them with

    --data DIR        or     HIPPARCHUS_V1_DATA=DIR

DIR holds two folders: `targets/` (retrieval_ledger.json and cutouts/ of epsilon Indi B and R Draconis, 23 files) and
`targets_d31/` (ledger.json, gaia/gaia_cones.json and cutouts/, 28 files). Each cutout's SHA-256 is recorded in the matching
evidence file in submission/evidence/, and `--check` compares the checksums of the files it reads with those records.

Output goes to --out (default data/cache/v1_rerun, which git ignores), never into submission/evidence/. With --check the
script then compares what it wrote with the stored evidence file and exits with 1 when they differ.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
EVID = ROOT / "submission" / "evidence"


# Read the command-line options shared by the version 1 rerun scripts.
def parse(description: str):
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--data", default=os.environ.get("HIPPARCHUS_V1_DATA"), help="folder with targets/ and targets_d31/ (or set HIPPARCHUS_V1_DATA)")
    ap.add_argument("--out", default=str(ROOT / "data" / "cache" / "v1_rerun"), help="where the log and the text report are written")
    ap.add_argument("--check", action="store_true", help="compare the result with the stored evidence file; exit 1 if it differs")
    a = ap.parse_args()
    if not a.data:
        ap.error("no input folder: pass --data DIR or set HIPPARCHUS_V1_DATA")
    data, out = Path(a.data).expanduser(), Path(a.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    return data, out, a.check


# SHA-256 of a file, as hex.
def sha256_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check_cutouts(evidence_name: str, folder: Path) -> list[str]:
    """Names of cutouts in `folder` whose SHA-256 differs from the one the evidence file recorded (empty list = all match)."""
    rec = json.loads((EVID / f"{evidence_name}.json").read_text())["inputs"]["cutout_fits_sha256"]
    return [n for n, h in sorted(rec.items()) if (folder / n).exists() and sha256_file(folder / n) != h]


# Walk two nested structures together and record where they differ.
def _walk(a, b, path, out, rel):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                out.append(f"{path}/{k}: only in {'stored' if k in a else 'rerun'}")
            else:
                _walk(a[k], b[k], f"{path}/{k}", out, rel)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append(f"{path}: length {len(a)} stored, {len(b)} rerun")
        for i, (x, y) in enumerate(zip(a, b)):
            _walk(x, y, f"{path}[{i}]", out, rel)
    elif isinstance(a, float) or isinstance(b, float):
        if not (isinstance(a, (int, float)) and isinstance(b, (int, float))) or not math.isclose(a, b, rel_tol=rel, abs_tol=rel):
            out.append(f"{path}: {a} stored, {b} rerun")
    elif a != b:
        out.append(f"{path}: {a!r} stored, {b!r} rerun")


def compare_with_stored(evidence_name: str, log_key: str, log_path: Path, rel: float = 1e-9) -> int:
    """Print whether the log just written equals the `data` of the stored evidence file. Returns 0 (same) or 1 (differs)."""
    ev = json.loads((EVID / f"{evidence_name}.json").read_text())
    new = json.loads(log_path.read_text())
    if sha256_file(log_path) == ev["log_sha256"][f"{log_key}.json"]:
        print(f"CHECK {evidence_name}: identical, the log has the recorded SHA-256")
        return 0
    diffs: list[str] = []
    _walk(ev["data"][log_key], new, "", diffs, rel)
    if not diffs:
        print(f"CHECK {evidence_name}: same values (relative tolerance {rel:g}), but not the same bytes as the recorded log")
        return 0
    print(f"CHECK {evidence_name}: {len(diffs)} differences from the stored file; first ones:")
    for d in diffs[:15]:
        print("   ", d)
    return 1
