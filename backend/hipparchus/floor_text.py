"""The sentences about the two calibration floors that every report and page quotes. Reads stored evidence only and changes no verdict.

The published floor (2.3% central, 10.0% conservative) is submission/evidence/calibration_floor.json. The floor measured later on 24 control stars
(submission/evidence/control_floor.json) is EXPERIMENTAL: it is shown beside the published one and never replaces it."""
from __future__ import annotations

import json

from hipparchus import calibration_floor

CONTROL_FILE = "control_floor.json"


def control_floor() -> dict | None:
    """{floor, interval_68, label} of the control-star measurement, or None when the stored file is missing."""
    try:
        d = json.loads((calibration_floor.EVIDENCE / CONTROL_FILE).read_text())["pooled_estimate"]
        return {"floor": d["floor"], "interval_68": list(d["interval_68"]), "label": "EXPERIMENTAL"}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def control_sentence() -> str:
    c = control_floor()
    if c is None:
        return ""
    lo, hi = c["interval_68"]
    return (f"EXPERIMENTAL: a later measurement on 24 control stars gave a pooled floor of {100 * c['floor']:.1f}% (68% interval "
            f"{100 * lo:.1f} to {100 * hi:.1f}%). All 24 stars occupy one 1.1° patch. The estimate cannot represent the whole sky. It is shown beside the published floor, replaces no published number and changes no verdict.")


def pair_sentence(pairs: list[dict]) -> str:
    """Both published floors and the significance of the strongest valid pair (largest statistical |S|) under each."""
    floor = calibration_floor.load()
    if floor is None:
        return "The calibration floor file is missing, so no floor significance is given."
    head = (f"Published calibration floor: {100 * floor['floor']:.1f}% central and {100 * floor['upper_95']:.1f}% conservative "
            f"(from {floor['n_ratios']} control-star ratios, so poorly constrained).")
    if not pairs:
        return head + " No valid pair, so no floor significance is given."
    p = max(pairs, key=lambda c: abs(c.get("significance") or 0.0))
    fa = (p.get("flux_a") or {}).get("flux")
    s = [calibration_floor.significance_with_floor(p.get("flux_ratio"), p.get("delta_flux_err"), fa, f) for f in (floor["floor"], floor["upper_95"])]
    if None in s:
        return head + " The strongest pair has no usable ratio, so no floor significance is given."
    return head + f" The strongest valid pair is at {abs(s[0]):.1f}σ with the central floor and {abs(s[1]):.1f}σ with the conservative floor."
