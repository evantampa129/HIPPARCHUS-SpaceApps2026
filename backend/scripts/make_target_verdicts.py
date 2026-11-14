"""One verdict per target, computed from the stored evidence files only (no archive access, no new measurement).

    python scripts/make_target_verdicts.py     # writes submission/evidence/target_verdicts.json

For a target with pair comparisons the verdict is the word of the shared display rule (hipparchus.display_verdict, with the calibration floor the server applies);
a target without comparisons is "not measurable" from the stored evidence.
"""

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVID = ROOT / "submission" / "evidence"
OUT = EVID / "target_verdicts.json"
sys.path.insert(0, str(ROOT / "backend"))

from hipparchus import calibration_floor, display_verdict  # noqa: E402

VERDICT_LABELS = ["Changed", "Likely changed, not confirmed", "Not confirmed", "No clear change", "We can't tell", "not measurable"]


# The word the app and the reports show for these stored comparisons; nothing is measured, the pairs are only annotated with the floor.
def _shown(ev):
    floor = calibration_floor.load()
    pairs = copy.deepcopy(ev["comparisons"])
    for p in pairs:
        calibration_floor.annotate(p, floor)
    return display_verdict.report_word(pairs)


# Read one evidence JSON file by name.
def _load(name):
    return json.loads((EVID / name).read_text())


# Summarise one run: epoch counts and the largest significance.
def _epoch_summary(ev):
    sig = [abs(c["significance"]) for c in ev["comparisons"] if c.get("significance") is not None]
    return {
        "n_epochs": ev["n_epochs"],
        "n_usable": ev["n_usable"],
        "n_comparisons": len(ev["comparisons"]),
        "n_changed": sum(1 for c in ev["comparisons"] if c.get("changed")),
        "max_abs_significance": max(sig) if sig else None,
        "refused_pairs_by_reason": ev["refused_pairs"],
    }


# Write one verdict per target from the committed run files.
def build():
    rw = _load("rw_aur_spherex-d1.json")
    rws = _epoch_summary(rw)
    ratio = max(c["flux_ratio"] for c in rw["comparisons"])
    wise = _load("wise0855_spherex-d6.json")
    ws = _epoch_summary(wise)
    bar = _load("barnard_spherex-d6.json")
    bs = _epoch_summary(bar)
    floor = _load("floor_pair_table.json")
    eps = _load("eps_ind_b_bayes_factor.json")["data"]["eps_ind_bayes"]
    fp = _load("forced_photometry_gaia.json")["data"]["forced_phot_gaia"]
    eps_fp = fp["epsilon_indi_B"]
    rd_fp = fp["r_draconis"]
    fit = eps["free_motion_fit_sys1"]

    targets = [
        {
            "id": "rw_aur", "name": "RW Aurigae", "verdict": _shown(rw),
            "reasons": [
                f"{rws['n_changed']} of {rws['n_comparisons']} wavelength-matched, same-detector pairs differ; "
                f"largest flux ratio x{ratio:.2f}, largest formal significance {rws['max_abs_significance']:.0f} sigma.",
                f"Only {rws['n_comparisons']} of {rw['n_epochs'] * (rw['n_epochs'] - 1) // 2} possible epoch pairs passed the checks; "
                "the rest were refused (a pair can carry both reasons: wavelength mismatch, flagged pixels).",
                f"Formal significance excludes the calibration floor ({floor['floor_central'] * 100:.1f}% central, {floor['floor_conservative'] * 100:.0f}% conservative; see README); the star is a known variable.",
            ],
            "numbers": rws | {"max_flux_ratio": ratio},
            "label": "measured",
            "evidence": ["rw_aur_spherex-d1.json"],
        },
        {
            "id": "wise0855", "name": "WISE 0855", "verdict": _shown(wise),
            "reasons": [
                f"Largest |significance| is {ws['max_abs_significance']:.2f} sigma over {ws['n_comparisons']} valid pairs; none flagged changed.",
                "The source is faint, so this does not prove it is constant.",
            ],
            "numbers": ws,
            "label": "measured",
            "evidence": ["wise0855_spherex-d6.json"],
        },
        {
            "id": "barnard", "name": "Barnard's Star", "verdict": _shown(bar), "detail": "refused: flagged pixels in every epoch",
            "reasons": [
                f"{bs['n_usable']} of {bs['n_epochs']} epochs are usable; every epoch has flagged pixels on the star "
                "(for example BLOOM and OVERFLOW).",
                "No comparison is attempted, so no brightness statement is made either way.",
            ],
            "numbers": bs,
            "label": "measured",
            "evidence": ["barnard_spherex-d6.json"],
        },
        {
            "id": "eps_ind_b", "name": "Epsilon Indi B", "verdict": "not measurable",
            "reasons": [
                "The stored evidence has no wavelength-matched, same-detector pair comparison for this target, so no brightness verdict exists.",
                f"Forced photometry is a recovery check only: {sum(1 for e in eps_fp if e['usable'])} of {len(eps_fp)} cutouts usable.",
                "Position (EXPERIMENTAL): a free proper-motion fit gives "
                f"({fit['E']['mu_arcsec_per_yr']:.2f} +/- {fit['E']['mu_err']:.2f}, {fit['N']['mu_arcsec_per_yr']:.2f} +/- {fit['N']['mu_err']:.2f}) arcsec/yr (E, N) "
                f"against SIMBAD ({eps['mu_simbad_arcsec_per_yr'][0]:.2f}, {eps['mu_simbad_arcsec_per_yr'][1]:.2f}); "
                f"lnB(proper motion vs static) = {eps['reference_case']['lnB_pm_vs_static']:.1f} at a 1 arcsec floor. "
                "Cutouts were centred on the predicted position, so the test is not blind and is not a calibrated significance.",
            ],
            "numbers": {
                "n_epochs_bayes": eps["n_epochs"],
                "lnB_pm_vs_static_reference": eps["reference_case"]["lnB_pm_vs_static"],
                "mu_fit_arcsec_per_yr": {"E": fit["E"]["mu_arcsec_per_yr"], "N": fit["N"]["mu_arcsec_per_yr"]},
                "mu_err_arcsec_per_yr": fit["E"]["mu_err"],
                "mu_simbad_arcsec_per_yr": eps["mu_simbad_arcsec_per_yr"],
                "forced_photometry_usable": sum(1 for e in eps_fp if e["usable"]),
                "forced_photometry_cutouts": len(eps_fp),
            },
            "label": "EXPERIMENTAL",
            "evidence": ["eps_ind_b_bayes_factor.json", "forced_photometry_gaia.json"],
        },
        {
            "id": "r_dra", "name": "R Draconis", "verdict": "not measurable",
            "reasons": [
                f"All {len(rd_fp)} stored cutouts fail the quality loader (usable = false), so there is no photometry to compare.",
                "R Draconis stays an abstention; the cause of the loader failure is not diagnosed here.",
            ],
            "numbers": {"forced_photometry_cutouts": len(rd_fp), "forced_photometry_usable": sum(1 for e in rd_fp if e["usable"])},
            "label": "EXPERIMENTAL",
            "evidence": ["forced_photometry_gaia.json"],
        },
    ]
    return {
        "label": "derived from stored evidence only; no new measurement",
        "verdict_labels": VERDICT_LABELS,
        "targets": targets,
    }


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), indent=1) + "\n")
    print("wrote", OUT)
