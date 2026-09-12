"""A SYNTHETIC stored-evidence directory for the tests of hipparchus/target_evidence.py: a ledger and six tiny generated FITS files (scripts/synthetic_cutouts.py).
Generated pixels prove code paths only; they validate nothing about the sky."""

import hashlib
import json
import sys
from pathlib import Path

from hipparchus import predicted_motion
from hipparchus import target_evidence as te

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import synthetic_cutouts as syn

# (target, detector, mjd, saturated): Epsilon Indi B has two compatible D1 exposures 0.2 day apart (a same-visit null test), a third D1 exposure 533 days later
# (compatible by the wavelength rule but the source moved 1.1 pixel), and a saturated D2 exposure; R Draconis is saturated everywhere.
EXPOSURES = [
    ("eps_indi_b", 1, 60790.0, False), ("eps_indi_b", 1, 60790.2, False), ("eps_indi_b", 1, 61323.0, False), ("eps_indi_b", 2, 60791.0, True),
    ("r_dra", 1, 60812.0, True), ("r_dra", 3, 61204.0, True),
]


def build_dir(root: Path) -> Path:
    """Write the ledger and the cutouts under root (which must not exist yet) and return it."""
    cut = root / "cutouts"
    cut.mkdir(parents=True)
    files = []
    for i, (tid, det, mjd, sat) in enumerate(EXPOSURES):
        rec = te.motion_record(tid)
        ra, dec = predicted_motion.predict(rec, mjd)       # the cutout is centred on the position at THIS exposure's date
        name = f"synthetic{i:02d}.fits"
        obs_id = f"2025W20_1A_{i:04d}_{det}"
        syn.write_cutout(cut / name, obs_id=obs_id, detector=det, mjd=mjd, centre=(ra, dec), stars=[(ra, dec)], nside=29, wavelength_um=1.1 if det == 1 else 2.0,
                         saturate_at_first_star=sat)
        data = (cut / name).read_bytes()
        files.append({"target": te.catalog()[tid]["ledger_target"], "stage": "synthetic", "obs_id": obs_id, "detector": f"SPHEREx-D{det}", "release": "spherex_dr1",
                      "mjd_mid": mjd, "center_ra": ra, "center_dec": dec, "size_deg": 0.05, "url": f"synthetic-fixture://{name}?center={ra}%2C{dec}&size=0.05",
                      "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "file": name, "cached": False})
    (root / "retrieval_ledger.json").write_text(json.dumps({"budget_bytes": 100000000, "files": files}, indent=1))
    return root
