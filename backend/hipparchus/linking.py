"""Bounded moving-object LINKING engine (milestone M3, EXPERIMENTAL).

What this module does
  It takes a table of point-source detections (RA/Dec, epoch, position
  uncertainty, exposure, detector, ids, optional observer position) and returns
  sets of detections that are consistent with ONE source whose sky-plane motion
  over the arc is a straight line plus a small, physically bounded acceleration
  ("tracklets"). Steps:

    1. make_detections()       validate the schema, sort into a canonical order.
    2. same-epoch duplicates   detections at the same time and position (for SPHEREx:
                               the same object on two detectors of one exposure
                               pair) are COMBINED into one node: inverse-variance
                               mean of the formal errors, systematic floor added
                               afterwards, all member ids kept.
    3. stationary rejection    OFF by default. When enabled it refuses to run unless
                               v_min is above the rate limit that the actual cadence
                               and errors imply (stationary_rate_limit()).
    4. candidate edges         pairs (i, j), t_j > t_i, in different exposures, whose
                               separation is allowed by the rate bound and the errors.
                               Spatial index: KD-tree on unit vectors (default),
                               HEALPix buckets, or all pairs (reference).
    5. search                  mode="grow" (default): from every edge we extend the
                               path forward in time. Each extension must fall inside
                               the prediction gate of the RUNNING fit of the whole
                               path so far (prediction covariance + candidate
                               error), and we take the earliest gated epoch (branching
                               over every gated candidate there). A path may skip at
                               most max_skips (default 1) such epochs, by also
                               branching at the second-earliest gated epoch. A
                               re-attachment pass then offers every unused node
                               within dt_max of each maximal accepted set (and of
                               4-node seeds) to the FINAL fit's gate, closest first.
                               An expansion budget (max_expansions) gives a
                               refusal (BUDGET_EXCEEDED), never a silent cut.
                               mode="exhaustive": a dynamic programme over the
                               edge DAG counts every path that passes the
                               consecutive-velocity (triple) test, then fits every
                               one; refuses above max_paths. Reference only.
    6. motion model and fit    weighted least squares in the tangent plane at the
                               first node: position = c0 + c1 t + a t^2 / 2 with a
                               Gaussian prior a ~ N(0, accel_sigma^2) per axis
                               (accel_sigma = 0 gives exactly linear motion). The
                               chi2 includes the prior term; dof = 2n - 4 in both
                               cases. Acceptance: chi2 survival >= fit_p_value,
                               n >= min_detections (5 with the prior, 4 if linear), >= min_visits distinct
                               visits, fitted rate compatible with [v_min, v_max].
                               There is NO trimming: a path that fails the fit is
                               rejected, never shortened to pass.
    7. selection               subsets of another accepted set are dropped; then
                               (default) greedy conflict resolution so that no
                               detection is in two reported tracklets.

What it does NOT do
  - No orbit determination. A tracklet is a statement about sky-plane motion over
    the arc, nothing more.
  - No new-asteroid claim, and no claim of any kind about a real object. A
    tracklet that passes every test is still only "consistent with the motion
    model within the stated errors"; it can be chance alignment.
  - No false-alarm probability. fit_p_value is a goodness-of-fit level under
    Gaussian errors (the probability that a TRUE track is rejected), not a
    false-link rate; false links are measured only by injection on synthetic data.
  - Slow movers. Objects slower than about 1 arcsec/h (TNOs at 40 au move
    ~0.6"/h at quadrature; a distant "Planet X" 0.01-0.3"/h) move by less than a
    few times the astrometric error between SPHEREx visits. They cannot be
    separated from fixed sources by this method and we do not claim to find
    them; they need long-baseline or shift-and-stack methods.

Honest limits (also in the M3 linking design notes)
  - There is NO real moving-object discovery from this engine. Real data used so
    far are the project's own measured positions of KNOWN asteroids (Kleopatra,
    Tamriko, Eros; submission/evidence/), used as regression tests.
  - Curvature, not spacecraft parallax, is the dominant departure from linear
    motion on multi-day arcs: for (216) Kleopatra over 75 h the Horizons
    geocentric track departs from a straight line by 7.07" rms (0.010" after a
    quadratic), while the non-linear part of the SPHEREx-minus-geocentre
    parallax is ~0.5" rms. The default accel_sigma (0.03"/h^2) is the main-belt
    scale (Kleopatra: 0.031"/h^2 measured on the Horizons track).
  - Error model: the default systematic_arcsec = 0.4 is a MODEL-ERROR ALLOWANCE,
    added in quadrature to the formal error. In the observed frame it mostly
    absorbs the spacecraft parallax that the quadratic cannot follow (0.49-0.52"
    rms for Kleopatra/Tamriko, 0.94" for Eros); the mover-vs-Horizons residual
    itself is only ~0.17". It is not a calibrated astrometric error. With the
    parallax removed (link_distance_grid) 0.15" suffices for the bright targets;
    an S/N-dependent model is not implemented. Heavier-than-Gaussian tails remain.
  - Spacecraft parallax: SPHEREx (|r| ~ 7000 km) sees a parallax of up to
    arcsin(|r|/D) (~4.8" at 2 au, ~20" at 0.47 au) that varies with the 95 min
    orbit. observer_to_geocentric() removes it for a HYPOTHESISED distance and
    link_distance_grid() runs the engine over a coarse 1/D grid and pools the
    results; this multiplies the number of hypotheses tried (and so the chance of
    a false link) by about the grid size. The heliocentric (r, rdot) transform of
    Holman2018 is optional future work for longer arcs, not implemented.
  - Time: input MJD is UTC (SPHEREx TIMESYS = 'UTC', MJD-AVG). We convert to TT
    with astropy for every interval; TDB - TT (< 2 ms) is ignored.
  - Frame: ICRS for RA/Dec; observer vectors are geocentric with ICRS-aligned
    axes (the header and Horizons vectors agree to ~1.9 km, an along-track
    timing offset of ~0.25 s).

Methods followed (bibliography keys, verified entries only): Kubica2007 (kd-tree
linking, tracklets), Denneau2013 (MOPS stages; we only do the tracklet stage),
Holman2018 (HelioLinC; only its hypothesised-distance idea is used, for the
parallax grid; the (r, rdot) transform is not implemented). Heinze2022 is UNVERIFIED in the project bibliography
and is not relied on.

Stage: Verify, Challenge.
Inputs: detection table (RA/Dec, epoch, uncertainty, detector, ids).
Outputs: tracklets and their fit diagnostics (EXPERIMENTAL).
"""

from __future__ import annotations

import itertools
import math
from dataclasses import asdict, dataclass, field

import numpy as np
from scipy import stats
from scipy.spatial import cKDTree

from .motion import to_plane

ARCSEC_PER_RAD = 180.0 / math.pi * 3600.0
AU_KM = 149_597_870.7
INDEX_METHODS = ("kdtree", "healpix", "allpairs")


def k_from_miss_prob(p: float) -> float:
    """Radius, in units of the per-axis sigma, that a 2-D Gaussian offset exceeds with probability p.

    For an isotropic 2-D Gaussian with per-axis sigma s the offset length r has
    the Rayleigh distribution, P(r > k s) = exp(-k^2 / 2). Every tolerance in
    this module is k * sigma with k chosen from a stated miss probability, never
    tuned on the data. p = 1e-3 gives k = 3.717.
    """
    if not 0.0 < p < 1.0:
        raise ValueError("miss probability must be in (0, 1)")
    return math.sqrt(-2.0 * math.log(p))


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------

# Unit vectors on the sky for positions in degrees.
def radec_to_unit(ra_deg, dec_deg) -> np.ndarray:
    ra, dec = np.radians(np.asarray(ra_deg, float)), np.radians(np.asarray(dec_deg, float))
    return np.stack([np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)], axis=-1)


# Right ascension and declination in degrees for unit vectors.
def unit_to_radec(u) -> tuple[np.ndarray, np.ndarray]:
    u = np.asarray(u, float)
    n = np.linalg.norm(u, axis=-1)
    ra = np.degrees(np.arctan2(u[..., 1], u[..., 0])) % 360.0
    dec = np.degrees(np.arcsin(np.clip(u[..., 2] / n, -1.0, 1.0)))
    return ra, dec


def angle_arcsec(u, v) -> np.ndarray:
    """Angle between unit vectors, stable at small separations (chord form)."""
    c = np.linalg.norm(np.asarray(u) - np.asarray(v), axis=-1)
    return 2.0 * np.arcsin(np.clip(c / 2.0, 0.0, 1.0)) * ARCSEC_PER_RAD


# Straight-line distance between two unit vectors for an angle in arcseconds.
def _chord(theta_arcsec):
    return 2.0 * np.sin(np.minimum(np.asarray(theta_arcsec, float) / ARCSEC_PER_RAD, math.pi) / 2.0)


def parallax_bound_arcsec(observer_distance_km: float, object_distance_au) -> np.ndarray:
    """Largest angle between the observer-centred and geocentric directions.

    For an object at geocentric distance D and an observer at |r| from the
    geocentre (r < D), the two directions differ by at most arcsin(|r| / D),
    reached when r is perpendicular to the object's geocentric direction.
    """
    d = np.asarray(object_distance_au, float) * AU_KM
    if np.any(d <= observer_distance_km):
        raise ValueError("object must be farther from the geocentre than the observer")
    return np.degrees(np.arcsin(observer_distance_km / d)) * 3600.0


def geocentric_to_observer(ra_g, dec_g, distance_au, obs_xyz_km):
    """Direction seen by an observer at obs_xyz_km (geocentric, ICRS axes).

    The object is at D * u_g from the geocentre; the observer sees D * u_g - r.
    Light-time differences between the two vantage points (|r| / c ~ 0.02 s) are
    ignored. Returns (ra, dec) in degrees.
    """
    ug = radec_to_unit(ra_g, dec_g)
    d = np.asarray(distance_au, float)[..., None] * AU_KM
    return unit_to_radec(d * ug - np.asarray(obs_xyz_km, float))


def observer_to_geocentric(ra_o, dec_o, obs_xyz_km, distance_au):
    """Inverse of geocentric_to_observer for a HYPOTHESISED geocentric distance D.

    We solve |r + s u_o| = D for the observer-centred range s > 0 and return the
    direction of r + s u_o. With the true D this removes the parallax exactly;
    with a wrong D a residual of order |r| |1/D_true - 1/D| remains.
    """
    uo = radec_to_unit(ra_o, dec_o)
    r = np.asarray(obs_xyz_km, float)
    d = np.asarray(distance_au, float) * AU_KM
    ru = np.sum(r * uo, axis=-1)
    rr = np.sum(r * r, axis=-1)
    disc = ru ** 2 - rr + d ** 2
    if np.any(disc < 0):
        raise ValueError("hypothesised distance is inside the observer's orbit")
    s = -ru + np.sqrt(disc)
    return unit_to_radec(r + s[..., None] * uo)


