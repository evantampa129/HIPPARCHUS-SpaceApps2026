"""M4 interpretable Bayesian baseline: compare four explicit hypotheses for ONE candidate place by marginal likelihood.

This is a model-comparison score for ranking places for human review. It is not a detector, not a p-value, not a
calibrated probability and not a machine-learning model (there are no labels to train one on). Read the "what a Bayes
factor means here" section of the M4 Bayesian-baseline notes before quoting any number from this module.

Data of one place: n paired differences d_k = y_b(k) - y_a(k) between two exposures a(k), b(k), with formal errors
err_a(k), err_b(k). One exposure can appear in several pairs, so the d_k are NOT independent. We therefore write the
likelihood on exposure-level terms: d = B y, where B is the n x E incidence matrix (-1 at a, +1 at b) and y holds one
measurement per exposure. Every hypothesis is a Gaussian model for y, so d is Gaussian with covariance
C = B diag(v) B^T + (m sigma_ref)^2 I, where v_e is the variance of exposure e. The constant source level drops out of
d (it is a nuisance that cancels in every difference), so no prior on it is needed.

Hypotheses (all relative to the stated formal errors):
  H0  constant source, errors as stated:      v_e = err_e^2.
  H1  constant source plus an unmodelled error floor: v_e = err_e^2 + f^2 F^2 per exposure, f >= 0 a fraction of the place
      flux scale F, prior half-normal(floor_scale).  (The experimental form err^2 + f^2 flux^2 of the fit-star analysis.)
  H2  one exposure j carries an additive deviation delta (y_j += delta), delta ~ N(0, (event_scale sigma_j)^2) with sigma_j
      the formal error of that exposure, j uniform over the exposures of the place. The weight of each j given H2 (a normalised marginal likelihood, conditional on H2, Gaussian errors and the stated variances) is reported.
      A zero-mean Gaussian delta at one exposure is also exactly "the variance of that exposure is wrong"; the model cannot tell
      an astrophysical event from a mis-stated error or a bad exposure.
  HT  the same structure as H2 with a small scale (tail_scale sigma_j): "one exposure sits in the tail of its error distribution".
      It is the comparison that H2 has to beat before a single-exposure deviation is read as more than a tail point. Events below
      about 6 sigma_j cannot be separated from heavy tails by any variant we tried (M4 Bayesian-baseline notes).
  H3  real variability: a free offset u_g per epoch g, u_g ~ N(0, tau^2), tau ~ half-normal(offset_scale sigma_ref).
      Exposures that share an epoch share the offset. With one exposure per epoch H3 and H1 have the SAME likelihood
      and differ only through their priors; the code reports that (h1_h3_distinguishable).

Integration: delta (H2) is Gaussian, so its integral is closed form; f (H1) and tau (H3) are one-dimensional and are
integrated numerically on a deterministic grid in log t (t = f/scale or tau/scale, trapezoid rule), using one generalised
eigendecomposition so that each grid point costs O(n). In the MODERATE regime (the integrand peak at t of order 1 to 10) the tests
recompute the marginal likelihoods by scipy.integrate.quad on a directly built covariance and by the same grid at eight times the
resolution. Outside it (peak at t well above 10, where the integrand is narrower than the grid step) we make no accuracy claim:
the result carries integration.resolved = False and the score must not be quoted. No sampling, no random numbers.

Pair mismatch. The model d = B y says that loops of pairs close exactly. Real pairs do not (a b exposure reprojected onto
different a grids has a different flux in each pair), so every place with loops gets its mismatch standard deviation estimated
from the loop-closure residuals (left null space of B), never below a floor of 0.05 sigma_ref. A place whose closure chi2 is far
above its degrees of freedom at the floor is flagged (closure.inconsistent); its scores are conditional on the estimated mismatch.

Pipeline stage: CHALLENGE (model comparison for one candidate place, for human review).
Inputs : paired differences with formal errors and exposure incidence (PreparedPlace).
Outputs: marginal likelihoods and Bayes factors for four hypotheses (uncalibrated scores).
"""

