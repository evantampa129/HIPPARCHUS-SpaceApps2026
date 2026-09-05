"""Frozen numbers copied from the read-only methodology package (never edited here).

Every value is cross-checked against the live frozen files by tests when those are readable.
Sources: plan.json (caps, engine_profile, grids, injection classes), harness.py (gap panel grid family),
pre-pilot/LIMITS_AND_GATES.md (resource limits), pre-pilot/TELEMETRY.md (status vocabulary).
"""

PARTITION = "synthetic-eval"
NAMESPACES = ("fixture", "dev", "evaluation")
ARMS = ("observed", "grid_1", "grid_3", "grid_full")
FAMILIES = ("main", "wide", "near")

PLAN_CAPS = {
    "scenarios": 28, "jobs": 160, "hypotheses_per_job": 49, "hypothesis_calls_total": 1136,
    "input_detections_per_field": 180, "reported_tracklets_per_job": 1000, "job_wall_seconds": 12,
    "global_wall_seconds": 600, "address_space_mib": 1024, "concurrent_jobs": 1, "blas_threads": 1,
}
ENGINE_PROFILE = {
    "v_min_arcsec_h": 1.0, "v_max_arcsec_h": 150.0, "dt_max_hours": 48.0, "stationary_dt_hours": None,
    "min_distinct_epochs": 5, "min_visits": 3, "observed_systematic_arcsec": 0.4,
    "grid_systematic_arcsec": 0.15, "accel_sigma_arcsec_h2": 0.03,
}
GRIDS = {
    "main": {"d_min_au": "1.5", "d_max_au": "5", "max_step_inverse_au": "0.1", "count": 6},
    "wide": {"d_min_au": "0.5", "d_max_au": "7", "max_step_inverse_au": "0.1", "count": 20},
    "near": {"d_min_au": "0.2", "d_max_au": "5", "max_step_inverse_au": "0.1", "count": 49},
}
INJECTION_CLASSES = {
    "hungaria": "wide", "inner_belt": "main", "mid_belt": "main", "outer_belt": "main",
    "hilda": "wide", "trojan": "wide", "near_earth_proxy": "near",
}
NULL_DESIGN = {"density": ("nominal", "crowded"), "clutter": ("static_uniform", "static_clustered_correlated"),
               "replicates": 2}
INJECTION_BRIGHTNESS = ("bright", "faint")
GAP_CADENCES = ("synthetic_short", "synthetic_extended")
GAP_VARIANTS = ("nominal", "random_epoch_drop_15pct", "contiguous_visit_gap_over_48h")
# NOT in plan.json or PROTOCOL.md: the gap-panel grid family is fixed only inside harness.py.
GAP_FAMILY_BY_CADENCE = {"synthetic_short": "main", "synthetic_extended": "wide"}
EXPECTED_TOTALS = {"scenarios": 28, "blocks": 17, "jobs": 160, "hypothesis_calls": 1136}

JOB_STATUSES = ("OK", "SKIPPED", "INPUT_REJECTED", "TIMEOUT", "MEMORY_CAP", "OUTPUT_CAP", "BUDGET_EXCEEDED",
                "ENGINE_ERROR")
HYPOTHESIS_STATUSES = ("OK", "TIMEOUT", "MEMORY_CAP", "OUTPUT_CAP", "BUDGET_EXCEEDED", "ENGINE_ERROR", "NOT_RUN")
COUNTER_NAMES = ("n_input", "n_active", "duplicates_stationary", "edges", "expansions", "fit_calls",
                 "accepted_fits", "reattachment", "n_accepted_sets")

# pre-pilot/LIMITS_AND_GATES.md
RESOURCE_LIMIT_MAX = {
    "job_wall_seconds": 12, "global_wall_seconds": 600, "memory_hard_limit_mib": 1024, "rlimit_as_mib": 1024,
    "max_tasks": 8, "max_input_bytes": 256 * 1024, "max_output_bytes_per_job": 16 * 1024 * 1024,
    "max_output_bytes_per_run": 128 * 1024 * 1024, "max_detections_per_field": 180,
    "max_reported_tracklets_per_job": 1000,
}
DENSITY_BACKGROUND = {"nominal": 5, "crowded": 10}
EPOCHS_PER_FIELD = 15
# Protected-name tokens come from the task brief (project rule), not from a frozen spec file.
# The holdout star names themselves are checked by hipparchus.protection (hashes only); only generic tokens stay literal here.
PROTECTED_PATH_TOKENS = ("PROTECTED", "holdout", "cache")
KNOWN_OBJECT_TOKENS = ("truth", "known_object", "known-object", "kleopatra", "tamriko", "eros", "horizons")
