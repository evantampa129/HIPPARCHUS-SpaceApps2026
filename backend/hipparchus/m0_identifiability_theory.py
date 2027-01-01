"""EXPERIMENTAL, SYNTHETIC: structural and practical identifiability of the SPHEREx calibration-floor model (M0 stays BLOCKED).

Pipeline stage: CHALLENGE (structural identifiability of the M0 floor model).
Inputs : a declared model class and a synthetic design.
Outputs: analytic and numerical identifiability statements; M0 stays BLOCKED.

Model class (exposure level, the one of backend/scripts/m0_redesign_fit_only.py). For exposure i of star s, in fractional flux units,

    y_i = mu_{g(i)} + s_s (lam_i - lam_ref) + gY (Y_i - Y_ref)/1000 + gX (X_i - X_ref)/1000 + noise_i,
    Var(noise_i) = k^2 e_i^2 + f(i)^2,

where g(i) is the (star, wavelength bin) group (one free level per group: the pair rule only compares exposures of one star
whose wavelengths agree, so the spectrum of the star is free at the bin scale), e_i the formal fractional error, f(i) the floor.
B5 lets f jump at a wavelength, B6 adds the position gradient (gY, gX) to the mean.

What we establish here, with exact linear algebra (no optimiser involved):

  1. STRUCTURAL (noise-free, infinite data) identifiability = rank of the Jacobian of the moment map theta -> (mean, variance).
     For the mean part this is the rank of the weighted design after the group levels are removed; for the variance part it is
     the rank of the matrix of variance derivatives after the REML projection that removes the levels.
  2. PRACTICAL identifiability = the Fisher information of the actual design: singular-value spectrum, condition number,
     parameter correlations, variance inflation factors, Cramer-Rao standard errors, null and near-null directions.
  3. MISSPECIFICATION: the bias of the mean-gradient estimate when the true spectrum has a within-bin slope that the model
     does not contain (the pseudo-true value), which is exactly the sandwich-free linear-algebra bias.

Everything is deterministic and uses numpy only. Nothing here touches real calibration data: the design is built from numbers
the caller supplies. A clean diagnostic says that the algebra is right on a design we built, never that the real stars are
identifiable.
"""

from __future__ import annotations

import numpy as np

LAMBDA_PER_Y = -0.39 / 2040.0  # um per detector pixel along the dispersion axis, from the stored fit-only summary (D1, 0.73-1.12 um)


def group_index(star: np.ndarray, lam: np.ndarray, bin_um: float) -> np.ndarray:
    """Group id of every exposure: one group per (star, wavelength bin of width bin_um). Deterministic, order independent."""
    star = np.asarray(star)
    b = np.floor(np.asarray(lam, float) / bin_um).astype(np.int64)
    keys = {}
    out = np.empty(len(b), dtype=np.int64)
    for i, key in enumerate(zip(star.tolist(), b.tolist())):
        out[i] = keys.setdefault(key, len(keys))
    return out


# Remove the weighted group mean from each column of a design matrix.
def _centre_by_group(A: np.ndarray, grp: np.ndarray, w: np.ndarray) -> np.ndarray:
    # We remove the weighted group mean from every column: this is the projection that profiles the free levels out.
    A = np.asarray(A, float)
    ng = grp.max() + 1
    W = np.bincount(grp, weights=w, minlength=ng)
    out = A.copy()
    for j in range(A.shape[1] if A.ndim == 2 else 1):
        col = A[:, j] if A.ndim == 2 else A
        m = np.bincount(grp, weights=w * col, minlength=ng) / W
        if A.ndim == 2:
            out[:, j] = col - m[grp]
        else:
            out = col - m[grp]
    return out