from __future__ import annotations

import copy
import math
from dataclasses import asdict, dataclass

import numpy as np
from scipy.linalg import eigh, null_space, solve_triangular
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
from scipy.special import erf, logsumexp
from scipy.stats import chi2 as _chi2

HYPOTHESES = ("H0", "H1", "H2", "H3")
MISMATCH_FLOOR = 0.05        # sigma_ref units: lowest pair mismatch sd we ever use
MIN_LOOP_DOF = 3             # loop-closure dimensions needed before the mismatch is estimated from the data
MAX_GRID_STEP = 0.05
_LOG_HN = math.log(2.0 / math.sqrt(2.0 * math.pi))   # log density of a half-normal(1) at t = 0


@dataclass(frozen=True)
class Priors:
    """Every prior the Bayes factors depend on. Units are chosen so that the scores do not depend on the flux unit."""
    floor_scale: float = 0.05    # H1: half-normal scale of the fractional floor f (dimensionless; f F is a flux)
    offset_scale: float = 3.0    # H3: half-normal scale of tau, in units of sigma_ref (the median exposure formal error)
    event_scale: float = 10.0    # H2: sd of the event delta, in units of the formal error of the exposure that carries it
    tail_scale: float = 3.0      # HT: same, for the tail-point comparison hypothesis
    grid_step: float = 0.01      # spacing of the log grid used for the H1/H3 integrals

    # Checks that every scale and the grid step are positive finite numbers.
    def __post_init__(self):
        for name in ("floor_scale", "offset_scale", "event_scale", "tail_scale", "grid_step"):
            v = getattr(self, name)
            if not (math.isfinite(v) and v > 0):
                raise ValueError(f"{name} must be a positive finite number, got {v!r}")
        if self.grid_step > MAX_GRID_STEP:
            raise ValueError(f"grid_step {self.grid_step} is above {MAX_GRID_STEP}: the integrals lose accuracy (error 0.07 at step 1)")


DEFAULT_PRIORS = Priors()


