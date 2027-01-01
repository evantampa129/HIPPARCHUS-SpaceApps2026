"""EXPERIMENTAL, SYNTHETIC: simulation and fitting engine of the B5 / B6 harness (M0 stays BLOCKED).

Pipeline stage: CHALLENGE (synthetic simulation and fitting for the M0 floor study).
Inputs : a seeded random generator and scenario parameters; nothing is read from files or the network.
Outputs: synthetic replicate fits (B2, B5, B6 statistics) for the harness.

Everything here is synthetic. The generator draws exposures of stable stars with a wavelength that is a known function of the
detector row (the real D1 relation: lam falls by 0.39 um over 2040 px, residual 0.77 nm), formal errors, a true floor, an
optional spectral slope per star, an optional position gradient and optional heavy tails, and the fitters apply the exposure-level
REML of the fit-only study (one free level per star x wavelength bin). Nothing reads a file or the network.

Analyses per replicate: B2 (one floor), B5 (floor split at a pre-registered wavelength, REML likelihood ratio against B2: the
mean model is identical so the REML likelihoods are comparable) and B6 (position gradient in the mean on top of B2's variance, Wald
test from the GLS covariance, because REML likelihoods with different fixed effects are not comparable).
"""

from __future__ import annotations

import numpy as np
from scipy import optimize

from hipparchus import m0_identifiability_theory as T

C_SCALE = 1e-3  # floors are optimised as c / C_SCALE, c = f^2
C_MAX = 0.04  # f <= 0.2, the search range of the fit-only study
TRUTH_KEYS = {"f", "f_blue", "f_red", "split_um", "step_axis", "tau", "g_y", "g_x", "sed_mean", "sed_sigma", "k_true", "t_df",
              "e_median", "e_logsd", "lambda_resid_um"}
DEFAULT_TRUTH = {"f": 0.015, "step_axis": None, "tau": 0.0, "g_y": 0.0, "g_x": 0.0, "sed_mean": 0.0, "sed_sigma": 0.0,
                 "k_true": 1.0, "t_df": None, "e_median": 0.01, "e_logsd": 0.3, "lambda_resid_um": 0.00077}


CURVATURE_UM_PER_PX2 = 2.3e-8  # reproduces the stored corr(lam, Y) = -0.998 for uniform Y on 0..2040 (a quadratic wavelength solution)


def make_design(cfg: dict, rng: np.random.Generator, resid_um: float = 0.00077, e_median: float = 0.01, e_logsd: float = 0.3) -> dict:
    """Exposures of the stars of cfg: {'exposures_per_star': [...], 'lambda_range_per_star': [[lo, hi], ...]} (stored fit-only
    numbers or a hypothetical design). lam = 1.12 + a Y + delta with the D1 slope a and a residual delta, X uniform on the array."""
    n_per, rngs = cfg["exposures_per_star"], cfg["lambda_range_per_star"]
    star, lam, x, y = [], [], [], []
    for s, (n, (lo, hi)) in enumerate(zip(n_per, rngs)):
        lam0 = rng.uniform(lo, hi, n)
        yy = (lam0 - 1.12) / T.LAMBDA_PER_Y
        star += [f"s{s:02d}"] * n
        y += list(yy)
        x += list(rng.uniform(7.0, 2009.0, n))
        lam += list(1.12 + T.LAMBDA_PER_Y * yy + CURVATURE_UM_PER_PX2 * (yy - 1020.0) ** 2 + rng.normal(0.0, resid_um, n))
    star = np.array(star)
    e = e_median * np.exp(e_logsd * rng.standard_normal(len(star)))
    return {"star": star, "lam": np.array(lam), "x": np.array(x), "y": np.array(y), "e_rel": e}


def simulate_y(design: dict, truth: dict, rng: np.random.Generator) -> np.ndarray:
    """Fractional flux residual of every exposure (group levels are free in the analysis and need not be simulated)."""
    t = {**DEFAULT_TRUTH, **truth}
    stars = sorted(set(design["star"].tolist()))
    idx = np.array([stars.index(s) for s in design["star"]])
    lam, yv = design["lam"], design["y"]
    f_const = t["f"]
    if t.get("step_axis") == "lambda":
        f = np.where(lam < t["split_um"], t["f_blue"], t["f_red"])
    elif t.get("step_axis") == "y":
        # The same step written on the detector row that agrees best with the wavelength step (fewest discordant exposures).
        ys = T.step_equivalence(lam, yv, t["split_um"])["equivalent_Y_split"]
        f = np.where(yv > ys, t["f_blue"], t["f_red"]) if ys is not None else np.full(len(lam), t["f_red"])
    else:
        f = np.full(len(lam), f_const)
    if t["tau"] > 0:
        f = f * np.exp(t["tau"] * rng.standard_normal(len(stars)))[idx]
    slopes = t["sed_mean"] + t["sed_sigma"] * rng.standard_normal(len(stars))
    mean = slopes[idx] * (lam - 1.0) + t["g_y"] * (yv - 1020.0) / 1000.0 + t["g_x"] * (design["x"] - 1020.0) / 1000.0
    sd = np.sqrt(t["k_true"] ** 2 * design["e_rel"] ** 2 + f ** 2)
    z = rng.standard_normal(len(lam)) if not t["t_df"] else rng.standard_t(t["t_df"], len(lam)) * np.sqrt((t["t_df"] - 2) / t["t_df"])
    return mean + sd * z


