"""Contract validators for the synthetic generator's configuration and its truth/detection/provenance tables.

Source: pre-pilot/SYNTHETIC_GENERATOR.md (+ PROTOCOL.md section 4-6). This module VALIDATES documents only; it
contains no trajectory model, no noise model and no random draws. The generator itself is not implemented.
"""
import hashlib

from . import common
from .constants import DENSITY_BACKGROUND, PLAN_CAPS

DET_COLUMNS = ("det_id", "exposure_id", "detector", "mjd_utc", "ra_deg", "dec_deg", "sigma_arcsec", "observer_xyz_km")
FORBIDDEN_COLUMN_HINTS = ("mover", "orbit", "snr", "s_n", "mask", "target", "truth", "source", "label", "epoch",
                          "visit", "object", "kind", "family", "class")
REQUIRED_FORBIDDEN_PRIMITIVES = {"two_body_track", "synthetic_field", "geocentric_to_observer",
                                 "observer_to_geocentric", "score_against_truth"}
FAMILY_E_PROPOSAL = {"hungaria": (0.03, 0.12), "inner_belt": (0.03, 0.12), "mid_belt": (0.03, 0.12),
                     "outer_belt": (0.03, 0.12), "hilda": (0.03, 0.12), "trojan": (0.03, 0.12),
                     "near_earth_proxy": (0.12, 0.30)}
FAMILY_A_PROPOSAL = {"hungaria": (1.90, 2.00), "inner_belt": (2.20, 2.50), "mid_belt": (2.50, 2.90),
                     "outer_belt": (2.90, 3.30), "hilda": (3.85, 3.95), "trojan": (5.10, 5.30),
                     "near_earth_proxy": (1.10, 1.50)}


def reference_namespace_digest(root_seed, block_id, component, item_id):
    """ASSUMPTION (spec gives only the tuple and 'SHA-256 canonical encoding'): sha256 of the canonical JSON list."""
    return hashlib.sha256(common.canonical_bytes([root_seed, block_id, component, item_id])).hexdigest()


def visit_epochs(schedule):
    return [c + o for c in schedule["centers_h"] for o in schedule["visit_offsets_h"]]


def max_gap(times):
    times = sorted(times)
    return max(b - a for a, b in zip(times, times[1:]))


def gap_after_removing_visit(schedule, visit_index):
    keep = [c for i, c in enumerate(schedule["centers_h"]) if i != visit_index]
    return max_gap([c + o for c in keep for o in schedule["visit_offsets_h"]])


def proposal_deviations(config):
    """Informational: ranges that differ from the spec's PROPOSED values (the reviewer locks the final ones)."""
    out = []
    for name, fam in config.get("families", {}).items():
        if name in FAMILY_A_PROPOSAL and tuple(fam["a_au"]) != FAMILY_A_PROPOSAL[name]:
            out.append(f"{name}.a_au differs from proposal {FAMILY_A_PROPOSAL[name]}")
        if name in FAMILY_E_PROPOSAL and tuple(fam["e"]) != FAMILY_E_PROPOSAL[name]:
            out.append(f"{name}.e differs from proposal {FAMILY_E_PROPOSAL[name]}")
    return out


