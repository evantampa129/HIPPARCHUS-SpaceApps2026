"""Run the native-pixel injection pilot offline on the committed real cutouts."""

import argparse
import hashlib
import json
from pathlib import Path

from hipparchus import archive, quality, validation
from hipparchus.cache_io import atomic_write

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


# Inject sources into the stored RW Aur epochs and recompute what the pipeline recovers.
def reproduce() -> dict:
    sources = json.loads((FIXTURES / "fixtures_provenance.json").read_text())
    inputs, epochs = [], []
    for key in ("rwaur_d1_2025", "rwaur_d1_2026"):
        path = FIXTURES / f"{key}.fits"
        source = sources[key]
        if hashlib.sha256(path.read_bytes()).hexdigest() != source["fixture_sha256"]:
            raise ValueError(f"Fixture checksum mismatch: {path}")
        inputs.append(source)
        epochs.append(quality.load(str(path), source["obs_id"], 76.956, 30.401, wavelength_source="wcs"))
    trials = validation.native_injection_recovery(*epochs)
    return {
        "experiment": "SIMULATED Gaussian sources injected into the later native SPHEREx cutout",
        "scope": "Pilot on one RW Aur pair. The production comparison reprojects each injected image.",
        "limitations": "Off-target apertures can contain field stars. Original masks, wavelengths and variance "
                       "are retained. Tests calibrated cutout to detection, with no source shot noise.",
        "inputs": inputs,
        "recovery": validation.recovery_curve(trials),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=archive.DATA_DIR / "cache/native_injections.json")
    output = parser.parse_args().output
    output.parent.mkdir(parents=True, exist_ok=True)
    result = json.dumps(reproduce(), indent=1, allow_nan=False) + "\n"
    atomic_write(output, result.encode())
    print(result)
