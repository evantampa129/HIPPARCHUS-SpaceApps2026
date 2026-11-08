"""The verdict chip of a whole run, as a pure function of its pairs (display rule only; no threshold, method or measurement is changed here).

RULE CHANGE (owner 2026-12-17), the same rule as frontend/src/verdict.ts for every target, live and stored:
  "changed"          at least one valid pair passes 5 sigma with the CONSERVATIVE floor AND the comparison star of that pair agrees (within its floor)
  "likely"           a pair passes 5 sigma with the CENTRAL floor but not both of those
  "notsig"           otherwise (No clear change)
  "refused"          no pair can be compared
Pairs without any floor number (legacy stored evidence) keep the earlier rule: changed, or likely when the comparison star moved more than the floor.
"""

from typing import Any

SIGMA = 5.0  # equals DETECTION_SIGMA; repeated here so this display module imports nothing from the method


# True for a finite number.
def _ok(v: Any) -> bool:
    return isinstance(v, (int, float)) and v == v and abs(v) != float("inf")


# The single verdict shown for a whole run, from its pair results.
def run_verdict(pairs: list[dict[str, Any]]) -> str:
    if not pairs:
        return "refused"
    if not any(p.get("changed") for p in pairs):
        return "notsig"
    if not any(_ok(p.get("significance_with_floor")) or _ok(p.get("significance_with_floor_conservative")) for p in pairs):
        head = max(pairs, key=lambda p: abs(p.get("significance") or 0.0))
        return "likely" if head.get("control_check") == "outside_floor" else "changed"
    if any(_ok(p.get("significance_with_floor_conservative")) and abs(p["significance_with_floor_conservative"]) >= SIGMA and p.get("control_check") == "within_floor" for p in pairs):
        return "changed"
    if any(_ok(p.get("significance_with_floor")) and abs(p["significance_with_floor"]) >= SIGMA for p in pairs):
        return "likely"
    return "notsig"


def likely_because(pairs: list[dict[str, Any]]) -> str:
    """Why a "likely" chip is not "changed" (the same words as likelyBecause in frontend/src/verdict.ts): "control" when a pair passes 5 sigma with the conservative floor
    but its comparison star does not agree (or no pair carries a conservative floor at all), "cautious" when no pair passes the conservative floor."""
    cons = [p for p in pairs if _ok(p.get("significance_with_floor_conservative"))]
    pass_cons = any(abs(p["significance_with_floor_conservative"]) >= SIGMA for p in cons)
    return "control" if pass_cons or not cons else "cautious"