def validate_config(doc):
    errors = [f"schema: {e}" for e in common.schema_errors("generator.config", doc)]
    if errors:
        return errors
    for name, fam in doc["families"].items():
        for key in ("a_au", "e", "inclination_deg"):
            lo, hi = fam[key]
            if not lo < hi:
                errors.append(f"GC-11 family {name}.{key}: range minimum must be below maximum")
        if not (0 <= fam["e"][0] and fam["e"][1] < 1):
            errors.append(f"GC-11 family {name}.e must lie in [0, 1)")
        if not fam["inclination_deg"][0] > 0:
            errors.append(f"GC-11 family {name}: inclination must be non-zero (minimum must be > 0)")
    gs = doc["geometry_selection"]
    bands = gs["elongation_bands_deg"]
    if not any(b[0] < 95 and b[1] > 85 for b in bands):
        errors.append("GC-12 elongation bands must include the 85-95 deg region")
    if not any(b[0] < 85 or b[1] > 95 for b in bands):
        errors.append("GC-12 elongation bands must also include wider geometries than 85-95 deg")
    if any(not b[0] < b[1] for b in bands):
        errors.append("GC-12 elongation band minimum must be below maximum")
    cad = doc["cadence"]
    dt_max = cad["dt_max_hours"]
    total = 0
    for name, sched in cad["schedules"].items():
        epochs = visit_epochs(sched)
        total = len(epochs)
        if len(set(epochs)) != len(epochs):
            errors.append(f"GC-14 schedule {name}: epoch times are not distinct")
        nominal = max_gap(epochs)
        removed = gap_after_removing_visit(sched, cad["visit_gap_variant"]["remove_visit_index"])
        if abs(nominal - sched["declared_nominal_max_gap_h"]) > 1e-9:
            errors.append(f"GC-14 schedule {name}: declared nominal max gap {sched['declared_nominal_max_gap_h']} "
                          f"!= recomputed {nominal}")
        if abs(removed - sched["declared_gap_after_visit_removal_h"]) > 1e-9:
            errors.append(f"GC-14 schedule {name}: declared gap after visit removal "
                          f"{sched['declared_gap_after_visit_removal_h']} != recomputed {removed}")
        if not removed > dt_max:
            errors.append(f"GC-14 schedule {name}: gap after visit removal {removed} h must exceed dt_max {dt_max} h")
        if not nominal <= dt_max:
            errors.append(f"GC-14 schedule {name}: nominal max gap {nominal} h must not exceed dt_max {dt_max} h")
    drop = cad["random_epoch_drop"]
    if drop["epochs_total"] != total:
        errors.append("GC-15 epochs_total must equal visits x offsets of the schedules")
    if drop["epochs_dropped"] != round(drop["fraction"] * drop["epochs_total"]):
        errors.append("GC-15 epochs_dropped must equal round(fraction x epochs_total)")
    cap = doc["background"]["capacity"]
    for density, per_exposure in doc["background"]["per_exposure"].items():
        planned = (drop["epochs_total"] * (per_exposure + cap["max_movers"]) + cap["predeclared_same_epoch_duplicates"])
        if planned > cap["input_cap_detections"]:
            errors.append(f"GC-17 {density}: planned rows {planned} exceed the input cap {cap['input_cap_detections']}")
    if cap["input_cap_detections"] > PLAN_CAPS["input_detections_per_field"]:
        errors.append("GC-17 input cap above the plan.json cap of 180")
    missing = REQUIRED_FORBIDDEN_PRIMITIVES - set(doc["independence"]["forbidden_primitives"])
    if missing:
        errors.append(f"GC-01 forbidden_primitives is missing {sorted(missing)}")
    seed = doc["seed"]
    if seed["stage"] == "sealed" and "revealed_root_seed" in seed:
        errors.append("GC-31 a sealed seed commitment must not carry the revealed root seed")
    if seed["stage"] == "revealed" and "revealed_root_seed" not in seed:
        errors.append("GC-31 a revealed seed stage requires the revealed root seed")
    return errors


def _forbidden_column_errors(row, where):
    errs = []
    for key in row:
        if key not in DET_COLUMNS:
            hint = any(h in key.lower() for h in FORBIDDEN_COLUMN_HINTS)
            errs.append(f"GC-23 {where}: {'forbidden truth-bearing' if hint else 'unknown'} column {key!r}")
    return errs


def validate_detections(doc):
    rows = doc.get("rows") if isinstance(doc, dict) else None
    errors = []
    if isinstance(rows, list):
        for i, row in enumerate(rows):
            if isinstance(row, dict):
                errors += _forbidden_column_errors(row, f"rows[{i}]")
    errors += [f"schema: {e}" for e in common.schema_errors("generator.detections", doc)]
    if errors:
        return errors
    ids = [r["det_id"] for r in rows]
    if len(set(ids)) != len(ids):
        errors.append("GC-24 detection ids are not unique")
    per_exposure = {}
    for row in rows:
        stamp = (row["mjd_utc"], tuple(row["observer_xyz_km"]))
        if per_exposure.setdefault(row["exposure_id"], stamp) != stamp:
            errors.append(f"GC-25 exposure {row['exposure_id']!r} has more than one timestamp or observer vector")
    if len(rows) > PLAN_CAPS["input_detections_per_field"]:
        errors.append("GC-17 more than 180 detections in the field")
    return errors


