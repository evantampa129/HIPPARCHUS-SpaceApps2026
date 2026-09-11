"""Dispatch table: contract name (as used in fixture files) -> validator returning a list of error strings."""
from . import adapter, gates, generator, scorer, telemetry

VALIDATORS = {
    "generator.config": generator.validate_config,
    "generator.detections": generator.validate_detections,
    "generator.truth": generator.validate_truth,
    "generator.provenance": generator.validate_provenance,
    "generator.bundle": generator.validate_bundle,
    "adapter.request": adapter.validate_request,
    "adapter.output": lambda doc: adapter.validate_output(doc["output"], doc["request"]),
    "scorer.input": scorer.validate_input,
    "scorer.output": scorer.validate_output,
    "telemetry.run_manifest": telemetry.validate_run_manifest,
    "telemetry.job": telemetry.validate_job_row,
    "telemetry.hypothesis": telemetry.validate_hypothesis_content,
    "telemetry.pair": lambda doc: telemetry.validate_hypothesis_pair(doc["content"], doc["operational"]),
    "telemetry.ledger": lambda doc: telemetry.validate_job_ledger(doc["job"], doc["hypotheses"]),
    "gates.state": gates.validate_gate_state,
}
