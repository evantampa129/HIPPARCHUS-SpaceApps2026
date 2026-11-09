"""Registration diagnostic (read-only, existing wide cutouts, offline): per same-target, same-detector epoch pair we match stars
between the two images, fit a robust affine map in the tangent plane and report the residual RMS and the offset
relative to the IRSA WCS, in pixels. Nothing in the production code is changed.

Deviation from the brief: the pairs are already pre-registered by the WCS to well under a pixel, so we seed the matching with
nearest neighbours on WCS sky positions (KD-tree, adaptive tolerance) instead of triangle invariants; invariants are only
needed for a blind start. RANSAC then rejects mismatches (proper motion, blends, cosmic rays).

Output: registration_diag_wide.json and REGISTRATION_DIAG_WIDE.txt in --out. It regenerates
submission/evidence/registration_diagnostic_wide.json ("data").

    python scripts/registration_diag_wide.py --data DIR [--out DIR] [--check]       (DIR: see scripts/v1_inputs.py)
"""
import itertools
import json
import sys
import warnings
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
from scipy.ndimage import maximum_filter, median_filter
from astropy.io import fits
from astropy.wcs import WCS

sys.path.insert(0, str(Path(__file__).resolve().parent))
import v1_inputs  # noqa: E402  (parses --data/--out/--check and puts backend/ on sys.path)

warnings.filterwarnings("ignore")
D = ""  # set in main(): the folder with ledger.json and cutouts/
RNG = np.random.default_rng(12345)  # fixed seed: deterministic report


# Detect stars in a cutout with the production loader and return their positions.
def detect(path, nsig=5.0, ra=0.0, dec=0.0):
    # We use the production loader so the bad-pixel definition (BAD_PLANES only; warn bits are not bad) is the project's own.
    from hipparchus import quality
    ep = quality.load(path, "diag", ra, dec)
    img, wcs, ok = ep.image, ep.wcs, ~ep.bad
    fl = ep.bad.astype(int)
    # We remove the smooth background with a large median filter before thresholding.
    bg = median_filter(np.where(ok, img, np.nanmedian(img[ok])), size=11, mode="nearest")
    r = np.where(ok, img - bg, 0.0)
    sig = 1.4826 * np.median(np.abs(r[ok] - np.median(r[ok])))
    pk = (r == maximum_filter(r, size=5)) & (r > nsig * sig)
    pk[:3, :] = pk[-3:, :] = False; pk[:, :3] = pk[:, -3:] = False
    ys, xs = np.nonzero(pk)
    out = []
    for y, x in zip(ys, xs):
        s = r[y-2:y+3, x-2:x+3]
        if (fl[y-2:y+3, x-2:x+3] != 0).any() or s.min() < -nsig * sig:
            continue
        w = np.clip(s, 0, None); yy, xx = np.mgrid[-2:3, -2:3]
        out.append((x + (w * xx).sum() / w.sum(), y + (w * yy).sum() / w.sum(), r[y, x]))
    return np.array(out).reshape(-1, 3), wcs, sig


# Project sky positions onto the tangent plane around a reference point.
def tangent(wcs, xy, ra0, dec0):
    ra, dec = wcs.all_pix2world(xy[:, 0], xy[:, 1], 0)
    a, d, a0, d0 = map(np.radians, (ra, dec, ra0, dec0))
    c = np.sin(d0) * np.sin(d) + np.cos(d0) * np.cos(d) * np.cos(a - a0)
    xi = np.cos(d) * np.sin(a - a0) / c; eta = (np.cos(d0) * np.sin(d) - np.sin(d0) * np.cos(d) * np.cos(a - a0)) / c
    return np.degrees(np.c_[xi, eta]) * 3600.0  # arcsec


# Least-squares affine transform taking points p to points q.
def affine(p, q):
    A = np.c_[p, np.ones(len(p))]
    M, *_ = np.linalg.lstsq(A, q, rcond=None)
    return M  # 3x2


# Fit an affine transform robustly by random sampling of three-point sets.
def ransac(p, q, tol, n=500):
    best = None
    for _ in range(n):
        idx = RNG.choice(len(p), 3, replace=False)
        if abs(np.linalg.det(np.c_[p[idx], np.ones(3)])) < 1e-9:
            continue
        M = affine(p[idx], q[idx])
        res = np.hypot(*(np.c_[p, np.ones(len(p))] @ M - q).T)
        inl = res < tol
        if best is None or inl.sum() > best.sum():
            best = inl
    if best is None or best.sum() < 3:
        return None, None
    M = affine(p[best], q[best])
    return M, best


