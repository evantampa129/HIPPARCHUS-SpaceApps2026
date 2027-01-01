"""ADV-05 (EXPERIMENTAL): proper motion from per-epoch PSF centroids of the stored SPHEREx cutouts.

For each epoch a 2-D Gaussian (fixed width from the exposure's PSF FWHM, free position, amplitude and constant background) is fitted to a 9x9 pixel
window with the cutout's own variance and flag mask. The fitted pixel position is converted to RA/Dec with that epoch's WCS. A weighted straight-line fit of
position against time then gives the proper motion. An injection test (known synthetic motion, real variance, flags and WCS, noise redrawn) checks the
whole chain. Published values are only the ones listed in REFERENCES, each with its source.

    python scripts/proper_motion.py --cache ~/projects/HIPPARCHUS/data/cache --eps-cutouts DIR   # offline; writes the evidence JSON and the figure

Both directories can also come from HIPPARCHUS_CACHE_DIR and HIPPARCHUS_EPS_CUTOUTS. Nothing is downloaded.
"""

import argparse
import dataclasses
import json
import math
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("HIPPARCHUS_PUBLIC", "1")   # stored listings only
os.environ.setdefault("HIPPARCHUS_OFFLINE", "1")

import numpy as np
from astropy.coordinates import SkyCoord
import astropy.units as u
from scipy import optimize

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from hipparchus import cutouts, pipeline, quality  # noqa: E402

OUT = ROOT / "submission" / "evidence" / "proper_motion.json"
FIG = ROOT / "report" / "figures" / "proper_motion.png"

HALF = 4                 # window half-size in pixels (9 x 9)
MIN_AMP_SNR = 5.0        # selection, fixed before looking at any fit: amplitude / its error
MAX_SIGMA_PX = 0.8       # selection: scaled centroid error
MAX_OFFSET_PX = 3.5      # selection: fitted position within this distance of the predicted one
CLIP_SIGMA = 4.0
INJECTED_MU = (-4.0, 6.0)   # arcsec/yr (E, N) of the synthetic mover; the other injection has zero motion

# Published values, each checked at its source.
REFERENCES = {
    "barnard": {
        "kind": "vector",
        "source": "Gaia DR3 4472832130942575872 (gaiadr3.gaia_source, queried through the Gaia archive TAP service), ref_epoch 2016.0",
        "pmra_cosdec_mas_yr": -801.5509783684709, "pmra_err": 0.031820867,
        "pmdec_mas_yr": 10362.394206546573, "pmdec_err": 0.036070455,
    },
    "eps_ind_b": {
        "kind": "vector",
        "source": "Gaia DR3 6412596012146801152 (gaiadr3.gaia_source, queried through the Gaia archive TAP service), ref_epoch 2016.0",
        "pmra_cosdec_mas_yr": 3981.97666296105, "pmra_err": 0.6016568,
        "pmdec_mas_yr": -2466.8318147663504, "pmdec_err": 0.6256827,
    },
    "wise0855": {
        "kind": "total",
        "source": "Luhman 2014, ApJ 786, L18, doi:10.1088/2041-8205/786/2/L18 (arXiv:1404.6501): proper motion 8.1 +/- 0.1 arcsec/yr; no Gaia DR3 entry exists",
        "pm_total_mas_yr": 8100.0, "pm_total_err": 100.0,
    },
}

TARGETS = [
    {"id": "wise0855", "name": "WISE 0855", "ra": 133.76, "dec": -7.2424, "detector": "SPHEREx-D6"},
    {"id": "barnard", "name": "Barnard's Star", "ra": 269.4463, "dec": 4.7667, "detector": "SPHEREx-D6"},
    {"id": "eps_ind_b", "name": "Epsilon Indi B", "ra": None, "dec": None, "detector": None},
]


