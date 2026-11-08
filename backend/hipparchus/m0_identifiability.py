"""EXPERIMENTAL, SYNTHETIC-TESTED: identifiability diagnostics for a calibration design matrix (M0 preparation).

Pipeline stage: VERIFY (identifiability of calibration terms before any fit).
Inputs : a design matrix X and its column names.
Outputs: column scalings, condition number, numerical rank, VIFs and a verdict per term.

Given a design matrix X (rows = observations, columns = candidate terms such as wavelength terms and detector-position
terms) this module reports how well the terms can be told apart:

  * column norms and the unit-norm scaling used everywhere below (so the answer does not depend on the units of a column),
  * singular values and the condition number of the scaled matrix,
  * the numerical rank at a stated tolerance,
  * variance-inflation factors (VIF) on mean-centred columns,
  * pairwise and partial correlations,
  * the null-space / near-collinearity directions (right singular vectors, mapped back to the original columns),
  * a "confusion" report: which pairs of terms cannot be separated at a stated tolerance.

Pure numpy, deterministic (no random numbers; the sign of every singular vector is fixed by a convention).

What this module is NOT: it does not touch any real calibration data and it changes no M0 criterion, threshold or status.
M0 stays BLOCKED. A clean diagnostic on a synthetic design says nothing about the real calibration stars; it only says
that the diagnostic code returns the analytic answer on matrices whose properties we built ourselves.
"""

from __future__ import annotations

import numpy as np

DEFAULT_RANK_TOL = None  # None -> max(n, p) * eps * s_max, the numpy convention
DEFAULT_COND_LIMIT = 30.0  # a pair (or group) whose scaled condition number exceeds this is called "confused"
DEFAULT_LOADING_CUT = 0.2  # |loading| above this (in unit-norm coordinates) is listed for a near-null direction


# Checks that the design matrix is a 2-D array with enough columns and returns it with its names.
def _validate(X, names) -> tuple[np.ndarray, list[str]]:
    X = np.asarray(X, float)
    if X.ndim != 2:
        raise ValueError("design matrix must be 2-D")
    n, p = X.shape
    if p < 2:
        raise ValueError("need at least 2 columns to diagnose confusion between terms")
    if n < p:
        raise ValueError(f"fewer rows ({n}) than columns ({p}): the design is rank deficient by construction")
    if not np.all(np.isfinite(X)):
        raise ValueError("design matrix contains NaN or inf")
    names = [f"c{i}" for i in range(p)] if names is None else [str(s) for s in names]
    if len(names) != p:
        raise ValueError("names must have one entry per column")
    if len(set(names)) != p:
        raise ValueError("column names must be unique")
    return X, names


# Flips a vector so its largest component is positive, giving the same answer every run.
def _canonical_sign(v: np.ndarray) -> np.ndarray:
    # We fix the sign so that the largest-magnitude component is positive (first index wins a tie): deterministic output.
    k = int(np.argmax(np.abs(v) >= np.abs(v).max() * (1 - 1e-12)))
    return v if v[k] >= 0 else -v


# Divides each column by its largest absolute value.
def _scale_by_max(X):
    X = np.asarray(X, float)
    scale = np.max(np.abs(X), axis=0)
    return np.divide(X, scale, out=np.zeros_like(X), where=scale != 0), scale


def scale_columns(X) -> tuple[np.ndarray, np.ndarray]:
    """Unit-L2-norm columns, with representable norms in the original units."""
    scaled, scale = _scale_by_max(X)
    if np.any(scale == 0):
        raise ValueError("a column is identically zero")
    # We compute the sum of squares in bounded units before restoring the magnitude.
    norms_scaled = np.linalg.norm(scaled, axis=0)
    with np.errstate(over="ignore"):
        norms = scale * norms_scaled
    if not np.isfinite(norms).all():
        raise ValueError("a column norm exceeds the representable range")
    return scaled / norms_scaled, norms