# Register one pair of exposures and report the residuals of the matched stars.
def pair(fa, fb, pix_as):
    A, wa, sa = detect(D + "cutouts/" + fa["file"], ra=fa["center_ra"], dec=fa["center_dec"]); B, wb, sb = detect(D + "cutouts/" + fb["file"], ra=fa["center_ra"], dec=fa["center_dec"])
    ra0, dec0 = fa["center_ra"], fa["center_dec"]
    res = {"a": fa["obs_id"], "b": fb["obs_id"], "target": fa["target"], "detector": fa["detector"], "n_a": len(A), "n_b": len(B)}
    if len(A) < 3 or len(B) < 3:
        res["status"] = "too few stars (<3)"; return res
    pa, pb = tangent(wa, A[:, :2], ra0, dec0), tangent(wb, B[:, :2], ra0, dec0)
    t = cKDTree(pa); d, j = t.query(pb)
    tol = max(3 * np.median(d) if len(d) else 0, 0.5 * pix_as)  # adaptive; WCS pre-registers so d is small
    keep = d < min(tol, 3 * pix_as)
    if keep.sum() < 3:
        res["status"] = f"too few matches ({int(keep.sum())})"; return res
    p, q = pb[keep], pa[j[keep]]
    M, inl = ransac(p, q, tol=0.5 * pix_as)
    if M is None:
        res["status"] = "RANSAC failed"; return res
    resid = np.hypot(*(np.c_[p[inl], np.ones(inl.sum())] @ M - q[inl]).T) / pix_as
    shift = (np.c_[p[inl], np.ones(inl.sum())] @ M - p[inl]).mean(0) / pix_as   # mean offset of b->a beyond the WCS
    # Raw WCS-only offset of the same stars (no fit) for comparison.
    raw = (q[inl] - p[inl]).mean(0) / pix_as
    res.update(status="ok", n_match=int(inl.sum()), rms_px=float(np.sqrt((resid ** 2).mean())),
               offset_px=[float(shift[0]), float(shift[1])], offset_mag_px=float(np.hypot(*shift)),
               raw_wcs_offset_px=[float(raw[0]), float(raw[1])], linear_part=M[:2].round(5).tolist())
    return res


# Run the registration diagnostic over all pairs and write the result.
def main():
    global D
    data, out_dir, check = v1_inputs.parse("Registration diagnostic on the wide cutouts (offline).")
    D = str(data / "targets_d31") + "/"
    bad = v1_inputs.check_cutouts("registration_diagnostic_wide", data / "targets_d31" / "cutouts")
    if bad:
        sys.exit(f"{len(bad)} cutouts differ from the recorded SHA-256, e.g. {bad[0]}")
    L = json.load(open(D + "ledger.json"))["files"]
    rows = []
    for key, g in itertools.groupby(sorted(L, key=lambda f: (f["target"], f["detector"], f["mjd_mid"])), lambda f: (f["target"], f["detector"])):
        g = list(g)
        for a, b in itertools.combinations(g, 2):
            rows.append(pair(a, b, 6.15))
    ok = [r for r in rows if r["status"] == "ok"]
    out = ["REGISTRATION DIAGNOSTIC (existing cutouts, 99 x 99 px, no production change)",
           "method: 5-sigma local-max stars, centroid, WCS tangent-plane KD-tree matching, RANSAC affine; pixel scale 6.15 arcsec assumed",
           f"pairs: {len(rows)}; with a usable fit: {len(ok)}", ""]
    for r in rows:
        if r["status"] != "ok":
            out.append(f"{r['target']} {r['detector']} {r['a']} vs {r['b']}: stars {r['n_a']}/{r['n_b']} -> {r['status']}")
        else:
            out.append(f"{r['target']} {r['detector']} {r['a']} vs {r['b']}: stars {r['n_a']}/{r['n_b']} matched {r['n_match']} rms {r['rms_px']:.3f} px offset {r['offset_mag_px']:.3f} px")
    if ok:
        off = np.array([r["offset_mag_px"] for r in ok]); n = np.array([r["n_match"] for r in ok])
        out += ["", f"offset beyond WCS: median {np.median(off):.3f} px, max {off.max():.3f} px; matched stars per usable pair median {np.median(n):.0f} (min {n.min()})"]
        out.append("CAVEAT: with cutouts this small the fit rests on very few stars; a sub-0.1 px offset is only meaningful when matched >= 5.")
        strong = [r for r in ok if r["n_match"] >= 5]
        out.append(f"pairs with >=5 matched stars: {len(strong)}")
        if strong and max(r["offset_mag_px"] for r in strong) < 0.1:
            out.append("VERDICT: registration not the bias cause (all well-constrained pairs < 0.1 px)")
        elif not strong:
            out.append("VERDICT: INCONCLUSIVE - no pair has >=5 matched stars; registration neither confirmed nor excluded by this data")
        else:
            out.append("VERDICT: offsets >= 0.1 px in some well-constrained pairs; an EXPERIMENTAL registration candidate is warranted (not implemented in this run)")
    else:
        out.append("VERDICT: INCONCLUSIVE - no pair with a usable star-matching fit")
    (out_dir / "REGISTRATION_DIAG_WIDE.txt").write_text("\n".join(out) + "\n")
    log = out_dir / "registration_diag_wide.json"
    with open(log, "w") as fh:
        json.dump(rows, fh, indent=1)
    print("\n".join(out))
    if check:
        sys.exit(v1_inputs.compare_with_stored("registration_diagnostic_wide", "registration_diag_wide", log))


if __name__ == "__main__":
    main()
