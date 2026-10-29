"""Ensemble v2: an ADDITIONAL, EXPERIMENTAL verdict that tests a target against the field stars of its own cutouts.

The statistical verdict of the pipeline (and the verdict with calibration floors) is unchanged. This module adds a third one, built only from methods
that are published for exactly this problem (full list in docs/METHOD_V2.md):

1. One zero point per exposure from the field stars, by inhomogeneous ensemble photometry (Honeycutt 1992, PASP 104, 435), with iterative clipping of
   comparison stars that are themselves variable or badly measured.
2. An empirical error: the scatter of the field stars after that correction, as a function of brightness, replaces the formal error. A target is
   "changed" only if it stands out from field stars of similar brightness (Sokolovsky et al. 2017, MNRAS 464, 274).
3. Multi-epoch variability indices over all valid epochs: chi-square against a constant with the empirical error, the interquartile range, and 1/eta
   (the inverse von Neumann ratio), all as in Sokolovsky et al. 2017; plus a Benjamini-Hochberg false-discovery-rate control across the pair tests.
4. SysRem (Tamuz, Mazeh and Zucker 2005, MNRAS 356, 1466) to remove a common trend, only when the field has at least SYSREM_MIN_STARS stars and
   SYSREM_MIN_EPOCHS epochs; otherwise the result says it was not applicable.

Nothing here reads pixels or the network: it works on a table of fluxes (epochs x stars) that the caller measured with hipparchus.compare.photometry.
DETECTION_SIGMA is the one of the pipeline and is not changed. This is a different, additional test, not a replacement of the other two.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy.stats import norm

from hipparchus import falsealarm
from hipparchus.compare import DETECTION_SIGMA, MAX_DLAMBDA_FRACTION

METHOD_VERSION = "ensemble-v2.1"
LABEL = "EXPERIMENTAL: additional verdict from the field stars of the same cutouts; the statistical and floor verdicts are unchanged."

MIN_SNR = 3.0               # a flux with S/N below this is not used (the error of its logarithm is not Gaussian any more)
MIN_STARS = 8               # fewer clean comparison stars than this: refused
CLIP = 3.0                  # a comparison star is dropped when its scatter is this many robust sigmas above the median star
MIN_POINTS_STAR = 3         # a comparison star needs this many valid epochs (v2.0 used 5, which dropped almost every star of a 5-epoch group)
MIN_EPOCHS = 4              # a target needs this many valid epochs in one wavelength-compatible group
N_BINS = 4                  # brightness bins for the empirical error
MIN_PER_BIN = 6
MATCH_DLN = 1.0             # field stars within a factor of e (2.7) in flux are "of similar brightness" (v2.0: factor 2)
MAX_MATCHED = 15
MIN_MATCHED = 8             # fewer similar field stars than this: refused (nothing to compare the target with; v2.0: 10)
RANK_ALPHA = 0.10           # the target's chi-square must beat all but this fraction of the matched field stars
Q_FDR = 0.05
SYSREM_MIN_STARS = 20
SYSREM_MIN_EPOCHS = 10
SAME_VISIT_DAYS = 0.5


# ------------------------------------------------------------------ helpers on the flux table

def log_table(flux: np.ndarray, err: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """ln(flux) and its 1-sigma error, NaN where the flux is missing, not positive or below MIN_SNR."""
    flux = np.asarray(flux, float)
    err = np.asarray(err, float)
    with np.errstate(invalid="ignore", divide="ignore"):
        ok = np.isfinite(flux) & np.isfinite(err) & (flux > 0) & (err > 0) & (flux / err >= MIN_SNR)
        lf = np.where(ok, np.log(np.where(ok, flux, 1.0)), np.nan)
        sg = np.where(ok, err / np.where(ok, flux, 1.0), np.nan)
    return lf, sg


def compatible_group(wavelength_um, bandwidth_um) -> list[int]:
    """Indices of the largest set of exposures whose wavelengths are mutually compatible (the pipeline's rule: at most half a band apart)."""
    lam = np.asarray(wavelength_um, float)
    bw = np.asarray(bandwidth_um, float)
    best: list[int] = []
    order = np.argsort(lam)
    for i in order:
        window = MAX_DLAMBDA_FRACTION * bw[i]
        idx = [int(j) for j in order if lam[i] <= lam[j] <= lam[i] + window + 1e-9 and MAX_DLAMBDA_FRACTION * min(bw[i], bw[j]) + 1e-9 >= abs(lam[j] - lam[i])]
        if len(idx) > len(best):
            best = idx
    return sorted(best)


def zero_points(lf: np.ndarray, sg: np.ndarray, clip: float = CLIP, min_stars: int = MIN_STARS) -> dict[str, Any] | None:
    """Honeycutt (1992) inhomogeneous ensemble photometry on ln fluxes: ln F[e, s] = z[e] + mu[s], weights 1/sigma^2.

    Comparison stars whose scatter about the solution is more than `clip` robust sigmas above the typical star are dropped and the solution is
    repeated (iterative clipping), so a variable comparison star cannot drag the zero points. Returns None when fewer than `min_stars` remain.
    """
    n_e, n_s = lf.shape
    valid = np.isfinite(lf) & np.isfinite(sg)
    lz = np.where(valid, lf, 0.0)
    use = valid.sum(0) >= MIN_POINTS_STAR
    z = np.zeros(n_e)
    mu = np.zeros(n_s)
    for _ in range(12):
        if use.sum() < min_stars:
            return None
        w = np.where(valid & use[None, :], 1.0 / np.maximum(sg, 1e-4) ** 2, 0.0)
        z = np.zeros(n_e)
        for _ in range(40):
            mu = (w * (lz - z[:, None])).sum(0) / np.maximum(w.sum(0), 1e-12)
            z_new = (w * (lz - mu[None, :])).sum(1) / np.maximum(w.sum(1), 1e-12)
            if np.nanmax(np.abs(z_new - z)) < 1e-9:
                z = z_new
                break
            z = z_new
        has = w.sum(1) > 0
        shift = float(np.median(z[has]))
        z = np.where(has, z - shift, np.nan)
        mu = mu + shift
        with np.errstate(invalid="ignore"):
            res = np.where(valid, lf - np.where(np.isfinite(z), z, np.nan)[:, None] - mu[None, :], np.nan)
            chi = np.sqrt(np.nanmedian((res / sg) ** 2, axis=0))
        ok = use & np.isfinite(chi)
        med = float(np.median(chi[ok]))
        mad = 1.4826 * float(np.median(np.abs(chi[ok] - med)))
        bad = ok & (chi > med + clip * max(mad, 0.1))
        if not bad.any():
            return {"z": z, "mu": mu, "use": use, "residual": res, "chi": chi, "n_used": int(use.sum())}
        use = use & ~bad
    return None


def sysrem(res: np.ndarray, sg: np.ndarray, n_iter: int = 50) -> tuple[np.ndarray, np.ndarray]:
    """One SysRem effect (Tamuz, Mazeh and Zucker 2005): res[e, s] ~ a[e] * c[s]; returns (a, c). Missing points have weight zero."""
    w = np.where(np.isfinite(res) & np.isfinite(sg), 1.0 / np.maximum(sg, 1e-4) ** 2, 0.0)
    r = np.nan_to_num(res)
    a = np.ones(res.shape[0])
    c = np.zeros(res.shape[1])
    for _ in range(n_iter):
        c = (w * r * a[:, None]).sum(0) / np.maximum((w * a[:, None] ** 2).sum(0), 1e-12)
        a_new = (w * r * c[None, :]).sum(1) / np.maximum((w * c[None, :] ** 2).sum(1), 1e-12)
        if np.max(np.abs(a_new - a)) < 1e-10:
            a = a_new
            break
        a = a_new
    return a, c


def bright_bins(brightness: np.ndarray, ratio: np.ndarray) -> list[tuple[float, float]]:
    """(median brightness, median error inflation) per brightness bin of the field stars; one bin if there are too few stars."""
    ok = np.isfinite(brightness) & np.isfinite(ratio)
    b, r = brightness[ok], ratio[ok]
    order = np.argsort(b)
    b, r = b[order], r[order]
    n_bins = max(1, min(N_BINS, len(b) // MIN_PER_BIN))
    out = []
    for chunk in np.array_split(np.arange(len(b)), n_bins):
        if len(chunk):
            out.append((float(np.median(b[chunk])), float(max(1.0, np.median(r[chunk])))))
    return out


def inflation_at(bins: list[tuple[float, float]], brightness: float) -> float:
    """The empirical-to-formal error ratio at a brightness (linear between bin centres, flat outside); never below 1."""
    xs = [x for x, _ in bins]
    ys = [y for _, y in bins]
    return float(max(1.0, np.interp(brightness, xs, ys)))


def indices(r: np.ndarray, sigma: np.ndarray, mjd: np.ndarray) -> dict[str, float | int | None]:
    """chi-square vs a constant with the empirical error, IQR and 1/eta (Sokolovsky et al. 2017) of one residual series."""
    ok = np.isfinite(r) & np.isfinite(sigma)
    n = int(ok.sum())
    if n < MIN_EPOCHS:
        return {"n": n, "chi2_red": None, "iqr": None, "inv_eta": None}
    x, s, t = r[ok], sigma[ok], mjd[ok]
    order = np.argsort(t)
    x, s = x[order], s[order]
    w = 1.0 / s ** 2
    m = float((w * x).sum() / w.sum())
    chi2 = float((((x - m) / s) ** 2).sum() / (n - 1))
    q75, q25 = np.percentile(x, [75, 25])
    d2 = float(np.sum(np.diff(x) ** 2) / (n - 1))
    var = float(np.var(x, ddof=1))
    return {"n": n, "chi2_red": chi2, "iqr": float(q75 - q25), "inv_eta": (var / d2) if d2 > 0 else None}


# ------------------------------------------------------------------ one target against a set of comparison stars

def _series(lf: np.ndarray, sg: np.ndarray, mjd: np.ndarray, col: int, others: np.ndarray, sysrem_on: bool | None = None) -> dict[str, Any]:
    """Residual series of column `col` after the ensemble zero point and the empirical error, using only the columns in `others`."""
    zp = zero_points(lf[:, others], sg[:, others])
    if zp is None:
        return {"ok": False, "reason": "fewer than %d clean comparison stars" % MIN_STARS}
    cols = np.flatnonzero(others)
    z = zp["z"]
    res = zp["residual"]
    used = np.zeros(lf.shape[1], bool)
    used[cols[zp["use"]]] = True
    applicable = bool(zp["use"].sum() >= SYSREM_MIN_STARS and np.isfinite(z).sum() >= SYSREM_MIN_EPOCHS)
    apply_sysrem = applicable if sysrem_on is None else (sysrem_on and applicable)
    a = None
    if apply_sysrem:
        a, c = sysrem(res[:, zp["use"]], sg[:, others][:, zp["use"]])
        res = res - a[:, None] * c[None, :]
    # empirical error from the comparison stars that were kept
    keep = zp["use"]
    rms = 1.4826 * np.nanmedian(np.abs(res[:, keep] - np.nanmedian(res[:, keep], axis=0)), axis=0)
    formal = np.nanmedian(sg[:, others][:, keep], axis=0)
    bright = np.nanmedian(lf[:, others][:, keep], axis=0)
    bins = bright_bins(bright, rms / formal)
    # the target
    with np.errstate(invalid="ignore"):
        t_raw = lf[:, col] - z
        mu_t = float(np.nanmedian(t_raw)) if np.isfinite(t_raw).sum() >= MIN_EPOCHS else float("nan")
        r_t = t_raw - mu_t
    if a is not None:
        ok = np.isfinite(r_t) & np.isfinite(a) & np.isfinite(sg[:, col])
        if ok.sum() >= MIN_EPOCHS:
            wt = 1.0 / sg[ok, col] ** 2
            ct = float((wt * a[ok] * r_t[ok]).sum() / max((wt * a[ok] ** 2).sum(), 1e-12))
            r_t = r_t - ct * a
    b_t = float(np.nanmedian(lf[:, col]))
    k = inflation_at(bins, b_t) if np.isfinite(b_t) else float("nan")
    sig_t = sg[:, col] * k
    return {"ok": True, "residual": r_t, "sigma": sig_t, "inflation": k, "brightness": b_t, "z": z, "n_stars": int(zp["use"].sum()),
            "n_stars_offered": int(others.sum()), "bins": bins, "sysrem_applicable": applicable, "sysrem_applied": bool(apply_sysrem)}


def _pair_tests(r: np.ndarray, s: np.ndarray, mjd: np.ndarray, pairs: list[tuple[int, int]]) -> dict[str, Any]:
    z, p, idx = [], [], []
    for i, j in pairs:
        if not (np.isfinite(r[i]) and np.isfinite(r[j]) and np.isfinite(s[i]) and np.isfinite(s[j])):
            continue
        zz = (r[j] - r[i]) / math.hypot(s[i], s[j])
        z.append(float(zz))
        p.append(float(2 * norm.sf(abs(zz))))
        idx.append((int(i), int(j)))
    if not z:
        return {"n_pairs": 0, "max_abs_z": None, "n_flagged": 0, "n_bh": 0, "pairs": []}
    flagged = [abs(v) >= DETECTION_SIGMA for v in z]
    bh = falsealarm.benjamini_hochberg(np.array(p), Q_FDR)
    top = int(np.argmax(np.abs(z)))
    return {"n_pairs": len(z), "max_abs_z": float(abs(z[top])), "top_pair": idx[top], "n_flagged": int(sum(flagged)), "n_bh": int(bh.sum()),
            "pairs": [{"i": i, "j": j, "z": zz, "p": pp, "flagged": f, "bh": bool(b)} for (i, j), zz, pp, f, b in zip(idx, z, p, flagged, bh)]}


def evaluate_column(lf: np.ndarray, sg: np.ndarray, mjd: np.ndarray, pairs: list[tuple[int, int]], col: int,
                    others: np.ndarray) -> dict[str, Any]:
    """Everything the verdict needs for one column of the table, measured against the columns in `others` only."""
    s = _series(lf, sg, mjd, col, others)
    if not s["ok"]:
        return s
    r, sig = s["residual"], s["sigma"]
    idx = indices(r, sig, mjd)
    pt = _pair_tests(r, sig, mjd, pairs)
    return s | {"indices": idx, "pairs": pt}


def verdict(target: dict[str, Any], matched: list[dict[str, Any]]) -> dict[str, Any]:
    """The ensemble-v2 verdict: 'changed', 'quiet' or 'refused', with the numbers that decided it.

    changed = at least one comparable pair at or above DETECTION_SIGMA with the empirical error, AND the target's chi-square is above all but
    RANK_ALPHA of the field stars of similar brightness (rank p-value). refused = too few comparison stars, too few epochs, or fewer than
    MIN_MATCHED field stars of similar brightness. The Benjamini-Hochberg count across the pair tests is reported next to it, not used to decide.
    """
    if not target.get("ok"):
        return {"verdict": "refused", "reason": target.get("reason", "no ensemble")}
    idx = target["indices"]
    if idx["chi2_red"] is None:
        return {"verdict": "refused", "reason": f"fewer than {MIN_EPOCHS} valid epochs in one wavelength group"}
    pt = target["pairs"]
    if pt["n_pairs"] == 0:
        return {"verdict": "refused", "reason": "no valid comparable pair"}
    pool = [m for m in matched if m.get("ok") and m["indices"]["chi2_red"] is not None
            and abs(m["brightness"] - target["brightness"]) <= MATCH_DLN]
    pool.sort(key=lambda m: abs(m["brightness"] - target["brightness"]))
    pool = pool[:MAX_MATCHED]
    if len(pool) < MIN_MATCHED:
        return {"verdict": "refused", "reason": f"only {len(pool)} field stars of similar brightness (need {MIN_MATCHED})"}
    n_ge = sum(m["indices"]["chi2_red"] >= idx["chi2_red"] for m in pool)
    p_rank = (1 + n_ge) / (1 + len(pool))
    flagged = pt["n_flagged"] > 0
    changed = flagged and p_rank <= RANK_ALPHA
    return {"verdict": "changed" if changed else "quiet", "max_abs_z": pt["max_abs_z"], "n_flagged": pt["n_flagged"], "n_bh": pt["n_bh"],
            "n_pairs": pt["n_pairs"], "p_rank": float(p_rank), "n_matched": len(pool), "chi2_red": idx["chi2_red"], "iqr": idx["iqr"],
            "inv_eta": idx["inv_eta"], "inflation": target["inflation"], "n_comparison_stars": target["n_stars"],
            "sysrem": "applied" if target["sysrem_applied"] else "not applicable (fewer than %d stars or %d epochs)" % (SYSREM_MIN_STARS, SYSREM_MIN_EPOCHS),
            "label": LABEL}


def pairs_from_times(mjd: np.ndarray, group: list[int]) -> list[tuple[int, int]]:
    """Comparison pairs inside a wavelength group: every two exposures at least SAME_VISIT_DAYS apart (closer ones are the null test)."""
    out = []
    for a in range(len(group)):
        for b in range(a + 1, len(group)):
            i, j = group[a], group[b]
            if abs(mjd[j] - mjd[i]) >= SAME_VISIT_DAYS:
                out.append((i, j) if mjd[i] <= mjd[j] else (j, i))
    return out


def analyse(flux: np.ndarray, err: np.ndarray, mjd: np.ndarray, pairs: list[tuple[int, int]], target: int = 0) -> dict[str, Any]:
    """Verdict for column `target` of the flux table against all other columns, with the leave-one-out null of every other column.

    flux, err: [epochs, stars]. Epochs outside the chosen wavelength group must already be removed, and `pairs` index the rows.
    """
    lf, sg = log_table(flux, err)
    mjd = np.asarray(mjd, float)
    n_s = lf.shape[1]
    others = np.ones(n_s, bool)
    others[target] = False
    tgt = evaluate_column(lf, sg, mjd, pairs, target, others)
    null = []
    for s in np.flatnonzero(others):
        o = others.copy()
        o[s] = False
        null.append(evaluate_column(lf, sg, mjd, pairs, int(s), o) | {"column": int(s)})
    return {"method": METHOD_VERSION, "target": tgt, "null": null, "verdict": verdict(tgt, null)}


def false_change_rate(lf: np.ndarray, sg: np.ndarray, mjd: np.ndarray, pairs: list[tuple[int, int]]) -> dict[str, Any]:
    """Leave-one-out on every column of a table of field stars: how many would be called 'changed' (the false-change rate of the method)."""
    n_s = lf.shape[1]
    res = []
    for s in range(n_s):
        o = np.ones(n_s, bool)
        o[s] = False
        res.append(evaluate_column(lf, sg, mjd, pairs, s, o) | {"column": s})
    rows = []
    for k, r in enumerate(res):
        v = verdict(r, [m for j, m in enumerate(res) if j != k])
        rows.append({"column": k, "verdict": v["verdict"], "reason": v.get("reason"), "max_abs_z": v.get("max_abs_z"), "n_flagged": v.get("n_flagged"),
                     "brightness": r.get("brightness")})
    return {"rows": rows, "results": res}