def centroid(ep, half=HALF):
    """Gaussian fit at the epoch's target pixel. Returns a dict or None."""
    img = np.asarray(ep.image, float)
    var = np.asarray(ep.variance, float)
    bad = np.asarray(ep.bad, bool) | ~np.isfinite(img) | ~np.isfinite(var) | (var <= 0)
    x0, y0 = float(ep.x), float(ep.y)
    ix, iy = int(round(x0)), int(round(y0))
    yy, xx = np.mgrid[iy - half:iy + half + 1, ix - half:ix + half + 1]
    inside = (yy >= 0) & (xx >= 0) & (yy < img.shape[0]) & (xx < img.shape[1])
    yc, xc = np.where(inside, yy, 0), np.where(inside, xx, 0)
    d, v = img[yc, xc], var[yc, xc]
    m = inside & ~bad[yc, xc]
    if m.sum() < 12:
        return None
    pix = float(np.sqrt(abs(np.linalg.det(ep.wcs.pixel_scale_matrix)))) * 3600.0
    sig = ep.psf_fwhm_arcsec / pix / 2.3548

    # Residual of the Gaussian-plus-background model against the cutout, in noise units.
    def resid(p):
        a, x, y, b = p
        return ((d - (a * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * sig ** 2)) + b)) / np.sqrt(v))[m]

    p0 = [max(float(d[m].max() - np.median(d[m])), 1e-6), x0, y0, float(np.median(d[m]))]
    try:
        r = optimize.least_squares(resid, p0)
        cov = np.linalg.inv(r.jac.T @ r.jac)
    except (np.linalg.LinAlgError, ValueError):
        return None
    chi = float((r.fun ** 2).sum() / max(m.sum() - 4, 1))
    scale = math.sqrt(max(chi, 1.0))        # a poor fit inflates the error, a good one does not shrink it
    err = np.sqrt(np.diag(cov)) * scale
    a, x, y, _ = r.x
    sky = ep.wcs.pixel_to_world(x, y)
    return {"x": float(x), "y": float(y), "dx": float(x - x0), "dy": float(y - y0), "sx_px": float(err[1]), "sy_px": float(err[2]),
            "amp": float(a), "amp_snr": float(a / err[0]) if err[0] > 0 else 0.0, "chi2_red": chi, "n_pix": int(m.sum()),
            "ra": float(sky.ra.deg), "dec": float(sky.dec.deg), "pix_arcsec": pix}


# Measure the star centroid in every epoch.
def measure(epochs):
    rows = []
    for ep in epochs:
        c = centroid(ep)
        row = {"obs_id": ep.obs_id, "detector": ep.detector, "mjd": float(ep.mjd), "usable": bool(ep.usable), "fit": c is not None}
        if c:
            row.update(c)
            sig = max(c["sx_px"], c["sy_px"])
            row["selected"] = bool(c["amp"] > 0 and c["amp_snr"] >= MIN_AMP_SNR and sig <= MAX_SIGMA_PX
                                   and math.hypot(c["dx"], c["dy"]) <= MAX_OFFSET_PX)
        else:
            row["selected"] = False
        rows.append(row)
    return rows


def tangent(rows, ra0, dec0):
    """Offsets in arcsec east and north of (ra0, dec0) and their errors, for the rows with a fit."""
    out = []
    for r in rows:
        e = (r["ra"] - ra0) * math.cos(math.radians(dec0)) * 3600.0
        n = (r["dec"] - dec0) * 3600.0
        out.append((r["mjd"], e, n, r["sx_px"] * r["pix_arcsec"], r["sy_px"] * r["pix_arcsec"]))
    return np.array(out)


# Weighted straight-line fit with its covariance.
def _wls(t, y, s):
    w = 1.0 / s ** 2
    A = np.vstack([np.ones_like(t), t]).T
    cov = np.linalg.inv(A.T @ (A * w[:, None]))
    p = cov @ (A.T @ (w * y))
    return p, cov, float((w * (y - A @ p) ** 2).sum())


def _jitter(t, y, s):
    """Smallest extra error, added in quadrature, that brings the reduced chi2 of the line to 1 (0 when it is already at most 1)."""
    dof = max(len(t) - 2, 1)
    if _wls(t, y, s)[2] / dof <= 1.0:
        return 0.0
    lo, hi = 0.0, float(np.ptp(y) + 1.0)
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if _wls(t, y, np.sqrt(s ** 2 + mid ** 2))[2] / dof > 1.0:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def fit_line(t, y, s):
    """Weighted straight line y = a + b t. A jitter term is added in quadrature when the fit has reduced chi2 above 1 (systematics between epochs).

    The jitter is set before any clipping, so understated errors do not make the clip discard good epochs; one pass of 4-sigma clipping then follows.
    Returns (a, b, err_b, jitter, chi2_red_before_jitter, keep mask)."""
    keep = np.ones(len(t), bool)
    for _ in range(2):
        jit = _jitter(t[keep], y[keep], s[keep])
        se = np.sqrt(s ** 2 + jit ** 2)
        p, _, _ = _wls(t[keep], y[keep], se[keep])
        new = np.abs((y - (p[0] + p[1] * t)) / se) < CLIP_SIGMA
        if (new == keep).all() or new.sum() < 4:
            break
        keep = new
    tk, yk, sk = t[keep], y[keep], s[keep]
    chi_red = _wls(tk, yk, sk)[2] / max(len(tk) - 2, 1)
    jit = _jitter(tk, yk, sk)
    p, cov, _ = _wls(tk, yk, np.sqrt(sk ** 2 + jit ** 2))
    return float(p[0]), float(p[1]), float(np.sqrt(cov[1, 1])), float(jit), float(chi_red), keep