class Fitter:
    """Exposure-level REML for one design (the group structure and the weights' ingredients are computed once)."""

    # Sets up the grouped design and the error terms shared by all the fits of one simulated data set.
    def __init__(self, design: dict, bin_um: float = 0.0225, split_um: float = 0.85, terms=("y_lin", "x_lin")):
        self.d = design
        self.lam = design["lam"]
        self.e2 = design["e_rel"] ** 2
        self.grp = T.group_index(design["star"], self.lam, bin_um)
        self.ng = int(self.grp.max() + 1)
        self.blue = self.lam < split_um
        cols = {"y_lin": (design["y"] - 1020.0) / 1000.0, "x_lin": (design["x"] - 1020.0) / 1000.0}
        self.terms = list(terms)
        self.Z = np.column_stack([cols[t] for t in terms]) if terms else None

    # Restricted log-likelihood of the data for a diagonal variance.
    def ll(self, y, v, Z=None):
        w = 1.0 / v
        g, ng = self.grp, self.ng
        W = np.bincount(g, weights=w, minlength=ng)
        yt = y - (np.bincount(g, weights=w * y, minlength=ng) / W)[g]
        base = np.log(v).sum() + np.log(W).sum()
        if Z is None:
            return -0.5 * (base + (w * yt * yt).sum()), None, None
        Zt = np.column_stack([Z[:, j] - (np.bincount(g, weights=w * Z[:, j], minlength=ng) / W)[g] for j in range(Z.shape[1])])
        A = Zt.T @ (w[:, None] * Zt)
        b = Zt.T @ (w * yt)
        gam = np.linalg.solve(A, b)
        rss = (w * yt * yt).sum() - b @ gam
        return -0.5 * (base + np.linalg.slogdet(A)[1] + rss), gam, np.linalg.inv(A)

    # Negative log-likelihood and its gradient for a variance model.
    def _nll_grad(self, y, make_v, dv_of, x):
        # We use the exact gradient of the REML objective for a diagonal variance (envelope theorem for the profiled levels):
        # d(-ll)/d v_i = (w_i - w_i^2 / W_g - w_i^2 yt_i^2) / 2.
        v = make_v(x)
        w = 1.0 / v
        g, ng = self.grp, self.ng
        W = np.bincount(g, weights=w, minlength=ng)
        yt = y - (np.bincount(g, weights=w * y, minlength=ng) / W)[g]
        nll = 0.5 * (np.log(v).sum() + np.log(W).sum() + (w * yt * yt).sum())
        gv = 0.5 * (w - w * w / W[g] - w * w * yt * yt)
        return nll, dv_of(x) @ gv

    # Minimises the negative log-likelihood from several starting points and keeps the best.
    def _fit(self, make_v, dv_of, y, starts, bounds):
        best = None
        for x0 in starts:
            r = optimize.minimize(lambda x: self._nll_grad(y, make_v, dv_of, x), x0, jac=True, method="L-BFGS-B", bounds=bounds,
                                  options={"maxiter": 100, "ftol": 1e-10, "gtol": 1e-7})
            if best is None or r.fun < best.fun:
                best = r
        return best

    # Fit of model B2: one extra variance term, with or without a free error scale.
    def fit_b2(self, y, k_free=False):
        one = np.ones(len(self.e2))
        if k_free:
            mk = lambda x: x[1] ** 2 * self.e2 + x[0] * C_SCALE
            dv = lambda x: np.vstack([one * C_SCALE, 2 * x[1] * self.e2])
            r = self._fit(mk, dv, y, [[0.1, 1.0], [2.0, 0.7]], [(0, C_MAX / C_SCALE), (0.2, 3.0)])
            return {"ll": -r.fun, "c": [float(r.x[0] * C_SCALE)], "k": float(r.x[1]), "ok": bool(r.success)}
        mk = lambda x: self.e2 + x[0] * C_SCALE
        dv = lambda x: (one * C_SCALE)[None, :]
        r = self._fit(mk, dv, y, [[0.3], [3.0]], [(0, C_MAX / C_SCALE)])
        return {"ll": -r.fun, "c": [float(r.x[0] * C_SCALE)], "k": 1.0, "ok": bool(r.success)}

    # Fit of model B5: separate extra variance for the blue and red parts.
    def fit_b5(self, y, k_free=False, b2=None):
        b2 = b2 or self.fit_b2(y, k_free)
        c0 = b2["c"][0] / C_SCALE
        starts = [[c0, c0], [0.4 * c0 + 0.02, 1.6 * c0 + 0.02]]
        bl, rd = self.blue.astype(float) * C_SCALE, (~self.blue).astype(float) * C_SCALE
        if k_free:
            mk = lambda x: x[2] ** 2 * self.e2 + np.where(self.blue, x[0], x[1]) * C_SCALE
            dv = lambda x: np.vstack([bl, rd, 2 * x[2] * self.e2])
            r = self._fit(mk, dv, y, [s + [b2["k"]] for s in starts], [(0, C_MAX / C_SCALE)] * 2 + [(0.2, 3.0)])
        else:
            mk = lambda x: self.e2 + np.where(self.blue, x[0], x[1]) * C_SCALE
            dv = lambda x: np.vstack([bl, rd])
            r = self._fit(mk, dv, y, starts, [(0, C_MAX / C_SCALE)] * 2)
        return {"ll": -r.fun, "c_blue": float(r.x[0] * C_SCALE), "c_red": float(r.x[1] * C_SCALE), "ok": bool(r.success),
                "n_blue": int(self.blue.sum())}

    # Fit of model B6: one extra variance parameter found on a grid and then refined.
    def fit_b6(self, y, k_free=False, b2=None):
        b2 = b2 or self.fit_b2(y, k_free)
        k2 = b2["k"] ** 2
        mk = lambda x: k2 * self.e2 + x * C_SCALE
        # One variance parameter: coarse grid (the objective can be flat or have its optimum at the boundary), then a bounded refinement.
        grid = np.array([0.0, 0.3, 1.0, 2.5, 6.0, 15.0, 40.0])
        vals = [self.ll(y, mk(c), self.Z)[0] for c in grid]
        j = int(np.argmax(vals))
        lo, hi = grid[max(j - 1, 0)], grid[min(j + 1, len(grid) - 1)]
        r = optimize.minimize_scalar(lambda c: -self.ll(y, mk(c), self.Z)[0], bounds=(lo, hi), method="bounded", options={"xatol": 1e-3})
        c = float(r.x) if -r.fun >= max(vals) else float(grid[j])
        llv, gam, cov = self.ll(y, mk(c), self.Z)
        wald = float(gam @ np.linalg.solve(cov, gam))
        return {"ll": llv, "gamma": [float(g) for g in gam], "se": [float(np.sqrt(q)) for q in np.diag(cov)], "wald": wald,
                "df": len(gam), "ok": True, "c": c * C_SCALE}