def information_report(I: np.ndarray, names: list[str], *, rank_tol: float | None = None, cond_limit: float = 1e8) -> dict:
    """Singular spectrum, rank, condition number, correlations, VIFs, CRLB and null directions of an information matrix.

    The matrix is first scaled to unit diagonal, so the numbers do not depend on the units of a parameter. A parameter
    whose information is zero (a derivative that is identically zero) is reported as NOT_IDENTIFIABLE and removed from the
    scaled analysis instead of dividing by zero."""
    I = np.asarray(I, float)
    p = I.shape[0]
    d = np.diag(I).copy()
    dead = [names[i] for i in range(p) if not d[i] > 0]
    live = [i for i in range(p) if d[i] > 0]
    out = {"names": list(names), "dead_parameters": dead, "n_parameters": p}
    if not live:
        out.update(rank=0, identifiable=False)
        return out
    s = np.sqrt(d[live])
    C = I[np.ix_(live, live)] / np.outer(s, s)
    ev, V = np.linalg.eigh(C)
    ev = ev[::-1]
    V = V[:, ::-1]
    tol = rank_tol if rank_tol is not None else len(live) * np.finfo(float).eps * max(ev[0], 1.0) * 1e3
    rank = int(np.sum(ev > tol))
    pos = np.clip(ev, 0, None)
    cond = float(np.sqrt(ev[0] / ev[-1])) if ev[-1] > tol else float("inf")
    Cinv = np.linalg.pinv(C, rcond=tol / max(ev[0], 1e-300))
    dd = np.sqrt(np.clip(np.diag(Cinv), 1e-300, None))
    corr = Cinv / np.outer(dd, dd)  # correlation of the estimators (Cramer-Rao), not of the information
    vif = np.diag(Cinv) if rank == len(live) else [float("inf")] * len(live)
    lnames = [names[i] for i in live]
    null = []
    for k in range(len(live)):
        if ev[k] <= max(tol, ev[0] * 1.0 / cond_limit ** 2):
            v = V[:, k]
            null.append({"eigenvalue_scaled": float(ev[k]), "loadings": {lnames[j]: float(v[j]) for j in range(len(live)) if abs(v[j]) > 0.1}})
    se = np.sqrt(np.diag(Cinv)) / s if rank == len(live) else [float("inf")] * len(live)
    out.update({
        "singular_values_scaled": [float(np.sqrt(x)) for x in pos],
        "rank": rank, "full_rank": rank == len(live) and not dead,
        "condition_number_scaled": cond,
        "cond_limit": cond_limit,
        "vif": {lnames[j]: float(vif[j]) for j in range(len(live))},
        "crlb_se": {lnames[j]: float(se[j]) for j in range(len(live))},
        "estimator_correlation": {f"{lnames[a]}|{lnames[b]}": float(corr[a, b]) for a in range(len(live)) for b in range(a + 1, len(live))},
        "null_or_near_null_directions": null,
        "identifiable": bool(rank == len(live) and not dead and cond < cond_limit),
    })
    return out