# Fit the selected centroids against time to get the proper motion.
def fit_motion(rows):
    sel = [r for r in rows if r["selected"]]
    if len(sel) < 4 or np.ptp([r["mjd"] for r in sel]) < 30:
        return {"status": "not measurable", "n_selected": len(sel),
                "reason": "fewer than 4 selected epochs or a baseline under 30 days"}
    ra0 = float(np.median([r["ra"] for r in sel]))
    dec0 = float(np.median([r["dec"] for r in sel]))
    d = tangent(sel, ra0, dec0)
    t0 = float(d[:, 0].mean())
    t = (d[:, 0] - t0) / 365.25
    ae, be, se, je, ce, ke = fit_line(t, d[:, 1], d[:, 3])
    an, bn, sn, jn, cn, kn = fit_line(t, d[:, 2], d[:, 4])
    return {"status": "measured", "n_selected": len(sel), "n_used_E": int(ke.sum()), "n_used_N": int(kn.sum()),
            "baseline_days": float(np.ptp(d[:, 0])), "t0_mjd": t0, "ref_ra_deg": ra0, "ref_dec_deg": dec0,
            "mu_E_arcsec_yr": be, "mu_E_err": se, "mu_N_arcsec_yr": bn, "mu_N_err": sn,
            "jitter_E_arcsec": je, "jitter_N_arcsec": jn, "chi2_red_E": ce, "chi2_red_N": cn,
            "mu_total_arcsec_yr": math.hypot(be, bn),
            "mu_total_err": math.hypot(be * se, bn * sn) / max(math.hypot(be, bn), 1e-9)}


# Compare the fitted motion with the published reference values.
def compare_published(key, fit):
    ref = REFERENCES.get(key)
    if not ref or fit["status"] != "measured":
        return None
    out = {"source": ref["source"]}
    if ref["kind"] == "vector":
        pe, pn = ref["pmra_cosdec_mas_yr"] / 1000.0, ref["pmdec_mas_yr"] / 1000.0
        ee, en = ref["pmra_err"] / 1000.0, ref["pmdec_err"] / 1000.0
        out.update({"published_mu_E_arcsec_yr": pe, "published_mu_N_arcsec_yr": pn,
                    "diff_E_arcsec_yr": fit["mu_E_arcsec_yr"] - pe, "diff_N_arcsec_yr": fit["mu_N_arcsec_yr"] - pn,
                    "diff_E_sigma": (fit["mu_E_arcsec_yr"] - pe) / math.hypot(fit["mu_E_err"], ee),
                    "diff_N_sigma": (fit["mu_N_arcsec_yr"] - pn) / math.hypot(fit["mu_N_err"], en)})
    else:
        p, e = ref["pm_total_mas_yr"] / 1000.0, ref["pm_total_err"] / 1000.0
        out.update({"published_mu_total_arcsec_yr": p, "diff_total_arcsec_yr": fit["mu_total_arcsec_yr"] - p,
                    "diff_total_sigma": (fit["mu_total_arcsec_yr"] - p) / math.hypot(fit["mu_total_err"], e)})
    return out