class PreparedPlace:
    """Everything about one place that does not depend on the priors (covariance, its Cholesky factor, eigenbases)."""

    # Stores the two series, their errors and the scales, and prepares the shared noise model.
    def __init__(self, a, b, d, err_a, err_b, flux_scale, *, epochs: dict | None = None, mismatch: float | None = None,
                 place_id: str | None = None, mjd: dict | None = None, exposure_flux: dict | None = None):
        a = [str(x) for x in a]
        b = [str(x) for x in b]
        d = np.asarray(d, float)
        ea, eb = np.asarray(err_a, float), np.asarray(err_b, float)
        n = len(d)
        if n < 1 or not (len(a) == len(b) == len(ea) == len(eb) == n):
            raise ValueError("a, b, d, err_a, err_b must have the same length n >= 1")
        if not (np.isfinite(d).all() and np.isfinite(ea).all() and np.isfinite(eb).all()):
            raise ValueError("non-finite difference or error: remove invalid pairs before the analysis")
        if (ea <= 0).any() or (eb <= 0).any():
            raise ValueError("formal errors must be positive")
        if any(x == y for x, y in zip(a, b)):
            raise ValueError("a pair needs two different exposures")
        if not (math.isfinite(flux_scale) and flux_scale >= 0):
            raise ValueError("flux_scale must be a finite number >= 0")
        if mismatch is not None and not (math.isfinite(mismatch) and mismatch > 0):
            raise ValueError("mismatch must be > 0 (or None to estimate it): it keeps the covariance positive definite")
        self.place_id, self.n, self.d = place_id, n, d
        self.flux_scale = float(flux_scale)
        self.mjd = dict(mjd) if mjd else None
        self.exposure_flux_in = dict(exposure_flux) if exposure_flux else None
        self.exposures = sorted(set(a) | set(b))     # sorted, so relabelling pairs never changes the numbers
        idx = {e: i for i, e in enumerate(self.exposures)}
        E = len(self.exposures)
        self.E = E
        ia = np.array([idx[x] for x in a])
        ib = np.array([idx[x] for x in b])
        B = np.zeros((n, E))
        B[np.arange(n), ia] -= 1.0
        B[np.arange(n), ib] += 1.0
        self.B = B
        # We give each exposure ONE variance, the mean of the squared errors it was reported with. In the stored data an
        # exposure that is the b side of several pairs has slightly different errors in each (it is reprojected onto each
        # a grid); the differences are below one percent, and this keeps the shared-exposure covariance exact and PSD.
        s, c = np.zeros(E), np.zeros(E)
        np.add.at(s, ia, ea ** 2)
        np.add.at(c, ia, 1.0)
        np.add.at(s, ib, eb ** 2)
        np.add.at(c, ib, 1.0)
        self.v = s / c
        self.sigma_ref = float(np.median(np.sqrt(self.v)))
        # per-exposure flux scale for the H1 variant; without stored fluxes every exposure gets the place scale
        self.exposure_flux = np.array([abs(float((exposure_flux or {}).get(e, self.flux_scale))) for e in self.exposures])
        self.sigma_min = float(np.sqrt((B ** 2 * self.v).sum(1).min()))
        # We estimate the pair-specific mismatch from loop closure. Any combination of pairs that cancels every exposure
        # (a vector u with u^T B = 0) must measure zero if d = B y held exactly, so u^T d is pure mismatch; with an
        # orthonormal basis U of that left null space its components have variance (m sigma_ref)^2 each.
        U = null_space(B.T)
        dof = U.shape[1]
        rho = U.T @ d
        ss = float(rho @ rho)
        m_hat = math.sqrt(ss / dof) / self.sigma_ref if dof > 0 else 0.0
        chi2_floor = ss / (MISMATCH_FLOOR * self.sigma_ref) ** 2
        if mismatch is None:
            mismatch = max(MISMATCH_FLOOR, m_hat) if dof >= MIN_LOOP_DOF else MISMATCH_FLOOR
        self.mismatch = float(mismatch)
        self.closure = {"loop_dof": int(dof), "chi2_at_floor": chi2_floor,
                        "chi2_per_dof_at_floor": chi2_floor / dof if dof else None,
                        "mismatch_estimate_sigma_ref": m_hat, "mismatch_used_sigma_ref": self.mismatch,
                        "estimated_from_closure": bool(dof >= MIN_LOOP_DOF and m_hat > MISMATCH_FLOOR),
                        # a diagnostic, not a probability: closure far above what the floor mismatch allows
                        "inconsistent": bool(dof >= MIN_LOOP_DOF and _chi2.sf(chi2_floor, dof) < 1e-3)}
        # The same term goes into every hypothesis. It also keeps C positive definite when the pairs close loops.
        C0 = (B * self.v) @ B.T + (self.mismatch * self.sigma_ref) ** 2 * np.eye(n)
        self.C0 = C0
        self.L = np.linalg.cholesky(C0)
        self.z0 = solve_triangular(self.L, d, lower=True)
        self.chi2_H0 = float(self.z0 @ self.z0)
        self.logL0 = float(-0.5 * self.z0 @ self.z0 - np.log(np.diag(self.L)).sum() - 0.5 * n * math.log(2 * math.pi))
        # epochs: exposure -> label; default one exposure per epoch
        ep = {e: (epochs or {}).get(e, e) for e in self.exposures}
        self.epoch_of = ep
        labels = sorted({str(v_) for v_ in ep.values()})
        eidx = {l: i for i, l in enumerate(labels)}
        self.n_epochs = len(labels)
        self._Eg = np.zeros((E, len(labels)))
        for e, i in idx.items():
            self._Eg[i, eidx[str(ep[e])]] = 1.0
        self.identity_epochs = self.n_epochs == E
        # connected components of the exposure graph (a component with one pair carries no more than one contrast)
        adj = csr_matrix((np.ones(n), (ia, ib)), shape=(E, E))
        self.n_components = int(connected_components(adj, directed=False)[0])
        # columns of B group exposures that no pair set can tell apart (same pairs up to sign)
        self.group_of = self._columns_groups()
        self._W = None
        self._eig = {}

    # -- shared-exposure structure -------------------------------------------------------------------------------
    def _columns_groups(self) -> list[int]:
        keys, out = {}, []
        for j in range(self.E):
            g = self.B[:, j]
            nz = np.flatnonzero(g)
            sign = g[nz[0]] if len(nz) else 1.0
            key = tuple((g * sign).astype(int))
            out.append(keys.setdefault(key, len(keys)))
        return out

    @property
    def snr(self) -> float:
        """Place flux scale over the typical exposure error: a descriptive S/N, not a detection significance."""
        return self.flux_scale / self.sigma_ref

    # Data columns whitened by the noise model, computed once and kept.
    def _whitened_columns(self):
        if self._W is None:
            self._W = solve_triangular(self.L, self.B, lower=True)
        return self._W

    def eigenbasis(self, kind: str):
        """Generalised eigenvalues of M with respect to C0 for the extra covariance phi * M (kind 'exposure' or 'epoch')."""
        if kind == "epoch" and self.identity_epochs:
            kind = "exposure"
        if kind not in self._eig:
            if kind == "exposure":
                Bm = self.B
            elif kind == "exposure_flux":
                # We weight each exposure by its own flux scale, so the H1 floor is f * flux_e instead of f * F.
                Bm = self.B * self.exposure_flux[None, :]
            else:
                Bm = self.B @ self._Eg
            M = Bm @ Bm.T
            X = solve_triangular(self.L, M, lower=True)
            A = solve_triangular(self.L, X.T, lower=True)
            lam, Q = eigh(0.5 * (A + A.T))
            lam = np.clip(lam, 0.0, None)
            self._eig[kind] = (lam, Q.T @ self.z0)
        return self._eig[kind]