def observer_state_from_header(header) -> dict:
    """Spacecraft geocentric state at mid-exposure from a SPHEREx Level-2 IMAGE header.

    Raises KeyError if the cards are absent and ValueError if the stated frame,
    time scale or sky frame is not the one we assume.
    """
    sysname = str(header["XYZ_SC_SYSTEM"]).strip().upper()
    if sysname != "GEOCENTER":
        raise ValueError(f"unexpected XYZ_SC_SYSTEM {sysname!r}")
    if str(header["TIMESYS"]).strip().upper() != "UTC":
        raise ValueError("unexpected TIMESYS")
    if str(header.get("RADESYS", "ICRS")).strip().upper() != "ICRS":
        raise ValueError("unexpected RADESYS")
    return {"mjd_utc_mid": float(header["MJD-AVG"]),
            "xyz_km": [float(header[k]) for k in ("X_SC", "Y_SC", "Z_SC")],
            "vxyz_km_s": [float(header[k]) for k in ("VX_SC", "VY_SC", "VZ_SC")],
            "xyz_km_start": [float(header[k]) for k in ("X_SC_START", "Y_SC_START", "Z_SC_START")],
            "xyz_km_end": [float(header[k]) for k in ("X_SC_END", "Y_SC_END", "Z_SC_END")],
            "exposure_s": float(header.get("XPOSURE", float("nan"))),
            "frame": "geocentric, axes assumed ICRS-aligned", "time_scale": "UTC"}


def utc_to_tt_mjd(mjd_utc) -> np.ndarray:
    """MJD(UTC) -> MJD(TT) with astropy (leap seconds included, no network)."""
    from astropy.time import Time
    return np.atleast_1d(Time(np.asarray(mjd_utc, float), format="mjd", scale="utc").tt.mjd)


def observer_barycentric_km(mjd_utc, obs_xyz_km) -> np.ndarray:
    """Barycentric ICRS position (km) of an observer given its geocentric position.

    Earth from astropy's built-in ephemeris (ERFA epv00) at TDB; no download.
    Not needed for sky-plane linking; provided so that a heliocentric reduction
    can start from an explicit, checked observer position.
    """
    from astropy.coordinates import get_body_barycentric, solar_system_ephemeris
    from astropy.time import Time
    t = Time(np.atleast_1d(np.asarray(mjd_utc, float)), format="mjd", scale="utc").tdb
    with solar_system_ephemeris.set("builtin"):
        e = get_body_barycentric("earth", t).xyz.to("km").value.T
    return e + np.atleast_2d(np.asarray(obs_xyz_km, float))


def _earth_heliocentric_lowprec_au(mjd_tt) -> np.ndarray:
    """VERIFICATION ONLY: Earth's heliocentric ICRS-axes position (au), low precision.

    Our own implementation of the Astronomical Almanac low-precision solar
    coordinates (mean equinox of date, about 0.01 deg), with the ecliptic
    longitude precessed to J2000 by the general precession (1.39697 deg per
    Julian century) and rotated to equatorial axes with the J2000 obliquity.
    Independent of ERFA; used to check observer_barycentric_km to ~1e-4 au plus
    the Sun's barycentric offset (< 0.01 au).
    """
    n = np.asarray(mjd_tt, float) - 51544.5
    L = np.radians((280.460 + 0.9856474 * n) % 360.0)
    g = np.radians((357.528 + 0.9856003 * n) % 360.0)
    lam = L + np.radians(1.915) * np.sin(g) + np.radians(0.020) * np.sin(2 * g)
    lam = lam - np.radians(1.39697 * n / 36525.0)
    R = 1.00014 - 0.01671 * np.cos(g) - 0.00014 * np.cos(2 * g)
    eps = np.radians(23.4392911)
    sun = np.stack([R * np.cos(lam), R * np.sin(lam) * np.cos(eps), R * np.sin(lam) * np.sin(eps)], axis=-1)
    return -sun


# ---------------------------------------------------------------------------
# Detection table
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Detections:
    """Validated detection table in canonical order (mjd, exposure_id, det_id).

    Columns: det_id (unique str), ra/dec (deg, ICRS), mjd_utc (mid-exposure),
    sigma_arcsec (1-sigma per axis, > 0), exposure_id (str), detector (str),
    source_id (str, '' if unknown; carried, never used), obs_xyz_km (n x 3,
    geocentric ICRS-aligned, NaN if unknown).
    """

    det_id: np.ndarray
    ra: np.ndarray
    dec: np.ndarray
    mjd_utc: np.ndarray
    sigma_arcsec: np.ndarray
    exposure_id: np.ndarray
    detector: np.ndarray
    source_id: np.ndarray
    obs_xyz_km: np.ndarray

    # Number of detections.
    def __len__(self):
        return len(self.det_id)

    # Subset of the detections at the given indices.
    def take(self, idx) -> Detections:
        idx = np.asarray(idx, int)
        return Detections(*(getattr(self, f)[idx] for f in self.__dataclass_fields__))


def make_detections(*, det_id, ra, dec, mjd_utc, sigma_arcsec, exposure_id, detector=None,
                    source_id=None, obs_xyz_km=None, epoch_tol_s: float = 1.0) -> Detections:
    """Validate the input columns and return them in canonical order.

    Refuses: non-unique or empty ids, non-finite or out-of-range coordinates,
    non-positive or non-finite sigma, non-finite times, and an exposure whose
    detections disagree in time by more than epoch_tol_s (one exposure has one
    mid time).
    """
    det_id = np.asarray([str(x) for x in det_id])
    n = det_id.size
    ra, dec = np.asarray(ra, float), np.asarray(dec, float)
    mjd, sig = np.asarray(mjd_utc, float), np.asarray(sigma_arcsec, float)
    exp = np.asarray([str(x) for x in exposure_id])
    detc = np.asarray([""] * n if detector is None else [str(x) for x in detector])
    src = np.asarray([""] * n if source_id is None else [str(x) for x in source_id])
    obs = np.full((n, 3), np.nan) if obs_xyz_km is None else np.asarray(obs_xyz_km, float).reshape(n, 3)
    for name, a in (("ra", ra), ("dec", dec), ("mjd_utc", mjd), ("sigma_arcsec", sig), ("exposure_id", exp),
                    ("detector", detc), ("source_id", src)):
        if a.shape != (n,):
            raise ValueError(f"column {name} has length {a.shape}, expected {n}")
    if np.unique(det_id).size != n or (n and min(len(x) for x in det_id) == 0):
        raise ValueError("det_id must be unique and non-empty")
    if not (np.all(np.isfinite(ra)) and np.all(np.isfinite(dec)) and np.all(np.abs(dec) <= 90.0)):
        raise ValueError("ra/dec must be finite with |dec| <= 90")
    ra = ra % 360.0
    if not np.all(np.isfinite(mjd)):
        raise ValueError("mjd_utc must be finite")
    if not (np.all(np.isfinite(sig)) and np.all(sig > 0)):
        raise ValueError("sigma_arcsec must be finite and > 0")
    if n and min(len(x) for x in exp) == 0:
        raise ValueError("exposure_id must be non-empty")
    order = np.lexsort((det_id, exp, mjd))
    d = Detections(det_id[order], ra[order], dec[order], mjd[order], sig[order], exp[order], detc[order],
                   src[order], obs[order])
    # We check that an exposure has a single time: the edge rule (different
    # exposures, strictly later time) relies on it.
    for e in np.unique(d.exposure_id):
        t = d.mjd_utc[d.exposure_id == e]
        if (t.max() - t.min()) * 86400.0 > epoch_tol_s:
            raise ValueError(f"exposure {e} spans more than epoch_tol_s in time")
    return d



# ---------------------------------------------------------------------------
# Parameters and results
# ---------------------------------------------------------------------------

# We use 0.4 arcsec as a model-error ALLOWANCE, not as a measured astrometric
# error. The number came from the field-star statistic floor_arcsec_bright_snr_ge_20
# (0.398" in the Kleopatra field, dominated by S/N 20-50 stars), but what it
# absorbs for a mover in the observed frame is the un-modelled spacecraft
# parallax (~0.5" rms); the mover-vs-Horizons residual is ~0.17". With the
# parallax removed by link_distance_grid we use 0.15".
SPHEREX_SYSTEMATIC_FLOOR_ARCSEC = 0.4
# We take the default acceleration scale from two-body geometry: main-belt
# objects at quadrature curve by ~0.03"/h^2 on the sky (the Horizons track of
# (216) Kleopatra over 75 h gives 0.031"/h^2).
MAIN_BELT_ACCEL_SIGMA_ARCSEC_H2 = 0.03


@dataclass(frozen=True)
class LinkParams:
    """Every tolerance of the engine. Units are in the names.

    v_max_arcsec_h and dt_max_hours have no default on purpose: the rate bound
    and the largest gap that may be bridged define which movers can be found
    and are the caller's stated choice, not a science claim of this module.
    """

    v_max_arcsec_h: float
    dt_max_hours: float
    v_min_arcsec_h: float = 0.0
    dt_min_hours: float = 0.01               # edges need t_j - t_i >= this (> epoch_tol)
    min_detections: int | None = None        # distinct-epoch nodes; None -> 5 with an acceleration prior, else 4
    min_visits: int = 3                      # distinct visits (groups closer than visit_gap_hours)
    visit_gap_hours: float = 1.0
    edge_miss_prob: float = 1e-3             # per true pair
    gate_miss_prob: float = 1e-3             # grow mode: per true extension
    triple_miss_prob: float = 1e-3           # exhaustive mode: per true consecutive triple
    fit_p_value: float = 1e-3                # chi2 level: probability of rejecting a TRUE track
    accel_sigma_arcsec_h2: float = MAIN_BELT_ACCEL_SIGMA_ARCSEC_H2   # prior, per axis; 0 = linear
    systematic_arcsec: float = SPHEREX_SYSTEMATIC_FLOOR_ARCSEC       # added in quadrature
    epoch_tol_s: float = 1.0                 # "same epoch" for duplicates
    duplicate_miss_prob: float = 1e-3
    stationary_dt_hours: float | None = None # None (default) disables stationary rejection
    stationary_miss_prob: float = 1e-3
    stationary_min_recurrences: int = 1
    geometry: str = "as_observed"            # or "geocentric_at_distance"
    distance_au: float | None = None
    index: str = "kdtree"
    mode: str = "grow"                       # "grow" (default) or "exhaustive" (small inputs)
    max_expansions: int = 2_000_000          # grow mode: refuse above this many gate evaluations
    max_paths: int = 200_000                 # exhaustive mode: refuse above this DP path count
    max_skips: int = 1                       # grow mode: gated epochs a path may pass over (diversion guard)
    reattach: bool = True                    # grow mode: re-attach gated nodes against the final fit
    report: str = "maximal"                  # or "all"
    resolve_conflicts: bool = True

    # Checks that the speed and time limits are positive.
    def __post_init__(self):
        if not (self.v_max_arcsec_h > 0 and self.dt_max_hours > 0):
            raise ValueError("v_max_arcsec_h and dt_max_hours must be > 0")
        if not 0 <= self.v_min_arcsec_h < self.v_max_arcsec_h:
            raise ValueError("need 0 <= v_min < v_max")
        if self.dt_min_hours * 3600.0 <= self.epoch_tol_s or self.dt_min_hours >= self.dt_max_hours:
            raise ValueError("need epoch_tol_s < dt_min_hours < dt_max_hours")
        if self.accel_sigma_arcsec_h2 < 0:
            raise ValueError("accel_sigma_arcsec_h2 must be >= 0")
        # We need 5 nodes whenever the acceleration is free: over 30-48 h gaps the
        # prior allows +-25-35", so a quadratic passes through almost any 4 points
        # and pure-clutter 4-chains are accepted at ~0.22-0.28 per synthetic
        # 0.25 deg^2 control field (rate ~ clutter^4). With 5 nodes the
        # semi-analytic rate is ~1e-4 per field.
        need = 5 if self.accel_sigma_arcsec_h2 > 0 else 4
        if self.min_detections is None:
            object.__setattr__(self, "min_detections", need)
        if self.min_detections < need:
            raise ValueError(f"min_detections must be >= {need} (4 without an acceleration prior, "
                             "5 with one; a 3-point fit is the triple test again)")
        if self.max_skips < 0:
            raise ValueError("max_skips must be >= 0")
        if self.min_visits < 1 or self.visit_gap_hours <= 0:
            raise ValueError("need min_visits >= 1 and visit_gap_hours > 0")
        if self.accel_sigma_arcsec_h2 < 0 or self.systematic_arcsec < 0:
            raise ValueError("accel_sigma_arcsec_h2 and systematic_arcsec must be >= 0")
        if self.stationary_dt_hours is not None and self.stationary_dt_hours <= 0:
            raise ValueError("stationary_dt_hours must be > 0 or None")
        if self.geometry not in ("as_observed", "geocentric_at_distance"):
            raise ValueError("unknown geometry")
        if self.geometry == "geocentric_at_distance" and not (self.distance_au and self.distance_au > 0):
            raise ValueError("geocentric_at_distance needs distance_au > 0")
        if self.index not in INDEX_METHODS:
            raise ValueError("unknown index")
        if self.mode not in ("grow", "exhaustive"):
            raise ValueError("mode must be 'grow' or 'exhaustive'")
        if self.report not in ("maximal", "all"):
            raise ValueError("report must be 'maximal' or 'all'")

    @property
    def k_edge(self):
        return k_from_miss_prob(self.edge_miss_prob)

    @property
    def k_gate(self):
        return k_from_miss_prob(self.gate_miss_prob)

    @property
    def k_triple(self):
        return k_from_miss_prob(self.triple_miss_prob)


