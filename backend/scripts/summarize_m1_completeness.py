"""Derive the small M1 completeness summary from the stored injection-recovery result.

We copy numbers verbatim from submission/benchmark/injection_recovery.json: no value is recomputed, re-binned,
smoothed or interpolated, and the original levels, bins and thresholds are kept. The source file must match the
SHA-256 in the evidence registry, otherwise we stop. Run from anywhere:

    python backend/scripts/summarize_m1_completeness.py            # writes the summary
    python backend/scripts/summarize_m1_completeness.py --check    # exits 1 if the stored summary differs
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "submission" / "benchmark"
SOURCE = BENCH / "injection_recovery.json"
REGISTRY = BENCH / "evidence_registry.json"
OUT = BENCH / "m1_completeness_summary.json"
SCHEMA = "m1-completeness-summary/1"

LEVEL_KEYS = ("n_injected", "snr_achieved_median", "completeness_var", "completeness_novar")


# Build the completeness summary from the source file, recording the source's hash.
def build() -> dict:
    raw = SOURCE.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    reg = json.loads(REGISTRY.read_text())
    expected = next(a["sha256"] for a in reg["artifacts"] if a["id"] == "m1.injection_recovery")
    if sha != expected:
        raise SystemExit(f"injection_recovery.json differs from the registry hash ({sha} != {expected}); not summarising")
    d = json.loads(raw)

    # We take only the completeness fields of each injected kind and level, exactly as stored.
    per_level = {kind: {lvl: {k: row[k] for k in LEVEL_KEYS} for lvl, row in levels.items()} for kind, levels in d["per_level"].items()}
    r2 = d["revision_2"]
    c1 = d["candidate1_reproduction"]
    ctl = d["controls_uninjected"]
    return {
        "schema_version": SCHEMA,
        "module": "M1",
        "scientific_status": "EXPERIMENTAL",
        "kind": "synthetic_injection_recovery",
        "label": d["label"],
        "not_performance_on_real_unknown_sources": True,
        "source": {"path": "submission/benchmark/injection_recovery.json", "sha256": sha, "schema_version": d["schema_version"]},
        "transformation": {"script": "backend/scripts/summarize_m1_completeness.py", "operation": "verbatim copy of selected fields; no recomputation, no re-binning"},
        "settings": {"seed": d["seed"], "detection_nsigma": d["detection_nsigma"], "match_radius_px": d["match_radius_px"],
                     "levels_expected_aperture_snr": d["levels_expected_aperture_snr"],
                     "injections_per_image_per_level": d["injection"]["injections_per_image_per_level"],
                     "n_host_epochs": d["hosts"]["n_completed"], "independent_unit": d["hosts"]["independent_unit"]},
        "completeness_by_label": per_level,
        "completeness_by_matched_filter_snr": r2["completeness_vs_matched_filter_snr"],
        "design_effect_by_label": r2["completeness_per_label_design_effect"],
        "candidate1_reproduction": {k: c1[k] for k in ("id", "obs_id", "pixel_xy", "image_value", "variance_pixel", "variance_5x5_median",
                                                       "variance_factor", "detections")},
        "controls": {"n_images": ctl["n_images"],
                     "negated_image_label": ctl["detector_var"]["negated_image_detections_per_image"]["label"],
                     "nonrecurrent_label": ctl["detector_var"]["positive_nonrecurrent_per_image"]["label"],
                     "independence": ctl["independence"], "limitation": ctl["limitation"]},
        "limitations": d["limitations"],
    }


# Print the summary, or with --check say whether the saved file is current.
def main() -> int:
    text = json.dumps(build(), indent=1, ensure_ascii=False) + "\n"
    if "--check" in sys.argv:
        return 0 if OUT.is_file() and OUT.read_text() == text else 1
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)} ({len(text)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
