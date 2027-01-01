"""Copy the spacecraft position cards of the Tamriko and Eros cutouts into
submission/evidence/linking_observer_vectors.json.

We read FITS headers only (no pixel data). Each cutout is located through the
cached SIA answer and the cutout cache key, and we keep it only if its SHA-256
equals the one already recorded in motion_followup.json, so the vectors are tied
to exactly the files the motion check measured.
"""
import hashlib
import json
from pathlib import Path

from astropy.io import fits
from hipparchus.archive import _parse
from hipparchus.cutouts import _key
from hipparchus.linking import observer_state_from_header

# Repository root and the cache and evidence folders this script reads and writes.
ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data" / "cache"
EVID = ROOT / "submission" / "evidence"


# Match each recorded exposure to its cached cutout by hash, read its spacecraft position and write the vectors file.
def main():
    fu = json.loads((EVID / "motion_followup.json").read_text())
    out = {"source": "SPHEREx Level-2 cutout headers (X_SC/Y_SC/Z_SC, XYZ_SC_SYSTEM=GEOCENTER), "
                      "matched to motion_followup.json by cutout_sha256; headers only",
           "units": {"spacecraft_xyz_km": "km", "mjd_mid_evidence": "MJD", "mjd_utc_mid_header": "MJD (UTC)"},
           "objects": {}, "unmatched_exposures": {}}
    for case in fu["validation_cases"]:
        obs = []
        for q in case["archive"]["queries"]:
            k = hashlib.sha256(q["url"].encode()).hexdigest()[:24] + ".xml"
            p = CACHE / "sia" / k
            if p.exists():
                obs += _parse(p.read_bytes(), q["release"])
        f = case["field"]
        rows = []
        unmatched = []
        for e in case["exposures"]:
            hit = None
            for o in obs:
                if o.obs_id != e["obs_id"]:
                    continue
                fp = CACHE / (_key(o.access_url, f["ra_center"], f["dec_center"], f["cutout_size_deg"]) + ".fits")
                if fp.exists() and hashlib.sha256(fp.read_bytes()).hexdigest() == e["cutout_sha256"]:
                    hit = fp
                    break
            if hit is None:
                # We record every exposure without a hash-matched cutout instead of skipping it silently.
                unmatched.append({"obs_id": e["obs_id"], "reason": "no cached cutout with the recorded SHA-256"})
                continue
            # We need the IMAGE extension header; the primary header may not carry the cards.
            with fits.open(hit, memmap=True, lazy_load_hdus=True) as hl:
                st = None
                for h in hl:
                    try:
                        st = observer_state_from_header(h.header)
                        break
                    except KeyError:
                        continue
            if st is None:
                unmatched.append({"obs_id": e["obs_id"], "reason": "no header with the observer-position cards"})
                continue
            rows.append({"obs_id": e["obs_id"], "detector": e["detector"], "cutout_sha256": e["cutout_sha256"],
                         "mjd_mid_evidence": e["mjd_mid"], "mjd_utc_mid_header": st["mjd_utc_mid"],
                         "spacecraft_xyz_km": st["xyz_km"], "spacecraft_frame": "GEOCENTER"})
        out["objects"][case["object"]] = rows
        out["unmatched_exposures"][case["object"]] = unmatched
        print(case["object"], len(case["exposures"]), "exposures,", len(rows), "vectors,", len(unmatched), "unmatched")
    (EVID / "linking_observer_vectors.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