def mean_information(X_levels_grp: np.ndarray, Z: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Information of the mean parameters Z (columns) after profiling one free level per group: Z~' W Z~."""
    w = 1.0 / v
    Zc = _centre_by_group(Z, X_levels_grp, w)
    return Zc.T @ (w[:, None] * Zc)


def reml_variance_information(grp: np.ndarray, dv: np.ndarray, v: np.ndarray, Z: np.ndarray | None = None) -> np.ndarray:
    """REML Fisher information I_jk = 1/2 tr(P D_j P D_k) of the variance parameters (rows of dv = d v_i / d theta_j), with the
    group levels (and the optional mean columns Z) as fixed effects. P = W - W X (X'WX)^-1 X'W."""
    n = len(v)
    w = 1.0 / v
    ng = int(grp.max()) + 1
    X = np.zeros((n, ng))
    X[np.arange(n), grp] = 1.0
    if Z is not None and np.size(Z):
        X = np.hstack([X, np.asarray(Z, float).reshape(n, -1)])
    WX = w[:, None] * X
    M = X.T @ WX
    P = np.diag(w) - WX @ np.linalg.pinv(M, hermitian=True) @ WX.T
    PP = P * P
    dv = np.asarray(dv, float)
    return 0.5 * dv @ PP @ dv.T


def variance_model(e_rel: np.ndarray, lam: np.ndarray, *, model: str, split_um: float | None, k2: float, floors) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Variance v_i and derivatives dv/dtheta for theta = (k2, c ...), c = f^2 (variance space keeps the derivative finite at f = 0).
    'B2': one c. 'B5': c_blue, c_red split at split_um."""
    e2 = np.asarray(e_rel, float) ** 2
    lam = np.asarray(lam, float)
    if model == "B2":
        c = float(floors[0])
        v = k2 * e2 + c
        dv = np.vstack([e2, np.ones_like(e2)])
        return v, dv, ["k2", "c"]
    if model == "B5":
        blue = lam < float(split_um)
        cb, cr = float(floors[0]), float(floors[1])
        v = k2 * e2 + np.where(blue, cb, cr)
        dv = np.vstack([e2, blue.astype(float), (~blue).astype(float)])
        return v, dv, ["k2", "c_blue", "c_red"]
    raise ValueError("model must be 'B2' or 'B5'")


def practical_identifiability(design: dict, *, model: str, split_um: float | None = None, k2: float = 1.0, floors=(4e-4,),
                              fix_k: bool = False, gradient_terms=(), bin_um: float = 0.0225, cond_limit: float = 1e8) -> dict:
    """Information-based report for a design {'star','lam','x','y','e_rel'}: variance part (REML) and mean part (gradient terms).
    fix_k drops k2 from the variance parameters (the B2 / B5 of the fit-only study have k = 1)."""
    lam = np.asarray(design["lam"], float)
    grp = group_index(design["star"], lam, bin_um)
    v, dv, names = variance_model(design["e_rel"], lam, model=model, split_um=split_um, k2=k2, floors=floors)
    if fix_k:
        dv, names = dv[1:], names[1:]
    cols = []
    for t in gradient_terms:
        if t == "y_lin":
            cols.append((np.asarray(design["y"], float) - 1020.0) / 1000.0)
        elif t == "x_lin":
            cols.append((np.asarray(design["x"], float) - 1020.0) / 1000.0)
        else:
            raise ValueError(f"unknown gradient term {t!r}")
    Z = np.column_stack(cols) if cols else None
    out = {"model": model, "n_exposures": len(lam), "n_groups": int(grp.max() + 1),
           "n_groups_with_2plus": int(np.sum(np.bincount(grp) >= 2))}
    out["variance"] = information_report(reml_variance_information(grp, dv, v, Z), names, cond_limit=cond_limit)
    if Z is not None:
        out["mean"] = information_report(mean_information(grp, Z, v), list(gradient_terms), cond_limit=cond_limit)
    return out


def misspecification_bias(design: dict, *, sed_slopes_per_um: dict, v: np.ndarray | None = None, bin_um: float = 0.0225,
                          terms=("y_lin",), common_slope_prior: bool = False) -> dict:
    """Pseudo-true value of the position-gradient estimate when the truth has a within-bin spectral slope s_star but the fitted
    model has none. By linear algebra, beta* = (Z~'WZ~)^-1 Z~'W t~ with t = s_star (lam - lam_ref) the omitted mean term and ~ the
    removal of group means. Reported in fractional units per 1000 px; zero gradient is true, so the number IS the bias.
    The decomposition of the bias into 'slope x dlam/dY' is exact when lam is an exact linear function of Y inside a group."""
    lam = np.asarray(design["lam"], float)
    grp = group_index(design["star"], lam, bin_um)
    vv = np.asarray(design["e_rel"], float) ** 2 + 4e-4 if v is None else np.asarray(v, float)
    w = 1.0 / vv
    cols = [(np.asarray(design["y"], float) - 1020.0) / 1000.0 if t == "y_lin" else (np.asarray(design["x"], float) - 1020.0) / 1000.0
            for t in terms]
    Z = _centre_by_group(np.column_stack(cols), grp, w)
    s = np.array([sed_slopes_per_um[st] for st in design["star"]], float)
    t = _centre_by_group(s * (lam - 1.0), grp, w)
    A = Z.T @ (w[:, None] * Z)
    beta = np.linalg.solve(A, Z.T @ (w * t))
    se = np.sqrt(np.diag(np.linalg.inv(A)))
    return {"terms": list(terms), "bias_per_1000px": [float(b) for b in beta], "se_per_1000px": [float(x) for x in se],
            "bias_in_se": [float(b / x) for b, x in zip(beta, se)],
            "mean_slope_times_dlam_per_1000px": float(np.mean(s) * LAMBDA_PER_Y * 1000.0)}


def spectral_slope_alias_rank(design: dict, *, bin_um: float = 0.0225, exact_linear: bool = False) -> dict:
    """Structural counterexample 1. The model with a position gradient gY AND a free spectral slope per star has the mean columns
    [Y~, lam~ * 1{star = s} (one per star)] (~ = group-centred). If lam is an EXACT linear function of Y the first column is a
    linear combination of the others: rank deficient by one, gY is not identifiable at all, however many exposures there are.
    With the real, slightly non-linear lam(X, Y) the deficiency becomes near-degeneracy; both are measured here."""
    lam = np.asarray(design["lam"], float)
    y = np.asarray(design["y"], float)
    if exact_linear:
        lam = 1.12 + LAMBDA_PER_Y * (y - 0.0)
    stars = sorted(set(design["star"]))
    grp = group_index(design["star"], lam, bin_um)
    w = np.ones(len(lam))
    cols = [(y - 1020.0) / 1000.0] + [np.where(np.asarray(design["star"]) == s, lam - 1.0, 0.0) for s in stars]
    Zc = _centre_by_group(np.column_stack(cols), grp, w)
    sv = np.linalg.svd(Zc / np.linalg.norm(Zc, axis=0), compute_uv=False)
    tol = Zc.shape[0] * np.finfo(float).eps * sv[0]
    return {"exact_linear_lambda": exact_linear, "n_columns": int(Zc.shape[1]), "rank": int(np.sum(sv > tol)),
            "smallest_scaled_singular_value": float(sv[-1]), "condition_number_scaled": float(sv[0] / sv[-1]) if sv[-1] > 0 else float("inf")}


def step_equivalence(lam: np.ndarray, y: np.ndarray, split_um: float) -> dict:
    """Structural counterexample 2. A floor step at wavelength split_um and a floor step at the detector row Y_s with the same
    blue/red membership for all but a few exposures are one hypothesis: B5 cannot be told from 'a floor that depends on Y'.
    We take Y_s as the row that minimises the number of discordant exposures and count them."""
    lam, y = np.asarray(lam, float), np.asarray(y, float)
    blue = lam < split_um
    order = np.argsort(y)
    ys = y[order]
    b = blue[order]
    # blue is the large-Y side (lam falls with Y): for a threshold between ys[j-1] and ys[j], discordant = blue below + red above
    best = (len(y), None)
    for j in range(len(y) + 1):
        disc = int(np.sum(b[:j]) + np.sum(~b[j:]))  # below the threshold should be red, above blue
        if disc < best[0]:
            best = (disc, None if j == 0 or j == len(y) else float(0.5 * (ys[j - 1] + ys[j])))
    return {"n": len(y), "n_blue": int(blue.sum()), "min_discordant_exposures": int(best[0]), "equivalent_Y_split": best[1],
            "discordant_fraction": best[0] / len(y)}


def flat_likelihood_demo(design: dict, *, seed: int = 0, bin_um: float = 0.0225) -> dict:
    """Structural counterexample 3: convergence is not identifiability. On noise-free data from (gY = 0, slopes = 0) with lam an exact
    linear function of Y, the objective is exactly flat along (gY, s_star) = (a t, -t / ... ) so an optimiser started from different
    points stops at different parameters with the identical, minimal objective and a vanishing gradient: every run 'converges'."""
    rng = np.random.default_rng(seed)
    y = np.asarray(design["y"], float)
    lam = 1.12 + LAMBDA_PER_Y * y
    stars = sorted(set(design["star"]))
    grp = group_index(design["star"], lam, bin_um)
    w = np.ones(len(lam))
    cols = [(y - 1020.0) / 1000.0] + [np.where(np.asarray(design["star"]) == s, lam - 1.0, 0.0) for s in stars]
    Zc = _centre_by_group(np.column_stack(cols), grp, w)
    target = np.zeros(len(y))  # noise-free data of the null truth, group levels already removed
    runs = []
    for _ in range(5):
        th = rng.normal(0.0, 1.0, Zc.shape[1])
        # We do exact least squares by minimum-norm step from a random start: this is what a converged optimiser reaches.
        th = th - np.linalg.pinv(Zc) @ (Zc @ th - target)
        runs.append({"gY": float(th[0]), "slope_star0": float(th[1]), "objective": float(np.sum((Zc @ th - target) ** 2)),
                     "gradient_norm": float(np.linalg.norm(Zc.T @ (Zc @ th - target)))})
    return {"runs": runs, "gY_spread": float(np.ptp([r["gY"] for r in runs])), "objective_spread": float(np.ptp([r["objective"] for r in runs]))}
