"""Record every file in submission/evidence/ in evidence_manifest.json, with its SHA-256 and the script that writes it.

    python scripts/index_evidence.py

The manifest keeps its original keys (generated_at, code_commit, config, cases); this adds one key, "files", and
leaves the rest as it is. A test (tests/test_evidence_manifest.py) fails when a file is missing from the list or
its checksum no longer matches. Run this after any evidence file is rewritten on purpose.
"""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVID = ROOT / "submission" / "evidence"
MANIFEST = EVID / "evidence_manifest.json"

# The script that writes each file. Files written by one run of a script share its entry.
WRITER = {
    "rw_aur_spherex-d1.json": "backend/scripts/reproduce_evidence.py",
    "barnard_spherex-d6.json": "backend/scripts/reproduce_evidence.py",
    "wise0855_spherex-d6.json": "backend/scripts/reproduce_evidence.py",
    "validation.json": "backend/scripts/reproduce_validation.py",
    "graph_": "backend/scripts/reproduce_validation.py",
    "zero_point.json": "backend/scripts/zero_point_2mass.py",
    "zero_point_2mass_stars.json": "backend/scripts/zero_point_2mass.py",
    "zero_point_gaia_xp.json": "backend/scripts/zero_point_gaia_xp.py",
    "zero_point_gaia_xp_stars.json": "backend/scripts/zero_point_gaia_xp.py",
    "zero_point_run_protocol.txt": None,   # written by hand before the run; the run recorded its SHA-256
    "shift_stack_real.json": "backend/scripts/shift_stack_real.py",
    "planetx_sensitivity_map.json": "backend/scripts/make_planetx_map.py",
    "assoc_graph_comparison.json": "backend/scripts/compare_graph_association.py",
    "robustness.json": "backend/scripts/reproduce_robustness.py",
    "robustness_current_floor.json": "backend/scripts/reproduce_robustness.py",
    "blind_test.json": "backend/scripts/run_blind_test.py",
    "method_v2_validation.json": "backend/scripts/method_v2_calibrate.py",
    "deep_field_validation.json": "backend/scripts/deep_field_validate.py",
    "multiplicity_by_pairs.json": "backend/scripts/multiplicity_by_pairs.py",
    "round2_catalogue_counts.json": "backend/scripts/round2_catalogue_counts.py",
    "dr4_relabel_calibration.json": "backend/scripts/dr4_relabel.py",
    "rw_aur_dr4.json": "backend/scripts/rw_aur_dr4.py",
    "control_floor.json": "backend/scripts/run_control_floor.py",
    "zero_point_run.json": "backend/scripts/run_zero_point.py",
    "zero_point_run_files.json": "backend/scripts/record_zero_point_files.py",
    "calibration_floor.json": "backend/scripts/make_calibration_floor.py",
    "external_check_rw_aur.json": "backend/scripts/make_external_check.py",
    "ensemble_star_count.json": "backend/scripts/make_ensemble_star_count.py",
    "short_gap_refusals.json": "backend/scripts/make_short_gap_refusals.py",
    "compat_check.json": "backend/scripts/reproduce_compat.py",
    "catalog_match.json": "backend/scripts/reproduce_catalogs.py",
    "irsa_tools_check.json": "backend/scripts/compare_irsa_tools.py",
    "wavecal_": "backend/scripts/reproduce_wavecal.py",
    "epsf_check.json": "backend/scripts/reproduce_epsf.py",
    "psfsub_check.json": "backend/scripts/reproduce_psfsub.py",
    "jointpsf_check.json": "backend/scripts/reproduce_jointpsf.py",
    "motion_check.json": "backend/scripts/reproduce_motion.py",
    "motion_followup.json": "backend/scripts/reproduce_motion_followup.py",
    "linking_observer_vectors.json": "backend/scripts/extract_linking_observer_vectors.py",
    "naive_baseline.json": "backend/scripts/reproduce_pair_check.py",
    "naive_baseline_pixels.json": "backend/scripts/naive_baseline_pixels.py",
    "refused_pairs.": "backend/scripts/reproduce_pair_check.py",
    "eps_ind_b_bayes_factor.json": "backend/scripts/eps_ind_bayes.py",
    "forced_photometry_gaia.json": "backend/scripts/forced_phot_gaia.py",
    "injection_recovery_real_cutouts.json": "backend/scripts/injection_real.py",
    "registration_diagnostic_wide.json": "backend/scripts/registration_diag_wide.py",
    "eps_ind_b_systematics.json": "backend/scripts/eps_ind_systematics.py",
    "channel_reliability.json": "backend/scripts/make_channel_reliability.py",
    "target_verdicts.json": "backend/scripts/make_target_verdicts.py",
    "proper_motion.json": "backend/scripts/proper_motion.py",
    "proper_motion_parallax.json": "backend/scripts/make_proper_motion_parallax.py",
    "rdra_optical.json": "backend/scripts/make_rdra_optical.py",
    "false_colour.json": "backend/scripts/make_false_colour.py",
}


# Find the script that writes a given evidence file, by exact name or by prefix.
def writer_of(name: str) -> str | None:
    for key, script in WRITER.items():
        if name == key or (key.endswith(("_", ".")) and name.startswith(key)):
            return script
    return None


# One manifest row (path, SHA-256, size, writer) for every evidence file.
def build() -> list[dict]:
    rows = []
    for p in sorted(EVID.iterdir()):
        if p.name == MANIFEST.name or not p.is_file():
            continue
        data = p.read_bytes()
        rows.append({"file": f"submission/evidence/{p.name}", "sha256": hashlib.sha256(data).hexdigest(),
                     "bytes": len(data), "written_by": writer_of(p.name)})
    return rows


# Rewrite the manifest's file list and leave its other keys as they are.
def main():
    m = json.loads(MANIFEST.read_text())
    m["files"] = build()
    MANIFEST.write_text(json.dumps(m, indent=1))
    print(len(m["files"]), "files indexed")


if __name__ == "__main__":
    main()
