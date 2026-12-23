"""One registry for every number we quote in public.

Pipeline stage: EXPLAIN (public numbers).
Inputs : evidence files under submission/evidence.
Outputs: one registry of quoted claims and the outputs that quote them.

Each claim is computed from the evidence files, formatted once, and listed with
the outputs that quote it (README, Judge Mode, report, portal texts). The drift
test rebuilds every claim and checks that each listed output still contains the
exact string, so a re-run that changes a number cannot leave a stale copy
somewhere else.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EV = ROOT / "submission" / "evidence"

DOIS = {"DR1": "10.26131/IRSA678", "QR3": "10.26131/IRSA662"}

# Output files a claim can be quoted in, by short name.
CHANNELS = {
    "readme": "docs/DETAILS.md",
    "site": "docs/index.html",
    "report": "report/HIPPARCHUS_AETHENOVA_FINAL.tex",
    "portal": "submission/portal_texts.md",
    "bench": "submission/benchmark/README.md",
}


# Path of an evidence file, in submission/evidence or relative to submission/.
def _path(name: str) -> Path:
    # Plain names live in submission/evidence; post-hackathon results are named
    # relative to submission/ (e.g. "benchmark/injection_completeness.json").
    return ROOT / "submission" / name if "/" in name else EV / name


# Loads an evidence file; a CSV claim is just its line count.
def _load(name: str):
    p = _path(name)
    if p.suffix == ".csv":
        return sum(1 for _ in p.open())          # a CSV claim counts its lines (header included)
    return json.loads(p.read_text())


# sha256 of an evidence file.
def _sha(name: str) -> str:
    return hashlib.sha256(_path(name).read_bytes()).hexdigest()


# Completeness of the empty-sky injections at a given signal-to-noise.
def _empty_sky(c, snr):
    return next(r["completeness"] for r in c["completeness_vs_snr"] if r["formal_snr_injected"] == snr)


def _px_recovery(d, kind):
    """Range over both visit windows and the speeds 0.6, 1.0 and 1.4 px/day of the single-frame flux error at which injected movers
    are recovered in at least half of the tracks (kind='half') or in all of them from there upward (kind='all'). SIMULATED."""
    vals = []
    for st in ("U1", "U2"):
        fl = d["sets"][st]["flux_levels"]
        for sp in ("0.6", "1.0", "1.4"):
            g = d["sets"][st]["recovered_fraction_by_speed"][sp]
            if kind == "half":
                vals.append(next(f for f, x in zip(fl, g) if x >= 0.5))
            else:
                vals.append(next(f for i, f in enumerate(fl) if all(x == 1.0 for x in g[i:])))
    return min(vals), max(vals)


def _rw_floor(ev, key):
    """The best pair's significance with the stored floor, computed the way the application does (calibration_floor.annotate), not from a rounded table."""
    from hipparchus import calibration_floor
    c = dict(_rw_best(ev))
    calibration_floor.annotate(c, calibration_floor.load())
    return c[key]


def bh_secondary(ev):
    """(pairs tested, flagged) for the secondary check of the round-2 pre-registration: Benjamini-Hochberg at q = 0.05 over one star's valid pairs,
    from the significances with the central floor (the way the application computes them). Display only; no verdict or threshold changes."""
    import math
    from hipparchus import calibration_floor
    fl = calibration_floor.load()
    sig = []
    for c in ev.get("comparisons") or []:
        c = dict(c)
        calibration_floor.annotate(c, fl)
        if c.get("significance_with_floor") is not None:
            sig.append(c["significance_with_floor"])
    ps = sorted(math.erfc(abs(x) / math.sqrt(2)) for x in sig)
    m = len(ps)
    return m, any(p * m <= 0.05 * (i + 1) * (1 + 1e-12) for i, p in enumerate(ps))


# Text for the blind-test pair count and whether a change was flagged.
def _bh_display(x):
    m, flag = x
    return "no pair to test" if m == 0 else f"{m} pairs: {'change flagged' if flag else 'no change flagged'}"


# The comparison with the largest flux ratio.
def _rw_best(ev):
    return max(ev["comparisons"], key=lambda c: c["flux_ratio"])


# Standard deviation of the null test over all targets.
def _null_scatter(v):
    return v["all_targets"]["null_test"]["std"]


# Recovered fraction of the simulated injections at a given signal-to-noise.
def _inj(v, snr):
    return next(r["recovered_fraction"] for r in v["all_targets"]["injection_SIMULATED"]
                if r["snr_injected"] == snr)