def synthetic_epochs(epochs, rows, ref, mu, rng):
    """Replace each epoch's image by a Gaussian source moving at mu (arcsec/yr E, N) plus noise drawn from that epoch's own variance.

    Flags, variance, WCS and PSF width stay the real ones. The amplitude of each epoch is its own fitted amplitude (or the median of the selected ones)."""
    sel_amp = [r["amp"] for r in rows if r.get("fit") and r["amp"] > 0]
    default_amp = float(np.median(sel_amp)) if sel_amp else 1.0
    ra0, dec0, t0 = ref["ref_ra_deg"], ref["ref_dec_deg"], ref["t0_mjd"]
    out = []
    for ep, r in zip(epochs, rows):
        dt = (ep.mjd - t0) / 365.25
        e, n = mu[0] * dt, mu[1] * dt
        sky = SkyCoord(ra0 * u.deg + (e / 3600.0) / math.cos(math.radians(dec0)) * u.deg, dec0 * u.deg + (n / 3600.0) * u.deg)
        x, y = ep.wcs.world_to_pixel(sky)
        pix = float(np.sqrt(abs(np.linalg.det(ep.wcs.pixel_scale_matrix)))) * 3600.0
        sig = ep.psf_fwhm_arcsec / pix / 2.3548
        yy, xx = np.mgrid[0:ep.image.shape[0], 0:ep.image.shape[1]]
        amp = r["amp"] if r.get("fit") and r["amp"] > 0 else default_amp
        model = amp * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * sig ** 2))
        var = np.where(np.isfinite(ep.variance) & (ep.variance > 0), ep.variance, np.nan)
        noise = rng.normal(0.0, np.sqrt(np.nan_to_num(var, nan=0.0)))
        image = np.where(np.isfinite(var), model + noise, np.nan)
        # The target pixel stays where the real epoch had it (the cutout is centred on the predicted position).
        out.append(dataclasses.replace(ep, image=image))
    return out


# Inject a known motion into the epochs and check the fit recovers it.
def injection_test(epochs, rows, fit, trials, seed=20260205):
    if fit["status"] != "measured":
        return None
    rng = np.random.default_rng(seed)
    result = {"trials": trials, "seed": seed, "model": "real variance, flags, WCS and PSF width; Gaussian source; noise redrawn each trial"}
    for label, mu in (("zero_motion", (0.0, 0.0)), ("known_motion", INJECTED_MU)):
        rec = []
        for _ in range(trials):
            f = fit_motion(measure(synthetic_epochs(epochs, rows, fit, mu, rng)))
            if f["status"] == "measured":
                rec.append((f["mu_E_arcsec_yr"], f["mu_E_err"], f["mu_N_arcsec_yr"], f["mu_N_err"]))
        a = np.array(rec)
        if len(a) == 0:
            result[label] = {"injected_mu_E_N_arcsec_yr": list(mu), "n_recovered": 0}
            continue
        pull_e = (a[:, 0] - mu[0]) / a[:, 1]
        pull_n = (a[:, 2] - mu[1]) / a[:, 3]
        result[label] = {
            "injected_mu_E_N_arcsec_yr": list(mu), "n_recovered": int(len(a)),
            "bias_E": float(a[:, 0].mean() - mu[0]), "bias_N": float(a[:, 2].mean() - mu[1]),
            "scatter_E": float(a[:, 0].std(ddof=1)), "scatter_N": float(a[:, 2].std(ddof=1)),
            "median_quoted_err_E": float(np.median(a[:, 1])), "median_quoted_err_N": float(np.median(a[:, 3])),
            "pull_std_E": float(pull_e.std(ddof=1)), "pull_std_N": float(pull_n.std(ddof=1)),
            "within_2_sigma_E_N": float(np.mean((np.abs(pull_e) < 2) & (np.abs(pull_n) < 2))),
        }
    return result


# Load the stored cutouts of a target without any download.
def load_stored(target, cache_dir):
    f = lambda url, ra, dec, size: cutouts.fetch(url, ra, dec, size, cache_dir=cache_dir, offline=True)  # noqa: E731
    loaded = pipeline.load_epochs(target["ra"], target["dec"], target["detector"], fetch_cutout=f)
    return sorted(loaded["epochs"], key=lambda e: e.mjd), len(loaded["failed"])


# Load epochs from a directory of saved epoch files.
def load_eps(directory):
    epochs = []
    for meta in sorted(Path(directory).glob("*.json")):
        try:
            url = json.loads(meta.read_text())["url"]
        except (OSError, ValueError, KeyError):
            continue
        m = re.search(r"level2_(\w+?)_(\d)D(\d)_spx.*center=([-\d.]+)%2C([-\d.]+)", url)
        if not m or not meta.with_suffix(".fits").exists():
            continue
        obs_id = f"{m.group(1)}_{m.group(2)}"
        ra, dec = float(m.group(4)), float(m.group(5))
        if not (330.0 < ra < 332.0 and -57.5 < dec < -56.0):
            continue                       # the directory also holds R Draconis cutouts
        try:
            epochs.append(quality.load(str(meta.with_suffix(".fits")), obs_id, ra, dec))
        except Exception:                  # one unreadable cutout must not stop the others
            continue
    return sorted(epochs, key=lambda e: e.mjd)


