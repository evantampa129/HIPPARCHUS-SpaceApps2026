"""Candidate GLS trend diagnostic for the frozen Bayesian baseline.

Pipeline stage: CHALLENGE (diagnostic on top of the frozen Bayesian baseline).
Inputs : a PreparedPlace and an optional extra scatter.
Outputs: a descriptive GLS slope dict, or None when timing does not identify it.
"""

from __future__ import annotations

import math

import numpy as np
from scipy.linalg import solve_triangular

from .bayes_baseline import PreparedPlace, ml_extra_sd


def trend_score(place: PreparedPlace, extra_sd: float | None = None) -> dict | None:
    """Return a descriptive GLS slope, or None when timing does not identify it."""
    if not place.mjd or any(e not in place.mjd for e in place.exposures):
        return None
    t = np.asarray([place.mjd[e] for e in place.exposures], dtype=float)
    if not np.isfinite(t).all():
        raise ValueError("exposure times must be finite")
    # We difference each pair directly, independent of the common time origin.
    dt = t[np.argmax(place.B, axis=1)] - t[np.argmin(place.B, axis=1)]
    scale = float(np.max(np.abs(dt)))
    if scale == 0:
        return None
    if not math.isfinite(scale):
        raise ValueError("exposure time differences must be finite")
    sd = ml_extra_sd(place) if extra_sd is None else float(extra_sd)
    if not math.isfinite(sd) or sd < 0:
        raise ValueError("extra_sd must be finite and non-negative")

    direction = dt / scale
    varied = np.linalg.cholesky(place.C0 + sd**2 * (place.B @ place.B.T)) if sd > 0 else place.L
    out = {"extra_sd_used": sd}
    for name, factor in (("under_C0", place.L), ("under_fitted_extra_variance", varied)):
        x = solve_triangular(factor, direction, lower=True)
        d = solve_triangular(factor, place.d, lower=True)
        norm = float(np.linalg.norm(x))
        z = float((x / norm) @ d)
        slope_in_scaled_units = z / norm
        out[name] = {"z": z, "slope_per_day": slope_in_scaled_units / scale}
    out["slope_over_median_baseline_fraction_of_F"] = (
        slope_in_scaled_units * float(np.median(np.abs(direction))) / place.flux_scale
        if place.flux_scale > 0 else None)
    return out