# A candidate moving object: the detections it links, its fitted motion and its quality numbers.
@dataclass
class Tracklet:
    det_ids: tuple                 # node representatives, time order
    duplicates: tuple              # per node: other ids combined into it (same epoch, same place)
    n: int                         # distinct-epoch nodes
    n_detections: int              # nodes + combined duplicates
    n_visits: int
    mjd_utc_first: float
    mjd_utc_last: float
    arc_hours: float
    ra_ref: float                  # fitted position at t_ref (deg, linking frame)
    dec_ref: float
    mjd_utc_ref: float
    rate_ra_cosdec_arcsec_h: float
    rate_dec_arcsec_h: float
    rate_err_arcsec_h: float       # per axis (equal weights on both axes)
    accel_ra_cosdec_arcsec_h2: float
    accel_dec_arcsec_h2: float
    accel_err_arcsec_h2: float
    accel_sigma_prior_arcsec_h2: float
    chi2: float                    # includes the acceleration prior term
    dof: int
    fit_p_value: float
    max_norm_resid: float
    robust_rate_arcsec_h: tuple    # Huber IRLS diagnostic
    n_huber_downweighted: int
    n_trimmed: int = 0             # always 0: the engine never trims
    distance_au_hypothesis: float | None = None   # NUISANCE VALUE set by link_distance_grid: the D at which this tracklet was linked, not a measured distance

    @property
    def rate_arcsec_h(self):
        return math.hypot(self.rate_ra_cosdec_arcsec_h, self.rate_dec_arcsec_h)

    # The tracklet as a plain dictionary with its total rate.
    def as_dict(self):
        d = asdict(self)
        d["rate_arcsec_h"] = self.rate_arcsec_h
        return d


# Everything a linking run returns: status, tracklets, ids of stationary detections and counts.
@dataclass
class LinkResult:
    status: str                    # OK | BUDGET_EXCEEDED
    tracklets: list
    n_input: int
    n_duplicates_merged: int
    n_stationary: int
    n_active: int
    n_edges: int
    n_triples: int                 # exhaustive mode only
    n_paths_counted: float         # exhaustive: DP count of constrained paths; grow: distinct grown paths
    n_expansions: int              # grow: gate evaluations
    n_paths_fitted: int
    n_paths_accepted: int
    accepted_paths: list = field(default_factory=list)   # det_id tuples before maximal/conflict selection
    stationary_ids: list = field(default_factory=list)
    stationary_rate_limit_arcsec_h: float | None = None
    timings_s: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)
    n_reattached: int = 0          # grow mode: nodes added to accepted paths by reattach_path()
    hypothesis_status: list = field(default_factory=list)   # link_distance_grid: (distance_au, status) per hypothesis

    # The result as a dictionary without the large lists.
    def summary(self):
        d = {k: v for k, v in asdict(self).items() if k not in ("tracklets", "stationary_ids", "accepted_paths")}
        d["n_tracklets"] = len(self.tracklets)
        return d


# ---------------------------------------------------------------------------
# Spatial index: candidate pairs (i < j in canonical order) within a per-point radius
# ---------------------------------------------------------------------------

# Pairs of detections closer than the radius, found with a k-d tree.
def _pairs_kdtree(u, radius_arcsec):
    tree = cKDTree(u)
    # We add a relative margin of 1e-9 to the chord so that rounding in the
    # tree never drops a pair the exact test in candidate_pairs would keep.
    chord = _chord(radius_arcsec) * (1 + 1e-9) + 1e-15
    if chord.max() <= 2.0 * np.median(chord):
        # We use one fixed-radius pair query (C loop, array output) when the
        # radii are similar; the superset is at most ~4x the area of the exact one.
        pr = tree.query_pairs(float(chord.max()), output_type="ndarray")
        return pr[:, 0], pr[:, 1]
    nb = tree.query_ball_point(u, r=chord, return_sorted=False)
    lens = np.fromiter((len(x) for x in nb), int, len(nb))
    i = np.repeat(np.arange(len(u)), lens)
    j = np.fromiter(itertools.chain.from_iterable(nb), int, int(lens.sum()))
    keep = j > i
    return i[keep], j[keep]


# Pairs of detections closer than the radius, found with a HEALPix grid.
def _pairs_healpix(u, radius_arcsec):
    import astropy.units as un
    from astropy_healpix import HEALPix
    n = len(u)
    if n == 0:
        return np.empty(0, int), np.empty(0, int)
    ra, dec = unit_to_radec(u)
    med = float(np.median(radius_arcsec)) if n else 1.0
    # We pick the finest nside whose pixels are still about as large as the
    # typical search radius, so one cone touches a handful of pixels.
    nside = 1
    while nside < 2 ** 20 and HEALPix(nside=nside * 2).pixel_resolution.to(un.arcsec).value >= med:
        nside *= 2
    hp = HEALPix(nside=nside, order="nested")
    pix = np.asarray(hp.lonlat_to_healpix(ra * un.deg, dec * un.deg))
    # cone_search returns pixels whose CENTRE is inside the cone (checked: not
    # inclusive). We therefore widen every cone by the largest distance between
    # an occupied point and its own pixel centre, computed exactly from the data.
    clon, clat = hp.healpix_to_lonlat(pix)
    pad = float(angle_arcsec(u, radec_to_unit(clon.to(un.deg).value, clat.to(un.deg).value)).max())
    order = np.argsort(pix, kind="stable")
    sp = pix[order]
    uniq, first = np.unique(sp, return_index=True)
    last = np.append(first[1:], sp.size)
    bucket = {int(p): order[a:b] for p, a, b in zip(uniq, first, last)}
    ii, jj = [], []
    for k in range(n):
        cone = hp.cone_search_lonlat(ra[k] * un.deg, dec[k] * un.deg,
                                     (radius_arcsec[k] + pad) * (1 + 1e-9) * un.arcsec)
        cand = [bucket[int(p)] for p in cone if int(p) in bucket]
        if not cand:
            continue
        c = np.concatenate(cand)
        c = c[c > k]
        ii.append(np.full(c.size, k))
        jj.append(c)
    if not ii:
        return np.empty(0, int), np.empty(0, int)
    i, j = np.concatenate(ii), np.concatenate(jj)
    o = np.lexsort((j, i))
    return i[o], j[o]


