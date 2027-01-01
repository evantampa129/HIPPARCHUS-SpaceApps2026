"""The three guided cases of the Home screen, read from the stored evidence files only (no archive access, no new measurement).

    python scripts/make_home_cases.py [--write]     # --write rewrites frontend/src/homeCases.json; without it the file is only compared

Every fact on a card comes from submission/evidence/ (target_verdicts.json, floor_pair_table.json, the three per-target files and proper_motion.json); the source of each card line is listed in
docs/design/CARD_SOURCES.md. A fact that is not in the evidence is not shown. A test (tests/test_home_cases.py) fails
when the committed file differs from what this script produces.
"""
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVID = ROOT / "submission" / "evidence"
OUT = ROOT / "frontend" / "src" / "homeCases.json"


# Read one evidence JSON file by name.
def _load(name: str) -> dict:
    return json.loads((EVID / name).read_text())


# Collect the numbers the home page shows for each case from the committed evidence files.
def build() -> dict:
    verdicts = {t["id"]: t for t in _load("target_verdicts.json")["targets"]}
    floor = _load("floor_pair_table.json")
    rw = _load("rw_aur_spherex-d1.json")
    best = max(rw["comparisons"], key=lambda p: p.get("flux_ratio") or 0)
    wise = _load("wise0855_spherex-d6.json")
    bar = _load("barnard_spherex-d6.json")
    pm_t = _load("proper_motion.json")["targets"]["wise0855"]
    pm, pub = pm_t["fit"], pm_t["published"]
    sn = [c[k]["flux"] / c[k]["flux_err"] for c in wise["comparisons"] for k in ("flux_a", "flux_b")]
    um = lambda d: f"{statistics.median(e['wavelength_um'] for e in d['epochs']):.1f} µm"
    rw_n, wise_n, bar_n = verdicts["rw_aur"]["numbers"], verdicts["wise0855"]["numbers"], verdicts["barnard"]["numbers"]
    at = floor["n_at_or_above_rule"]
    n_pairs = floor["n_pairs"]
    rule = f"{floor['rule_sigma']:g}"
    # Control-star rule (frontend/src/calibration.ts): the control star of the strongest pair moved by more than the central calibration floor, so the change is "likely", not confirmed.
    ctrl = best.get("control_star")
    ctrl_dev = abs(ctrl["ratio"] - 1.0) if ctrl else None
    rw_kind = "likely" if ctrl_dev is not None and ctrl_dev > floor["floor_central"] else "changed"
    ctrl_pct = (ctrl_dev or 0) * 100
    ctrl_err = ctrl_pct / abs(ctrl['significance']) if ctrl and ctrl.get('significance') else 0.0  # one-sigma error of the control ratio, from its stored significance
    cases = [
        {"id": "rw_aur", "star": "RW Aurigae", "kind": rw_kind, "label": "LIKELY CHANGED" if rw_kind == "likely" else "CHANGED", "eyebrow": f"RW AURIGAE · D1 · {best['lambda_a_um']:.2f} µm",
         "title": "A young star that likely brightened" if rw_kind == "likely" else "A young star that brightened",
         "key": (f"Likely brighter ×{rw_n['max_flux_ratio']:.2f} at {best['lambda_a_um']:.2f} µm, not confirmed: a control star differs by {ctrl_pct:.0f}% ± {ctrl_err:.0f}%" if rw_kind == "likely"
                 else f"Change supported ×{rw_n['max_flux_ratio']:.2f} at {best['lambda_a_um']:.2f} µm"),
         "detail": f"{round(best['dt_days'])} days apart · {at['central']}/{n_pairs} pairs ≥{rule}σ with the central floor · {at['conservative']}/{n_pairs} with the conservative floor · {at['stat']}/{n_pairs} statistical only"},
        {"id": "barnard", "star": "Barnard's Star", "kind": "refused", "label": "REFUSED", "eyebrow": f"BARNARD'S STAR · D6 · {um(bar)}",
         "title": "Why we say no",
         "key": f"Comparison refused, 0/{bar_n['n_epochs']} usable",
         "detail": f"Flagged pixels on the star in all {bar_n['n_epochs']} epochs (saturation and related flags); {len(bar['comparisons'])} of {bar_n['n_epochs'] * (bar_n['n_epochs'] - 1) // 2:,} possible pairs can be compared; the reason is shown for each"},
        {"id": "wise0855", "star": "WISE 0855−0714", "kind": "notsig", "label": "NOT SIGNIFICANT", "eyebrow": f"WISE 0855-0714 · D6 · {um(wise)}",
         "title": "Our coldest neighbour",
         "key": f"{wise_n['n_comparisons']} valid pairs, no change ≥{rule}σ",
         "detail": f"Largest change {wise_n['max_abs_significance']:.1f}σ; median S/N {statistics.median(sn):.1f} in the {len(sn)} aperture sums, so faint; measured motion {pm['mu_total_arcsec_yr']:.1f} ± {pm['mu_total_err']:.1f}″ per year (experimental), published {pub['published_mu_total_arcsec_yr']:.1f}″ per year (Luhman 2014)"},
    ]
    floor_info = {"rule_sigma": floor["rule_sigma"], "central": floor["floor_central"], "conservative": floor["floor_conservative"], "n_control_ratios": floor["n_control_ratios"],
                  "note": f"The floor rests on N = {floor['n_control_ratios']} control-star ratios, so it is poorly constrained. The {rule}σ rule is unchanged."}
    blind = _load("blind_test.json")
    sc, fl = blind["score"], blind["secondary_with_floors"]["outcome_central_floor"]["stable_control"]
    plain = {
        "rw_aur": (f"RW Aurigae looks {rw_n['max_flux_ratio']:.1f} times brighter. This is not confirmed. A comparison star differs by {ctrl_pct:.0f}% ± {ctrl_err:.0f}%, so the readings may have shifted."
                   if rw_kind == "likely" else f"A young star got {rw_n['max_flux_ratio']:.2f} times brighter in {round(best['dt_days'])} days, at one infrared colour."),
        "barnard": "A very bright star. Its photos are overloaded, so we refuse to compare them.",
        "wise0855": "A very cold, faint brown dwarf, not a star. None of its photos shows a clear change.",
    }
    tour = {"blind": {"variables_total": 10, "variables_refused": blind["counts"]["known_variable"]["refused"],
                      "steady_flagged": sc["S2_stable_flagged"]["k"], "steady_n": sc["S2_stable_flagged"]["n"],
                      "steady_flagged_with_calibration": fl["k"], "overall": sc["overall"],
                      "evidence": "submission/evidence/blind_test.json", "doc": "docs/BLIND_TEST_PREREGISTRATION.md"}}
    return {"_note": "Generated by backend/scripts/make_home_cases.py from the stored evidence files; do not edit by hand.", "plain": plain, "tour": tour, "cases": cases, "floor": floor_info}


# Print the home-case JSON, or write it to its file with --write.
def main() -> int:
    text = json.dumps(build(), indent=1, ensure_ascii=False) + "\n"
    if "--write" in sys.argv:
        OUT.write_text(text)
        print(f"wrote {OUT}")
        return 0
    if not OUT.exists() or OUT.read_text() != text:
        print(f"{OUT} is out of date: run python scripts/make_home_cases.py --write")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
