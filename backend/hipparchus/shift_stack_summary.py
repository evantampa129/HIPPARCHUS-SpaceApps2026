"""Display summary of the stored shift-and-stack study (EXPERIMENTAL, simulated movers) for the app's panel.

Inputs: submission/evidence/shift_stack_real.json (frozen; read only). Outputs: a small dict with the false-alarm rates of the real
stored cutouts and the recovery of simulated sources. Nothing is measured here and no detection is claimed."""
from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel

THRESHOLD = "6.0"
# Flux levels (in units of the single-frame flux error) shown in the panel; the stored file has nine.
FLUX_SHOWN = ("2", "4", "8", "12")


# Display name of a stacked set.
def _name(key: str, s: dict) -> str:
    if key == "G":
        return "RW Aur, the pairs that pass the checks"
    return f"RW Aur, {s['geometry']['frames']} frames within {math.ceil(s['geometry']['baseline_days'])} days"


# Reduce one set of false-alarm controls to the numbers shown on the page.
def _control(c: dict | None) -> dict | None:
    if not c:
        return None
    hits, ci = c["false_positives"][THRESHOLD]
    return {"n_searches": c["n_searches"], "false_alarms": hits, "ci95": ci, "max_snr_median": c["max_snr_median"]}


# Recovery counts for the flux levels shown, added up over all speeds.
def _recovery(by_speed: dict[str, Any]) -> list[dict]:
    out = []
    for lvl in FLUX_SHOWN:
        n = sum(sp["by_flux"][lvl]["n"] for sp in by_speed.values())
        k = sum(sp["by_flux"][lvl]["recovered"] for sp in by_speed.values())
        out.append({"flux": float(lvl), "n": n, "recovered": k})
    return out


# Reduce the stored shift-and-stack evidence to the small summary the page shows.
def summarize(ev: dict) -> dict:
    sets = []
    for key, s in ev["sets"].items():
        c = s["false_positive_controls"]
        base = s["geometry"]["baseline_days"]
        sets.append({"id": key, "name": _name(key, s), "frames": s["geometry"]["frames"],
                     "baseline_days_min": min(base) if isinstance(base, list) else base, "baseline_days_max": max(base) if isinstance(base, list) else base,
                     "real_no_injection": _control(c.get("real")), "noise_only": _control(c.get("noise")), "time_shuffled": _control(c.get("shuffled")),
                     "recovery": _recovery(s["recovery_by_speed_px_per_day"])})
    return {"label": "EXPERIMENTAL", "movers": "SIMULATED", "threshold_snr": float(THRESHOLD), "psf_note": ev["design"]["psf"],
            "flux_unit": "single-frame flux error at the injection position", "sets": sets,
            "why_not_a_detection": ev["exploratory_added_after_the_first_full_run"]["why"]}


# False-alarm result of the control searches of one set.
class Control(BaseModel):
    n_searches: int
    false_alarms: int
    ci95: list[float]
    max_snr_median: float


# Recovery count at one injected flux level.
class Recovery(BaseModel):
    flux: float
    n: int
    recovered: int


# Summary of one stacked set: its geometry, controls and recovery.
class StackSet(BaseModel):
    id: str
    name: str
    frames: int
    baseline_days_min: float
    baseline_days_max: float
    real_no_injection: Control | None
    noise_only: Control | None
    time_shuffled: Control | None
    recovery: list[Recovery]


# Full summary returned for the shift-and-stack evidence.
class Summary(BaseModel):
    label: str
    movers: str
    threshold_snr: float
    psf_note: str
    flux_unit: str
    sets: list[StackSet]
    why_not_a_detection: str
