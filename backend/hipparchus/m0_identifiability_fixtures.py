"""SYNTHETIC design-matrix fixtures with KNOWN identifiability properties (M0 preparation; no real data anywhere).

Pipeline stage: VERIFY (test fixtures for the identifiability diagnostics).
Inputs : a seed and a fixture name.
Outputs: a design matrix, its column names and the analytic truth the diagnostics must reproduce.

Every constructor returns (X, names, truth) where ``truth`` holds the analytic value(s) the diagnostics must reproduce.
Deterministic: a seeded numpy Generator, nothing else.
"""

from __future__ import annotations

import numpy as np


# Random n-by-k matrix with orthonormal columns, reproducible from the seed.
def _orthonormal(n: int, k: int, seed: int) -> np.ndarray:
    A = np.random.default_rng(seed).standard_normal((n, k))
    Q, _ = np.linalg.qr(A)
    return Q[:, :k]


def orthogonal_design(n: int = 60, p: int = 4, seed: int = 0, scales=None):
    """p exactly orthogonal columns with chosen column norms. Scaled condition number is exactly 1, all VIF are 1 on
    centred columns only if the columns are also centred, so the columns here are made orthogonal to the constant vector."""
    ones = np.ones(n) / np.sqrt(n)
    Q = _orthonormal(n, p + 1, seed)
    Q = Q - np.outer(ones, ones @ Q)  # remove the mean of every column (centred and still mutually orthogonal up to rank)
    Q, _ = np.linalg.qr(Q)
    Q = Q[:, :p]
    Q = Q - np.outer(ones, ones @ Q)
    # Re-orthogonalise exactly after centring (Gram-Schmidt on centred vectors keeps them centred).
    out = []
    for j in range(p):
        v = Q[:, j].copy()
        for u in out:
            v -= (u @ v) * u
        out.append(v / np.linalg.norm(v))
    Q = np.column_stack(out)
    scales = np.ones(p) if scales is None else np.asarray(scales, float)
    return Q * scales, [f"t{j}" for j in range(p)], {"condition_number": 1.0, "vif": 1.0}


def exactly_collinear_design(n: int = 60, seed: int = 1):
    """Columns a, b and c = 2a - 3b (exact). Rank 2 of 3, one null direction proportional to (2, -3, -1) in raw units."""
    Q = _orthonormal(n, 2, seed)
    a, b = Q[:, 0] * 3.0, Q[:, 1] * 0.5
    c = 2 * a - 3 * b
    X = np.column_stack([a, b, c])
    return X, ["a", "b", "c"], {"rank": 2, "null_raw": np.array([2.0, -3.0, -1.0]) / np.sqrt(14.0)}


def nearly_collinear_pair(n: int = 80, angle: float = 1e-2, seed: int = 2):
    """Two unit columns at a controlled angle: x1 = u1, x2 = cos(angle) u1 + sin(angle) u2 (u1, u2 orthonormal).

    The singular values are exactly sqrt(1 + cos a) and sqrt(1 - cos a), the condition number is
    sqrt((1 + cos a) / (1 - cos a)) = cot(a / 2). Columns are not centred, so the 'cosine' is the uncentred one."""
    Q = _orthonormal(n, 2, seed)
    x1 = Q[:, 0]
    x2 = np.cos(angle) * Q[:, 0] + np.sin(angle) * Q[:, 1]
    cond = float(np.sqrt((1 + np.cos(angle)) / (1 - np.cos(angle))))
    return np.column_stack([x1, x2]), ["x1", "x2"], {"condition_number": cond, "cosine": float(np.cos(angle))}


def correlated_pair_centred(n: int = 200, rho: float = 0.95, seed: int = 3):
    """Two centred columns whose sample correlation is EXACTLY rho (the noise is orthogonalised against the first column).
    VIF of each is exactly 1 / (1 - rho^2); the partial correlation equals the Pearson one for two columns."""
    rng = np.random.default_rng(seed)
    y = rng.standard_normal(n)
    y -= y.mean()
    y /= np.linalg.norm(y)
    e = rng.standard_normal(n)
    e -= e.mean()
    e -= (y @ e) * y
    e /= np.linalg.norm(e)
    z = rho * y + np.sqrt(1 - rho ** 2) * e
    return np.column_stack([y, z]), ["y", "z"], {"rho": rho, "vif": 1.0 / (1.0 - rho ** 2)}


def wavelength_position_confound(n: int = 300, rho: float = -0.998, seed: int = 4, include_x: bool = True):
    """SYNTHETIC mimic of the project's known problem: wavelength is almost a linear function of the detector Y row
    (the fit-only study measured corr(lambda, Y) = -0.998 on its stars; we only reuse that number as a construction
    target, we use none of the data). Columns: intercept, lam, y, [x], lam^2 centred, y^2 centred.

    lam is built with sample correlation exactly ``rho`` to y; x is built orthogonal to both. The pair (lam, y) is the
    confused one; (x, anything) is not."""
    rng = np.random.default_rng(seed)

    # Centre a vector and scale it to unit standard deviation.
    def std(v):
        v = v - v.mean()
        return v / np.linalg.norm(v) * np.sqrt(len(v))

    y = std(rng.uniform(0, 1, n))
    e = rng.standard_normal(n)
    e = e - e.mean()
    e = e - (e @ y) / (y @ y) * y
    e = std(e)
    lam_z = rho * y + np.sqrt(1 - rho ** 2) * e  # unit sample variance, corr(lam_z, y) = rho exactly
    lam = 0.75 + 0.1 * lam_z  # um; the offset/scale are cosmetic (the diagnostics are scale invariant)
    ypix = 1024.0 + 400.0 * y
    cols = [np.ones(n), lam, ypix]
    names = ["const", "lam", "y_px"]
    if include_x:
        x = rng.standard_normal(n)
        x = x - x.mean()
        for v in (y, lam_z):
            x = x - (x @ v) / (v @ v) * v
        cols.append(1024.0 + 300.0 * std(x))
        names.append("x_px")
    lam_c = lam - lam.mean()
    cols.append(lam_c ** 2)
    names.append("lam_sq")
    ycs = ypix - ypix.mean()
    cols.append(ycs ** 2)
    names.append("y_sq")
    return np.column_stack(cols), names, {"rho_lam_y": rho, "confused_pair": ("lam", "y_px")}
