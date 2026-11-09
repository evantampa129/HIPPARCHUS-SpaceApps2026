"""Prepare the public Hugging Face Dataset of the preset cutouts and the pinned manifest the image build checks against.

    python scripts/make_cutout_dataset.py OUTDIR          # copies cutouts + sidecars + README into OUTDIR and writes deploy/cutouts_manifest.json

Offline: it reads only the cutouts already in the local cache that belong to the three presets (RW Aur, Barnard's Star, WISE 0855). Nothing is downloaded and nothing is uploaded here.
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Make the backend package importable when this file is run as a script.
sys.path.insert(0, str(ROOT / "backend"))
from hipparchus import api, cutouts, mover_example  # noqa: E402

# Dataset repository name and the acknowledgement text that SPHEREx asks users to show.
DATASET = "evantampa129/hipparchus-cutouts"
ACK = ('This publication makes use of data products from the Spectro-Photometer for the History of the Universe, Epoch of Reionization and Ices Explorer (SPHEREx), '
       'which is a joint project of the Jet Propulsion Laboratory and the California Institute of Technology, and is funded by the National Aeronautics and Space Administration.')


def select() -> list[str]:
    """Keys (file stems) of the preset cutouts present in the local cache, in sorted order."""
    names = cutouts.preset_cutout_files([t for t in api.TARGETS]) | mover_example.cutout_files()
    return sorted(n[:-5] for n in names if (cutouts.CACHE_DIR / n).exists() and (cutouts.CACHE_DIR / (n[:-5] + ".json")).exists())


# Check every cutout against its sidecar checksum and build the manifest of sizes, hashes and source URLs.
def manifest(keys: list[str]) -> dict:
    files = {}
    for k in keys:
        raw = (cutouts.CACHE_DIR / f"{k}.fits").read_bytes()
        meta = json.loads((cutouts.CACHE_DIR / f"{k}.json").read_text())
        assert hashlib.sha256(raw).hexdigest() == meta["sha256"], f"{k}: sidecar checksum differs from the file"
        files[f"{k}.fits"] = {"sha256": meta["sha256"], "bytes": len(raw), "url": meta["url"]}
    per = {}
    for t in api.TARGETS:
        per[t["id"]] = len(cutouts.preset_cutout_files([t]) & {f for f in files})
    per["kleopatra_example"] = len(mover_example.cutout_files() & {f for f in files})
    return {"dataset": DATASET, "n_files": len(files), "total_bytes": sum(f["bytes"] for f in files.values()), "presets": per, "files": files}


# The dataset card (README) text for the Hugging Face Dataset.
def card(m: dict) -> str:
    return f"""---
license: other
pretty_name: HIPPARCHUS preset cutouts
---
# HIPPARCHUS preset cutouts

{m['n_files']} SPHEREx spectral-image cutouts (3 arcmin, one per exposure) of the three HIPPARCHUS preset targets, as returned by the NASA/IPAC Infrared Science Archive (IRSA) cutout service and kept byte for byte: {', '.join(f'{k}: {v}' for k, v in m['presets'].items())}.
Total {m['total_bytes'] / 1e6:.1f} MB. They let the live demonstration (Hugging Face Space `evantampa129/hipparchus`) run the presets on all epochs without downloading from IRSA.

## Source
SPHEREx Data Release 1 and Quick Release 3 spectral images (level 2), IRSA, https://irsa.ipac.caltech.edu/Missions/spherex.html. The `url` of every file in `manifest.json` is the archive file it was cut from.
IRSA states that most data it hosts are public with no usage restrictions. This repository is an independent copy by team AETHENOVA and is not an official NASA, IPAC or Caltech product.

## Acknowledgement (requested by SPHEREx)
"{ACK}"

## Integrity
`manifest.json` lists the SHA-256 and size of every file. The same checksums are pinned in the HIPPARCHUS repository (`deploy/cutouts_manifest.json`); the image build downloads the files and stops if one differs.
"""


# Copy the cutouts and sidecars into the output folder and write both manifests and the card.
def main(out: Path) -> None:
    keys = select()
    m = manifest(keys)
    out = Path(out); (out / "cutouts").mkdir(parents=True, exist_ok=True)
    for k in keys:
        for ext in ("fits", "json"):
            shutil.copy2(cutouts.CACHE_DIR / f"{k}.{ext}", out / "cutouts" / f"{k}.{ext}")
    (out / "manifest.json").write_text(json.dumps(m, indent=1) + "\n")
    (out / "README.md").write_text(card(m))
    (ROOT / "deploy" / "cutouts_manifest.json").write_text(json.dumps(m, indent=1) + "\n")
    print(f"{m['n_files']} files, {m['total_bytes']} bytes, presets {m['presets']}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