# ------------------------------------------------------------------------------------------------ marginal likelihoods

def log_ratio_extra_variance(place: PreparedPlace, kind: str, c_eff: float, step: float) -> tuple[float, dict]:
    """log of  integral p(t) L(phi = (c_eff t)^2) dt / L0  with t ~ half-normal(1), by the trapezoid rule in log t.

    The extra covariance is phi * M. With C0^-1/2 M C0^-1/2 = Q diag(lam) Q^T and zq = Q^T C0^-1/2 d, the Gaussian log
    likelihood ratio against phi = 0 is  -1/2 sum log(1 + phi lam) + 1/2 sum zq^2 phi lam / (1 + phi lam).
    Below t_min we take the likelihood to equal L0 (c_eff t_min is at most 1e-3 sigma_min, so the relative change is of order 1e-6
    in the moderate regime; we have not checked it elsewhere), so that piece contributes erf(t_min / sqrt 2).
    """
    lam, zq = place.eigenbasis(kind)
    if c_eff <= 0 or lam.max() <= 0:
        return 0.0, {"grid_points": 0, "peak_at_edge": False, "resolved": True, "t_peak": 0.0}
    t_min = min(1e-3, 1e-3 * place.sigma_min / c_eff)
    # We extend the grid until the extra standard deviation c_eff t is 100 times the largest difference: beyond that the
    # likelihood is falling like a power of phi while the prior is falling like a Gaussian in t.
    t_max = max(12.0, 100.0 * float(np.abs(place.d).max()) / c_eff)
    npts = int(math.ceil(math.log(t_max / t_min) / step)) + 1
    lt = np.linspace(math.log(t_min), math.log(t_max), npts)
    h = lt[1] - lt[0]
    t = np.exp(lt)
    pl = ((c_eff * t) ** 2)[:, None] * lam[None, :]
    lr = -0.5 * np.log1p(pl).sum(1) + 0.5 * ((zq ** 2) * (pl / (1.0 + pl))).sum(1)
    lg = lr + _LOG_HN - 0.5 * t * t + lt                    # integrand with respect to ln t
    w = np.ones(npts)
    w[0] = w[-1] = 0.5
    lint = float(logsumexp(lg, b=w) + math.log(h))
    low = float(erf(t_min / math.sqrt(2.0)))
    total = float(np.logaddexp(lint, math.log(low)))
    # We call the integral resolved when at least 8 grid points lie within 3 nats of the integrand maximum; a peak much
    # narrower than the step (large t) fails this, and then the value is NOT claimed to be accurate.
    ipk = int(np.argmax(lg))
    resolved = bool(int((lg > lg.max() - 3.0).sum()) >= 8 and ipk not in (0, npts - 1))
    return total, {"grid_points": npts, "peak_at_edge": bool(ipk in (0, npts - 1)), "resolved": resolved,
                   "t_peak": float(t[ipk]), "upper_edge_gap": float(lg.max() - lg[-1])}