# Mask of the columns that are not constant.
def _live(X, ss) -> np.ndarray:
    # A column is "constant" when its centred sum of squares is at rounding level relative to its raw norm.
    raw2 = (np.asarray(X, float) ** 2).sum(axis=0)
    return ss > 1e-18 * np.maximum(raw2, 1e-300)


def vif(X) -> np.ndarray:
    """Variance-inflation factor of each column: 1 / (1 - R^2) of the mean-centred column on the other centred columns.

    Constant columns (an intercept) have no variance to inflate and get NaN. Exact collinearity gives +inf.
    """
    X, _ = _scale_by_max(X)
    Xc = X - X.mean(axis=0)
    ss = (Xc ** 2).sum(axis=0)
    out = np.full(X.shape[1], np.nan)
    live = _live(X, ss)
    Z = Xc[:, live] / np.sqrt(ss[live])
    idx = np.flatnonzero(live)
    for a, j in enumerate(idx):
        others = np.delete(Z, a, axis=1)
        if others.shape[1] == 0:
            out[j] = 1.0
            continue
        coef, *_ = np.linalg.lstsq(others, Z[:, a], rcond=None)
        resid = Z[:, a] - others @ coef
        one_minus_r2 = float(resid @ resid)  # Z[:, a] has unit norm, so this is 1 - R^2
        out[j] = float("inf") if one_minus_r2 < 1e-12 else 1.0 / one_minus_r2
    return out


def correlations(X) -> tuple[np.ndarray, np.ndarray]:
    """Pairwise (Pearson, mean-centred) and partial correlation matrices. Constant columns give NaN rows/columns.

    The partial correlation of i and j given all the others is -P_ij / sqrt(P_ii P_jj) with P the inverse of the
    correlation matrix; a (numerically) singular matrix gets NaN partials, never a silently regularised value.
    """
    X, _ = _scale_by_max(X)
    Xc = X - X.mean(axis=0)
    ss = (Xc ** 2).sum(axis=0)
    p = X.shape[1]
    live = _live(X, ss)
    R = np.full((p, p), np.nan)
    PC = np.full((p, p), np.nan)
    idx = np.flatnonzero(live)
    if not idx.size:
        return R, PC
    Z = Xc[:, idx] / np.sqrt(ss[idx])
    Rl = Z.T @ Z
    np.fill_diagonal(Rl, 1.0)
    R[np.ix_(idx, idx)] = Rl
    if np.linalg.matrix_rank(Rl) == len(idx) and np.linalg.cond(Rl) < 1e12:
        P = np.linalg.inv(Rl)
        d = np.sqrt(np.diag(P))
        PCl = -P / np.outer(d, d)
        np.fill_diagonal(PCl, 1.0)
        PC[np.ix_(idx, idx)] = PCl
    return R, PC