def replicate(cfg: dict, truth: dict, seed_seq, *, split_um: float, terms, bin_um: float, k_free: bool, redraw_design: bool,
              fixed_design: dict | None = None) -> dict:
    """One synthetic world and the three analyses. Deterministic given seed_seq."""
    rng = np.random.default_rng(seed_seq)
    t = {**DEFAULT_TRUTH, **truth}
    d = fixed_design if (fixed_design is not None and not redraw_design) else make_design(
        cfg, rng, resid_um=t["lambda_resid_um"], e_median=t["e_median"], e_logsd=t["e_logsd"])
    y = simulate_y(d, truth, rng)
    F = Fitter(d, bin_um, split_um, terms)
    b2 = F.fit_b2(y, k_free)
    b5 = F.fit_b5(y, k_free, b2)
    b6 = F.fit_b6(y, k_free, b2)
    return {"lrt_b5": float(max(2.0 * (b5["ll"] - b2["ll"]), 0.0)), "c_blue": b5["c_blue"], "c_red": b5["c_red"], "c_b2": b2["c"][0],
            "k_b2": b2["k"], "n_blue": b5["n_blue"], "gamma": b6["gamma"], "se": b6["se"], "wald_b6": b6["wald"], "df_b6": b6["df"],
            "ok": bool(b2["ok"] and b5["ok"] and b6["ok"]), "b5_lt_b2_ll": bool(b5["ll"] < b2["ll"] - 1e-6)}