def event_terms(place: PreparedPlace, event_scale: float):
    """Per-exposure log Bayes factors of 'deviation at exposure j' against H0, and the conditional moments of delta given H2 (closed form).

    delta_j ~ N(0, s_j^2) with s_j = event_scale * (formal error of exposure j). With g_j the column of B,
    q_j = g_j^T C0^-1 g_j and r_j = g_j^T C0^-1 d, the integral over delta gives
    log BF_j = -1/2 log(1 + s_j^2 q_j) + 1/2 s_j^2 r_j^2 / (1 + s_j^2 q_j).
    """
    W = place._whitened_columns()
    q = (W * W).sum(0)
    r = W.T @ place.z0
    s2 = event_scale ** 2 * place.v
    lbf = -0.5 * np.log1p(s2 * q) + 0.5 * s2 * r ** 2 / (1.0 + s2 * q)
    prec = 1.0 / s2 + q
    return lbf, r / prec, 1.0 / np.sqrt(prec), q, r


def ml_extra_sd(place: PreparedPlace, kind: str = "exposure") -> float:
    """Extra standard deviation per exposure (flux units) that maximises the likelihood; descriptive, a grid search."""
    lam, zq = place.eigenbasis(kind)
    ts = np.geomspace(0.01, 300.0, 3000) * place.sigma_ref
    pl = (ts ** 2)[:, None] * lam[None, :]
    lr = -0.5 * np.log1p(pl).sum(1) + 0.5 * ((zq ** 2) * (pl / (1.0 + pl))).sum(1)
    return float(ts[int(np.argmax(lr))])


def trend_score(place: PreparedPlace, extra_sd: float | None = None) -> dict | None:
    """Generalised-least-squares slope of d on the time difference of each pair (needs mjd for every exposure).

    Reported next to the scores because a drift is a hypothesis the data can ask for and the four above do not contain it.
    extra_sd=None uses the maximum-likelihood extra standard deviation of H1 (the covariance we would otherwise be fitting).
    """
    if not place.mjd or any(e not in place.mjd for e in place.exposures):
        return None
    t = np.array([place.mjd[e] for e in place.exposures])
    x = place.B @ t
    sd = ml_extra_sd(place) if extra_sd is None else extra_sd
    out = {"extra_sd_used": sd}
    for name, C in (("under_C0", place.C0), ("under_fitted_extra_variance", place.C0 + sd ** 2 * place.B @ place.B.T)):
        Ci_x = np.linalg.solve(C, x)
        den = float(x @ Ci_x)
        out[name] = {"z": float(Ci_x @ place.d / math.sqrt(den)), "slope_per_day": float(Ci_x @ place.d / den)}
    out["slope_over_median_baseline_fraction_of_F"] = (out["under_fitted_extra_variance"]["slope_per_day"] * float(np.median(np.abs(x)))
                                                       / place.flux_scale if place.flux_scale > 0 else None)
    return out


