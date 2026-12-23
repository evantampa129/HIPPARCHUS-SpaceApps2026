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


# ---------------------------------------------------------------- the words every output prints (PDF, LaTeX, HTML report, TXT, minireport)

CHIP_WORDS = {"changed": "Changed", "likely": "Likely changed", "notsig": "No clear change", "refused": "We can't tell"}   # the chip of the app (Chip.tsx)
CAUTIOUS_WORD = "Not confirmed"   # the chip of a "likely" run whose pairs all fail the cautious floor


def is_cautious(pairs: list[dict[str, Any]], kind: str | None = None) -> bool:
    """True when the run is "likely" only because no pair passes the cautious floor: the app then shows the chip "Not confirmed"."""
    return (kind or run_verdict(pairs)) == "likely" and likely_because(pairs) == "cautious"


def chip_word(pairs: list[dict[str, Any]]) -> str:
    """The word on the app chip for these pairs: Changed, Likely changed, Not confirmed, No clear change or We can't tell."""
    kind = run_verdict(pairs)
    return CAUTIOUS_WORD if is_cautious(pairs, kind) else CHIP_WORDS[kind]


def report_word(pairs: list[dict[str, Any]]) -> str:
    """The chip word as a report headline: a plain "Likely changed" always says it is not confirmed; "Not confirmed" already does."""
    w = chip_word(pairs)
    return "Likely changed, not confirmed" if w == "Likely changed" else w


def photon_noise_mag(pair: dict[str, Any]) -> float | None:
    """The photon-noise error of the flux ratio of one pair in magnitudes (1.0857 * sigma_R / R, sigma_R = |R - 1| / S), or None when it cannot be told."""
    r, s = pair.get("flux_ratio"), pair.get("significance")
    if not (_ok(r) and _ok(s)) or r <= 0 or not s or r == 1:
        return None
    return 2.5 / 2.302585092994046 * (abs(r - 1.0) / abs(s)) / r


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%" if round(x * 100, 1) != round(x * 100) else f"{x * 100:.0f}%"


def verdict_sentence(pairs: list[dict[str, Any]], sigma: float = SIGMA) -> str:
    """The one sentence under the verdict word (the same words as explainSentence in frontend/src/ResultView.tsx), with the reason named truthfully:
    a pair below the rule on photon noise alone is "within the photon noise (±x mag)", never "within what the calibration allows"."""
    kind = run_verdict(pairs)
    n = len(pairs)
    if kind == "refused":
        return "No pair of exposures can be compared, so nothing is said about the star."
    rule = f"{sigma:g}σ"
    ge = lambda v: _ok(v) and abs(v) >= sigma  # noqa: E731
    stat = sum(1 for p in pairs if ge(p.get("significance")))
    has_c = all(_ok(p.get("significance_with_floor")) for p in pairs)
    has_k = all(_ok(p.get("significance_with_floor_conservative")) for p in pairs)
    central = sum(1 for p in pairs if ge(p.get("significance_with_floor"))) if has_c else None
    cons = sum(1 for p in pairs if ge(p.get("significance_with_floor_conservative"))) if has_k else None
    fc = next((p["calibration_floor"] for p in pairs if _ok(p.get("calibration_floor"))), None)
    fk = next((p["calibration_floor_conservative"] for p in pairs if _ok(p.get("calibration_floor_conservative"))), None)
    verb = "changes" if stat == 1 else "change"
    if kind == "notsig":
        if stat > 0 and has_c and central == 0:
            return (f"{stat} of {n} comparable pairs {verb} by {rule} or more on photon noise alone, but none does once the "
                    f"{_pct(fc) if fc is not None else 'central'} calibration allowance is counted, so the difference is within the calibration allowance.")
        head = max(pairs, key=lambda p: abs(p.get("significance") or 0.0))
        mag = photon_noise_mag(head)
        tail = f" (±{mag:.2f} mag)" if mag is not None else ""
        return f"None of the {n} comparable pairs changes by {rule} or more: the difference is within the photon noise{tail}."
    if kind == "likely" and likely_because(pairs) == "cautious":
        return (f"{stat} of {n} comparable pairs {verb} by {rule} or more on photon noise alone and {central or 0} still {'does' if central == 1 else 'do'} with the "
                f"{_pct(fc) if fc is not None else 'central'} calibration allowance, but none does with the cautious {_pct(fk) if fk is not None else ''} allowance, so the change is not confirmed.")
    if kind == "likely":
        controls = [p for p in pairs if p.get("control_check") == "outside_floor"]
        star = "no comparison star in these photos could check the calibration"
        if controls:
            strongest = max(controls, key=lambda p: abs(p.get("significance") or 0))
            significance = (strongest.get("control_star") or {}).get("significance")
            star = "a comparison star in the same photos differs by more than the calibration floor"
            if _ok(significance):
                star += f" ({abs(significance):.1f}σ from no change, insufficient on its own to confirm a calibration shift)"
        return f"{stat} of {n} comparable pairs {verb} by {rule} or more on photon noise alone, but {star}, so a calibration shift cannot be ruled out and the change is not confirmed."
    tail = f"; {cons} of {n} still {'does' if cons == 1 else 'do'} with the cautious {_pct(fk) if fk is not None else ''} calibration allowance" if cons is not None else ""
    return f"{stat} of {n} comparable pairs {verb} by {rule} or more on photon noise alone{tail}."