# Pairs of detections closer than the radius, found by testing all pairs in blocks.
def _pairs_allpairs(u, radius_arcsec, chunk=None):
    n = len(u)
    # We bound the temporary block to about 4e6 pairs (~100 MB of float64).
    chunk = chunk or max(1, int(4_000_000 // max(n, 1)))
    ii, jj = [], []
    for a in range(0, n, chunk):
        b = min(n, a + chunk)
        ang = angle_arcsec(u[a:b, None, :], u[None, :, :])
        ok = ang <= radius_arcsec[a:b, None] * (1 + 1e-9)
        i, j = np.nonzero(ok)
        i = i + a
        keep = j > i
        ii.append(i[keep]), jj.append(j[keep])
    if not ii:
        return np.empty(0, int), np.empty(0, int)
    return np.concatenate(ii), np.concatenate(jj)


def candidate_pairs(u, radius_arcsec, method="kdtree"):
    """All pairs (i < j) with angle(u_i, u_j) <= radius_arcsec[i], sorted by (i, j).

    Each method first returns a superset; we then apply the same exact test to
    all of them, so the three methods must return identical arrays (tested).
    """
    radius_arcsec = np.asarray(radius_arcsec, float)
    # We return empty index arrays for zero points, because the KD-tree radius bound takes a maximum over an empty array.
    if len(u) == 0:
        if method not in ("kdtree", "healpix", "allpairs"):
            raise ValueError(method)
        return np.empty(0, int), np.empty(0, int)
    if method == "kdtree":
        i, j = _pairs_kdtree(u, radius_arcsec)
    elif method == "healpix":
        i, j = _pairs_healpix(u, radius_arcsec)
    elif method == "allpairs":
        i, j = _pairs_allpairs(u, radius_arcsec)
    else:
        raise ValueError(method)
    keep = angle_arcsec(u[i], u[j]) <= radius_arcsec[i] * (1 + 1e-9)
    i, j = i[keep], j[keep]
    o = np.lexsort((j, i))
    return i[o], j[o]



# ---------------------------------------------------------------------------
# Preprocessing: duplicates, stationary sources, visits
# ---------------------------------------------------------------------------

# Groups of connected items from a list of links, using union-find.
def _union_find(n, i, j):
    parent = np.arange(n)

    # Union-find lookup with path compression.
    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for a, b in zip(i, j):
        ra_, rb = find(a), find(b)
        if ra_ != rb:
            parent[max(ra_, rb)] = min(ra_, rb)
    return np.array([find(a) for a in range(n)])


def merge_duplicates(det: Detections, t_tt, u, sig, p: LinkParams):
    """Representative index per detection (itself if not a duplicate).

    Two detections are the same-epoch duplicate of each other when their times
    agree within epoch_tol_s and their separation is <= k * sqrt(s_i^2 + s_j^2),
    k from duplicate_miss_prob (s includes the systematic floor). Groups are
    transitive (union-find). The representative, which only names the node,
    is the member with the smallest sigma, ties by det_id; combine_duplicates()
    then uses every member.
    """
    n = len(det)
    k = k_from_miss_prob(p.duplicate_miss_prob)
    smax = float(sig.max()) if n else 0.0
    i, j = candidate_pairs(u, k * np.sqrt(sig ** 2 + smax ** 2), p.index)
    # We merge two detections only if their epochs agree and their separation is within k combined sigmas,
    # so the chance of splitting a true duplicate is set by duplicate_miss_prob rather than a fixed radius.
    ok = (np.abs(t_tt[j] - t_tt[i]) * 86400.0 <= p.epoch_tol_s) & \
         (angle_arcsec(u[i], u[j]) <= k * np.sqrt(sig[i] ** 2 + sig[j] ** 2))
    root = _union_find(n, i[ok], j[ok])
    rep = np.arange(n)
    order = np.lexsort((det.det_id, sig, root))
    r_sorted = root[order]
    first = np.r_[True, r_sorted[1:] != r_sorted[:-1]]
    # We sort by (group, sigma, det_id), so the first member of each group is
    # its representative: smallest sigma, ties by det_id.
    leader = order[first][np.cumsum(first) - 1]
    rep[order] = leader
    return rep


def combine_duplicates(rep, u, sigma_formal, systematic):
    """Combined unit vector and total sigma for every node (meaningful at representatives).

    We average the members' unit vectors with inverse-variance weights from
    their FORMAL errors and add the systematic floor afterwards, in quadrature,
    without dividing it by the number of members: we do not assume that the
    systematic errors of two detectors are independent.
    """
    n = rep.size
    w = 1.0 / sigma_formal ** 2
    acc = np.zeros((n, 3))
    np.add.at(acc, rep, u * w[:, None])
    wsum = np.zeros(n)
    np.add.at(wsum, rep, w)
    has = wsum > 0
    uc = u.copy()
    uc[has] = acc[has] / np.linalg.norm(acc[has], axis=1)[:, None]
    sf = sigma_formal.copy()
    # We combine members by inverse-variance weights, so the formal error is 1/sqrt(sum of weights).
    sf[has] = 1.0 / np.sqrt(wsum[has])
    # We add the systematic floor in quadrature because it does not average down with more members.
    return uc, np.sqrt(sf ** 2 + systematic ** 2)


def stationary_rate_limit(t_tt, sig, p: LinkParams) -> float:
    """Rate (arcsec/h) below which a REAL mover may be flagged stationary, for this cadence.

    The rule compares detections at least stationary_dt_hours apart, so the
    shortest such gap that the input actually contains, dt_eff, sets the limit.
    A mover at rate v is flagged with probability <= stationary_miss_prob only
    when v * dt_eff exceeds the flag radius k * sqrt(2) * s by a further
    k * sqrt(2) * s, so we return 2 k sqrt(2) s90 / dt_eff, with s90 the 90th
    percentile of the sigmas (heavier-tailed sigmas raise it). Returns 0.0 if no
    pair of epochs is that far apart (the rule cannot fire) or the rule is off.
    """
    if p.stationary_dt_hours is None or len(t_tt) == 0:
        return 0.0
    tu = np.unique(np.asarray(t_tt, float)) * 24.0
    j = np.searchsorted(tu, tu + p.stationary_dt_hours - 1e-9)
    ok = j < tu.size
    if not ok.any():
        return 0.0
    dt_eff = float(np.min(tu[j[ok]] - tu[ok]))
    k = k_from_miss_prob(p.stationary_miss_prob)
    return 2.0 * k * math.sqrt(2.0) * float(np.percentile(sig, 90)) / dt_eff


def flag_stationary(t_tt, u, sig, active, p: LinkParams):
    """True for active detections that recur at the same position at a clearly different time.

    Rule: i is stationary if at least `stationary_min_recurrences` other active
    detections j have |t_j - t_i| >= stationary_dt_hours and separation
    <= k * sqrt(s_i^2 + s_j^2), k from stationary_miss_prob. link_detections()
    refuses to use the rule when v_min is below stationary_rate_limit().
    """
    n = len(t_tt)
    out = np.zeros(n, bool)
    if p.stationary_dt_hours is None or n == 0 or not np.any(active):
        return out
    k = k_from_miss_prob(p.stationary_miss_prob)
    idx = np.nonzero(active)[0]
    s = sig[idx]
    i, j = candidate_pairs(u[idx], k * np.sqrt(s ** 2 + s.max() ** 2), p.index)
    ok = (np.abs(t_tt[idx][j] - t_tt[idx][i]) * 24.0 >= p.stationary_dt_hours) & \
         (angle_arcsec(u[idx][i], u[idx][j]) <= k * np.sqrt(s[i] ** 2 + s[j] ** 2))
    cnt = np.bincount(i[ok], minlength=idx.size) + np.bincount(j[ok], minlength=idx.size)
    out[idx] = cnt >= p.stationary_min_recurrences
    return out


def visit_ids(t_tt, gap_hours):
    """Visit number per detection: epochs closer than gap_hours (in time order) share a visit."""
    t = np.asarray(t_tt, float) * 24.0
    if t.size == 0:
        return np.empty(0, int)
    tu = np.unique(t)
    vid = np.r_[0, np.cumsum(np.diff(tu) > gap_hours)]
    return vid[np.searchsorted(tu, t)]


# ---------------------------------------------------------------------------
# Edges, triples, DP (the DP serves exhaustive mode)
# ---------------------------------------------------------------------------

def edge_mask(i, j, t_tt, u, sig, exposure, p: LinkParams):
    """The exact edge rule (shared by every index method and by the brute force)."""
    dt = (t_tt[j] - t_tt[i]) * 24.0
    s = np.sqrt(sig[i] ** 2 + sig[j] ** 2)
    ang = angle_arcsec(u[i], u[j])
    # We widen the bound by the acceleration a path may have accumulated over
    # the gap (k * accel_sigma * dt^2 / 2): over a 30 h gap this is ~50".
    curv = p.k_edge * p.accel_sigma_arcsec_h2 * dt ** 2 / 2.0
    return ((dt >= p.dt_min_hours) & (dt <= p.dt_max_hours) & (exposure[i] != exposure[j])
            & (ang <= p.v_max_arcsec_h * dt + p.k_edge * s + curv)
            & (ang >= p.v_min_arcsec_h * dt - p.k_edge * s - curv))


def build_edges(t_tt, u, sig, exposure, p: LinkParams, method=None):
    """Directed edges (src, dst), src earlier, sorted by (src, dst)."""
    n = len(t_tt)
    if n == 0:
        return np.empty(0, int), np.empty(0, int)
    span_h = np.minimum(p.dt_max_hours, (t_tt.max() - t_tt) * 24.0)
    # We search from each detection with the largest radius any LATER partner
    # could need: v_max * dt + k * sqrt(s_i^2 + s_max^2) + k * accel * dt^2 / 2.
    rad = p.v_max_arcsec_h * span_h + p.k_edge * np.sqrt(sig ** 2 + sig.max() ** 2) \
        + p.k_edge * p.accel_sigma_arcsec_h2 * span_h ** 2 / 2.0
    i, j = candidate_pairs(u, rad, method or p.index)
    ok = edge_mask(i, j, t_tt, u, sig, exposure, p)
    return i[ok], j[ok]


def _tangent(u0, u):
    """Gnomonic offsets (arcsec) of unit vectors u about u0 (xi east, eta north)."""
    ra0 = math.atan2(u0[1], u0[0])
    dec0 = math.asin(max(-1.0, min(1.0, u0[2])))
    e = np.array([-math.sin(ra0), math.cos(ra0), 0.0])
    nvec = np.array([-math.sin(dec0) * math.cos(ra0), -math.sin(dec0) * math.sin(ra0), math.cos(dec0)])
    w = u @ u0
    return (u @ e) / w * ARCSEC_PER_RAD, (u @ nvec) / w * ARCSEC_PER_RAD


def triple_ok_matrix(h, i, js, t_tt, u, sig, p: LinkParams):
    """Velocity agreement of in-edges (h -> i) with out-edges (i -> j): |H| x |J| bool.

    Under the motion model the velocity change across the triple is
    a * (dt1 + dt2) / 2 with a ~ N(0, accel_sigma^2) per axis; we add that
    variance to the measurement variance of the two velocities.
    """
    xh, yh = _tangent(u[i], u[h])
    xj, yj = _tangent(u[i], u[js])
    dt1 = (t_tt[i] - t_tt[h]) * 24.0
    dt2 = (t_tt[js] - t_tt[i]) * 24.0
    v1x, v1y = -xh / dt1, -yh / dt1
    v2x, v2y = xj / dt2, yj / dt2
    dv = np.hypot(v2x[None, :] - v1x[:, None], v2y[None, :] - v1y[:, None])
    a, b = dt1[:, None], dt2[None, :]
    # We propagate the position errors of the three points into the velocity difference of the two legs.
    sv2 = (sig[h][:, None] / a) ** 2 + (sig[i] * (1 / a + 1 / b)) ** 2 + (sig[js][None, :] / b) ** 2
    # We allow for real acceleration (parallax, curvature) as an extra variance so true movers are not rejected.
    sv2 = sv2 + (p.accel_sigma_arcsec_h2 * (a + b) / 2.0) ** 2
    return dv <= p.k_triple * np.sqrt(sv2)


def triple_ok_scalar(h, i, j, t_tt, ra, dec, sig, p: LinkParams) -> bool:
    """Same rule as triple_ok_matrix, written independently with motion.to_plane (reference)."""
    xs, ys = to_plane(np.array([ra[h], ra[j]]), np.array([dec[h], dec[j]]), ra[i], dec[i])
    dt1, dt2 = (t_tt[i] - t_tt[h]) * 24.0, (t_tt[j] - t_tt[i]) * 24.0
    dv = math.hypot(xs[1] / dt2 + xs[0] / dt1, ys[1] / dt2 + ys[0] / dt1)
    sv2 = (sig[h] / dt1) ** 2 + (sig[i] * (1 / dt1 + 1 / dt2)) ** 2 + (sig[j] / dt2) ** 2 \
        + (p.accel_sigma_arcsec_h2 * (dt1 + dt2) / 2.0) ** 2
    return dv <= p.k_triple * math.sqrt(sv2)


def line_graph(n, src, dst, t_tt, u, sig, p: LinkParams):
    """Compatible consecutive edge pairs (CSR over edges) and a path-counting DP.

    counts[e, m] for m < L-2: number of triple-constrained paths with m + 2
    nodes ending with edge e; counts[e, L-2]: number with >= L nodes. Edges are
    processed node by node in canonical (time) order, so every predecessor's
    counts are final before they are used.
    """
    L = p.min_detections
    m_edges = src.size
    counts = np.zeros((m_edges, L - 1))
    counts[:, 0] = 1.0
    out_ptr = np.searchsorted(src, np.arange(n + 1))  # edges sorted by src
    in_order = np.lexsort((src, dst))
    in_ptr = np.searchsorted(dst[in_order], np.arange(n + 1))
    pe, pf = [], []
    for i in range(n):
        A = in_order[in_ptr[i]:in_ptr[i + 1]]
        B = np.arange(out_ptr[i], out_ptr[i + 1])
        if A.size == 0 or B.size == 0:
            continue
        M = triple_ok_matrix(src[A], i, dst[B], t_tt, u, sig, p)
        if not M.any():
            continue
        # We extend every compatible predecessor path by one node: a path with
        # m nodes ending in (h -> i) becomes one with m + 1 nodes ending in (i -> j).
        S = M.T.astype(float) @ counts[A]
        counts[B, 1:L - 2] = S[:, 0:L - 3]
        counts[B, L - 2] = S[:, L - 3] + S[:, L - 2]
        a, b = np.nonzero(M)
        pe.append(A[a]), pf.append(B[b])
    if pe:
        pe, pf = np.concatenate(pe), np.concatenate(pf)
    else:
        pe, pf = np.empty(0, int), np.empty(0, int)
    o = np.lexsort((pe, pf))
    pe, pf = pe[o], pf[o]
    ptr = np.searchsorted(pf, np.arange(m_edges + 1))
    return ptr, pe, counts


def enumerate_paths(src, dst, ptr, pred, L):
    """Every triple-constrained path with >= L nodes, as tuples of node indices in time order."""
    out = []
    for f in range(src.size):
        stack = [(f, [dst[f], src[f]])]
        while stack:
            e, rev = stack.pop()
            if len(rev) >= L:
                out.append(tuple(int(x) for x in reversed(rev)))
            for g in pred[ptr[e]:ptr[e + 1]]:
                stack.append((g, rev + [src[g]]))
    return out


# ---------------------------------------------------------------------------
# Motion model: linear + acceleration with a Gaussian prior
# ---------------------------------------------------------------------------

# Design matrix of the motion fit: position and rate, plus acceleration when it has a prior.
def _design(h, accel_sigma):
    h = np.asarray(h, float)
    X = np.empty(h.shape + (3 if accel_sigma > 0 else 2,))
    X[..., 0] = 1.0
    X[..., 1] = h
    if accel_sigma > 0:
        X[..., 2] = 0.5 * h * h
    return X


def _solve(h, x, y, w, accel_sigma):
    """Weighted LS with the acceleration prior; returns design, covariance (per axis), coefficients."""
    X = _design(h, accel_sigma)
    N = X.T @ (X * w[:, None])
    if accel_sigma > 0:
        # We add the prior a ~ N(0, accel_sigma^2) as one pseudo-observation per axis.
        N[2, 2] += 1.0 / accel_sigma ** 2
    cov = np.linalg.inv(N)
    return X, cov, cov @ (X.T @ (w * x)), cov @ (X.T @ (w * y))


def fit_motion(t_tt, u_path, sig, accel_sigma=0.0):
    """Weighted LS fit of tangent-plane position vs time (hours from the weighted mean time).

    Tangent point: the first detection. Model per axis: c0 + c1 t + a t^2 / 2,
    with prior a ~ N(0, accel_sigma^2); accel_sigma = 0 drops the a column.
    chi2 = sum of squared normalised residuals + prior term; dof = 2n - 4 in
    both cases (the prior adds one pseudo-observation and one parameter per
    axis). c1 is the rate at the reference time.
    """
    w = 1.0 / sig ** 2
    t_ref = float(np.sum(w * t_tt) / np.sum(w))
    h = (t_tt - t_ref) * 24.0
    x, y = _tangent(u_path[0], u_path)
    X, cov, cx, cy = _solve(h, x, y, w, accel_sigma)
    rx, ry = x - X @ cx, y - X @ cy
    chi2 = float(np.sum(w * (rx ** 2 + ry ** 2)))
    if accel_sigma > 0:
        chi2 += float((cx[2] ** 2 + cy[2] ** 2) / accel_sigma ** 2)
    return {"t_ref_tt": t_ref, "cx": cx, "cy": cy, "cov": cov, "chi2": chi2, "dof": 2 * len(h) - 4,
            "norm_resid": np.hypot(rx, ry) / sig, "X": X, "x": x, "y": y, "w": w, "sig": sig,
            "accel_sigma": accel_sigma}


def huber_rate(fit, c=1.345, n_iter=10):
    """Huber IRLS rate (arcsec/h) and number of down-weighted points (diagnostic only)."""
    X, x, y, w, sig, a = fit["X"], fit["x"], fit["y"], fit["w"], fit["sig"], fit["accel_sigma"]
    wr = np.ones_like(w)
    hx, hy = fit["cx"], fit["cy"]
    for _ in range(n_iter):
        r = np.hypot(x - X @ hx, y - X @ hy) / sig
        new = np.where(r <= c, 1.0, c / np.maximum(r, 1e-12))
        if np.max(np.abs(new - wr)) < 1e-6:
            break
        wr = new
        ww = w * wr
        A = X.T @ (X * ww[:, None])
        if a > 0:
            A[2, 2] += 1.0 / a ** 2
        hx = np.linalg.solve(A, X.T @ (ww * x))
        hy = np.linalg.solve(A, X.T @ (ww * y))
    return (float(hx[1]), float(hy[1])), int(np.sum(wr < 1.0))


def accept_path(path, t_tt, u, sig, visit, p: LinkParams, min_n: int | None = None):
    """Final acceptance of one node path; returns (fit, p_value) or None. No trimming.

    min_n (internal) lowers the node minimum for re-attachment seeds only."""
    pa = np.asarray(path)
    if pa.size < (min_n or p.min_detections) or np.unique(visit[pa]).size < p.min_visits:
        return None
    fit = fit_motion(t_tt[pa], u[pa], sig[pa], p.accel_sigma_arcsec_h2)
    pv = float(stats.chi2.sf(fit["chi2"], fit["dof"]))
    if pv < p.fit_p_value:
        return None
    rate = math.hypot(fit["cx"][1], fit["cy"][1])
    err = p.k_edge * math.sqrt(fit["cov"][1, 1])
    # We reject only tracks whose rate is clearly outside [v_min, v_max].
    if rate + err < p.v_min_arcsec_h or rate - err > p.v_max_arcsec_h:
        return None
    return fit, pv


def reattach_path(path, fit, t_tt, u, sig, visit, p: LinkParams, max_rounds: int = 3):
    """Try every other active node against the FINAL fit of an accepted path.

    The grow search only extends forward and takes the earliest gated epoch, so
    a true point that fell outside one intermediate gate (or that sits before
    the seed) is never offered again. Here we predict every node within
    dt_max_hours of the arc, at an epoch the path does not use, from the
    accepted fit; nodes inside the k_gate prediction gate are added one at a
    time (closest first, at most one per epoch) and kept only if the enlarged
    path still passes accept_path(). Returns (path, fit, p_value, n_added).
    """
    path = tuple(sorted(path, key=lambda q: (t_tt[q], q)))
    pv = float(stats.chi2.sf(fit["chi2"], fit["dof"]))
    added = 0
    tol = max(p.dt_min_hours, p.epoch_tol_s / 3600.0)
    for _ in range(max_rounds):
        pa = np.asarray(path)
        th = t_tt * 24.0
        lo, hi = th[pa].min() - p.dt_max_hours, th[pa].max() + p.dt_max_hours
        cand = np.nonzero((th >= lo) & (th <= hi))[0]
        if cand.size == 0:
            break
        # We skip epochs the path already uses (one node per epoch).
        busy = np.min(np.abs(th[cand][:, None] - th[pa][None, :]), axis=1) < tol
        cand = cand[~busy]
        u0 = u[pa[0]]
        cand = cand[u[cand] @ u0 > 0.9]
        if cand.size == 0:
            break
        x, y = _tangent(u0, u[cand])
        G = _design((t_tt[cand] - fit["t_ref_tt"]) * 24.0, fit["accel_sigma"])
        var = np.einsum("ij,jk,ik->i", G, fit["cov"], G)
        d = np.hypot(x - G @ fit["cx"], y - G @ fit["cy"]) / np.sqrt(sig[cand] ** 2 + var)
        g = d <= p.k_gate
        if not g.any():
            break
        order = np.argsort(d[g], kind="stable")
        grew = False
        for c in cand[g][order]:
            if np.min(np.abs(th[c] - th[np.asarray(path)])) < tol:
                continue
            trial = tuple(sorted(path + (int(c),), key=lambda q: (t_tt[q], q)))
            r = accept_path(list(trial), t_tt, u, sig, visit, p)
            if r is not None:
                path, (fit, pv), grew = trial, r, True
                added += 1
        if not grew:
            break
    return path, fit, pv, added


# Raised to stop a search that has used up its budget.
class _BudgetExceeded(Exception):
    pass


def grow_paths(t_tt, u, sig, src, dst, p: LinkParams, keep_min: int | None = None):
    """Fit-gated forward growth from every edge (the default search).

    A path P (time order) is extended by the out-neighbours c of its last node
    whose position lies within k_gate * sqrt(s_c^2 + var_pred(t_c)) of the
    prediction of the running fit of ALL of P (same motion model and prior as
    the final fit; tangent plane at P's first node). Among gated candidates we
    take the earliest epoch and branch over every candidate there; while the
    path has used fewer than max_skips skips we ALSO branch over the candidates
    at the second-earliest gated epoch (so one spurious point at an early epoch
    cannot divert the path for good). A path ends when no out-neighbour is gated. Returns (set of terminal node tuples with
    >= min_detections nodes, number of gate evaluations); raises
    _BudgetExceeded above max_expansions.
    """
    n = len(t_tt)
    out_ptr = np.searchsorted(src, np.arange(n + 1))
    t_h = (np.asarray(t_tt, float) - (t_tt.min() if n else 0.0)) * 24.0
    tol = p.epoch_tol_s / 3600.0
    k, acc = p.k_gate, p.accel_sigma_arcsec_h2
    paths, n_exp = set(), 0
    L = keep_min or p.min_detections
    stack = []
    # First extension of every seed edge (h -> j), batched per middle node j:
    # most seeds die here. For these 2-point fits we use the tangent plane at j
    # and time from t_j (the scalar loop below uses the first node); the gate
    # value differs only by the gnomonic distortion, O(theta^2) relative.
    in_order = np.lexsort((src, dst))
    in_ptr = np.searchsorted(dst[in_order], np.arange(n + 1))
    for j in range(n):
        A = in_order[in_ptr[j]:in_ptr[j + 1]]
        if A.size == 0 or out_ptr[j + 1] == out_ptr[j]:
            continue
        n_exp += A.size
        if n_exp > p.max_expansions:
            raise _BudgetExceeded
        hs = src[A]
        cand = dst[out_ptr[j]:out_ptr[j + 1]]
        xa, ya = _tangent(u[j], u[hs])
        xb, yb = _tangent(u[j], u[cand])
        Xa = _design(t_h[hs] - t_h[j], acc)                   # |A| x m
        e0 = _design(np.zeros(1), acc)[0]                     # node j itself, at (0, 0)
        wa = 1.0 / sig[hs] ** 2
        N = wa[:, None, None] * Xa[:, :, None] * Xa[:, None, :] + (e0[:, None] * e0[None, :]) / sig[j] ** 2
        if acc > 0:
            N[:, 2, 2] += 1.0 / acc ** 2
        cov = np.linalg.inv(N)
        bx = np.einsum("aij,aj->ai", cov, Xa * (wa * xa)[:, None])
        by = np.einsum("aij,aj->ai", cov, Xa * (wa * ya)[:, None])
        G = _design(t_h[cand] - t_h[j], acc)                  # |B| x m
        var = np.einsum("bi,aij,bj->ab", G, cov, G)
        d = np.hypot(xb[None, :] - bx @ G.T, yb[None, :] - by @ G.T)
        ok = d <= k * np.sqrt(sig[cand][None, :] ** 2 + var)
        tc = t_h[cand]
        for r in np.nonzero(ok.any(axis=1))[0]:
            for c, sk in _next_epochs(cand, tc, ok[r], tol, 0, p.max_skips):
                stack.append(((int(hs[r]), j, int(c)), sk))
    while stack:
        path, skips = stack.pop()
        cand = dst[out_ptr[path[-1]]:out_ptr[path[-1] + 1]]
        if cand.size == 0:
            if len(path) >= L:
                paths.add(path)
            continue
        n_exp += 1
        if n_exp > p.max_expansions:
            raise _BudgetExceeded
        pa = np.asarray(path)
        u0 = u[pa[0]]
        x, y = _tangent(u0, u[pa])
        xc, yc = _tangent(u0, u[cand])
        h0 = t_h[pa[0]]
        _, cov, bx, by = _solve(t_h[pa] - h0, x, y, 1.0 / sig[pa] ** 2, acc)
        G = _design(t_h[cand] - h0, acc)
        var = np.einsum("ij,jk,ik->i", G, cov, G)
        # We gate on the 2-D offset from the running prediction (Rayleigh
        # quantile), with the prediction variance of the whole path fit.
        ok = np.hypot(xc - G @ bx, yc - G @ by) <= k * np.sqrt(sig[cand] ** 2 + var)
        if not ok.any():
            if len(path) >= L:
                paths.add(path)
            continue
        for c, sk in _next_epochs(cand, t_h[cand], ok, tol, skips, p.max_skips):
            stack.append((path + (int(c),), sk))
    return paths, n_exp


def _next_epochs(cand, tc, ok, tol, skips, max_skips):
    """(candidate, skips) pairs to push: every gated candidate at the earliest gated
    epoch, and, if the path may still skip, every one at the second-earliest."""
    t_ok = tc[ok]
    first = t_ok.min()
    out = [(c, skips) for c in cand[ok & (tc <= first + tol)][::-1]]
    if skips < max_skips:
        later = t_ok[t_ok > first + tol]
        if later.size:
            second = later.min()
            out += [(c, skips + 1) for c in cand[ok & (np.abs(tc - second) <= tol)][::-1]]
    return out


# Sky position of a point on the tangent plane around a unit vector.
def _from_tangent(u0, x, y):
    ra0, dec0 = unit_to_radec(u0)
    from .motion import from_plane
    return from_plane(x, y, float(ra0), float(dec0))


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------

def _prepare(det: Detections, p: LinkParams):
    """Times (TT), unit vectors and total sigmas per node, plus representatives, stationary flags,
    active mask and the stationary rate limit for this cadence."""
    t_tt = utc_to_tt_mjd(det.mjd_utc) if len(det) else np.empty(0)
    sig_tot = np.sqrt(det.sigma_arcsec ** 2 + p.systematic_arcsec ** 2)
    u_obs = radec_to_unit(det.ra, det.dec).reshape(-1, 3)
    # We find duplicates and stationary sources on the OBSERVED positions: a
    # parallax reduction for a hypothesised distance would make a fixed star
    # wobble and hide it from the stationary test.
    rep = merge_duplicates(det, t_tt, u_obs, sig_tot, p)
    is_rep = rep == np.arange(len(det))
    u_c, sig = combine_duplicates(rep, u_obs, det.sigma_arcsec, p.systematic_arcsec)
    limit = stationary_rate_limit(t_tt[is_rep], sig[is_rep], p) if p.stationary_dt_hours is not None else None
    if limit is not None and p.v_min_arcsec_h < limit:
        raise ValueError(f"stationary rejection would flag real movers slower than {limit:.3g} arcsec/h for this "
                         f"cadence and these errors; set v_min_arcsec_h >= that, or disable it "
                         f"(stationary_dt_hours=None)")
    stat = flag_stationary(t_tt, u_c, sig, is_rep, p)
    active = is_rep & ~stat
    if p.geometry == "geocentric_at_distance":
        if not np.all(np.isfinite(det.obs_xyz_km[active])):
            raise ValueError("geocentric_at_distance needs obs_xyz_km for every active detection")
        u = u_c.copy()
        if active.any():
            ra_c, dec_c = unit_to_radec(u_c[active])
            ra_g, dec_g = observer_to_geocentric(ra_c, dec_c, det.obs_xyz_km[active], p.distance_au)
            u[active] = radec_to_unit(ra_g, dec_g)
    else:
        u = u_c
    return t_tt, u, sig, rep, stat, active, limit


# Builds a tracklet from a chosen path of detections and its fit.
def _make_tracklet(det, path, t_tt, u, dup_of, visit, fit, pv):
    path = list(path)
    cx, cy, cov = fit["cx"], fit["cy"], fit["cov"]
    ra_ref, dec_ref = _from_tangent(u[path[0]], cx[0], cy[0])
    # We convert t_ref back to UTC by the TT-UTC offset of the first member (no
    # leap second is expected inside one tracklet's arc).
    off = t_tt[path[0]] - det.mjd_utc[path[0]]
    hub = huber_rate(fit)
    has_a = fit["accel_sigma"] > 0
    dups = tuple(tuple(dup_of.get(k, ())) for k in path)
    return Tracklet(
        det_ids=tuple(det.det_id[path].tolist()), duplicates=dups, n=len(path),
        n_detections=len(path) + sum(len(d) for d in dups), n_visits=int(np.unique(visit[path]).size),
        mjd_utc_first=float(det.mjd_utc[path[0]]), mjd_utc_last=float(det.mjd_utc[path[-1]]),
        arc_hours=float((t_tt[path[-1]] - t_tt[path[0]]) * 24.0),
        ra_ref=float(ra_ref), dec_ref=float(dec_ref), mjd_utc_ref=float(fit["t_ref_tt"] - off),
        rate_ra_cosdec_arcsec_h=float(cx[1]), rate_dec_arcsec_h=float(cy[1]),
        rate_err_arcsec_h=float(math.sqrt(cov[1, 1])),
        accel_ra_cosdec_arcsec_h2=float(cx[2]) if has_a else 0.0,
        accel_dec_arcsec_h2=float(cy[2]) if has_a else 0.0,
        accel_err_arcsec_h2=float(math.sqrt(cov[2, 2])) if has_a else 0.0,
        accel_sigma_prior_arcsec_h2=float(fit["accel_sigma"]),
        chi2=fit["chi2"], dof=fit["dof"], fit_p_value=pv, max_norm_resid=float(fit["norm_resid"].max()),
        robust_rate_arcsec_h=hub[0], n_huber_downweighted=hub[1])


# A path that was accepted by the search, with its fit.
@dataclass
class _Accepted:
    det_ids: tuple
    path: tuple          # global detection indices
    fit: dict
    pv: float

    @property
    def n(self):
        return len(self.det_ids)

    # Sort key: more detections first, then the smaller chi-squared per degree of freedom.
    @property
    def score(self):
        return (-self.n, self.fit["chi2"] / max(self.fit["dof"], 1), self.det_ids)


def select_tracklets(acc, p: LinkParams):
    """Maximal filter (optional), deterministic ordering, conflict resolution (default on)."""
    if p.report == "maximal":
        sets = [frozenset(a.det_ids) for a in acc]
        holders = {}
        for k, st in enumerate(sets):
            for d in st:
                holders.setdefault(d, []).append(k)
        keep = []
        for k, st in enumerate(sets):
            # We drop a tracklet whose detections are a strict subset of another
            # accepted tracklet: it adds no association the larger one lacks.
            first = acc[k].det_ids[0]
            if not any(len(sets[m]) > len(st) and st < sets[m] for m in holders[first]):
                keep.append(acc[k])
        acc = keep
    acc = sorted(acc, key=lambda a: a.score)
    if p.resolve_conflicts:
        used, out = set(), []
        # We take tracklets greedily, longest first, then best chi2/dof, then by
        # det_id: deterministic, and no detection is used twice.
        for a in acc:
            if used.isdisjoint(a.det_ids):
                out.append(a)
                used.update(a.det_ids)
        acc = out
    return acc


def link_detections(det: Detections, p: LinkParams) -> LinkResult:
    """Run the full engine on a validated table. See the module docstring."""
    import time
    tm = {}
    t0 = time.perf_counter()
    t_tt, u, sig, rep, stat, active, limit = _prepare(det, p)
    tm["prepare"] = time.perf_counter() - t0
    idx = np.nonzero(active)[0]
    ti, ui, si, ei = t_tt[idx], u[idx], sig[idx], det.exposure_id[idx]
    vi = visit_ids(ti, p.visit_gap_hours)
    t0 = time.perf_counter()
    s, d = build_edges(ti, ui, si, ei, p)
    tm["edges"] = time.perf_counter() - t0
    res = LinkResult("OK", [], len(det), int(np.sum(rep != np.arange(len(det)))), int(stat.sum()), int(idx.size),
                     int(s.size), 0, 0.0, 0, 0, 0, stationary_ids=sorted(det.det_id[stat].tolist()),
                     stationary_rate_limit_arcsec_h=limit)
    if limit is not None:
        res.notes.append(f"stationary rejection on: movers slower than {limit:.3g} arcsec/h (this cadence) are "
                         "out of scope")
    t0 = time.perf_counter()
    if p.mode == "exhaustive":
        ptr, pred, counts = line_graph(idx.size, s, d, ti, ui, si, p)
        res.n_triples = int(pred.size)
        res.n_paths_counted = float(counts[:, -1].sum()) if counts.size else 0.0
        if res.n_paths_counted > p.max_paths:
            res.status = "BUDGET_EXCEEDED"
            res.notes.append(f"{res.n_paths_counted:.6g} constrained paths exceed max_paths={p.max_paths}; "
                             "nothing enumerated")
            res.timings_s = tm
            return res
        paths = enumerate_paths(s, d, ptr, pred, p.min_detections)
    else:
        try:
            # With re-attachment on we also keep 4-node paths as SEEDS: they are
            # reported only if the re-attachment pass grows them to min_detections.
            seed_min = 4 if p.reattach else p.min_detections
            grown, res.n_expansions = grow_paths(ti, ui, si, s, d, p, keep_min=seed_min)
        except _BudgetExceeded:
            res.status = "BUDGET_EXCEEDED"
            res.n_expansions = p.max_expansions
            res.notes.append(f"grow search exceeded max_expansions={p.max_expansions}; nothing reported")
            res.timings_s = tm
            return res
        paths = sorted(g for g in grown if len(g) >= seed_min)
        res.n_paths_counted = float(len(grown))
    tm["search"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    uniq, seeds = {}, {}
    for path in paths:
        r = accept_path(path, ti, ui, si, vi, p, min_n=4)
        if r is not None:
            g = tuple(idx[np.asarray(path)].tolist())
            ids = tuple(det.det_id[list(g)].tolist())
            (uniq if len(path) >= p.min_detections else seeds).setdefault(ids, _Accepted(ids, g, r[0], r[1]))
    if p.mode == "grow" and p.reattach and (uniq or seeds):
        # We re-attach only to sets that are not strict subsets of another
        # accepted set or seed: the subsets would mostly grow back into the same set.
        pool = {**seeds, **uniq}
        loc = {int(g): k for k, g in enumerate(idx)}
        sets = {k: frozenset(k) for k in pool}
        holders = {}
        for k, st in sets.items():
            for d_ in st:
                holders.setdefault(d_, []).append(k)
        for k in sorted(pool):
            st = sets[k]
            if any(len(sets[m]) > len(st) and st < sets[m] for m in holders[k[0]]):
                continue
            a = pool[k]
            path = tuple(loc[g] for g in a.path)
            path, fit, pv, k_add = reattach_path(path, a.fit, ti, ui, si, vi, p)
            if k_add and len(path) >= p.min_detections:
                res.n_reattached += k_add
                g = tuple(idx[np.asarray(path)].tolist())
                ids = tuple(det.det_id[list(g)].tolist())
                uniq.setdefault(ids, _Accepted(ids, g, fit, pv))
    acc = [uniq[k] for k in sorted(uniq)]
    tm["fit"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    res.n_paths_fitted, res.n_paths_accepted = len(paths), len(acc)
    res.accepted_paths = [a.det_ids for a in acc]
    dup_of = {}
    for k in np.nonzero(rep != np.arange(len(det)))[0]:
        dup_of.setdefault(int(rep[k]), []).append(str(det.det_id[k]))
    dup_of = {k: sorted(v) for k, v in dup_of.items()}
    visit_all = np.zeros(len(det), int)
    visit_all[idx] = vi
    res.tracklets = [_make_tracklet(det, a.path, t_tt, u, dup_of, visit_all, a.fit, a.pv)
                     for a in select_tracklets(acc, p)]
    tm["select"] = time.perf_counter() - t0
    res.timings_s = tm
    return res


# ---------------------------------------------------------------------------
# Brute-force reference for exhaustive mode (small inputs only)
# ---------------------------------------------------------------------------

def brute_force_tracklets(det: Detections, p: LinkParams, max_active: int = 16) -> dict:
    """Reference result by checking every time-ordered subset; for tests against exhaustive mode.

    It shares preprocessing, the exact edge rule and accept_path() with the
    engine, but uses all pairs instead of an index, a set lookup instead of the
    line graph, and the independently written triple_ok_scalar. Returns
    {"accepted": set of det_id tuples (before selection), "n_paths": count of
    constrained paths with >= L nodes}.
    """
    t_tt, u, sig, rep, stat, active, _ = _prepare(det, p)
    idx = np.nonzero(active)[0]
    if idx.size > max_active:
        raise ValueError("brute force is limited to small inputs")
    ra, dec = unit_to_radec(u)
    visit = np.zeros(len(det), int)
    visit[idx] = visit_ids(t_tt[idx], p.visit_gap_hours)
    ii, jj = np.triu_indices(idx.size, 1)
    ok = edge_mask(idx[ii], idx[jj], t_tt, u, sig, det.exposure_id, p)
    edges = set(zip(idx[ii][ok].tolist(), idx[jj][ok].tolist()))
    L = p.min_detections
    accepted, n_paths = set(), 0
    for r in range(L, idx.size + 1):
        for combo in itertools.combinations(idx.tolist(), r):
            if any((a, b) not in edges for a, b in zip(combo, combo[1:])):
                continue
            if not all(triple_ok_scalar(a, b, c, t_tt, ra, dec, sig, p)
                       for a, b, c in zip(combo, combo[1:], combo[2:])):
                continue
            n_paths += 1
            if accept_path(list(combo), t_tt, u, sig, visit, p) is not None:
                accepted.add(tuple(det.det_id[list(combo)].tolist()))
    return {"accepted": accepted, "n_paths": n_paths}


# ---------------------------------------------------------------------------
# Spacecraft parallax: distance hypotheses and a free 1/D diagnostic
# ---------------------------------------------------------------------------

def inverse_distance_grid(d_min_au: float, d_max_au: float, step_inv_au: float = 0.1) -> np.ndarray:
    """Evenly spaced 1/D values (1/au) covering [d_min, d_max].

    We space the grid in 1/D because the parallax is linear in 1/D. On the real
    SPHEREx cadence the part of the parallax that a quadratic cannot absorb is
    about 1.4" rms per unit of 1/D (Kleopatra: 0.49" at 1/D = 0.342), so a step
    of 0.1 leaves at most ~0.07" rms at the nearest grid value.
    """
    if not (0 < d_min_au < d_max_au) or step_inv_au <= 0:
        raise ValueError("need 0 < d_min_au < d_max_au and step_inv_au > 0")
    q_lo, q_hi = 1.0 / d_max_au, 1.0 / d_min_au
    n = int(math.ceil((q_hi - q_lo) / step_inv_au)) + 1
    return np.linspace(q_lo, q_hi, max(n, 2))


def link_distance_grid(det: Detections, p: LinkParams, inverse_distance_au) -> LinkResult:
    """Run the engine once per hypothesised geocentric distance and merge the results.

    Each run removes the spacecraft parallax for D = 1/q (geometry
    "geocentric_at_distance"; obs_xyz_km required). Accepted sets from all runs
    are pooled (same det_ids: best chi2/dof kept), then the usual maximal
    filter and conflict resolution are applied across hypotheses. Every
    reported tracklet carries the distance it was linked at; its positions and
    rates are geocentric for that hypothesis. Searching more hypotheses
    multiplies the chance of a false link by about the number of grid values.
    """
    import dataclasses
    qs = np.atleast_1d(np.asarray(inverse_distance_au, float))
    if qs.size == 0 or np.any(qs <= 0):
        raise ValueError("inverse_distance_au must be positive values (1/au)")
    pooled, notes, status, out = {}, [], "OK", None
    for q in qs:
        pq = dataclasses.replace(p, geometry="geocentric_at_distance", distance_au=float(1.0 / q),
                                 report="all", resolve_conflicts=False)
        r = link_detections(det, pq)
        if out is None:
            out = r
        else:
            # We sum every work counter over the hypotheses so the totals describe the whole grid.
            out.n_edges += r.n_edges
            out.n_triples += r.n_triples
            out.n_paths_counted += r.n_paths_counted
            out.n_expansions += r.n_expansions
            out.n_paths_fitted += r.n_paths_fitted
            out.n_reattached += r.n_reattached
        out.hypothesis_status.append((float(1.0 / q), r.status))
        if r.status != "OK":
            # We keep the worst status: one budget-limited hypothesis makes the whole grid incomplete.
            status = r.status
            notes.append(f"D={1.0 / q:.3g} au: {r.status}")
        for t in r.tracklets:
            t.distance_au_hypothesis = float(1.0 / q)
            old = pooled.get(t.det_ids)
            if old is None or t.chi2 / max(t.dof, 1) < old.chi2 / max(old.dof, 1):
                pooled[t.det_ids] = t
    acc = [pooled[k] for k in sorted(pooled)]
    if p.report == "maximal":
        sets = [frozenset(t.det_ids) for t in acc]
        acc = [t for t, st in zip(acc, sets) if not any(len(o) > len(st) and st < o for o in sets)]
    # We order and resolve exactly as select_tracklets does: longest, then chi2/dof, then ids.
    acc.sort(key=lambda t: (-t.n, t.chi2 / max(t.dof, 1), t.det_ids))
    if p.resolve_conflicts:
        used, keep = set(), []
        for t in acc:
            if used.isdisjoint(t.det_ids):
                keep.append(t)
                used.update(t.det_ids)
        acc = keep
    out.status = status
    out.tracklets = acc
    out.accepted_paths = sorted(pooled)
    out.n_paths_accepted = len(pooled)
    out.notes = notes + [f"distance grid: {qs.size} hypotheses, D = {1.0 / qs.max():.3g}-{1.0 / qs.min():.3g} au"]
    return out


def fit_motion_with_parallax(mjd_utc, ra_deg, dec_deg, sigma_arcsec, obs_xyz_km, accel_sigma=None):
    """Quadratic motion plus ONE free parameter q = 1/D (1/au) for the spacecraft parallax.

    Small-angle model in the tangent plane at the first point: observed offset =
    c0 + c1 t + a t^2/2 - q * (r_perp / 1 au), where r_perp is the observer's
    geocentric position projected on the plane. The parallax column is shared by
    both axes, so we solve the two axes jointly. Diagnostic only (the search
    uses link_distance_grid). accel_sigma: None = free quadratic (default),
    > 0 = Gaussian prior as in fit_motion, 0 = linear. Returns q, its error,
    chi2 (prior included), dof and the residual rms per axis.
    """
    t_tt = utc_to_tt_mjd(mjd_utc)
    sig = np.asarray(sigma_arcsec, float)
    u = radec_to_unit(ra_deg, dec_deg).reshape(-1, 3)
    R = np.asarray(obs_xyz_km, float).reshape(-1, 3)
    x, y = _tangent(u[0], u)
    ra0 = math.atan2(u[0][1], u[0][0])
    dec0 = math.asin(u[0][2])
    e = np.array([-math.sin(ra0), math.cos(ra0), 0.0])
    nv = np.array([-math.sin(dec0) * math.cos(ra0), -math.sin(dec0) * math.sin(ra0), math.cos(dec0)])
    px, py = -(R @ e) / AU_KM * ARCSEC_PER_RAD, -(R @ nv) / AU_KM * ARCSEC_PER_RAD
    w = 1.0 / sig ** 2
    h = (t_tt - np.sum(w * t_tt) / np.sum(w)) * 24.0
    n, z = h.size, np.zeros(h.size)
    cols = [np.r_[np.ones(n), z], np.r_[z, np.ones(n)], np.r_[h, z], np.r_[z, h]]
    quad = accel_sigma is None or accel_sigma > 0
    prior = accel_sigma is not None and accel_sigma > 0
    if quad:
        cols += [np.r_[0.5 * h * h, z], np.r_[z, 0.5 * h * h]]
    cols.append(np.r_[px, py])
    A = np.stack(cols, 1)
    W = np.r_[w, w]
    N = A.T @ (A * W[:, None])
    if prior:
        N[4, 4] += 1.0 / accel_sigma ** 2
        N[5, 5] += 1.0 / accel_sigma ** 2
    cov = np.linalg.inv(N)
    b = np.r_[x, y]
    beta = cov @ (A.T @ (W * b))
    r = b - A @ beta
    chi2 = float(np.sum(W * r * r))
    if prior:
        chi2 += float((beta[4] ** 2 + beta[5] ** 2) / accel_sigma ** 2)
    # dof: 2n data (+2 prior pseudo-observations) minus the parameters.
    dof = 2 * n - len(cols) + (2 if prior else 0)
    return {"inv_distance_au": float(beta[-1]), "inv_distance_err": float(math.sqrt(cov[-1, -1])),
            "chi2": chi2, "dof": dof, "resid_rms_arcsec_per_axis": float(math.sqrt(np.mean(r * r)))}


# ---------------------------------------------------------------------------
# SYNTHETIC data generator (tests and benchmark only)
# ---------------------------------------------------------------------------

GAUSS_K_AU_DAY = 0.01720209895          # Gaussian gravitational constant (au^1.5 / day)
C_AU_DAY = 173.1446326846693            # speed of light (au / day)
_OBLIQUITY_J2000 = math.radians(23.4392911)


def leo_observer_xyz_km(mjd_utc, radius_km=7000.0, period_min=95.0, incl_deg=97.6, raan_deg=0.0, phase0=0.0):
    """SYNTHETIC circular low-Earth orbit, geocentric ICRS-aligned axes (km).

    The benchmark uses the real SPHEREx header vectors instead; this stays for
    unit tests that need an observer without data files.
    """
    th = phase0 + 2 * math.pi * (np.asarray(mjd_utc, float) * 1440.0 / period_min)
    i, O = math.radians(incl_deg), math.radians(raan_deg)
    x, y = np.cos(th), np.sin(th)
    return radius_km * np.stack([x * math.cos(O) - y * math.cos(i) * math.sin(O),
                                 x * math.sin(O) + y * math.cos(i) * math.cos(O),
                                 y * math.sin(i)], axis=-1)


def two_body_track(a_au, elong_deg, beta_deg, mjd_utc_mid):
    """SYNTHETIC two-body mover: a function (mjd_utc, obs_xyz_km) -> (ra, dec) in degrees.

    The object is on a circular heliocentric orbit of radius a_au, prograde, in
    the plane through the Sun that contains its position and is closest to the
    ecliptic. At mjd_utc_mid it is seen from the geocentre at solar elongation
    elong_deg (east of the Sun) and ecliptic latitude beta_deg. Earth: our
    low-precision formula. We include light time (two iterations) and the
    observer's geocentric offset, so curvature, parallax and light time are all
    in the track. No planetary perturbations, no aberration.
    """
    ce, se = math.cos(_OBLIQUITY_J2000), math.sin(_OBLIQUITY_J2000)
    eq2ecl = np.array([[1, 0, 0], [0, ce, se], [0, -se, ce]])
    t_mid = float(utc_to_tt_mjd([mjd_utc_mid])[0])
    E = eq2ecl @ _earth_heliocentric_lowprec_au(t_mid)
    lam_sun = math.atan2(-E[1], -E[0])
    lam, bet = lam_sun + math.radians(elong_deg), math.radians(beta_deg)
    d = np.array([math.cos(bet) * math.cos(lam), math.cos(bet) * math.sin(lam), math.sin(bet)])
    ed = float(E @ d)
    disc = ed ** 2 - float(E @ E) + a_au ** 2
    if disc < 0:
        raise ValueError("no circular orbit of this radius at that elongation")
    r0 = E + (-ed + math.sqrt(disc)) * d
    rhat = r0 / np.linalg.norm(r0)
    z = np.array([0.0, 0.0, 1.0])
    nvec = z - (z @ rhat) * rhat
    nvec /= np.linalg.norm(nvec)
    s = np.cross(nvec, rhat)
    w = GAUSS_K_AU_DAY / a_au ** 1.5

    # Position of the simulated object at a time.
    def pos(t_tt):
        th = w * (np.asarray(t_tt, float) - t_mid)
        return a_au * (np.cos(th)[..., None] * rhat + np.sin(th)[..., None] * s)

    # Sky positions of the simulated object as seen from an observer at the given times.
    def track(mjd_utc, obs_xyz_km):
        t = utc_to_tt_mjd(np.atleast_1d(mjd_utc))
        obs = eq2ecl @ _earth_heliocentric_lowprec_au(t).T + (eq2ecl @ np.atleast_2d(obs_xyz_km).T) / AU_KM
        obs = obs.T
        tau = np.zeros_like(t)
        for _ in range(2):
            # We iterate the light time: the object is seen where it was at t - tau.
            rel = pos(t - tau) - obs
            tau = np.linalg.norm(rel, axis=-1) / C_AU_DAY
        rel = pos(t - tau) - obs
        return unit_to_radec((eq2ecl.T @ rel.T).T)

    return track


# Random position error of the chosen kind: Gaussian, Student t with 3 degrees of freedom, or a mixture with rare large errors.
def _noise(rng, s, kind):
    if kind == "gauss":
        return rng.normal(0, s, 2)
    if kind == "t3":
        return rng.standard_t(3, 2) * s
    if kind == "mix":
        return rng.normal(0, s * (5.0 if rng.random() < 0.05 else 1.0), 2)
    raise ValueError("noise must be gauss, t3 or mix")


def synthetic_field(rng, *, epochs=None, ra0=200.0, dec0=-8.0, half_width_deg=0.25,
                    visit_offsets_h=(0, 6, 18, 30, 48, 72), exposures_per_visit=2, exposure_gap_min=4.0,
                    mjd0=60843.0, n_static=150, n_spurious_per_exposure=10, spurious="uniform", movers=(),
                    sigma_range=(0.2, 0.8), sigma_true_scale=1.0, noise="gauss", p_detect=0.9, observer=None):
    """SYNTHETIC detections: fixed stars, spurious detections and movers.

    epochs: optional list of (exposure_id, mjd_utc, obs_xyz_km) giving a real
    cadence and real observer vectors; otherwise visits at visit_offsets_h with
    `observer` (None: geocentre, or a function mjd -> xyz_km).
    movers: dicts, either {rate_arcsec_h, pa_deg, ra, dec} for straight
    great-circle geocentric motion (position at the mid time; with distance_au
    and an observer, parallax is added), or {"track": f} with
    f(mjd_utc, obs_xyz_km) -> (ra, dec), e.g. two_body_track().
    noise: "gauss", "t3" (Student t, 3 dof, scale sigma) or "mix" (5 % of points
    at 5 sigma); sigma_true_scale > 1 makes the real noise larger than stated.
    spurious: "uniform"; "clump_fixed" (two persistent sky spots, Poisson(5)
    detections each within 8"); "clump_moving" (two new spots per exposure).
    Returns (Detections, truth) where truth[det_id] = 'mover:k' | 'static:k' | 'spurious'.
    """
    if epochs is None:
        epochs = []
        for v, off in enumerate(visit_offsets_h):
            for e in range(exposures_per_visit):
                t = mjd0 + off / 24.0 + e * exposure_gap_min / 1440.0
                epochs.append((f"v{v}e{e}", t, observer(t) if observer is not None else np.zeros(3)))
    hw = half_width_deg
    cosd = math.cos(math.radians(dec0))

    # Random positions inside the simulated field.
    def rand_pos(k):
        return ra0 + rng.uniform(-hw, hw, k) / cosd, dec0 + rng.uniform(-hw, hw, k)

    sra, sdec = rand_pos(n_static)
    clumps = np.stack(rand_pos(2), axis=-1)
    rows = []
    mjds = [e[1] for e in epochs]
    t_mid = 0.5 * (min(mjds) + max(mjds)) if mjds else mjd0

    for exp, t, obs in epochs:
        obs = np.asarray(obs, float)

        # Adds one simulated detection with its own error and a truth label.
        def add(ra, dec, label):
            s = rng.uniform(*sigma_range)
            dra, ddec = _noise(rng, s * sigma_true_scale, noise) / 3600.0
            rows.append(((ra + dra / math.cos(math.radians(dec))) % 360.0, dec + ddec, t, s, exp, label, obs))

        for k in range(n_static):
            if rng.random() < p_detect:
                add(sra[k], sdec[k], f"static:{k}")
        for k, m in enumerate(movers):
            if rng.random() >= p_detect:
                continue
            if "track" in m:
                ra_g, dec_g = m["track"](t, obs)
                add(float(np.ravel(ra_g)[0]), float(np.ravel(dec_g)[0]), f"mover:{k}")
                continue
            u0 = radec_to_unit(m["ra"], m["dec"])
            pa = math.radians(m["pa_deg"])
            ra_r, de_r = math.radians(m["ra"]), math.radians(m["dec"])
            east = np.array([-math.sin(ra_r), math.cos(ra_r), 0.0])
            north = np.array([-math.sin(de_r) * math.cos(ra_r), -math.sin(de_r) * math.sin(ra_r), math.cos(de_r)])
            dvec = math.sin(pa) * east + math.cos(pa) * north
            ang = math.radians(m["rate_arcsec_h"] * (t - t_mid) * 24.0 / 3600.0)
            ug = math.cos(ang) * u0 + math.sin(ang) * dvec
            ra_g, dec_g = unit_to_radec(ug)
            if m.get("distance_au") and np.any(obs != 0):
                ra_g, dec_g = geocentric_to_observer(ra_g, dec_g, m["distance_au"], obs)
            add(float(ra_g), float(dec_g), f"mover:{k}")
        if spurious == "uniform":
            centres = [rand_pos(1) for _ in range(rng.poisson(n_spurious_per_exposure))]
        else:
            cl = clumps if spurious == "clump_fixed" else np.stack(rand_pos(2), axis=-1)
            centres = []
            for c in cl:
                for _ in range(rng.poisson(n_spurious_per_exposure / 2.0)):
                    off = rng.normal(0, 8.0, 2) / 3600.0
                    centres.append((np.array([c[0] + off[0] / cosd]), np.array([c[1] + off[1]])))
        for a, b in centres:
            add(float(a[0]), float(b[0]), "spurious")
    order = rng.permutation(len(rows))
    rows = [rows[k] for k in order]
    ids = [f"d{k:06d}" for k in range(len(rows))]
    det = make_detections(det_id=ids, ra=[r[0] for r in rows], dec=[r[1] for r in rows],
                          mjd_utc=[r[2] for r in rows], sigma_arcsec=[r[3] for r in rows],
                          exposure_id=[r[4] for r in rows], detector=["SYNTH"] * len(rows),
                          obs_xyz_km=np.array([r[6] for r in rows]) if rows else None)
    truth = dict(zip(ids, (r[5] for r in rows)))
    return det, truth


def score_against_truth(result: LinkResult, truth: dict, min_detections=4):
    """Completeness, fragmentation and false-tracklet counts for SYNTHETIC runs.

    For each findable mover (>= min_detections detections in the input):
      complete      one reported tracklet holds ALL its detections and nothing else
      all_in_one    one reported tracklet holds all its detections (others allowed)
      any_pure      some reported tracklet of >= min_detections holds only its
                    detections (the weak Phase-1 metric, kept for comparison)
      fragments     number of reported tracklets with >= min_detections of its
                    detections (1 is ideal; 0 = lost)
      best_fraction largest share of its detections in one reported tracklet
    Reported tracklets: false = members not all from one mover; contaminated =
    a mover holds the majority but not all; junk = no mover holds a majority.
    """
    movers = {}
    for k, v in truth.items():
        if v.startswith("mover:"):
            movers.setdefault(v, set()).add(k)
    members = [set(t.det_ids) | {d for g in t.duplicates for d in g} for t in result.tracklets]
    out = {"n_findable": 0, "n_complete": 0, "n_all_in_one": 0, "n_any_pure": 0, "fragments": [],
           "best_fraction": [], "n_reported": len(result.tracklets), "n_false": 0, "n_contaminated": 0,
           "n_junk": 0}
    for m, ids in sorted(movers.items()):
        if len(ids) < min_detections:
            continue
        out["n_findable"] += 1
        out["n_complete"] += int(any(s == ids for s in members))
        out["n_all_in_one"] += int(any(ids <= s for s in members))
        out["n_any_pure"] += int(any(len(s) >= min_detections and s <= ids for s in members))
        out["fragments"].append(sum(1 for s in members if len(s & ids) >= min_detections))
        out["best_fraction"].append(max((len(s & ids) / len(ids) for s in members), default=0.0))
    for s in members:
        labels = [truth[d] for d in s]
        if len(set(labels)) == 1 and labels[0].startswith("mover:"):
            continue
        out["n_false"] += 1
        top = max(set(labels), key=labels.count)
        if top.startswith("mover:") and labels.count(top) * 2 > len(labels):
            out["n_contaminated"] += 1
        else:
            out["n_junk"] += 1
    return out
