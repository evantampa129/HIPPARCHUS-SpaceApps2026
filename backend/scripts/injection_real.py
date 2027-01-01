"""SIMULATED injection-recovery on the real wide 99 x 99 px cutouts (offline, no download).
We add a circular Gaussian source (assumed sigma 1.2 px, NOT the measured SPHEREx ePSF) at known total flux, expressed in units of the
local aperture noise (flux_err of photometry_v2 at that position before injection), and measure it with the repository aperture.
Output: injection_real.json and INJECTION_REAL.txt in --out. It regenerates submission/evidence/injection_recovery_real_cutouts.json ("data").
A recovery check of the aperture machinery, not a detection claim.

    python scripts/injection_real.py --data DIR [--out DIR] [--check]       (DIR: see scripts/v1_inputs.py)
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
# Assumed Gaussian width in pixels, the injected signal to noise values, positions per epoch and the random seed.
SIGMA, SNRS, NPOS, SEED = 1.2, (1, 2, 3, 5, 10, 20), 12, 20261201


# A circular Gaussian of the given total flux centred at (x, y) on an image grid.
def gauss(shape, x, y, flux):
    yy, xx = np.mgrid[:shape[0], :shape[1]]
    g = np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * SIGMA ** 2))
    return flux * g / (2 * np.pi * SIGMA ** 2)


# Inject sources at known signal to noise on the real cutouts, measure them back and write the recovery table.
def main():
    data, out_dir, check = v1_inputs.parse("Injection-recovery on the real wide cutouts (SIMULATED, offline).")
    D = data / "targets_d31"
    bad = v1_inputs.check_cutouts("injection_recovery_real_cutouts", D / "cutouts")
    if bad:
        sys.exit(f"{len(bad)} cutouts differ from the recorded SHA-256, e.g. {bad[0]}")
    led = json.load(open(D / "ledger.json"))["files"]
    gaia = json.load(open(D / "gaia" / "gaia_cones.json"))
    rng = np.random.default_rng(SEED)
    acc = {k: [] for k in SNRS}
    n_ep = 0
    for f in sorted(led, key=lambda x: (x["target"], x["mjd_mid"])):
        ep = quality.load(str(D / "cutouts" / f["file"]), f["obs_id"], f["center_ra"], f["center_dec"])
        if not ep.usable:
            continue
        n_ep += 1
        ny, nx = ep.image.shape
        dt = (f["mjd_mid"] - 57388.0) / 365.25
        # We keep injection positions at least 7 px from every Gaia source (G<19, propagated) and from the edges.
        pts = []
        for s in gaia[f["target"]]["rows"]:
            if s["g"] is None or s["g"] > 19:
                continue
            ra = s["ra"] + (s["pmra"] or 0) * dt / 3.6e6 / np.cos(np.radians(s["dec"]))
            de = s["dec"] + (s["pmdec"] or 0) * dt / 3.6e6
            pts.append(ep.wcs.all_world2pix(ra, de, 0))
        pts = np.array(pts, float).reshape(-1, 2)
        pos, tries = [], 0
        while len(pos) < NPOS and tries < 2000:
            tries += 1
            x, y = rng.uniform(15, nx - 16), rng.uniform(15, ny - 16)
            if len(pts) and np.min(np.hypot(pts[:, 0] - x, pts[:, 1] - y)) < 7:
                continue
            pos.append((x, y))
        for x, y in pos:
            if not np.isfinite(ep.image[int(round(y)), int(round(x))]) or ep.bad[int(round(y)), int(round(x))]:
                continue
            p0 = compare.photometry_v2(ep.image, ep.variance, ep.bad, x, y)
            if not (np.isfinite(p0["flux"]) and np.isfinite(p0["flux_err"]) and p0["flux_err"] > 0):
                continue
            for k in SNRS:
                F = k * p0["flux_err"]
                p1 = compare.photometry_v2(ep.image + gauss(ep.image.shape, x, y, F), ep.variance, ep.bad, x, y)
                if np.isfinite(p1["flux"]):
                    acc[k].append(((p1["flux"] - p0["flux"]) / F, p1["flux"] / p1["flux_err"]))
    lines = [f"INJECTION-RECOVERY ON REAL WIDE CUTOUTS, SIMULATED; {n_ep} usable epochs, seed {SEED}, <= {NPOS} positions/epoch",
             f"Injected: circular Gaussian sigma {SIGMA} px (assumption, not the ePSF), total flux = k x local aperture flux_err; >= 7 px from Gaia G<19 sources.",
             "ratio = (measured_after - measured_before)/injected: aperture encircled fraction x any bias; completeness = fraction with post-injection snr>3.", "",
             "k(flux/err)   n    median_ratio  IQR_ratio        completeness(snr>3)"]
    out = {}
    for k in SNRS:
        a = np.array(acc[k])
        if not len(a):
            continue
        r, s = a[:, 0], a[:, 1]
        q1, q3 = np.percentile(r, [25, 75])
        out[k] = {"n": len(a), "median_ratio": float(np.median(r)), "q1": float(q1), "q3": float(q3), "completeness_snr3": float(np.mean(s > 3))}
        lines.append(f"{k:6d}    {len(a):6d}    {np.median(r):7.3f}    [{q1:6.3f},{q3:6.3f}]    {np.mean(s > 3):.2f}")
    lines += ["", "Caveat: Gaussian sigma is assumed; the ratio below 1 mostly reflects the aperture encircled fraction, not a photometric bias.",
              "Noise is the pipeline's propagated flux_err; correlated real noise is not tested (injected into the real image, so real noise is present in the measurement)."]
    (out_dir / "INJECTION_REAL.txt").write_text("\n".join(lines) + "\n")
    log = out_dir / "injection_real.json"
    log.write_text(json.dumps(out, indent=1))
    print("\n".join(lines))
    if check:
        sys.exit(v1_inputs.compare_with_stored("injection_recovery_real_cutouts", "injection_real", log))


if __name__ == "__main__":
    main()