LABELS = {"H0": "constant source, errors as stated", "H1": "extra variance per exposure (floor)",
          "H2": "one-exposure deviation (event or mis-stated error)", "H3": "per-epoch offsets (real variability)",
          "EXTRA_VARIANCE_H1_H3": "extra variance (H1 and H3 not distinguishable with these epochs)"}


def evaluate(place: PreparedPlace, priors: Priors = DEFAULT_PRIORS, *, top_k: int = 5) -> dict:
    """Log Bayes factors against H0 under the stated priors, pairwise scores, and the exposure weights given H2.

    `top_scoring_hypothesis` is the label with the largest log marginal likelihood among H0..H3 under these priors. It is a
    label for sorting, not a decision, not a probability and not a posterior probability of the model.
    """
    lbf1, diag1 = log_ratio_extra_variance(place, "exposure", place.flux_scale * priors.floor_scale, priors.grid_step)
    # H1 with the floor tied to each exposure's own flux (the sensitivity of H1 to the choice of F, reported not hidden)
    lbf1e = log_ratio_extra_variance(place, "exposure_flux", priors.floor_scale, priors.grid_step)[0]
    lbf3, diag3 = log_ratio_extra_variance(place, "epoch", priors.offset_scale * place.sigma_ref, priors.grid_step)
    lj, dmean, dsd, q, r = event_terms(place, priors.event_scale)
    lbf2 = float(logsumexp(lj) - math.log(place.E))      # uniform prior over the exposures of the place
    ljt = event_terms(place, priors.tail_scale)[0]
    lbft = float(logsumexp(ljt) - math.log(place.E))
    post = np.exp(lj - logsumexp(lj))
    order = np.argsort(-post, kind="stable")
    n_in = (place.B != 0).sum(0)
    top = [{"exposure": place.exposures[j], "weight_given_H2": float(post[j]), "log_bf_vs_H0": float(lj[j]),
            "delta_mean": float(dmean[j]), "delta_sd": float(dsd[j]),
            "delta_mle": float(r[j] / q[j]), "delta_mle_over_own_formal_error": float(r[j] / q[j] / math.sqrt(place.v[j])),
            "event_z": float(r[j] / math.sqrt(q[j])), "exposure_formal_error": float(math.sqrt(place.v[j])),
            "chi2_H0": place.chi2_H0, "chi2_after_one_free_delta": float(place.chi2_H0 - r[j] ** 2 / q[j]),
            "max_log_likelihood_ratio": float(r[j] ** 2 / (2 * q[j])),
            "n_pairs_with_exposure": int(n_in[j]),
            "indistinguishable_exposures": int(sum(1 for g in place.group_of if g == place.group_of[j]))}
           for j in order[:top_k]]
    lbf = {"H0": 0.0, "H1": lbf1, "H2": lbf2, "H3": lbf3, "HT": lbft}
    # a tail-point rival is part of the comparison H2 must beat; a variance-type rival only counts where it is distinguishable
    best = max(HYPOTHESES, key=lambda h: (lbf[h], -HYPOTHESES.index(h)))     # ties go to the simpler hypothesis
    if best in ("H1", "H3") and place.identity_epochs:
        best = "EXTRA_VARIANCE_H1_H3"        # same likelihood: the data cannot name one of them
    rivals = [0.0, lbf1, lbft] + ([lbf3] if not place.identity_epochs else [])
    return {
        "priors": asdict(priors),
        "log_bf_vs_H0": lbf,
        "log_bf_pairwise": {"H2_vs_H1": lbf2 - lbf1, "H3_vs_H1": lbf3 - lbf1, "H2_vs_H3": lbf2 - lbf3, "H2_vs_HT": lbf2 - lbft,
                            "H2_vs_best_other": lbf2 - max(rivals)},
        "log_bf_h1_per_exposure_flux": lbf1e,
        "top_scoring_hypothesis": best,
        "h1_h3_distinguishable": not place.identity_epochs,
        "exposure_weight_given_H2": top,
        "place": {"flux_scale": place.flux_scale, "sigma_ref": place.sigma_ref, "chi2_H0": place.chi2_H0, "n_pairs": place.n,
                  "closure": place.closure},
        "integration": {"H1": diag1, "H3": diag3},
    }


