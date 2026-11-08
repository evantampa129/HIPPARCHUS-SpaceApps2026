"""The "Why not?" checklist for one loaded target.

One list of every check a claimed change has to survive, each passed, partly passed, refused or not available, with the evidence value
next to it. It only re-reads outputs the analysis already has (the comparisons, the refused-pair counts, the stored stability run and the
stored calibration floor). It runs no photometry and changes nothing. A check that cannot run is "na" and is never counted as a pass.
EXPERIMENTAL, like the numbers it shows.
"""
from __future__ import annotations

import copy
from typing import Any

from hipparchus import calibration_floor
from hipparchus.compare import SAME_VISIT_DAYS
from hipparchus.typography import typo

LABEL = "EXPERIMENTAL: re-reads the outputs of this analysis and the stored stability run; it adds no new measurement."
DETECTION_SIGMA = 5.0
NULL_LIMIT_SIGMA = 3.0


# Build one check row, with the fraction clamped between 0 and 1 and the texts typeset.
def _row(rid: str, title: str, state: str, fraction: float | None, value: str, why: str, source: str) -> dict[str, Any]:
    if fraction is not None:
        fraction = max(0.0, min(1.0, float(fraction)))
    return {"id": rid, "title": title, "state": state, "fraction": fraction, "value": typo(value), "why": typo(why), "source": source}


# Fraction as a percentage with one decimal.
def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def _stability_parts(cl: dict) -> str:
    """What the stored checks of one claim are made of, from the stored counts, so the total agrees with the table of cells shown next to it."""
    g, lo, wl = cl.get("settings_grid"), cl.get("leave_one_pair_out"), cl.get("wavelength_rule")
    if not (g and lo and wl and cl.get("with_current_floors")):
        return "Stored run over aperture, annulus, mask, calibration and leave-one-pair-out."
    return (f"The {cl['n_checks']} checks are the {g[1]} aperture × annulus cells of the table, {lo[1]} leave-one-pair-out runs, 2 calibration floors "
            f"(central and conservative) and {wl[1]} wavelength rules. The table shows the as-flagged mask without extra calibration; the other masks and calibrations were also run.")


def _no_detection(pair: dict[str, Any]) -> bool:
    """True when the target's flux is below the detection threshold (flux over its error) in BOTH epochs of the pair. Reads the pair's own flux numbers."""
    snr = []
    for k in ("flux_a", "flux_b"):
        f = pair.get(k) or {}
        fl, er = f.get("flux"), f.get("flux_err")
        if not isinstance(fl, (int, float)) or not isinstance(er, (int, float)) or er <= 0:
            return False
        snr.append(fl / er)
    return all(x < DETECTION_SIGMA for x in snr)