# We keep the claim table as plain data: (id, status, evidence file, how to get
# the value, how to print it, channels, claim text, caveat). The formatter is
# the single place where rounding happens.
SPEC = [
    ("rw_aur.flux_ratio", "validated_real_observation", "rw_aur_spherex-d1.json",
     lambda e: _rw_best(e)["flux_ratio"], lambda x: f"{x:.2f}",
     ["readme", "site", "report", "portal"],
     "RW Aur is about 2.56 times brighter at 0.76 µm about a year later (largest ratio among the compared pairs).",
     "RW Aur A+B is unresolved by SPHEREx; ratio includes both components."),
    ("rw_aur.formal_sigma", "validated_real_observation", "rw_aur_spherex-d1.json",
     lambda e: _rw_best(e)["significance"], lambda x: f"{x:.0f}",
     ["readme", "site", "report", "portal"],
     "Formal significance of the largest change.",
     "Statistical only; 25.7σ with the central calibration floor (2.3%) and 6.1σ with the conservative one (10.0%); the floor rests on N=6 control ratios and is poorly constrained."),
    ("rw_aur.control_deviation", "validated_real_observation", "rw_aur_spherex-d1.json",
     lambda e: abs(_rw_best(e)["control_star"]["ratio"] - 1.0), lambda x: f"{x * 100:.0f}%",
     ["readme", "site", "portal"],
     "A comparison (control) star differs by about 14% between the same two photos as the largest RW Aur change (± 9%, see rw_aur.control_error).",
     "More than the 10.0% conservative calibration allowance, so the RW Aur change is called likely, not confirmed."),
    ("rw_aur.control_error", "validated_real_observation", "rw_aur_spherex-d1.json",
     lambda e: abs(_rw_best(e)["control_star"]["ratio"] - 1.0) / abs(_rw_best(e)["control_star"]["significance"]), lambda x: f"{x * 100:.0f}%",
     ["readme", "site", "portal"],
     "The one-sigma error of that comparison star's ratio is about 9%, so its 14% difference is about 1.4 sigma.",
     "A calibration shift cannot be ruled out; this is why the RW Aur change is not confirmed."),
    ("rw_aur.dt_days", "validated_real_observation", "rw_aur_spherex-d1.json",
     lambda e: round(_rw_best(e)["dt_days"]), lambda x: f"{x}",
     ["readme", "site", "report", "portal"],
     "The two RW Aur photos with the largest ratio were taken 371 days apart.",
     "RW Aur A and B are not separated by SPHEREx; the measurement includes both."),
    ("rw_aur.valid_pairs", "validated_real_observation", "rw_aur_spherex-d1.json",
     lambda e: len(e["comparisons"]), lambda x: f"{x}",
     ["readme", "site", "report", "portal"],
     "Number of RW Aur pairs that pass every check.", ""),
    ("rw_aur.all_pairs", "validated_real_observation", "rw_aur_spherex-d1.json",
     lambda e: e["n_epochs"] * (e["n_epochs"] - 1) // 2, lambda x: f"{x}",
     ["readme", "site", "report", "portal"],
     "Number of RW Aur epoch pairs considered.", ""),
    ("wise0855.detected_epochs", "experimental_real_observation", "wise0855_position_check.json",
     lambda e: (e["n_detected"], e["n_epochs"]), lambda x: f"{x[0]} of {x[1]}", ["readme"],
     "WISE 0855 epochs in which the source is detected at the propagated position.",
     "The other epochs are consistent with noise at that position."),
    ("rw_aur.refused_pairs", "validated_real_observation", "rw_aur_spherex-d1.json",
     lambda e: e["n_epochs"] * (e["n_epochs"] - 1) // 2 - len(e["comparisons"]), lambda x: f"{x:,}",
     ["readme"], "RW Aur epoch pairs refused, each with its reason.", ""),
    ("barnard.epochs", "validated_real_observation", "barnard_spherex-d6.json",
     lambda e: e["n_epochs"], lambda x: f"{x}",
     ["readme", "site", "report", "portal"],
     "Barnard's Star epochs found; none usable (saturation flags), so the comparison is refused.", ""),
    ("barnard.usable", "validated_real_observation", "barnard_spherex-d6.json",
     lambda e: e["n_usable"], lambda x: f"{x}", [],
     "Usable Barnard's Star epochs.", ""),
    ("wise0855.valid_pairs", "validated_real_observation", "wise0855_spherex-d6.json",
     lambda e: len(e["comparisons"]), lambda x: f"{x}",
     ["readme", "site", "report", "portal"],
     "WISE 0855 valid pairs.", "Low sensitivity: cannot prove constancy."),
    ("wise0855.max_sigma", "validated_real_observation", "wise0855_spherex-d6.json",
     lambda e: max(abs(c["significance"]) for c in e["comparisons"]), lambda x: f"{x:.1f}",
     ["readme", "site", "report", "portal"],
     "Largest WISE 0855 change in σ; no ≥5σ change.", ""),
    ("robustness.rw_aur_settings_frozen", "validated_real_observation", "robustness.json",
     lambda e: (e["targets"]["rw_aur"]["claims"][0]["n_holding"], e["targets"]["rw_aur"]["claims"][0]["n_checks"]),
     lambda x: f"{x[0]}/{x[1]}", ["readme", "report"],
     "RW Aur '≥1.5× at ≥5σ' holds across the analysis settings (24/24) in the FROZEN first-submission run, which used the retired 12.5% field-star floor (historical).",
     "Rule-based stability labels, not probabilities. Superseded by robustness.rw_aur_settings_current."),
    ("robustness.rw_aur_settings_current", "validated_real_observation", "robustness_current_floor.json",
     lambda e: (e["targets"]["rw_aur"]["claims"][0]["n_holding"], e["targets"]["rw_aur"]["claims"][0]["n_checks"]),
     lambda x: f"{x[0]}/{x[1]}", ["readme", "report", "site", "portal"],
     "RW Aur '≥1.5× at ≥5σ' holds across the analysis settings (25/25) with the current control-star floors (2.3% central, 10.0% conservative).",
     "Rule-based stability labels, not probabilities. Same labels as the frozen run (NF-01)."),
    ("validation.null_scatter", "validated_real_observation", "validation.json",
     _null_scatter, lambda x: f"{x:.2f}", ["readme", "site", "report", "portal"],
     "Blank-sky null-test scatter (ideal 1).", ""),
    ("validation.injection_snr5", "synthetic_test", "validation.json",
     lambda v: _inj(v, 5), lambda x: f"{100 * x:.0f}%", ["readme", "portal"],
     "SIMULATED injection recovery at S/N 5.", "SIMULATED sources on real backgrounds."),
    ("validation.injection_snr7", "synthetic_test", "validation.json",
     lambda v: _inj(v, 7), lambda x: f"{100 * x:.0f}%", ["readme", "portal"],
     "SIMULATED injection recovery at S/N 7.", "SIMULATED sources on real backgrounds."),
    ("kleopatra.rms_ra", "experimental_real_observation", "motion_check.json",
     lambda m: m["residuals_vs_horizons_spherex_arcsec"]["all_detections_near_prediction"]["rms_ra_cosdec"],
     lambda x: f"{x:.2f}", ["readme", "site", "report", "portal"],
     "Kleopatra RA·cosDec rms offset from JPL Horizons (observer SPHEREx), arcsec.",
     "Known asteroid; method validation only, not a discovery."),
    ("kleopatra.rms_dec", "experimental_real_observation", "motion_check.json",
     lambda m: m["residuals_vs_horizons_spherex_arcsec"]["all_detections_near_prediction"]["rms_dec"],
     lambda x: f"{x:.2f}", ["readme", "site", "report", "portal"],
     "Kleopatra Dec rms offset from JPL Horizons (observer SPHEREx), arcsec.", ""),
    # The numbers shown inside the films (Manim clips M06 and M20). The README sentence "Numbers shown inside the films" quotes them; the Manim tests tie the clips to the same files.
    ("kleopatra.track_detections", "experimental_real_observation", "motion_check.json",
     lambda m: m["residuals_vs_horizons_spherex_arcsec"]["linked_track_members"]["n"], lambda x: f"{x} detections", ["readme"],
     "Detections of (216) Kleopatra in the linked track shown in the film (clip M06).", "Known asteroid; method validation only, not a discovery."),
    ("kleopatra.track_visits", "experimental_real_observation", "motion_check.json",
     lambda m: m["blind_search"]["tracks"][0]["n_visits"], lambda x: f"{x} visits", ["readme"],
     "Visits of the linked Kleopatra track shown in the film (clip M06).", ""),
    ("kleopatra.rate_sigma", "experimental_real_observation", "motion_check.json",
     lambda m: max(abs(m["fitted_motion"]["rate_difference_arcsec_h"][k]) for k in ("sigma_ra_cosdec", "sigma_dec")), lambda x: f"{x:.2f}σ", ["readme"],
     "Largest difference between the fitted and the JPL Horizons rate of Kleopatra, in sigma (clip M06).", ""),
    ("kleopatra.irsa_most_images", "experimental_real_observation", "irsa_tools_check.json",
     lambda m: m["most"]["match"]["n_most"], lambda x: f"{x}", ["readme"],
     "Kleopatra images that IRSA's Moving Object Search Tool lists, all among the exposures of our blind search.", "Consistency check only; IRSA's tools are references, not ground truth."),
    ("barnard.pm_epochs_used", "experimental_real_observation", "proper_motion.json",
     lambda p: (p["targets"]["barnard"]["fit"]["n_selected"], p["targets"]["barnard"]["n_epochs_loaded"]), lambda x: f"{x[0]} of {x[1]}", ["readme"],
     "Barnard's Star stored exposures used for the EXPERIMENTAL proper-motion fit shown in the film (clip M20).", "Experimental; the preset comparison itself is refused."),
    ("kleopatra.outlier_flagged", "validated_real_observation", "motion_check.json",
     lambda m: (m["pipeline_flag_finding"]["n_with_outlier"], m["pipeline_flag_finding"]["n_exposures"]),
     lambda x: f"{x[0]} of {x[1]}", ["site", "report", "portal"],
     "Exposures where the SPHEREx pipeline flags the asteroid as OUTLIER.", ""),
    # The calibration floor (V1). The counts come from floor_pair_table.json; the floor is poorly constrained (N=6) and every row says so.
    ("floor.central", "experimental_real_observation", "floor_pair_table.json",
     lambda f: f["floor_central"], lambda x: f"{100 * x:.1f}%", ["readme", "site"],
     "Central calibration floor measured from the stored control stars.", "N=6 control ratios, all from RW Aur: poorly constrained."),
    ("floor.conservative", "experimental_real_observation", "floor_pair_table.json",
     lambda f: f["floor_conservative"], lambda x: f"{100 * x:.1f}%", ["readme", "site"],
     "Conservative calibration floor (95% upper limit).", "N=6 control ratios, all from RW Aur: poorly constrained."),
    ("floor.pairs_stat", "experimental_real_observation", "floor_pair_table.json",
     lambda f: (f["n_at_or_above_rule"]["stat"], f["n_pairs"]), lambda x: f"{x[0]} of {x[1]}", ["readme", "site"],
     "RW Aur valid pairs at 5 sigma or more on the statistical error.", ""),
    ("floor.pairs_central", "experimental_real_observation", "floor_pair_table.json",
     lambda f: (f["n_at_or_above_rule"]["central"], f["n_pairs"]), lambda x: f"{x[0]} of {x[1]}", ["readme", "site"],
     "RW Aur valid pairs at 5 sigma or more with the central floor.", "N=6 control ratios: poorly constrained."),
    ("floor.pairs_conservative", "experimental_real_observation", "floor_pair_table.json",
     lambda f: (f["n_at_or_above_rule"]["conservative"], f["n_pairs"]), lambda x: f"{x[0]} of {x[1]}", ["readme", "site"],
     "RW Aur valid pairs at 5 sigma or more with the conservative floor.", "N=6 control ratios: poorly constrained."),
    # The zero point run (EXPERIMENTAL, pre-registered, larger cutouts). The 2MASS band was tested; every detector is NOT RELIABLE.
    ("zp.2mass_exposures", "experimental_real_observation", "zero_point_run.json",
     lambda z: z["bands"]["2mass"]["n_star_exposures_snr10"], lambda x: f"{x:,}", ["readme", "site"],
     "Zero point run, 2MASS band: star-exposures at S/N 10 or more over three fields.", "NOT RELIABLE on both detectors: the check that the two wavelength halves agree failed."),
    ("zp.det2_scatter", "experimental_real_observation", "zero_point_run.json",
     lambda z: z["bands"]["2mass"]["detectors"]["2"]["relative_scatter"], lambda x: f"{100 * x:.1f}%", ["readme", "site"],
     "Zero point run, 2MASS band, detector 2: scatter of the measured to expected ratio.", "NOT RELIABLE (halves check A3 failed)."),
    ("zp.det3_scatter", "experimental_real_observation", "zero_point_run.json",
     lambda z: z["bands"]["2mass"]["detectors"]["3"]["relative_scatter"], lambda x: f"{100 * x:.1f}%", ["readme", "site"],
     "Zero point run, 2MASS band, detector 3: scatter of the measured to expected ratio.", "NOT RELIABLE (halves check A3 and brightness-trend check A5 failed)."),
    ("floor.n_control", "experimental_real_observation", "floor_pair_table.json",
     lambda f: f["n_control_ratios"], lambda x: f"N={x}", ["readme", "site"],
     "Number of control ratios the floor rests on.", "All from one field."),
    ("floor.control_pooled", "experimental_real_observation", "control_floor.json",
     lambda f: f["pooled_estimate"]["floor"], lambda x: f"{100 * x:.1f}%", ["readme", "site"],
     "EXPERIMENTAL pooled floor measured on 24 control stars, shown beside the published floor.", "All 24 stars occupy one 1.1° patch. The estimate cannot represent the whole sky. The pairs share epochs. No verdict changed."),
    ("floor.control_interval", "experimental_real_observation", "control_floor.json",
     lambda f: tuple(f["pooled_estimate"]["interval_68"]), lambda x: f"{100 * x[0]:.1f}% to {100 * x[1]:.1f}%", ["readme", "site"],
     "68% interval of the control-star floor.", "Optimistic: the pairs share epochs."),
    ("rw_aur.sigma_central", "experimental_real_observation", "rw_aur_spherex-d1.json",
     lambda e: _rw_floor(e, "significance_with_floor"), lambda x: f"{x:.1f}σ", ["readme", "site"],
     "Significance of the largest RW Aur change with the central floor.", "Floor poorly constrained (N=6)."),
    ("rw_aur.sigma_conservative", "experimental_real_observation", "rw_aur_spherex-d1.json",
     lambda e: _rw_floor(e, "significance_with_floor_conservative"), lambda x: f"{x:.1f}σ", ["readme", "site"],
     "Significance of the largest RW Aur change with the conservative floor.", "Floor poorly constrained (N=6)."),
    ("wise0855.max_sigma_2dp", "validated_real_observation", "wise0855_spherex-d6.json",
     lambda e: max(abs(c["significance"]) for c in e["comparisons"]), lambda x: f"{x:.2f}σ", ["readme"],
     "Largest WISE 0855 change in sigma (two decimals, as in the verdict table).", "Low sensitivity: cannot prove constancy."),
    # The Planet X sensitivity map (D3, SIMULATED): one quantitative sentence for the stated assumptions. Never a limit on the real sky.
    ("planetx.sim_half_recovery", "synthetic_test", "planetx_sensitivity_map.json",
     lambda d: _px_recovery(d, "half"), lambda x: f"{x[0]:g} to {x[1]:g}", ["readme", "site"],
     "SIMULATED movers injected into real RW Aur cutouts: single-frame flux errors at which at least half of the tracks are recovered (speeds 0.6 to 1.4 px/day, two visit windows).",
     "SIMULATED, one field, false alarms not controlled; no calibrated magnitude."),
    ("planetx.sim_full_recovery", "synthetic_test", "planetx_sensitivity_map.json",
     lambda d: _px_recovery(d, "all"), lambda x: f"{x[0]:g} to {x[1]:g}", ["readme", "site"],
     "SIMULATED movers injected into real RW Aur cutouts: single-frame flux errors from which every injected track is recovered.",
     "SIMULATED, one field, false alarms not controlled; no calibrated magnitude."),
    ("planetx.sim_motion", "synthetic_test", "planetx_sensitivity_map.json",
     lambda d: tuple(d["motion_range"]["px_per_day"]), lambda x: f"{x[0]:g} to {x[1]:g}", ["readme", "site"],
     "SIMULATED motion range in pixels per day (parallax of a body at about 400 to 1000 AU).",
     "SIMULATED; an assumption about where such a body would be, not a measurement."),
    # The pre-registered blind test (REAL data, not the protected holdout). Reported as defined in docs/BLIND_TEST_PREREGISTRATION.md.
    ("blind.var_detected", "experimental_real_observation", "blind_test.json",
     lambda d: (d["score"]["S1_variables_detected"]["k"], d["score"]["S1_variables_detected"]["n"]), lambda x: f"{x[0]} of {x[1]}", ["readme", "site"],
     "Blind test, variables with a valid pair that the unchanged pipeline flagged as changed (S1 needs at least 5 such variables, so it is inconclusive).",
     "Only one of 10 variables had a valid pair; the verdict is inconclusive, not a pass."),
    ("blind.var_refused", "experimental_real_observation", "blind_test.json",
     lambda d: (d["counts"]["known_variable"]["refused"], 10), lambda x: f"{x[0]} of {x[1]}", ["readme", "site"],
     "Blind test, Gaia variables the pipeline refused (no valid pair, mostly saturated bright red giants).",
     "A refusal is a result, not a failure to run."),
    ("blind.stable_flagged", "experimental_real_observation", "blind_test.json",
     lambda d: (d["score"]["S2_stable_flagged"]["k"], d["score"]["S2_stable_flagged"]["n"]), lambda x: f"{x[0]} of {x[1]}", ["readme", "site"],
     "Blind test, unflagged Gaia stars with a valid pair that the pipeline flagged as changed WITHOUT a calibration floor (pre-registered S2 allows at most 25%: not met).",
     "Small sample (5); every flag came from pairs with large statistical significance and no floor."),
    ("blind.stable_floor_flagged", "experimental_real_observation", "blind_test.json",
     lambda d: (d["secondary_with_floors"]["outcome_central_floor"]["stable_control"]["k"], d["secondary_with_floors"]["outcome_central_floor"]["stable_control"]["n"]),
     lambda x: f"{x[0]} of {x[1]}", ["readme", "site"],
     "Blind test, the same stable stars flagged once the 2.3% central floor is applied (pre-registered secondary analysis).",
     "Secondary, not the pass criterion; the floor was set before this test, but the sample is only 5."),
    ("blind.stable_refused", "experimental_real_observation", "blind_test.json",
     lambda d: (d["counts"]["stable_control"]["refused"], 10), lambda x: f"{x[0]} of {x[1]}", ["readme", "site"],
     "Blind test, unflagged Gaia stars the pipeline refused.", "A refusal is a result."),
    # Method v2 calibration on 4 other fields (REAL data, NOT blind; steps are SIMULATED), deep fields and the Gaia DR4 check of RW Aur.
    ("calib.central_false", "experimental_real_observation", "method_v2_validation.json",
     lambda d: (d["false_change"]["central_floor_flagged"], d["false_change"]["stars_with_a_valid_pair"]), lambda x: f"{x[0]} of {x[1]}", ["readme", "site"],
     "Calibration fields (4, not blind): Gaia-stable stars with a valid pair that the 2.3% central floor flagged as changed (the floor was set on RW Aur only).",
     "Gaia DR3 labels; 4 to 5 same-wavelength epochs per star; development data, not a blind test."),
    ("calib.central_x2", "experimental_real_observation", "method_v2_validation.json",
     lambda d: (d["injection_recovery_simulated"]["2.00"]["central_floor"]["k"], d["injection_recovery_simulated"]["2.00"]["central_floor"]["n"]), lambda x: f"{x[0]} of {x[1]}", ["readme", "site"],
     "Calibration fields: SIMULATED x2 steps (applied to real field stars) that the central-floor verdict recovered.", "SIMULATED steps on photometry, not on pixels."),
    ("calib.central_x15", "experimental_real_observation", "method_v2_validation.json",
     lambda d: (d["injection_recovery_simulated"]["1.50"]["central_floor"]["k"], d["injection_recovery_simulated"]["1.50"]["central_floor"]["n"]), lambda x: f"{x[0]} of {x[1]}", ["readme", "site"],
     "Calibration fields: SIMULATED x1.5 steps recovered by the central-floor verdict (the sensitivity limit with 4 to 5 epochs).", "SIMULATED steps on photometry, not on pixels."),
    ("calib.v2_false", "experimental_real_observation", "method_v2_validation.json",
     lambda d: (d["false_change"]["v2_changed"], d["false_change"]["v2_evaluated"]), lambda x: f"{x[0]} of {x[1]}", ["readme", "site"],
     "Calibration fields: Gaia-stable stars that the frozen ensemble-v2.1 verdict (EXPERIMENTAL) called changed, among the stars it evaluated.",
     "v2.1 does not beat the central floor; it refused many stars."),
    ("calib.v2_x2", "experimental_real_observation", "method_v2_validation.json",
     lambda d: (d["injection_recovery_simulated"]["2.00"]["v2"]["k"], d["injection_recovery_simulated"]["2.00"]["v2"]["n"]), lambda x: f"{x[0]} of {x[1]}", ["readme", "site"],
     "Calibration fields: SIMULATED x2 steps that ensemble-v2.1 recovered.", "SIMULATED steps; v2.1 is EXPERIMENTAL."),
    ("calib.v2_refused", "experimental_real_observation", "method_v2_validation.json",
     lambda d: (d["false_change"]["v2_refused"], d["false_change"]["stars"]), lambda x: f"{x[0]} of {x[1]}", ["readme", "site"],
     "Calibration fields: Gaia-stable stars that ensemble-v2.1 refused (too few epochs or too few comparison stars).", "A refusal is a result."),
    ("deep.epochs", "experimental_real_observation", "deep_field_validation.json",
     lambda d: d["fields"][0]["n_epochs"], lambda x: f"{x} same-wavelength epochs", ["readme", "site"],
     "Deep-field calibration position SEP-2 (not blind): same-wavelength epochs per star, each from a different visit (the 4 calibration fields have 4 to 5).",
     "Two positions only; one is crowded (near the LMC)."),
    ("deep.central_false", "experimental_real_observation", "deep_field_validation.json",
     lambda d: (d["false_change"]["central_floor_flagged"], d["false_change"]["stars_with_a_valid_pair"]), lambda x: f"{x[0]} of {x[1]}", ["readme", "site"],
     "Deep-field positions: Gaia-stable stars with a valid pair flagged by the central floor (the 2.3% floor is not shown to hold with 12-epoch groups).",
     "Interval overlaps the baseline; crowded field; 66 pairs per star."),
    ("multi.any_pair_rate", "experimental_real_observation", "multiplicity_by_pairs.json",
     lambda d: (d["subsampled_deep_fields"]["3"]["any_pair_rate"], d["subsampled_deep_fields"]["12"]["any_pair_rate"]),
     lambda x: f"{100 * x[0]:.1f} to {100 * x[1]:.1f} per cent", ["readme", "site", "report"],
     "Calibration stars of the deep fields (12 epochs): the any-pair central-floor false-change rate rises from 3 epochs (3 pairs) to 12 epochs (66 pairs). The any-pair rule needs a multiplicity correction when there are many epochs.",
     "Random epoch subsets of the same stars; the draws are not independent; Gaia-neighbour confusion in the same fields may add to the rise."),
    ("multi.bh_q05_rate", "experimental_real_observation", "multiplicity_by_pairs.json",
     lambda d: d["subsampled_deep_fields"]["12"]["bh_rate"], lambda x: f"{100 * x:.1f} per cent", ["readme", "site"],
     "The same stars with 66 pairs: flagged by a Benjamini-Hochberg step at q = 0.05 over each star's pairs. This is more liberal than the 5-sigma any-pair rule, so it is not a correction at that level.",
     "Secondary verdict of the round-2 pre-registration, as specified by the owner; reported, not a pass criterion."),
    ("multi.bh_5sigma_rate", "experimental_real_observation", "multiplicity_by_pairs.json",
     lambda d: d["subsampled_deep_fields"]["12"]["bh_5sigma_level_rate"], lambda x: f"{100 * x:.1f} per cent", ["readme", "site"],
     "The same stars with 66 pairs: flagged by the Benjamini-Hochberg step at the 5-sigma tail probability (a one-pair star is flagged exactly when the single-pair rule flags it).",
     "Variant added to the pre-registration as a second secondary verdict; same subsampling caveats."),
    ("distant.feasible", "experimental_real_observation", "distant_bodies_feasibility.json",
     lambda d: (len(d["plausibly_detectable_bodies"]), len(d["bodies"])), lambda x: f"{x[0]} of {x[1]} distant bodies", ["report"],
     "Feasibility only (SIA listings, Horizons ephemerides, a pre-launch SPHEREx depth): Makemake and Haumea are plausibly detectable in a single exposure, Eris marginal, Sedna not. No cutout was downloaded and nothing was detected.",
     "The depth is a pre-launch simulation, not an on-orbit measurement; reflectance is assumed; the Makemake size and albedo are quoted from Ortiz et al. 2012 as printed in Alvarez-Candal et al. 2020 (arXiv:2008.01472, checked against the paper text on 2026-12-14)."),
    ("rwaur.dr4", "experimental_real_observation", "rw_aur_dr4.json",
     lambda d: (sum(c["phot_variable_flag"] == "VARIABLE" for c in d["components"]), len(d["components"])), lambda x: f"{x[0]} of {x[1]}", ["readme", "site"],
     "Gaia DR4 (released 2 December 2026): bright Gaia sources at RW Aur flagged variable (both classified YSO). DR4 epochs predate SPHEREx.",
     "Checks that the star is strongly variable, not the specific SPHEREx change."),
    ("refused.total", "validated_real_observation", "refused_pairs.csv",
     lambda rows: (rows - 1, 1540 + 1653 + 990), lambda x: f"{x[0]:,} of {x[1]:,}", ["readme"],
     "Pairs of the three stars refused, each with its reason code.", "One line per refused pair of the stored runs."),
    ("external.change_mar", "experimental_real_observation", "external_check_rw_aur.json",
     lambda e: -e["primary"]["pairs"]["sep2025->mar2026"]["delta_mag"],
     lambda x: f"{x:.2f} mag (about ×{10 ** (0.4 * x):.2f})", ["readme"],
     "ASAS-SN Sky Patrol V3 g band: RW Aur brighter from September 2025 to March 2026.",
     "Another band; the 8 arcsec aperture holds both stars; direction and order of magnitude only."),
    ("external.change_sep", "experimental_real_observation", "external_check_rw_aur.json",
     lambda e: -e["primary"]["pairs"]["sep2025->sep2026"]["delta_mag"],
     lambda x: f"{x:.2f} mag (about ×{10 ** (0.4 * x):.2f})", ["readme"],
     "ASAS-SN Sky Patrol V3 g band: RW Aur brighter from September 2025 to September 2026.",
     "Another band; the 8 arcsec aperture holds both stars; direction and order of magnitude only."),
    ("random.planned", "experimental_real_observation", "random_search_summary.json",
     lambda e: e["planned_stars"], lambda x: f"{x}", ["site"],
     "Stars planned for the random search of 2026-12-15 (10 bright, 10 G 8-12, 10 G 12-16).", "A random sample, not a blind test."),
    ("random.sampled", "experimental_real_observation", "random_search_summary.json",
     lambda e: e["sampled_stars"], lambda x: f"{x}", ["site"],
     "Stars actually drawn: the Gaia catalogue service failed on most sky-cell queries, and no star was added by hand.", "A random sample, not a blind test."),
    ("random.no_usable", "experimental_real_observation", "random_search_summary.json",
     lambda e: e["no_usable_epochs"], lambda x: f"{x}", ["site"],
     "Analysed stars with no usable epoch among the 8 the live mode analyses (all bright and all G 8-12 stars), so we cannot tell.", "The live mode analyses at most 8 epochs per star."),
    ("random.valid_pairs", "experimental_real_observation", "random_search_summary.json",
     lambda e: e["with_valid_pairs"], lambda x: f"{x}", ["site"],
     "Stars with at least one valid pair; that star shows no clear change.", ""),
    ("random.changed", "experimental_real_observation", "random_search_summary.json",
     lambda e: e["changed_stars"], lambda x: f"{x}", ["site"],
     "Stars called Changed in the random search.", ""),
    ("external.window_days", "experimental_real_observation", "external_check_rw_aur.json",
     lambda e: e["rule"]["window_days"], lambda x: f"±{x:.0f} days", ["readme"],
     "Window around each SPHEREx epoch group for the ground-based points (fixed before the data were seen).", ""),
    ("external.neighbour_percent", "experimental_real_observation", "external_check_rw_aur.json",
     lambda e: e["source"]["neighbour_flux_percent"], lambda x: f"{x}%", ["readme"],
     "Share of the ASAS-SN aperture flux that comes from neighbours (the service's own estimate).", ""),
    # Post-hackathon follow-up (16-23 Nov 2026). None of these changes a submitted number.
    ("followup.empty_sky_snr5", "synthetic_test", "benchmark/injection_completeness.json",
     lambda c: _empty_sky(c, 5), lambda x: f"{100 * x:.0f}%", ["readme", "bench"],
     "SIMULATED completeness on empty sky at formal S/N 5, 100 real pairs.",
     "Formal-error units; intervals assume independent positions."),
    ("followup.empty_sky_snr6", "synthetic_test", "benchmark/injection_completeness.json",
     lambda c: _empty_sky(c, 6), lambda x: f"{100 * x:.0f}%", ["readme", "bench"],
     "SIMULATED completeness on empty sky at formal S/N 6.", ""),
    ("followup.empty_sky_snr7", "synthetic_test", "benchmark/injection_completeness.json",
     lambda c: _empty_sky(c, 7), lambda x: f"{100 * x:.1f}%", ["readme", "bench"],
     "SIMULATED completeness on empty sky at formal S/N 7.", ""),
    ("followup.empty_sky_null_robust_sd", "experimental_real_observation", "benchmark/injection_completeness.json",
     lambda c: c["null_empty_sky"]["robust_sd"], lambda x: f"{x:.2f}", ["bench", "report"],
     "Robust spread of the uninjected comparison on empty sky (ideal 1).",
     "Formal errors exceed the real scatter on empty sky."),
    ("followup.field_sources_ge5", "experimental_real_observation", "benchmark/injection_completeness.json",
     lambda c: (c["null_field_sources"]["abs_ge_5"], c["null_field_sources"]["n_positions"]),
     lambda x: f"{x[0]} of {x[1]}", ["report"],
     "Field-source positions reaching |z| >= 5 before injection.",
     "A few field stars measured in many pairs; cause untested."),
    ("followup.holdout_stars", "experimental_real_observation", "benchmark/calibration_followup_result.json",
     lambda r: r["held_out_stars"], lambda x: f"{x}", [],
     "Usable holdout standards in the calibration follow-up (rule needs 5).", "v2 not validated."),
    ("fainter.wasp18_valid", "experimental_real_observation", "fainter_stars.json",
     lambda e: e["wasp18"]["valid_pairs"], lambda x: f"{x}", ["site"],
     "WASP-18 (a stable star) pairs that pass every check in the pre-registered fainter-star run.", "Experimental; not a stored preset."),
    ("fainter.wasp18_flagged", "experimental_real_observation", "fainter_stars.json",
     lambda e: e["wasp18"]["flagged_no_floor"], lambda x: f"{x}", ["site"],
     "WASP-18 pairs that reach the detection rule on photon noise alone, although the star is stable.",
     "Before the display rule of 2026-12-16 the app called this star Likely changed; it now says No clear change. No threshold was changed."),
    ("fainter.wasp18_central", "experimental_real_observation", "fainter_stars.json",
     lambda e: e["wasp18"]["flagged_central_floor"], lambda x: f"{x}", ["site"],
     "WASP-18 pairs that reach the detection rule with the central calibration floor.", "Same run; floor from the stored control stars."),
    ("fainter.wasp18_conservative", "experimental_real_observation", "fainter_stars.json",
     lambda e: e["wasp18"]["flagged_conservative_floor"], lambda x: f"{x}", ["site"],
     "WASP-18 pairs that reach the detection rule with the conservative calibration floor.", "Same run; floor from the stored control stars."),
    ("fainter.wasp12_flagged", "experimental_real_observation", "fainter_stars.json",
     lambda e: e["wasp12"]["flagged_no_floor"], lambda x: f"{x}", ["site"],
     "WASP-12 (a stable star) pairs that reach the detection rule on photon noise alone.", "The app shows No clear change for this star."),
    ("bh.rw_aur", "experimental_real_observation", "rw_aur_spherex-d1.json", bh_secondary, _bh_display, ["site"],
     "Secondary check (Benjamini-Hochberg, q = 0.05, over the star's valid pairs, central floor) for RW Aur.", "Display only; pre-registered for round 2; the primary verdict is unchanged."),
    ("bh.wise0855", "experimental_real_observation", "wise0855_spherex-d6.json", bh_secondary, _bh_display, ["site"],
     "Secondary check (Benjamini-Hochberg, q = 0.05, over the star's valid pairs, central floor) for WISE 0855.", "Display only; pre-registered for round 2; the primary verdict is unchanged."),
    ("bh.barnard", "experimental_real_observation", "barnard_spherex-d6.json", bh_secondary, _bh_display, ["site"],
     "Secondary check (Benjamini-Hochberg, q = 0.05) for Barnard's Star, which has no valid pair.", "Display only; the pair is refused, so there is nothing to test."),
]