def validate_truth(doc):
    errors = [f"schema: {e}" for e in common.schema_errors("generator.truth", doc)]
    if errors:
        return errors
    objects = {o["object_id"]: o for o in doc["objects"]}
    if len(objects) != len(doc["objects"]):
        errors.append("GC-28 duplicate object ids")
    movers = [o for o in doc["objects"] if o["kind"] == "mover"]
    if doc["scenario_kind"] == "null" and movers:
        errors.append("GC-34 a null scenario must contain zero movers")
    if doc["scenario_kind"] != "null":
        prim = [o for o in movers if o["primary"]]
        if len(prim) != 1 or doc["primary_mover_id"] != (prim[0]["object_id"] if prim else None):
            errors.append("GC-27 exactly one primary mover must be declared in advance and match primary_mover_id")
    elif doc["primary_mover_id"] is not None:
        errors.append("GC-27 a null scenario has no primary mover")
    if len(movers) > 2:
        errors.append("GC-17 at most two movers per field")
    exposures = {e["exposure_id"]: e for e in doc["exposures"]}
    if len(exposures) != len(doc["exposures"]):
        errors.append("GC-13 duplicate exposure ids")
    epoch_visit = {}
    for e in doc["exposures"]:
        if epoch_visit.setdefault(e["epoch_id"], e["visit_id"]) != e["visit_id"]:
            errors.append(f"GC-29 epoch {e['epoch_id']!r} maps to more than one visit")
    dmap = {d["det_id"]: d for d in doc["detection_map"]}
    if len(dmap) != len(doc["detection_map"]):
        errors.append("GC-24 duplicate det_id in detection_map")
    per_obj = {}
    bg = {}
    for d in doc["detection_map"]:
        if d["object_id"] not in objects:
            errors.append(f"GC-28 detection {d['det_id']} references unknown object {d['object_id']!r}")
            continue
        exp = exposures.get(d["exposure_id"])
        if exp is None or not exp["retained"]:
            errors.append(f"GC-13 detection {d['det_id']} sits in an unknown or dropped exposure")
            continue
        if (exp["epoch_id"], exp["visit_id"]) != (d["epoch_id"], d["visit_id"]):
            errors.append(f"GC-29 detection {d['det_id']} epoch/visit ids disagree with its exposure")
        per_obj.setdefault(d["object_id"], []).append(d)
        if d["duplicate_of"] is not None:
            orig = dmap.get(d["duplicate_of"])
            if orig is None or orig["exposure_id"] != d["exposure_id"] or orig["object_id"] != d["object_id"]:
                errors.append(f"GC-29 duplicate {d['det_id']} must reference a same-exposure, same-object detection")
        elif objects[d["object_id"]]["kind"] != "mover":
            bg[d["exposure_id"]] = bg.get(d["exposure_id"], 0) + 1
    for oid, o in objects.items():
        if o["kind"] == "mover":
            if o["detected"] and not per_obj.get(oid):
                errors.append(f"GC-28 mover {oid} is flagged detected but has no detections")
            if not o["detected"] and per_obj.get(oid):
                errors.append(f"GC-28 mover {oid} is flagged undetected but has detections")
    expected_bg = DENSITY_BACKGROUND[doc["density"]]
    for eid, e in exposures.items():
        if e["retained"]:
            if e["n_background"] != expected_bg or bg.get(eid, 0) != expected_bg:
                errors.append(f"GC-16 exposure {eid}: background count must be exactly {expected_bg} "
                              f"(declared {e['n_background']}, mapped {bg.get(eid, 0)})")
        elif e["n_background"] != 0 or any(d["exposure_id"] == eid for d in doc["detection_map"]):
            errors.append(f"GC-15 dropped exposure {eid} must carry no detections")
    return errors


def validate_provenance(doc):
    errors = [f"schema: {e}" for e in common.schema_errors("generator.provenance", doc)]
    if errors:
        return errors
    if doc["geometry_draws"]["count"] != len(doc["geometry_draws"]["attempts"]):
        errors.append("GC-08 geometry_draws.count must equal the number of logged attempts")
    return errors


def validate_bundle(bundle):
    """Cross-document checks over {config, detections, truth, provenance}."""
    errors = []
    for key, fn in (("config", validate_config), ("detections", validate_detections), ("truth", validate_truth),
                    ("provenance", validate_provenance)):
        if key not in bundle:
            return [f"bundle: missing {key}"]
        errors += [f"{key}: {e}" for e in fn(bundle[key])]
    if errors:
        return errors
    cfg, det, truth, prov = bundle["config"], bundle["detections"], bundle["truth"], bundle["provenance"]
    if (det["block_id"], det["scenario_id"]) != (truth["block_id"], truth["scenario_id"]):
        errors.append("bundle: block_id/scenario_id differ between detections and truth")
    if det["namespace"] != cfg["namespace"] or truth["namespace"] != cfg["namespace"]:
        errors.append("bundle: namespace differs from the generator config")
    ids = {r["det_id"] for r in det["rows"]}
    mapped = {d["det_id"] for d in truth["detection_map"]}
    if ids != mapped:
        errors.append("GC-24 det_id sets of detections and truth.detection_map differ")
    sig = {r["det_id"]: r for r in det["rows"]}
    exps = {e["exposure_id"]: e for e in truth["exposures"]}
    for d in truth["detection_map"]:
        r = sig.get(d["det_id"])
        if r is None:
            continue
        if abs(r["sigma_arcsec"] - d["reported_sigma_arcsec"]) > 1e-12:
            errors.append(f"GC-18 detection {d['det_id']}: declared sigma differs from truth.reported_sigma")
        if r["exposure_id"] != d["exposure_id"] or r["mjd_utc"] != exps[d["exposure_id"]]["mjd_utc"]:
            errors.append(f"GC-25 detection {d['det_id']}: exposure id or timestamp differs between tables")
    if (prov["generator"]["version"], prov["generator"]["sha256"]) != (cfg["generator"]["version"],
                                                                      cfg["generator"]["sha256"]):
        errors.append("GC-37 provenance generator hash/version differs from the config")
    if prov["seed_commitment_sha256"] != cfg["seed"]["commitment_sha256"]:
        errors.append("GC-31 provenance seed commitment differs from the config")
    if prov["outputs"]["detections_sha256"] != common.canonical_sha256(det):
        errors.append("GC-21 provenance detections_sha256 does not match the canonical hash of the detections table")
    if prov["outputs"]["truth_sha256"] != common.canonical_sha256(truth):
        errors.append("GC-21 provenance truth_sha256 does not match the canonical hash of the truth table")
    if truth["adapter_mount_allowed"] is not False:
        errors.append("GC-26 truth must stay outside the adapter mount")
    return errors


def validate_bundle_wrapper(doc):
    return validate_bundle(doc)
