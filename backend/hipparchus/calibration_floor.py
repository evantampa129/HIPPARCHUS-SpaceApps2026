"""A calibration floor, measured from the control-star ratios in the stored evidence, reported beside the statistical significance.

Pipeline stage: VERIFY (an additional quantity; the frozen thresholds and the frozen evidence files are not touched).
Inputs : The control-star ratios of the stored comparisons (submission/evidence/<target>_spherex-d<n>.json).
Outputs: A fractional floor f (the scatter of a constant star's flux ratio between two epochs that photon noise does not explain), and per pair
         sigma_stat next to sigma_with_floor.

Method (EXPERIMENTAL). Every stored comparison that has a control star gives its flux ratio R = flux_b / flux_a and its significance S. A control star
is assumed constant, so d = R - 1 is noise plus calibration. The statistical error of the ratio is recovered from the stored values, sigma = |d / S|.
We model d_i ~ Normal(0, sigma_i^2 + f^2) and take the f that maximises the likelihood (grid of 0.0001 from 0 to 0.5). The interval is the profile
likelihood: 68 % two-sided where -2 ln L rises by 1, and a one-sided 95 % upper limit where it rises by 2.71. Nothing is assumed: with few, noisy
control stars the interval is wide and says so. The pairs share epochs, so the rows are not independent; the interval is therefore optimistic.

With the floor, the significance of a change with ratio R and statistical error sigma_R = delta_flux_err / flux_a is
    S_f = (R - 1) / sqrt(sigma_R^2 + (f R)^2),
the formula of the live QA report (AETHENOVA-TR-2026-03, Section 6.2) with the measured f. It never replaces the statistical significance.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

EVIDENCE = Path(__file__).resolve().parents[2] / "submission" / "evidence"
FLOOR_FILE = "calibration_floor.json"
STORED_RUNS = ("rw_aur_spherex-d1.json", "wise0855_spherex-d6.json", "barnard_spherex-d6.json")
GRID = [i / 10000 for i in range(0, 5001)]
RATIO_MIN_SNR = 5.0   # below this S/N in either photo a flux ratio is mostly noise (display limit, the same as noiseNote.ts)
RATIO_NA = "n/a (S/N < 5), dominated by noise"
BARELY_DETECTED_SNR = 3.0


def control_rows(comparisons: list[dict]) -> list[dict[str, Any]]:
    """(ratio, statistical error of the ratio) of every comparison whose control star has a usable significance."""
    rows = []
    for c in comparisons:
        cs = c.get("control_star")
        if not cs or not cs.get("significance") or cs.get("ratio") is None:
            continue
        d = cs["ratio"] - 1.0
        sigma = abs(d / cs["significance"])
        if sigma > 0 and math.isfinite(sigma):
            rows.append({"a": c["a"], "b": c["b"], "ratio": cs["ratio"], "deviation": d, "sigma_stat": sigma})
    return rows


# Negative log-likelihood of the pair deviations when a floor f is added to each statistical error.
def _nll(rows: list[dict], f: float) -> float:
    return 0.5 * sum(math.log(r["sigma_stat"] ** 2 + f * f) + r["deviation"] ** 2 / (r["sigma_stat"] ** 2 + f * f) for r in rows)


def estimate(rows: list[dict]) -> dict[str, Any]:
    """Maximum-likelihood floor with its profile-likelihood interval. No rows: no floor (None), never a default."""
    if len(rows) < 2:
        return {"floor": None, "n_ratios": len(rows), "reason": "fewer than two control-star ratios"}
    nll = [_nll(rows, f) for f in GRID]
    best = min(range(len(GRID)), key=nll.__getitem__)
    delta = [2 * (v - nll[best]) for v in nll]
    inside = [GRID[i] for i, d in enumerate(delta) if d <= 1.0]
    upper95 = max(GRID[i] for i, d in enumerate(delta) if d <= 2.71)
    return {"floor": GRID[best], "interval_68": [min(inside), max(inside)], "upper_95": upper95, "n_ratios": len(rows)}


def load() -> dict[str, Any] | None:
    """The stored measurement (submission/evidence/calibration_floor.json), or None when it is missing or unreadable."""
    try:
        d = json.loads((EVIDENCE / FLOOR_FILE).read_text())
        return d if isinstance(d.get("floor"), (int, float)) and d["floor"] >= 0 else None
    except (OSError, ValueError, AttributeError):
        return None


def significance_with_floor(ratio: float, delta_flux_err: float, flux_a: float, floor: float) -> float | None:
    """S_f = (R - 1) / sqrt(sigma_R^2 + (f R)^2), or None when the ratio or its error is not usable."""
    if not (flux_a and flux_a > 0 and ratio is not None and math.isfinite(ratio) and delta_flux_err is not None and delta_flux_err >= 0):
        return None
    sigma_r = delta_flux_err / flux_a
    total = math.hypot(sigma_r, floor * ratio)
    return (ratio - 1.0) / total if total > 0 else None


def annotate(pair: dict[str, Any], floor: dict[str, Any] | None) -> None:
    """Add to a live comparison, next to (never instead of) its own numbers:
    significance_with_floor, calibration_floor, control_check ('within_floor' | 'outside_floor' | 'no_control_star'), snr_a, snr_b and barely_detected."""
    fa, fb = pair.get("flux_a") or {}, pair.get("flux_b") or {}
    snr = [(p["flux"] / p["flux_err"]) if p.get("flux_err") else None for p in (fa, fb)]
    pair["snr_a"], pair["snr_b"] = snr
    pair["barely_detected"] = any(s is not None and s < BARELY_DETECTED_SNR for s in snr)
    pair["flux_ratio_valid"] = not any(s is not None and abs(s) < RATIO_MIN_SNR for s in snr)   # the raw ratio is kept; this says whether to read it
    f = floor["floor"] if floor else None
    pair["calibration_floor"] = f
    if f is not None and pair.get("flux_ratio") is not None and pair.get("delta_flux_err") is not None:
        pair["significance_with_floor"] = significance_with_floor(pair["flux_ratio"], pair["delta_flux_err"], fa.get("flux"), f)
    # The conservative floor (the 95 % upper limit) is the one that decides "significant with floor"; the central value is shown beside it.
    fc = floor.get("upper_95") if floor else None
    pair["calibration_floor_conservative"] = fc
    if fc is not None and pair.get("flux_ratio") is not None and pair.get("delta_flux_err") is not None:
        pair["significance_with_floor_conservative"] = significance_with_floor(pair["flux_ratio"], pair["delta_flux_err"], fa.get("flux"), fc)
    ctrl = pair.get("control_star")
    if not ctrl:
        pair["control_check"] = "no_control_star"
    elif f is None:
        pair["control_check"] = "floor_unknown"
    else:
        pair["control_check"] = "within_floor" if abs(ctrl["ratio"] - 1.0) <= f else "outside_floor"