def prior_sensitivity(place: PreparedPlace, floor_scales=(0.01, 0.02, 0.05, 0.1, 0.2), offset_scales=(1.0, 3.0, 10.0, 30.0),
                      event_scales=(0.3, 1.0, 3.0, 10.0, 30.0, 100.0, 1e3, 1e4), base: Priors = DEFAULT_PRIORS) -> list[dict]:
    """One prior at a time away from `base`; the score that depends on it is recomputed, the other two stay as they are."""
    rows = []
    for name, grid in (("floor_scale", floor_scales), ("offset_scale", offset_scales), ("event_scale", event_scales)):
        for val in grid:
            r = evaluate(place, Priors(**{**asdict(base), name: val}), top_k=1)
            rows.append({"varied": name, "value": val, **{f"log_bf_{h}": r["log_bf_vs_H0"][h] for h in ("H1", "H2", "H3", "HT")},
                         "top_scoring": r["top_scoring_hypothesis"]})
    return rows


# --------------------------------------------------------------------------------------------------- input from rows

def epochs_from_mjd(mjd: dict, gap_days: float) -> dict:
    """Group exposures into epochs: a new epoch starts wherever the sorted observation times jump by more than gap_days.

    Exposures of one epoch are then assumed to share the same true flux (an achromatic assumption: they are usually taken at
    different wavelengths, which this does not model).
    """
    order = sorted(mjd, key=lambda e: (mjd[e], e))
    out, g, last = {}, 0, None
    for e in order:
        if last is not None and mjd[e] - last > gap_days:
            g += 1
        out[e] = f"epoch{g:03d}"
        last = mjd[e]
    return out


def place_from_rows(rows: list[dict], *, flux_scale: float | None = None, epochs: dict | None = None, epoch_gap_days: float | None = None,
                    mismatch: float | None = None, place_id: str | None = None) -> PreparedPlace:
    """Build a place from stored measurements (keys obs_a, obs_b, flux_a, flux_b, err_a, err_b, optionally delta_flux, mjd_a, mjd_b).

    The flux scale F of the floor defaults to the median |flux| over the exposures of the place (a median, so that one
    event exposure does not set the floor). The H1 score depends on this choice (see the document). Epochs come from `epochs`,
    or from the stored times with `epoch_gap_days`; the default is one exposure per epoch.
    """
    a = [r["obs_a"] for r in rows]
    b = [r["obs_b"] for r in rows]
    d = [r["delta_flux"] if r.get("delta_flux") is not None else r["flux_b"] - r["flux_a"] for r in rows]
    per, mjd = {}, {}
    for r in rows:
        per.setdefault(r["obs_a"], r["flux_a"])
        per.setdefault(r["obs_b"], r["flux_b"])
        if r.get("mjd_a") is not None and r.get("mjd_b") is not None:
            mjd.setdefault(r["obs_a"], r["mjd_a"])
            mjd.setdefault(r["obs_b"], r["mjd_b"])
    if flux_scale is None:
        flux_scale = float(np.median(np.abs(list(per.values()))))
    if epochs is None and epoch_gap_days is not None:
        if len(mjd) != len(per):
            raise ValueError("epoch_gap_days needs mjd_a and mjd_b on every row")
        epochs = epochs_from_mjd(mjd, epoch_gap_days)
    return PreparedPlace(a, b, d, [r["err_a"] for r in rows], [r["err_b"] for r in rows], flux_scale, epochs=epochs,
                         mismatch=mismatch, place_id=place_id, mjd=mjd if len(mjd) == len(per) else None,
                         exposure_flux={k: abs(v) for k, v in per.items()})


# ----------------------------------------------------------------------------------------------- features and ranking

