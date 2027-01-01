"""Candidate 1 (hc-6f2e8ca680bf): what does the simultaneous D4 exposure show at the same sky position?

The archive lists a D4 exposure (2.40 to 3.85 micron) taken at the same instant as the D1 exposure
2026W38_1A_0673_1 (MJD 61300.449), and it covers the same position. A within-exposure event of detector D1 (a particle
hit, a readout artifact) has no reason to appear in D4. A real source with any spectrum will usually show
something at 2.4 to 3.85 micron, if it is bright enough there.

Rule, fixed before the measurement: measure the production aperture flux at the candidate position in the D4 exposure of
the same instant and in the D4 exposures within one day of it (the archive manifest of the field is the list), with
the same photometry as everywhere else. Report each flux, its formal error and S/N, and the flagged pixels in the
aperture. We do not compare spectra or colours: the D4 flux of this position in the other exposures is the reference
for "what this position normally gives in D4", and the question is only whether the instant of b stands out from it.
A non-detection says the D4 flux is below what this band can see; its limit says how bright the source could be there.

Network: 13 small IRSA cutouts, two at a time. Output: submission/benchmark/candidate1_simultaneous_d4.json.
"""

from __future__ import annotations

import json
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from hipparchus import cutouts, quality
from hipparchus.cache_io import atomic_write
from hipparchus.compare import photometry

# Stored field listing, output path, candidate position, time of exposure b and the one-day window.
ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "data" / "cache" / "calibration_coverage" / "obs_149.4736_+85.4945.json"
OUT = ROOT / "submission" / "benchmark" / "candidate1_simultaneous_d4.json"
RA, DEC = 149.60782, 85.52574
MJD_B = 61300.449
WINDOW_DAYS = 1.0
FIELD_RA, FIELD_DEC = 149.473645, 85.494492


# Fetch one D4 cutout and measure the production aperture flux at the candidate position; a failure becomes an error row.
def one(o):
    try:
        c = cutouts.fetch(o["access_url"], FIELD_RA, FIELD_DEC, 0.1)
        ep = quality.load(c["path"], o["obs_id"], RA, DEC)
    except Exception as e:  # a failed download is a result, never a gap
        return {"obs_id": o["obs_id"], "detector": o["detector"], "mjd": o["mjd_mid"], "error": f"{type(e).__name__}: {e}"}
    ph = photometry(ep.image, ep.variance, ep.bad, ep.x, ep.y)
    ok = np.isfinite(ph["flux"])
    return {"obs_id": o["obs_id"], "detector": o["detector"], "mjd": round(o["mjd_mid"], 4), "dt_hours_from_b": round((o["mjd_mid"] - MJD_B) * 24, 2),
            "wavelength_um": round(ep.wavelength_um, 3), "usable_epoch": ep.usable, "reject_issues": [i.code for i in ep.issues if i.severity == "reject"],
            "pixel": [round(ep.x, 2), round(ep.y, 2)], "cutout_shape": list(ep.image.shape),
            "flux": float(ph["flux"]) if ok else None, "flux_err": float(ph["flux_err"]) if ok else None,
            "snr": float(ph["flux"] / ph["flux_err"]) if ok and ph["flux_err"] > 0 else None, "n_bad_in_aperture": ph["n_bad"], "n_sky": ph["n_sky"],
            "sha256": c["sha256"], "release": o["release"]}


# Measure every D4 exposure within a day of exposure b and compare the simultaneous one with the rest.
def main() -> None:
    warnings.filterwarnings("ignore")
    obs = [o for o in json.loads(MANIFEST.read_text())["observations"] if o["detector"] == "SPHEREx-D4" and abs(o["mjd_mid"] - MJD_B) <= WINDOW_DAYS]
    obs.sort(key=lambda o: o["mjd_mid"])
    with ThreadPoolExecutor(2) as pool:
        rows = list(pool.map(one, obs))
    valid = [r for r in rows if r.get("flux") is not None]
    same = [r for r in rows if r["obs_id"] == "2026W38_1A_0673_1"]
    others = [r for r in valid if r["obs_id"] != "2026W38_1A_0673_1"]
    out = {"schema_version": 1, "label": "MEASURED, D4 exposures at the position of candidate hc-6f2e8ca680bf; development field", "position": [RA, DEC],
           "d1_exposure_of_interest": "2026W38_1A_0673_1", "rule": __doc__.split("Rule, fixed before the measurement:")[1].split("Network:")[0].strip(),
           "n_d4_exposures_listed": len(rows), "n_valid": len(valid), "exposures": rows,
           "same_instant_d4": same[0] if same else None,
           "others_median_flux": float(np.median([r["flux"] for r in others])) if others else None,
           "others_robust_scatter": float(1.4826 * np.median(np.abs(np.array([r["flux"] for r in others]) - np.median([r["flux"] for r in others])))) if len(others) > 2 else None,
           "limitations": ["development field", "13 exposures within one day only; the long-term D4 behaviour at this position is not measured here",
                           "a D4 non-detection constrains the 2.4-3.85 micron flux, not the D1 flux"]}
    atomic_write(OUT, (json.dumps(out, indent=1, allow_nan=False) + "\n").encode())
    print("written", OUT.name, "| valid", len(valid), "of", len(rows))
    for r in rows:
        print(f"  {r['obs_id']:19s} dt {r.get('dt_hours_from_b', float('nan')):+7.2f} h  lam {r.get('wavelength_um')}  flux {r.get('flux')}  +- {r.get('flux_err')}  S/N {r.get('snr')}  bad_in_ap {r.get('n_bad_in_aperture')} {r.get('error', '')[:60]}")


if __name__ == "__main__":
    main()
