"""Write submission/evidence/wise0855_position_check.json: for each stored WISE 0855 epoch, is the source detected at the propagated position, or is that position noise?

    python scripts/make_wise_position_check.py [--write]

Offline. Reads only submission/evidence/proper_motion.json (the per-epoch Gaussian fits of the stored cutouts). Nothing is downloaded and no
threshold is new: the selection thresholds are the ones stored in that file (amplitude S/N >= 5, centroid within 3.5 pixels of the expected position).
dx, dy are the fitted centroid minus the expected (propagated) position, in pixels."""
import argparse
import json
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "submission" / "evidence" / "proper_motion.json"
OUT = ROOT / "submission" / "evidence" / "wise0855_position_check.json"


# Compare the measured position of the WISE target with the catalogue positions.
def build() -> dict:
    d = json.loads(SRC.read_text())
    sel, w = d["selection"], d["targets"]["wise0855"]
    rows = []
    for e in w["epochs"]:
        off = math.hypot(e["dx"], e["dy"]) if e.get("fit") else None
        det = bool(e.get("fit") and e["amp_snr"] >= sel["min_amp_snr"] and off <= sel["max_offset_px"])
        rows.append({"obs_id": e["obs_id"], "mjd": round(e["mjd"], 3), "amp_snr": round(e["amp_snr"], 2) if e.get("fit") else None,
                     "offset_px": round(off, 2) if off is not None else None, "usable": e["usable"], "class": "detected" if det else "not detected"})
    det = [r for r in rows if r["class"] == "detected"]
    pix = w["epochs"][0]["pix_arcsec"]
    return {
        "label": "EXPERIMENTAL", "target": "WISE 0855-0714", "source_file": "submission/evidence/proper_motion.json",
        "thresholds": {"min_amp_snr": sel["min_amp_snr"], "max_offset_px": sel["max_offset_px"], "pixel_arcsec": round(pix, 3)},
        "n_epochs": len(rows), "n_detected": len(det), "n_not_detected": len(rows) - len(det),
        "detected_median_offset_arcsec": round(statistics.median(r["offset_px"] for r in det) * pix, 2) if det else None,
        "wording": ("In the detected epochs the source is found at the propagated position. In the others the position is consistent with noise: "
                    "the aperture flux there is not a measurement of the object, and a comparison of two such epochs says nothing about whether it changed."),
        "epochs": rows,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    out = build()
    print({k: v for k, v in out.items() if k not in ("epochs", "wording")})
    if ap.parse_args().write:
        OUT.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