FEATURE_COLUMNS = ("place_id", "n_pairs", "n_exposures", "n_components", "snr", "max_abs_nominal_z", "log_bf_h1_vs_h0",
                   "log_bf_h2_vs_h0", "log_bf_h3_vs_h0", "log_bf_tail_vs_h0", "log_bf_h1_per_exposure_flux", "log_bf_h2_vs_h1", "log_bf_h3_vs_h1",
                   "log_bf_h2_vs_best_other", "top_scoring_hypothesis", "top_exposure", "top_exposure_weight_given_h2",
                   "top_exposure_event_z", "top_exposure_group_size", "h1_h3_distinguishable", "loop_dof",
                   "closure_chi2_per_dof_at_floor", "mismatch_used_sigma_ref", "closure_inconsistent", "trend_z_fitted_extra_variance")
DEFAULT_RANK_COLUMN = "log_bf_h2_vs_best_other"


def feature_row(place: PreparedPlace, result: dict, caller_flags: dict | None = None) -> dict:
    """One transparent row for the review table. Flags are the caller's own values; they are copied and passed through untouched.

    log_bf_h2_vs_h0 grows with brightness for a place with a plain floor (a floor f F is larger when F is larger), so it
    must not be used to rank events: DEFAULT_RANK_COLUMN compares H2 with the best of H0, H1, the tail hypothesis and, when
    the epochs make it distinguishable, H3.
    """
    lb, pw = result["log_bf_vs_H0"], result["log_bf_pairwise"]
    top = result["exposure_weight_given_H2"][0]
    nominal = np.abs(place.d) / np.sqrt(np.diag((place.B * place.v) @ place.B.T))
    cl = place.closure
    row = {"place_id": place.place_id, "n_pairs": place.n, "n_exposures": place.E, "n_components": place.n_components,
           "snr": place.snr, "max_abs_nominal_z": float(nominal.max()),
           "log_bf_h1_vs_h0": lb["H1"], "log_bf_h2_vs_h0": lb["H2"], "log_bf_h3_vs_h0": lb["H3"], "log_bf_tail_vs_h0": lb["HT"],
           "log_bf_h2_vs_h1": pw["H2_vs_H1"], "log_bf_h3_vs_h1": pw["H3_vs_H1"], "log_bf_h2_vs_best_other": pw["H2_vs_best_other"],
           "top_scoring_hypothesis": result["top_scoring_hypothesis"],
           "top_exposure": top["exposure"], "top_exposure_weight_given_h2": top["weight_given_H2"],
           "top_exposure_event_z": top["event_z"], "top_exposure_group_size": top["indistinguishable_exposures"],
           "h1_h3_distinguishable": result["h1_h3_distinguishable"], "loop_dof": cl["loop_dof"],
           "closure_chi2_per_dof_at_floor": cl["chi2_per_dof_at_floor"], "mismatch_used_sigma_ref": cl["mismatch_used_sigma_ref"],
           "closure_inconsistent": cl["inconsistent"], "log_bf_h1_per_exposure_flux": result["log_bf_h1_per_exposure_flux"]}
    tr = trend_score(place)
    row["trend_z_fitted_extra_variance"] = tr["under_fitted_extra_variance"]["z"] if tr else None
    for k, v in copy.deepcopy(caller_flags or {}).items():
        row[f"flag_{k}"] = v
    return row


def rank_for_review(rows: list[dict], by: str = DEFAULT_RANK_COLUMN) -> list[dict]:
    """Sort rows by one named column, largest first, ties by place_id. No combined score: the reviewer picks the column.

    Ranking is for human triage only. A non-finite value in the column is an error: NaN would make the order depend on the
    order of the input.
    """
    if any(by not in r for r in rows):
        raise KeyError(f"column {by!r} is missing from some rows")
    bad = [r.get("place_id") for r in rows if not (isinstance(r[by], (int, float)) and math.isfinite(r[by]))]
    if bad:
        raise ValueError(f"column {by!r} is not finite for places {bad}")
    return sorted(rows, key=lambda r: (-r[by], str(r["place_id"])))
