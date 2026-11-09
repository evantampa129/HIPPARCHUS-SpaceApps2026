"""EXPERIMENTAL. Budavari-Szalay style cross-identification Bayes factor for epsilon Indi B on the 23 stored cutouts (offline, no download).

Question: are the per-epoch centroids of the source near the predicted position the SAME object moving with the SIMBAD proper motion?
Hypotheses (tangent plane, all positions in arcsec, flat prior on the unknown reference position over a window of area OMEGA):
  H_pm      : one object, position(t) = theta0 + mu (t - t0), mu = SIMBAD proper motion (fixed; its error is negligible here)
  H_static  : one object, position(t) = theta0 (zero proper motion)
  H_indep   : every epoch's centroid is an unrelated source, uniform over the window (Budavari & Szalay 2008; Kerekes+2010 for the PM term)
Gaussian centroid errors sigma_i^2 = sigma_fit^2 + sigma_sys^2; theta0 is marginalised analytically, so
  ln B(H_a : H_indep) = (N-1) ln OMEGA - N ln(2 pi) - sum ln(sigma_i^2) - 0.5 chi2_min(H_a) + ln(2 pi / W),  W = sum 1/sigma_i^2  (per axis pair)
Nothing here changes a stored claim, a threshold or a scientific label. Output: eps_ind_bayes.json in --out. It regenerates the "eps_ind_bayes" part of submission/evidence/eps_ind_b_bayes_factor.json;
the second part of that file ("eps_ind_bayes_robust", the bootstrap variant) is written by a script that is not in this repository.

    python scripts/eps_ind_bayes.py --data DIR [--out DIR] [--check]       (DIR: see scripts/v1_inputs.py)
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import v1_inputs  # noqa: E402  (parses --data/--out/--check and puts backend/ on sys.path)
from hipparchus import quality, compare  # noqa: E402
from scipy.optimize import least_squares  # noqa: E402
from scipy.special import erf  # noqa: E402

PM_RA, PM_DEC = 3981.977, -2466.832          # mas/yr, SIMBAD (pmRA already includes cos dec)
EPOCH_REF_MJD = 61041.0                       # arbitrary reference epoch near the middle of the baseline (cancels in the marginal)
WINDOW_ARCSEC = 0.05 * 3600                   # cutout side 0.05 deg = 180 arcsec


def fit_centroid(ep):
    """Same pixel-integrated Gaussian as compare.gaussian_centroid, but we also keep the covariance so that sigma_fit is real."""
    half, sigma = compare.CENTROID_HALF, compare.PSF_SIGMA_PX
    img, var, bad = ep.image, ep.variance, ep.bad
    x0, y0 = ep.x, ep.y
    xs, ys = int(round(x0)), int(round(y0))
    ny, nx = img.shape
    x1, x2, y1, y2 = max(xs - half, 0), min(xs + half + 1, nx), max(ys - half, 0), min(ys + half + 1, ny)
    sub, v = img[y1:y2, x1:x2], var[y1:y2, x1:x2]
    ok = ~bad[y1:y2, x1:x2] & np.isfinite(sub) & np.isfinite(v) & (v > 0)
    if ok.sum() < 0.6 * (2 * half + 1) ** 2:
        return None
    gx, gy = np.arange(x1, x2), np.arange(y1, y2)
    w = np.where(ok, 1 / np.sqrt(np.where(ok, v, 1.0)), 0.0)
    b0 = float(np.median(sub[ok]))
    f0 = float(np.sum((sub - b0)[ok]))
    if not f0 > 0:
        return None

    # Pixel-integrated Gaussian plus a flat background.
    def model(p):
        f, cx, cy, b = p
        t = 1 / (np.sqrt(2) * sigma)
        ix = 0.5 * (erf((gx + 0.5 - cx) * t) - erf((gx - 0.5 - cx) * t))
        iy = 0.5 * (erf((gy + 0.5 - cy) * t) - erf((gy - 0.5 - cy) * t))
        return b + f * iy[:, None] * ix[None, :]

    r = least_squares(lambda p: ((model(p) - sub) * w)[ok], [f0, x0, y0, b0],
                      bounds=([0, x0 - 2, y0 - 2, -np.inf], [np.inf, x0 + 2, y0 + 2, np.inf]))
    if not r.success or abs(r.x[1] - x0) > 2 or abs(r.x[2] - y0) > 2:
        return None
    dof = max(int(ok.sum()) - 4, 1)
    chi2r = float(2 * r.cost / dof)
    cov = np.linalg.pinv(r.jac.T @ r.jac)
    # We scale by the reduced chi2 only upwards, so an optimistic variance plane cannot shrink the error.
    s = max(chi2r, 1.0)
    return {"x": float(r.x[1]), "y": float(r.x[2]), "sx": float(np.sqrt(cov[1, 1] * s)), "sy": float(np.sqrt(cov[2, 2] * s)),
            "flux": float(r.x[0]), "chi2_red": chi2r}


# Fit the centroid in every usable epoch and express it as an east/north offset from the predicted position.
def measure(OUT):
    led = json.load(open(OUT / "retrieval_ledger.json"))
    rows = []
    for f in sorted((x for x in led["files"] if x["target"] == "epsilon_indi_B"), key=lambda x: x["mjd_mid"]):
        ep = quality.load(str(OUT / "cutouts" / f["file"]), f["obs_id"], f["center_ra"], f["center_dec"])
        if not ep.usable:
            continue
        c = fit_centroid(ep)
        if c is None:
            continue
        ra, dec = ep.wcs.all_pix2world([[c["x"], c["y"]]], 0)[0]
        # We convert the fitted pixel to a tangent-plane offset (arcsec, East/North) about the predicted position of that epoch.
        pra, pdec = ep.wcs.all_pix2world([[ep.x, ep.y]], 0)[0]
        # The predicted pixel is where the cutout was centred, i.e. SIMBAD's linearly moved position at that date.
        dE = (ra - pra) * np.cos(np.radians(pdec)) * 3600.0
        dN = (dec - pdec) * 3600.0
        scale = np.sqrt(abs(np.linalg.det(ep.wcs.pixel_scale_matrix))) * 3600.0
        rows.append({"obs_id": f["obs_id"], "detector": int(ep.detector), "mjd": float(ep.mjd), "pred_ra": float(pra), "pred_dec": float(pdec),
                     "dE_pred": float(dE), "dN_pred": float(dN), "sE": c["sx"] * scale, "sN": c["sy"] * scale, "pix_arcsec": float(scale),
                     "chi2_red": c["chi2_red"], "flux": c["flux"]})
    return rows


def positions(rows):
    """Sky offsets (E, N, arcsec) of each centroid relative to the SIMBAD J2000 position, and the PM-predicted offsets."""
    ra0, dec0 = 331.04414659, -56.7828442
    out = []
    for r in rows:
        E = (r["pred_ra"] - ra0) * np.cos(np.radians(dec0)) * 3600.0 + r["dE_pred"]
        N = (r["pred_dec"] - dec0) * 3600.0 + r["dN_pred"]
        out.append((E, N))
    return np.array(out)


def lnB(pos, sig, t_yr, mu, omega):
    """ln Bayes factor of 'one object with motion mu (arcsec/yr, 2-vector)' vs 'independent uniform sources' for this window."""
    n = len(pos)
    res = pos - np.outer(t_yr, mu)                       # We remove the hypothesised motion; a static object has mu = 0.
    w = 1.0 / sig ** 2
    th = (res * w[:, None]).sum(0) / w.sum()
    chi2 = float((((res - th) ** 2) * w[:, None]).sum())
    W = w.sum()
    return (n - 1) * np.log(omega) - n * np.log(2 * np.pi) - 2 * np.sum(np.log(sig ** 2)) / 2 * 1.0 - 0.5 * chi2 + np.log(2 * np.pi / W), chi2


# Measure the centroids, compute the Bayes factor over a grid of systematic errors and window sizes, and write the result.
def main():
    data, out_dir, check = v1_inputs.parse("Cross-identification Bayes factor for epsilon Indi B (EXPERIMENTAL, offline).")
    src = data / "targets"
    bad = v1_inputs.check_cutouts("eps_ind_b_bayes_factor", src / "cutouts")
    if bad:
        sys.exit(f"{len(bad)} cutouts differ from the recorded SHA-256, e.g. {bad[0]}")
    rows = measure(src)
    pos = positions(rows)
    t_yr = np.array([(r["mjd"] - 51544.5) / 365.25 for r in rows])  # years since J2000: the offsets above are relative to the J2000 position
    # Predicted offsets with the SIMBAD motion; the cutouts were centred on exactly this.
    mu = np.array([PM_RA, PM_DEC]) / 1000.0              # arcsec/yr (E, N)
    sfit = np.array([np.hypot(r["sE"], r["sN"]) / np.sqrt(2) for r in rows])
    res = {"status": "EXPERIMENTAL; descriptive; no stored claim changes", "n_epochs": len(rows), "epochs": rows,
           "mu_simbad_arcsec_per_yr": mu.tolist(), "window_arcsec": WINDOW_ARCSEC, "sensitivity": []}
    # Absolute positions: the cutout centre of each epoch is the PM-predicted position, so the sky offset of the centroid from J2000
    # equals the predicted motion plus the residual dE/dN. H_pm therefore has chi2 from the residuals alone; H_static needs the full motion.
    for sys_arc in (0.0, 0.5, 1.0, 2.0, 3.0):
        sig = np.sqrt(sfit ** 2 + sys_arc ** 2)
        for om_arc in (WINDOW_ARCSEC, 10 * WINDOW_ARCSEC):
            om = om_arc ** 2
            lpm, c_pm = lnB(pos, sig, t_yr, mu, om)
            lst, c_st = lnB(pos, sig, t_yr, np.zeros(2), om)
            res["sensitivity"].append({"sys_arcsec": sys_arc, "window_arcsec": om_arc, "lnB_pm_vs_indep": lpm, "lnB_static_vs_indep": lst,
                                       "lnB_pm_vs_static": lpm - lst, "chi2_pm": c_pm, "chi2_static": c_st, "dof_pm": 2 * (len(rows) - 1)})
    # Posterior for H_pm vs H_static with equal prior odds (reference case: sys 1 arcsec, window 180 arcsec).
    ref = next(s for s in res["sensitivity"] if s["sys_arcsec"] == 1.0 and s["window_arcsec"] == WINDOW_ARCSEC)
    res["reference_case"] = {**ref, "posterior_pm_vs_static_equal_prior": float(1 / (1 + np.exp(-ref["lnB_pm_vs_static"])))}
    # Free-motion check: weighted fit of position and motion to the centroids, to compare with SIMBAD.
    sig = np.sqrt(sfit ** 2 + 1.0)
    A = np.column_stack([np.ones_like(t_yr), t_yr])
    Wm = np.diag(1 / sig ** 2)
    cov = np.linalg.inv(A.T @ Wm @ A)
    fit = {}
    for k, name in enumerate(("E", "N")):
        beta = cov @ A.T @ Wm @ pos[:, k]
        fit[name] = {"pos0_arcsec": float(beta[0]), "mu_arcsec_per_yr": float(beta[1]), "mu_err": float(np.sqrt(cov[1, 1]))}
    res["free_motion_fit_sys1"] = fit
    log = out_dir / "eps_ind_bayes.json"
    log.write_text(json.dumps(res, indent=1))
    print(f"N={len(rows)} epochs; baseline {t_yr.min():.2f}..{t_yr.max():.2f} yr; median sigma_fit {np.median(sfit):.2f} arcsec")
    for s in res["sensitivity"]:
        print(f"sys={s['sys_arcsec']:.1f}\" win={s['window_arcsec']:.0f}\"  lnB(pm:indep)={s['lnB_pm_vs_indep']:7.1f}  lnB(static:indep)={s['lnB_static_vs_indep']:9.1f}  "
              f"chi2 pm={s['chi2_pm']:.1f} static={s['chi2_static']:.0f} (dof {s['dof_pm']})")
    print("free fit:", fit, "SIMBAD:", mu)
    if check:
        sys.exit(v1_inputs.compare_with_stored("eps_ind_b_bayes_factor", "eps_ind_bayes", log))


if __name__ == "__main__":
    main()