def diagnose(X, names=None, *, rank_tol=DEFAULT_RANK_TOL, cond_limit: float = DEFAULT_COND_LIMIT,
             loading_cut: float = DEFAULT_LOADING_CUT) -> dict:
    """Full identifiability report for the design matrix X (see the module docstring). Raises on NaN/inf and zero columns.

    Rank-deficient input is handled explicitly: ``rank < p``, ``condition_number`` is ``inf`` and the exact null-space
    directions are listed under ``null_space``; nothing is regularised behind the caller's back.
    """
    X, names = _validate(X, names)
    n, p = X.shape
    Z, norms = scale_columns(X)
    U, s, Vt = np.linalg.svd(Z, full_matrices=False)
    tol = (max(n, p) * np.finfo(float).eps * s[0]) if rank_tol is None else float(rank_tol) * s[0]
    rank = int((s > tol).sum())
    cond = float("inf") if rank < p else float(s[0] / s[-1])

    # Describes one singular direction: its unit vector and the same direction scaled by the column norms.
    def direction(k: int) -> dict:
        v = _canonical_sign(Vt[k])  # unit-norm coordinates
        # We rescale the inverse norms before applying them to avoid overflow and underflow in normalization.
        nonzero = v != 0
        raw = np.zeros_like(v)
        raw[nonzero] = v[nonzero] * (norms[nonzero].min() / norms[nonzero])
        raw /= np.linalg.norm(raw)
        return {
            "singular_value": float(s[k]),
            "relative_singular_value": float(s[k] / s[0]),
            "loadings_scaled": {names[i]: float(v[i]) for i in range(p) if abs(v[i]) >= loading_cut},
            "loadings_original_units_normalised": {names[i]: float(raw[i]) for i in range(p) if abs(v[i]) >= loading_cut},
        }

    null_dirs = [direction(k) for k in range(rank, p)]
    # Near-collinear directions: those whose singular value makes the scaled condition number exceed cond_limit.
    near_dirs = [direction(k) for k in range(p) if k < rank and s[0] / s[k] > cond_limit]

    R, PC = correlations(Z)
    V = vif(Z)

    # Pair confusion. For the two unit-norm columns i, j with cosine c the singular values of [z_i z_j] are
    # sqrt(1 + |c|) and sqrt(1 - |c|), so the pair condition number is sqrt((1 + |c|) / (1 - |c|)); no SVD is needed.
    # When an intercept (a constant column) is present it absorbs every column's mean, so two non-constant terms are compared
    # on their mean-centred versions (cosine = Pearson correlation); any pair that involves the constant uses the raw cosine.
    G = Z.T @ Z
    Zc = Z - Z.mean(axis=0)
    live = _live(Z, (Zc ** 2).sum(axis=0))
    has_const = bool((~live).any())
    pairs = []
    for i in range(p):
        for j in range(i + 1, p):
            cos_ij = float(R[i, j]) if (has_const and live[i] and live[j]) else float(G[i, j])
            c = float(min(1.0, abs(cos_ij)))
            pc = float("inf") if c >= 1.0 - 1e-15 else float(np.sqrt((1 + c) / (1 - c)))
            pairs.append({
                "terms": [names[i], names[j]],
                "cosine_scaled": cos_ij,
                "cosine_kind": "pearson_centred" if (has_const and live[i] and live[j]) else "raw_unit_norm",
                "pearson_centred": None if np.isnan(R[i, j]) else float(R[i, j]),
                "pair_condition_number": pc,
                "confused": bool(pc > cond_limit),
            })
    pairs.sort(key=lambda r: (-r["pair_condition_number"] if np.isfinite(r["pair_condition_number"]) else -1e308,
                              r["terms"]))
    confused = [r for r in pairs if r["confused"]]
    return {
        "label": "SYNTHETIC-TESTED diagnostic; says nothing about real calibration data; M0 status unchanged",
        "n_rows": n,
        "n_cols": p,
        "names": names,
        "column_norms": {names[i]: float(norms[i]) for i in range(p)},
        "singular_values_scaled": [float(x) for x in s],
        "rank_tolerance_absolute": float(tol),
        "rank": rank,
        "full_rank": rank == p,
        "condition_number": cond,
        "vif": {names[i]: (None if np.isnan(V[i]) else float(V[i])) for i in range(p)},
        "pearson": {"names": names, "matrix": [[None if np.isnan(x) else float(x) for x in row] for row in R]},
        "partial": {"names": names, "matrix": [[None if np.isnan(x) else float(x) for x in row] for row in PC]},
        "null_space": null_dirs,
        "near_collinear_directions": near_dirs,
        "intercept_detected": has_const,
        "confusion": {
            "cond_limit": float(cond_limit),
            "statement": f"pairs listed cannot be separated at scaled pair condition number <= {cond_limit:g}",
            "pairs": pairs,
            "confused_pairs": confused,
        },
    }


def confused_pair_names(report: dict) -> list[tuple[str, str]]:
    """The confused pairs of a report as sorted name tuples (convenient for set comparison in tests)."""
    return sorted(tuple(sorted(r["terms"])) for r in report["confusion"]["confused_pairs"])