# Run the proper-motion measurement for every target and collect the result.
def run(cache_dir, eps_dir, trials):
    result = {"label": "EXPERIMENTAL", "method": __doc__.strip().split("\n\n")[0],
              "selection": {"min_amp_snr": MIN_AMP_SNR, "max_sigma_px": MAX_SIGMA_PX, "max_offset_px": MAX_OFFSET_PX, "clip_sigma": CLIP_SIGMA},
              "targets": {}}
    for tg in TARGETS:
        entry = {"name": tg["name"]}
        if tg["id"] == "eps_ind_b":
            epochs = load_eps(eps_dir) if eps_dir else []
            entry["input"] = "stored v1.0 cutouts, centred on the predicted position (not blind)"
        else:
            epochs, failed = load_stored(tg, Path(cache_dir))
            entry["input"] = f"stored cutouts, {failed} not found in the cache"
        entry["n_epochs_loaded"] = len(epochs)
        if not epochs:
            entry["fit"] = {"status": "not measurable", "reason": "no cutouts could be loaded offline"}
            result["targets"][tg["id"]] = entry
            continue
        rows = measure(epochs)
        entry["epochs"] = rows
        entry["n_fitted"] = sum(1 for r in rows if r["fit"])
        entry["n_selected"] = sum(1 for r in rows if r["selected"])
        entry["fit"] = fit_motion(rows)
        entry["published"] = compare_published(tg["id"], entry["fit"])
        entry["injection"] = injection_test(epochs, rows, entry["fit"], trials)
        result["targets"][tg["id"]] = entry
    return result


# Draw the proper-motion figure.
def figure(result):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ids = [i for i, t in result["targets"].items() if t["fit"]["status"] == "measured"]
    if not ids:
        return
    fig, axes = plt.subplots(2, len(ids), figsize=(4.6 * len(ids), 6), squeeze=False)
    for j, i in enumerate(ids):
        t = result["targets"][i]
        f = t["fit"]
        sel = [r for r in t["epochs"] if r["selected"]]
        d = tangent(sel, f["ref_ra_deg"], f["ref_dec_deg"])
        yrs = (d[:, 0] - f["t0_mjd"]) / 365.25
        for k, (lab, col, mu, s) in enumerate((("East", 1, f["mu_E_arcsec_yr"], 3), ("North", 2, f["mu_N_arcsec_yr"], 4))):
            ax = axes[k][j]
            ax.errorbar(yrs, d[:, col], d[:, s], fmt="o", ms=3, lw=0.8)
            xs = np.array([yrs.min(), yrs.max()])
            w = 1.0 / (d[:, s] ** 2 + f["jitter_E_arcsec" if col == 1 else "jitter_N_arcsec"] ** 2)
            ref = np.average(d[:, col] - mu * yrs, weights=w) + mu * xs   # the stored slope, with the weighted intercept
            ax.plot(xs, ref, "-", color="C1", label=f"fit {mu:+.2f} arcsec/yr")
            ax.set_xlabel("years from the middle epoch")
            ax.set_ylabel(f"{lab} offset (arcsec)")
            ax.legend(fontsize=8)
            if k == 0:
                ax.set_title(f"{t['name']} ({len(sel)} epochs)", fontsize=10)
    fig.suptitle("EXPERIMENTAL: per-epoch centroid positions and straight-line fit", fontsize=10)
    fig.tight_layout()
    FIG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG, dpi=130)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=os.environ.get("HIPPARCHUS_CACHE_DIR"), help="directory of stored cutouts (default: $HIPPARCHUS_CACHE_DIR)")
    ap.add_argument("--eps-cutouts", default=os.environ.get("HIPPARCHUS_EPS_CUTOUTS"), help="directory of the stored Epsilon Indi B cutouts")
    ap.add_argument("--trials", type=int, default=200)
    a = ap.parse_args()
    if not a.cache:
        ap.error("give --cache or set HIPPARCHUS_CACHE_DIR")
    res = run(a.cache, a.eps_cutouts, a.trials)
    OUT.write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    figure(res)
    for i, t in res["targets"].items():
        f = t["fit"]
        print(i, f["status"], {k: round(v, 3) for k, v in f.items() if isinstance(v, float) and k.startswith("mu_")}, t.get("published"))
