"""EXPERIMENTAL: the log-ratio floor score ("logratio-floor-v1"), computed beside the frozen method, never instead of it.

No published verdict, threshold or evidence file uses anything here. For one pair with fluxes FA, FB and errors sA, sB, R = FB / FA and

    S = ln(R) / sqrt((sA / FA)^2 + (sB / FB)^2 + f^2)

where f is the calibration floor. S is defined only when both S/N = F / s are at least MIN_SNR (the logarithm and its first-order error mean
nothing for a flux lost in noise). Swapping the two photos changes the sign of S and keeps its size.

Control star: the same score with the control's own two fluxes and errors and the CENTRAL floor; the control agrees when |S_control| <= 1
(its change is inside its own error and the floor added in quadrature, the counterpart of the frozen |R - 1| <= f). A control below
MIN_CONTROL_SNR in either photo checks nothing. MIN_CONTROL_SNR equals the target's own minimum and was set before any verdict of this
method was computed.
"""
import math
from typing import Any

from .calibration_floor import RATIO_MIN_SNR
from .compare import DETECTION_SIGMA

METHOD_NAME = "logratio-floor-v1 (EXPERIMENTAL)"
MIN_SNR = RATIO_MIN_SNR          # 5: the S/N under which the app already refuses to read a ratio
MIN_CONTROL_SNR = RATIO_MIN_SNR  # 5
CONTROL_LIMIT = 1.0              # |S_control| up to this agrees


def score(flux_a: float, err_a: float, flux_b: float, err_b: float, floor: float, min_snr: float = MIN_SNR) -> float | None:
    """S as above, or None when an input is not usable or either S/N is under min_snr."""
    values = (flux_a, err_a, flux_b, err_b, floor)
    if not all(v is not None and math.isfinite(v) for v in values) or err_a <= 0 or err_b <= 0 or floor < 0:
        return None
    if flux_a / err_a < min_snr or flux_b / err_b < min_snr:
        return None
    # ln(FB) - ln(FA), not ln(FB / FA): swapping the photos then flips the sign exactly.
    return (math.log(flux_b) - math.log(flux_a)) / math.sqrt((err_a / flux_a) ** 2 + (err_b / flux_b) ** 2 + floor ** 2)


def control_check(flux_a: float, err_a: float, flux_b: float, err_b: float, floor_central: float) -> str:
    """'consistent', 'differs', or 'not_checkable' (no usable control, or its S/N is under MIN_CONTROL_SNR)."""
    s = score(flux_a, err_a, flux_b, err_b, floor_central, MIN_CONTROL_SNR)
    if s is None:
        return "not_checkable"
    return "consistent" if abs(s) <= CONTROL_LIMIT else "differs"


def pair_scores(pair: dict[str, Any], floor: dict[str, Any]) -> dict[str, Any]:
    """The experimental numbers of one stored or live comparison. The pair is not changed.

    A stored control star keeps its two fluxes and (FB - FA) / e, e = sqrt(sA^2 + sB^2), but not sA and sB. When they are missing, both are
    bounded by e, the largest either can be: the S/N is then a lower bound and the control's error an upper bound.
    """
    fa, fb = pair["flux_a"], pair["flux_b"]
    out: dict[str, Any] = {key: score(fa["flux"], fa["flux_err"], fb["flux"], fb["flux_err"], floor[name])
                           for key, name in (("central", "floor"), ("conservative", "upper_95"))}
    ctrl = pair.get("control_star")
    if not ctrl:
        out["control"] = "no_control_star"
        return out
    ea, eb = ctrl.get("flux_err_a"), ctrl.get("flux_err_b")
    if ea is None or eb is None:
        sig = ctrl.get("significance")
        ea = eb = (ctrl["flux_b"] - ctrl["flux_a"]) / sig if sig else None
        out["control_errors"] = "upper bound"
    out["control"] = control_check(ctrl["flux_a"], ea, ctrl["flux_b"], eb, floor["floor"]) if ea else "not_checkable"
    return out


def verdict(scores: list[dict[str, Any]]) -> str:
    """The same display rule as display_verdict.py, on the experimental numbers: 'changed', 'likely', 'notsig', or 'refused' (no pair scored)."""
    ok = [s for s in scores if s["central"] is not None and s["conservative"] is not None]
    if not ok:
        return "refused"
    if any(abs(s["conservative"]) >= DETECTION_SIGMA and s["control"] == "consistent" for s in ok):
        return "changed"
    return "likely" if any(abs(s["central"]) >= DETECTION_SIGMA for s in ok) else "notsig"