# Where in the evidence file each number is read, in words (shown in CLAIMS.md; backend/tests/test_claims_md.py fails if a claim has no entry).
FIELDS = {
    "rw_aur.flux_ratio": "comparisons[].flux_ratio, the largest",
    "fainter.wasp18_valid": "wasp18.valid_pairs",
    "fainter.wasp18_flagged": "wasp18.flagged_no_floor",
    "fainter.wasp18_central": "wasp18.flagged_central_floor",
    "fainter.wasp18_conservative": "wasp18.flagged_conservative_floor",
    "fainter.wasp12_flagged": "wasp12.flagged_no_floor",
    "external.change_mar": "primary.pairs[sep2025->mar2026].delta_mag, sign reversed",
    "external.change_sep": "primary.pairs[sep2025->sep2026].delta_mag, sign reversed",
    "random.planned": "planned_stars",
    "random.sampled": "sampled_stars",
    "random.no_usable": "no_usable_epochs",
    "random.valid_pairs": "with_valid_pairs",
    "random.changed": "changed_stars",
    "external.window_days": "rule.window_days",
    "external.neighbour_percent": "source.neighbour_flux_percent",
    "rw_aur.formal_sigma": "comparisons[].significance of that pair",
    "rw_aur.control_deviation": "comparisons[].control_star.ratio of that pair, distance from 1",
    "rw_aur.control_error": "distance from 1 of comparisons[].control_star.ratio, divided by comparisons[].control_star.significance (absolute values)",
    "rw_aur.dt_days": "comparisons[].dt_days of that pair, rounded",
    "rw_aur.valid_pairs": "length of comparisons[]",
    "rw_aur.all_pairs": "n_epochs x (n_epochs - 1) / 2",
    "wise0855.detected_epochs": "n_detected / n_epochs",
    "rw_aur.refused_pairs": "n_epochs x (n_epochs - 1) / 2 minus the length of comparisons[]",
    "barnard.epochs": "n_epochs",
    "barnard.usable": "n_usable",
    "wise0855.valid_pairs": "length of comparisons[]",
    "wise0855.max_sigma": "max |comparisons[].significance|",
    "robustness.rw_aur_settings_frozen": "targets.rw_aur.claims[0].n_holding / n_checks",
    "robustness.rw_aur_settings_current": "targets.rw_aur.claims[0].n_holding / n_checks (robustness_current_floor.json)",
    "validation.null_scatter": "all_targets.null_test.std",
    "validation.injection_snr5": "all_targets.injection_SIMULATED[snr_injected=5].recovered_fraction",
    "validation.injection_snr7": "all_targets.injection_SIMULATED[snr_injected=7].recovered_fraction",
    "kleopatra.rms_ra": "residuals_vs_horizons_spherex_arcsec.all_detections_near_prediction.rms_ra_cosdec",
    "kleopatra.rms_dec": "residuals_vs_horizons_spherex_arcsec.all_detections_near_prediction.rms_dec",
    "kleopatra.outlier_flagged": "pipeline_flag_finding.n_with_outlier / n_exposures",
    "kleopatra.track_detections": "residuals_vs_horizons_spherex_arcsec.linked_track_members.n",
    "kleopatra.track_visits": "blind_search.tracks[0].n_visits",
    "kleopatra.irsa_most_images": "most.match.n_most",
    "kleopatra.rate_sigma": "max |fitted_motion.rate_difference_arcsec_h.sigma_*|",
    "barnard.pm_epochs_used": "targets.barnard.fit.n_selected of n_epochs_loaded",
    "floor.central": "floor_central",
    "floor.conservative": "floor_conservative",
    "floor.pairs_stat": "n_at_or_above_rule.stat / n_pairs",
    "floor.pairs_central": "n_at_or_above_rule.central / n_pairs",
    "floor.pairs_conservative": "n_at_or_above_rule.conservative / n_pairs",
    "zp.2mass_exposures": "bands.2mass.n_star_exposures_snr10",
    "zp.det2_scatter": "bands.2mass.detectors.2.relative_scatter",
    "zp.det3_scatter": "bands.2mass.detectors.3.relative_scatter",
    "floor.n_control": "n_control_ratios",
    "floor.control_pooled": "pooled_estimate.floor",
    "floor.control_interval": "pooled_estimate.interval_68",
    "blind.var_detected": "score.S1_variables_detected k and n",
    "blind.var_refused": "counts.known_variable.refused of 10 targets",
    "blind.stable_flagged": "score.S2_stable_flagged k and n",
    "blind.stable_floor_flagged": "secondary_with_floors.outcome_central_floor.stable_control k and n",
    "blind.stable_refused": "counts.stable_control.refused of 10 targets",
    "calib.central_false": "false_change.central_floor_flagged of stars_with_a_valid_pair",
    "calib.central_x2": "injection_recovery_simulated 2.00 central_floor k and n",
    "calib.central_x15": "injection_recovery_simulated 1.50 central_floor k and n",
    "calib.v2_false": "false_change.v2_changed of v2_evaluated",
    "calib.v2_x2": "injection_recovery_simulated 2.00 v2 k and n",
    "calib.v2_refused": "false_change.v2_refused of stars",
    "deep.epochs": "fields[0].n_epochs",
    "deep.central_false": "false_change.central_floor_flagged of stars_with_a_valid_pair",
    "multi.any_pair_rate": "subsampled_deep_fields[3].any_pair_rate and [12].any_pair_rate (200 random epoch subsets per field and k)",
    "multi.bh_q05_rate": "subsampled_deep_fields[12].bh_rate",
    "multi.bh_5sigma_rate": "subsampled_deep_fields[12].bh_5sigma_level_rate",
    "distant.feasible": "len(plausibly_detectable_bodies) of len(bodies)",
    "rwaur.dr4": "components flagged VARIABLE of components",
    "planetx.sim_half_recovery": "min..max over U1,U2 and speeds 0.6, 1.0, 1.4 of the first flux level with recovered fraction >= 0.5",
    "planetx.sim_full_recovery": "min..max over U1,U2 and speeds 0.6, 1.0, 1.4 of the first flux level from which every level has recovered fraction 1.0",
    "planetx.sim_motion": "motion_range.px_per_day",
    "rw_aur.sigma_central": "significance_with_floor of the largest pair, from calibration_floor.annotate (unrounded)",
    "rw_aur.sigma_conservative": "significance_with_floor_conservative of the largest pair, from calibration_floor.annotate (unrounded)",
    "wise0855.max_sigma_2dp": "max |comparisons[].significance|, two decimals",
    "refused.total": "data lines of refused_pairs.csv / pairs of the three stars (1540 + 1653 + 990)",
    "followup.empty_sky_snr5": "completeness_vs_snr[formal_snr_injected=5].completeness",
    "followup.empty_sky_snr6": "completeness_vs_snr[formal_snr_injected=6].completeness",
    "followup.empty_sky_snr7": "completeness_vs_snr[formal_snr_injected=7].completeness",
    "followup.empty_sky_null_robust_sd": "null_empty_sky.robust_sd",
    "followup.field_sources_ge5": "null_field_sources.abs_ge_5 / n_positions",
    "followup.holdout_stars": "held_out_stars",
    "bh.rw_aur": "comparisons[] with the central floor, Benjamini-Hochberg q = 0.05",
    "bh.wise0855": "comparisons[] with the central floor, Benjamini-Hochberg q = 0.05",
    "bh.barnard": "comparisons[] (none), Benjamini-Hochberg q = 0.05",
}


# Evaluates every claim in SPEC against its evidence file and returns the full claims table.
def build() -> dict:
    cache: dict[str, dict] = {}
    claims = []
    for cid, status, src, get, fmt, chans, text, caveat in SPEC:
        ev = cache.setdefault(src, _load(src))
        value = get(ev)
        claims.append({
            "id": cid, "status": status, "claim": text, "caveat": caveat,
            "value": list(value) if isinstance(value, tuple) else value,
            "display": fmt(value) if value is not None else None,
            "evidence": str(_path(src).relative_to(ROOT)), "evidence_sha256": _sha(src),
            "datasets": DOIS, "quoted_in": [CHANNELS[c] for c in chans],
        })
    return {
        "note": ("Built by backend/scripts/make_claims_registry.py from the evidence files. "
                 "backend/tests/test_claims_drift.py fails if a number changes here or "
                 "disappears from an output that quotes it."),
        "statuses": ["validated_real_observation", "experimental_real_observation",
                     "synthetic_test", "conceptual_explanation", "future_work"],
        "claims": claims,
    }
