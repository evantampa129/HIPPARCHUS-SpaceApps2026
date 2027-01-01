"""TEST-SUPPORT ONLY: synthetic exposure sets under the NULL with a known covariance, for checking M2 statistics.

Pipeline stage: CHALLENGE (synthetic null exposure sets for M2; test support only).
Inputs : an exposure-set specification and a seed.
Outputs: synthetic exposures with a known covariance.

GENERATOR CONTRACT (what is exactly known, what is not)

  Model.  One place is measured in E exposures. Under the null the true flux is constant:  y = flux + g 1 + e, with
    e ~ N(0, Sigma_e), Sigma_e[i, j] = sigma_i sigma_j rho_ij (rho_ii = 1, rho_ij = rho for i != j: equicorrelated errors), and
    g ~ N(0, shared_sd^2) one extra variance term SHARED by every exposure of the place (a common offset, drawn once per place).
  Exact consequences (used by the tests as ground truth):
    Cov(y) = Sigma_e + shared_sd^2 1 1^T                              (spec.covariance())
    y_b - y_a has variance sigma_a^2 + sigma_b^2 - 2 rho sigma_a sigma_b; the shared term CANCELS in every difference
    (spec.pair_difference_variance); it does NOT cancel in a statistic that uses the level, such as (y - flux)/sigma.
  Reproducibility.  Every draw takes an explicit numpy Generator; draw_exposure_sets(spec, rng, n) with the same seeded
    generator gives bit-identical output.
  NOT modelled (so a pass here says nothing about them): heavy tails, non-Gaussian errors, errors mis-stated per exposure in a
    place-dependent way, pair mismatch from reprojection, time trends, detector systematics, selection effects, and any real
    SPHEREx property. These are SYNTHETIC fixtures, not real-sky validation; M2 remains NOT_CALIBRATED.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


# Settings for a synthetic null place: exposures, flux, noise, correlation and shared variance.
@dataclass(frozen=True)
class NullSpec:
    n_exposures: int = 18
    flux: float = 100.0
    sigma: float | tuple = 1.0        # a scalar, or one standard deviation per exposure
    shared_sd: float = 0.0            # sd of the extra variance term shared by every exposure of a place
    rho: float = 0.0                  # equicorrelation of the exposure errors

    # Reject settings that cannot describe a valid set of exposures.
    def __post_init__(self):
        E = self.n_exposures
        if E < 2:
            raise ValueError("n_exposures must be at least 2")
        if not (self.shared_sd >= 0 and math.isfinite(self.shared_sd)):
            raise ValueError("shared_sd must be finite and >= 0")
        if not (-1.0 / (E - 1) < self.rho < 1.0):
            raise ValueError("rho must lie in (-1/(E-1), 1) for a positive definite equicorrelation matrix")
        s = self.sigmas()
        if not (np.isfinite(s).all() and (s > 0).all()):
            raise ValueError("every sigma must be positive and finite")

    # Noise standard deviation per exposure, expanded from a scalar if needed.
    def sigmas(self) -> np.ndarray:
        s = np.broadcast_to(np.asarray(self.sigma, float), (self.n_exposures,))
        return np.array(s, float)

    # Covariance matrix of the exposure errors from the noise levels and the correlation.
    def error_covariance(self) -> np.ndarray:
        s = self.sigmas()
        corr = np.full((self.n_exposures,) * 2, self.rho)
        np.fill_diagonal(corr, 1.0)
        return corr * np.outer(s, s)

    def covariance(self) -> np.ndarray:
        """Exact covariance of one exposure set: errors plus the shared variance on every entry."""
        return self.error_covariance() + self.shared_sd ** 2

    def pair_difference_variance(self, a: int, b: int) -> float:
        """Exact variance of y_b - y_a (the shared term cancels)."""
        s = self.sigmas()
        return float(s[a] ** 2 + s[b] ** 2 - 2.0 * self.rho * s[a] * s[b])


def draw_exposure_sets(spec: NullSpec, rng, n_sets: int) -> np.ndarray:
    """n_sets independent places, shape (n_sets, E): flux + shared term + correlated errors (drawn in that order, from one generator)."""
    # We draw correlated errors through the Cholesky factor of their covariance.
    L = np.linalg.cholesky(spec.error_covariance())
    e = rng.standard_normal((n_sets, spec.n_exposures)) @ L.T
    g = spec.shared_sd * rng.standard_normal((n_sets, 1))
    return spec.flux + g + e


def disjoint_pairs(n_exposures: int) -> list[tuple[int, int]]:
    """(0,1), (2,3), ...: pairs that share no exposure, so differences of a null place are uncorrelated when rho = 0."""
    return [(i, i + 1) for i in range(0, n_exposures - 1, 2)]


def nominal_pair_z(y: np.ndarray, spec: NullSpec, pairs=None) -> np.ndarray:
    """The production-style statistic: (y_b - y_a) / sqrt(sigma_a^2 + sigma_b^2), i.e. the FORMAL error, ignoring any correlation.

    Under rho = 0 it is exactly N(0, 1); under rho != 0 its true variance is 1 - 2 rho sigma_a sigma_b/(sigma_a^2 + sigma_b^2).
    """
    # We divide by the formal error only, deliberately ignoring any correlation between the two exposures.
    pairs = disjoint_pairs(spec.n_exposures) if pairs is None else pairs
    s = spec.sigmas()
    ia, ib = np.array([p[0] for p in pairs]), np.array([p[1] for p in pairs])
    return (y[..., ib] - y[..., ia]) / np.sqrt(s[ia] ** 2 + s[ib] ** 2)


def standardised_residuals(y: np.ndarray, spec: NullSpec, assumed_sigma=None) -> np.ndarray:
    """(y - flux) / assumed_sigma. With assumed_sigma = None the TRUE sigma is used (the correct formal errors).

    Pass a different assumed_sigma to build a deliberately mis-stated variance (a negative control for a calibration checker).
    This statistic uses the level, so the shared term does NOT cancel in it.
    """
    s = spec.sigmas() if assumed_sigma is None else np.broadcast_to(np.asarray(assumed_sigma, float), (spec.n_exposures,))
    return (y - spec.flux) / s


def place_range(e: np.ndarray) -> np.ndarray:
    """(max - min) / sqrt 2 over the exposures of each place: the statistic scripts.m2_feasibility_simulations.place_extreme_range
    computes (re-stated here in one line so the fixtures do not depend on the code under test)."""
    return (e.max(-1) - e.min(-1)) / math.sqrt(2.0)