# Build the list of check rows for a target from its analysis and robustness results.
def build(analysis: dict[str, Any], robustness: dict[str, Any] | None = None, floor: Any = "load") -> dict[str, Any]:
    n_epochs = int(analysis.get("n_epochs") or 0)
    n_usable = int(analysis.get("n_usable") or 0)
    comps = list(analysis.get("comparisons") or [])
    refused = analysis.get("refused_pairs") or {}
    total_pairs = n_epochs * (n_epochs - 1) // 2
    if floor == "load":
        floor = calibration_floor.load()
    rows: list[dict[str, Any]] = []

    # 1. Quality flags
    if n_usable == 0:
        st, why = "refused", "No exposure has clean pixels around the target, so there is nothing to compare."
    elif n_epochs and n_usable / n_epochs < 0.5:
        st, why = "caution", "Fewer than half of the exposures are usable; the rest were dropped for flagged or invalid pixels."
    else:
        st, why = "passed", "Most exposures have clean pixels around the target."
    rows.append(_row("quality", "Quality flags", st, n_usable / n_epochs if n_epochs else 0.0,
                     f"{n_usable} of {n_epochs} exposures usable", why, "n_usable, n_epochs"))

    # 2. Wavelength rule
    wm = int(refused.get("wavelength_mismatch", 0))
    if total_pairs == 0:
        st, why, frac = "na", "There are no pairs to test.", None
    elif wm >= total_pairs:
        st, why, frac = "refused", "Every pair compares different wavelengths, which would be a colour difference, not a brightness change.", 0.0
    else:
        st, why, frac = "passed", "Pairs whose wavelengths differ by more than half a band were refused; the rest compare like with like.", 1 - wm / total_pairs
    rows.append(_row("wavelength", "Wavelength rule", st, frac, f"{wm:,} of {total_pairs:,} pairs refused for wavelength mismatch", why, "refused_pairs.wavelength_mismatch"))

    # 3. Pair compatibility
    # A pair can carry several refusal reasons, so the reasons are listed one by one and never added up (they used to sum to more than the number of pairs).
    other_reasons = dict(sorted(((k, int(v)) for k, v in refused.items() if k != "wavelength_mismatch" and int(v) > 0), key=lambda kv: (-kv[1], kv[0])))   # largest first; equal counts by name, so the sentence never changes order between runs
    other = len(other_reasons)
    if comps:
        st, why = "passed", "These pairs have the same detector, a valid wavelength match and clean pixels in both exposures."
    else:
        st, why = "refused", "No pair survived the quality and wavelength rules, so no change can be claimed."
    rows.append(_row("pairs", "Pair compatibility", st, len(comps) / total_pairs if total_pairs else 0.0,
                     f"{len(comps)} of {total_pairs:,} pairs comparable", why + (" Other reasons for refusing pairs (a pair can have more than one): " + ", ".join(f"{k.replace('_', ' ').replace('nan pixels', 'pixels with no data (NaN)')} in {v:,}" for k, v in other_reasons.items()) + "." if other else ""),
                     "comparisons, refused_pairs"))

    # 4. Same-visit null test
    nulls = [t for t in (analysis.get("null_tests") or []) if isinstance(t, dict) and t.get("significance") is not None]
    if nulls:
        worst = max(abs(t["significance"]) for t in nulls)
        ok = worst < NULL_LIMIT_SIGMA
        rows.append(_row("null", "Same-visit null test", "passed" if ok else "refused", min(1.0, 1 - worst / (2 * NULL_LIMIT_SIGMA)) if ok else 0.0,
                         f"{len(nulls)} same-visit pairs, largest {worst:.1f}σ",
                         "Two exposures of the same visit should not differ.", "null_tests"))
    else:
        nts = analysis.get("null_test_status") or {}
        n_sv = int(nts.get("same_visit_pairs") or 0)
        if not nts:  # stored evidence has no status: count the pairs closer than the same-visit window from the stored epoch times
            mjds = sorted(e["mjd"] for e in (analysis.get("epochs") or []) if isinstance(e, dict) and e.get("mjd") is not None)
            n_sv = sum(1 for i, a in enumerate(mjds) for b in mjds[i + 1:] if b - a < SAME_VISIT_DAYS)
        if n_sv:
            rows.append(_row("null", "Same-visit null test", "na", None, f"{n_sv} same-visit pairs, none comparable",
                             f"There are {n_sv} pairs taken within 0.5 days, but none can be compared: exposures of one visit see the star at different "
                             "wavelengths or have flagged pixels. This is not a pass.", "null_tests"))
        else:
            rows.append(_row("null", "Same-visit null test", "na", None, "no same-visit pair available",
                             "A pair taken within 0.5 days is needed; no two exposures of this target are that close. This is not a pass.", "null_tests"))

    # 5. Statistical significance
    best = max(comps, key=lambda c: abs(c.get("significance") or 0.0)) if comps else None
    best_sig = abs(best["significance"]) if best and best.get("significance") is not None else None
    if best_sig is None:
        rows.append(_row("significance", "Statistical significance", "na", None, "no valid pair", "Nothing was measured.", "comparisons.significance"))
    elif best_sig >= DETECTION_SIGMA:
        rows.append(_row("significance", "Statistical significance", "passed", min(best_sig / DETECTION_SIGMA, 1.0), f"largest {best_sig:.1f}σ, at least 5σ",
                         "Statistical significance alone is not a verdict; the next checks test it.", "comparisons.significance"))
    elif _no_detection(best):
        # Nothing is detected in either epoch of the strongest pair, so there is no source to compute a significance for. That is not a refusal.
        rows.append(_row("significance", "Statistical significance", "na", None, f"no detection in either epoch (largest pair {best_sig:.2f}σ)",
                         "No detection in either epoch, so no significance can be computed.", "comparisons.significance"))
    else:
        rows.append(_row("significance", "Statistical significance", "refused", best_sig / DETECTION_SIGMA, f"largest {best_sig:.2f}σ, below 5σ",
                         f"No pair reaches the 5σ detection threshold, so no change is claimed. The largest pair is {best_sig:.2f}σ, below the 5σ needed to call a change.", "comparisons.significance"))

    # 6. Calibration floors (central and conservative), on the strongest pair, by the same function as the app
    f_row = None
    c_sig = k_sig = None
    if best is not None and best_sig is not None and best_sig >= DETECTION_SIGMA:
        c = copy.deepcopy(best)
        calibration_floor.annotate(c, floor)
        c_sig, k_sig = c.get("significance_with_floor"), c.get("significance_with_floor_conservative")
        if c_sig is None or k_sig is None:
            f_row = _row("floors", "Calibration floors", "na", None, f"{best_sig:.1f}σ statistical; floor not available",
                         "The stored calibration floor could not be read or applied.", "calibration_floor.json")
        else:
            fc, fk = c.get("calibration_floor"), c.get("calibration_floor_conservative")
            ac, ak = abs(c_sig), abs(k_sig)
            st = "passed" if (ac >= DETECTION_SIGMA and ak >= DETECTION_SIGMA) else ("caution" if ac >= DETECTION_SIGMA else "refused")
            why = {"passed": "The change stays at least 5σ with both floors.",
                   "caution": "The change holds with the central floor but not with the conservative one.",
                   "refused": "The change falls below 5σ once the central floor is added."}[st]
            f_row = _row("floors", "Calibration floors", st, min(ak / DETECTION_SIGMA, 1.0),
                         f"{best_sig:.1f}σ statistical → {ac:.1f}σ with {_pct(fc)} → {ak:.1f}σ with {_pct(fk)}", why + " (N=6 control ratios: poorly constrained.)",
                         "calibration_floor.json")
    if f_row is None:
        f_row = _row("floors", "Calibration floors", "na", None, "nothing to test", "No pair reaches 5σ, so there is no change for the floors to test.", "calibration_floor.json")
    rows.append(f_row)

    # 7. Control star
    ctrl = (best or {}).get("control_star") if f_row["state"] != "na" else None
    fl = floor.get("floor") if isinstance(floor, dict) else None
    if ctrl and fl is not None and ctrl.get("ratio") is not None:
        dev = abs(ctrl["ratio"] - 1.0)
        ok = dev <= fl
        rows.append(_row("control", "Control star", "passed" if ok else "refused", max(0.0, 1 - dev / (2 * fl)) if ok else 0.0,
                         f"control ratio {ctrl['ratio']:.3f} (floor ±{_pct(fl)})",
                         "A nearby star that should not change stays within the floor." if ok else
                         "A nearby star that should not change moved by more than the floor, so part of the change may be calibration.",
                         "comparisons.control_star"))
    else:
        rows.append(_row("control", "Control star", "na", None, "no control star or no change to test",
                         "No control star was measured for the strongest pair. This is not a pass.", "comparisons.control_star"))

    # 8. Stability across analysis settings (stored run, not recomputed)
    claims = (robustness or {}).get("claims") or []
    if claims and claims[0].get("n_checks"):
        cl = claims[0]
        n, h = int(cl["n_checks"]), int(cl["n_holding"])
        st = "passed" if h == n else ("caution" if h * 2 >= n else "refused")
        rows.append(_row("stability", "Stability", st, h / n, f"{h} of {n} analysis settings hold",
                         f"Claim: {cl.get('claim', '')}. {_stability_parts(cl)}", "robustness_current_floor.json"))
    else:
        rows.append(_row("stability", "Stability", "na", None, "no stored stability run for this target",
                         "The stored run has no claim for this target. This is not a pass.", "robustness_current_floor.json"))

    tally = {s: sum(r["state"] == s for r in rows) for s in ("passed", "caution", "refused", "na")}
    if not comps:
        head = f"No valid pair, so no change is claimed. {tally['na']} of 8 checks could not run."
    elif best_sig is not None and best_sig < DETECTION_SIGMA:
        head = f"{len(comps)} valid pairs; none changes by 5σ (largest {best_sig:.2f}σ). {tally['passed']} of 8 checks passed, {tally['na']} not available."
    else:
        head = (f"Largest change {best_sig:.1f}σ. {tally['passed']} of 8 checks passed, {tally['caution']} partly, "
                f"{tally['refused']} refused, {tally['na']} not available.")
    return {"headline": head, "rows": rows, "label": LABEL}
