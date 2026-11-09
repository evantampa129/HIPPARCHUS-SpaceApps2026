"""Forced aperture photometry at Gaia DR3 positions on the wide (99 x 99 px) cutouts of epsilon Indi B and R Draconis (EXPERIMENTAL, offline).
Each Gaia source (G < GMAX) is propagated from epoch 2016.0 to the SPHEREx epoch with its Gaia proper motion, projected with the
cutout WCS, and measured with the repository's photometry_v2. Output: forced_phot_gaia.json and FORCED_PHOT_GAIA.txt in --out. It regenerates submission/evidence/forced_photometry_gaia.json ("data").
This is a recovery check of the aperture machinery, NOT a calibrated detection claim.

    python scripts/forced_phot_gaia.py --data DIR [--out DIR] [--check]       (DIR: see scripts/v1_inputs.py)
"""
import json
import sys
import warnings
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import v1_inputs  # noqa: E402  (parses --data/--out/--check and puts backend/ on sys.path)
from hipparchus import quality, compare  # noqa: E402

warnings.filterwarnings("ignore")
# Faintest Gaia G magnitude that is measured.
GMAX = 19.0


# Measure every bright Gaia source in each epoch, test flux against brightness, and write the JSON and text summaries.
def main():
    data, out_dir, check = v1_inputs.parse("Forced photometry at Gaia DR3 positions (EXPERIMENTAL, offline).")
    D = data / "targets_d31"
    bad = v1_inputs.check_cutouts("forced_photometry_gaia", D / "cutouts")
    if bad:
        sys.exit(f"{len(bad)} cutouts differ from the recorded SHA-256, e.g. {bad[0]}")
    led = json.load(open(D / "ledger.json"))["files"]
    gaia = json.load(open(D / "gaia" / "gaia_cones.json"))
    out, lines = {}, []
    for f in sorted(led, key=lambda x: (x["target"], x["mjd_mid"])):
        cone = gaia[f["target"]]
        ep = quality.load(str(D / "cutouts" / f["file"]), f["obs_id"], f["center_ra"], f["center_dec"])
        if not ep.usable:
            out.setdefault(f["target"], []).append({"obs_id": f["obs_id"], "usable": False}); continue
        # We propagate each source with its Gaia proper motion from the 2016.0 reference epoch to the observation epoch.
        dt_yr = (f["mjd_mid"] - 57388.0) / 365.25
        ny, nx = ep.image.shape
        rows = []
        for s in cone["rows"]:
            if s["g"] is None or s["g"] > GMAX:
                continue
            pmra = s["pmra"] or 0.0; pmde = s["pmdec"] or 0.0
            ra = s["ra"] + pmra * dt_yr / 3.6e6 / np.cos(np.radians(s["dec"]))
            de = s["dec"] + pmde * dt_yr / 3.6e6
            x, y = ep.wcs.all_world2pix(ra, de, 0)
            if not (8 < x < nx - 9 and 8 < y < ny - 9):
                continue
            p = compare.photometry_v2(ep.image, ep.variance, ep.bad, float(x), float(y))
            if not np.isfinite(p["flux"]):
                continue
            rows.append({"source_id": s["source_id"], "g": s["g"], "pm_mas_yr": float(np.hypot(pmra, pmde)), "x": float(x), "y": float(y),
                         "flux": p["flux"], "err": p["flux_err"], "snr": p["flux"] / p["flux_err"], "nbr": p["neighbour_in_aperture"]})
        clean = [r for r in rows if not r["nbr"]]
        # We expect flux to rise as G falls; the rank correlation of -G with flux tests recovery without any calibration.
        rho = None
        if len(clean) >= 5:
            from scipy.stats import spearmanr
            rho = float(spearmanr([-r["g"] for r in clean], [r["flux"] for r in clean])[0])
        n3 = sum(r["snr"] > 3 for r in clean)
        out.setdefault(f["target"], []).append({"obs_id": f["obs_id"], "detector": ep.detector, "mjd": f["mjd_mid"], "usable": True,
                                                "n_measured": len(rows), "n_clean": len(clean), "n_snr_gt3": n3, "spearman_negG_vs_flux": rho,
                                                "sources": rows})
        lines.append(f"{f['target']:15s} {f['obs_id']:22s} {str(ep.detector):10s} measured={len(rows):3d} clean={len(clean):3d} snr>3={n3:3d} rho(-G,flux)={rho if rho is None else round(rho,2)}")
    log = out_dir / "forced_phot_gaia.json"
    log.write_text(json.dumps(out, indent=1, default=float))
    hdr = ["FORCED PHOTOMETRY AT GAIA DR3 POSITIONS, EXPERIMENTAL", f"Sources G<{GMAX}, proper-motion propagated from 2016.0, photometry_v2 (repository aperture).",
           "rho = Spearman(-G, flux) over neighbour-free sources: a recovery check, not calibration or a detection claim.", ""]
    rhos = [e["spearman_negG_vs_flux"] for t in out.values() for e in t if e.get("spearman_negG_vs_flux") is not None]
    ftr = ["", f"epochs with rho: {len(rhos)}; median rho = {np.median(rhos):.2f}; min = {min(rhos):.2f}" if rhos else "no epochs with enough sources"]
    (out_dir / "FORCED_PHOT_GAIA.txt").write_text("\n".join(hdr + lines + ftr) + "\n")
    print("\n".join(lines + ftr))
    if check:
        sys.exit(v1_inputs.compare_with_stored("forced_photometry_gaia", "forced_phot_gaia", log))


if __name__ == "__main__":
    main()
