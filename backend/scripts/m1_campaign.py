"""M1 validation campaigns: bounded SYNTHETIC benchmark and a separate evaluation of the stored real-data evidence (M1 stays EXPERIMENTAL).

Run (offline):  HIPPARCHUS_OFFLINE=1 taskset -c 3 nice -n 10 python scripts/m1_campaign.py <out_dir> [--stage synthetic|real|all]

Synthetic stage: development campaign (thresholds are looked at here only), test campaigns with disjoint blocks, seeds and image hashes
(standard and stress conditions), pure-null campaigns, leakage checks and scorer controls. Real stage: only files already stored in
submission/benchmark/ (no network, no cache, no protected object), scored by the detector-independent module, reported separately."""
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

# Folder of this script; the package and the test helpers are put on the import path from here.
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "tests"))
from hipparchus import m1_evaluation as E
from hipparchus import m1_synthetic_campaign as C
from hipparchus import m1_validation as V
from hipparchus.protection import is_protected_name
from socket_guard import SocketGuard

# Repository root and the folder of the stored benchmark files that the real stage reads.
REPO = HERE.parent.parent
BENCH = REPO / "submission" / "benchmark"


# SHA-256 of a file, used to record the exact outputs and code of a run.
def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# Keep only the headline numbers of a campaign score for the results file.
def brief(s):
    keep = ("recall", "precision", "false_positives", "faint_object_sensitivity", "field_independence", "observational_heterogeneity", "failure_modes")
    out = {k: s[k] for k in keep}
    out["completeness_by_snr"] = {k: {"n": v["n"], "k": v["k"], "fraction": v["fraction"], "cluster_bootstrap95_over_units": v.get("cluster_bootstrap95_over_units")}
                                  for k, v in s["base"]["completeness_by_snr"].items()}
    out["strata"] = {k: {"n": v["n"], "fraction": v["fraction"]} for k, v in s["base"]["strata"].items()}
    return out


# Blocks, seeds and image hashes of a campaign, the data the leakage check compares.
def manifest_of(c):
    return {"blocks": [b["block"] for b in c["blocks"]], "seeds": [f"{c['seed']}:{b['block']}" for b in c["blocks"]], "image_hashes": c["image_hashes"]}


# Synthetic stage: build the campaigns, pick the operating point on the development campaign only, then score every detector on the others.
def synthetic(out):
    t0 = time.perf_counter()
    # Development, test, stress and pure-null campaigns, each with its own seed and blocks.
    camps = {"dev": C.make_campaign("dev", 11000, 16, C.STANDARD), "test_standard": C.make_campaign("test_standard", 22000, 24, C.STANDARD),
             "test_stress": C.make_campaign("test_stress", 33000, 24, C.STRESS), "null_standard": C.make_campaign("null_standard", 44000, 24, C.NULL_STANDARD),
             "null_stress": C.make_campaign("null_stress", 55000, 24, C.NULL_STRESS)}
    res = {"label": "SYNTHETIC campaigns; not real-sky performance", "generator_config": {"standard": C.STANDARD, "stress": C.STRESS},
           "size_px": C.SIZE, "match_radius_px": C.MATCH_RADIUS_PX, "snr_edges": C.SNR_EDGES, "nsigma_grid": C.NSIGMA_GRID,
           "operating_point_rule": "lowest nsigma in the grid with false positives per image <= 0.25 on the DEVELOPMENT campaign",
           "campaign_sizes": {k: {"blocks": len(v["blocks"]), "images": len(v["images"]), "truth": len(v["truth"])} for k, v in camps.items()},
           "leakage": {}, "detectors": {}}
    for k in ("test_standard", "test_stress", "null_standard", "null_stress"):
        res["leakage"][k] = V.leakage_checks({**manifest_of(camps["dev"])}, {**manifest_of(camps[k]), "operating_point_selected_on": manifest_of(camps["dev"])["blocks"]})
    # a deliberately leaking selection (operating point chosen on a test campaign) must fail the check
    res["leakage"]["negative_control_selection_on_test"] = V.leakage_checks(
        manifest_of(camps["dev"]), {**manifest_of(camps["test_standard"]), "operating_point_selected_on": manifest_of(camps["test_standard"])["blocks"]})
    tables = {k: {"images": v["images"], "truth": v["truth"], "image_hashes": v["image_hashes"]} for k, v in camps.items()}
    for dname, mk in C.DETECTORS.items():
        d = {}
        sweep = C.threshold_sweep(camps["dev"], dname)
        d["dev_sweep"] = sweep
        op = C.select_operating_point(sweep)
        d["selected_operating_point_nsigma"] = op
        d["historical_nsigma"] = 5.0
        ops = {"historical_5.0": 5.0}
        if op is not None:
            ops[f"selected_{op}"] = op
        d["results"] = {}
        for cname, c in camps.items():
            if cname == "dev":
                continue
            for oname, ns in ops.items():
                det = C.run_detector(c, mk, ns)
                tables.setdefault("detections", {})[f"{dname}:{cname}:{oname}"] = det
                d["results"][f"{cname}@{oname}"] = brief(C.score(c, det, seed=1)) if c["truth"] else {
                    "false_positives": V.score_campaign(c["images"], [], det, unit_key="block", radius=C.MATCH_RADIUS_PX, snr_edges=C.SNR_EDGES, n_boot=300, seed=1)["false_positives"]}
        res["detectors"][dname] = d
        print(dname, "op", op, round(time.perf_counter() - t0), "s", flush=True)
    # scorer controls: the scorer must give chance-level for random detections, 1 for a copy of the truth, and refuse a leaking table
    c = camps["test_standard"]
    rng = np.random.default_rng(0)
    n_rand = 400
    rnd = [{"det_id": f"r{i}", "image_id": c["images"][int(rng.integers(len(c["images"])))]["image_id"], "x": float(rng.uniform(0, C.SIZE)), "y": float(rng.uniform(0, C.SIZE))} for i in range(n_rand)]
    perfect = [{"det_id": f"p{i}", "image_id": t["image_id"], "x": t["x"], "y": t["y"]} for i, t in enumerate(c["truth"])]
    leak = [dict(perfect[0], truth_id="x")]
    ctl = {}
    for name, det in (("random_400_detections", rnd), ("copy_of_truth", perfect)):
        s = C.score(c, det, n_boot=100)
        ctl[name] = {"recall": s["recall"]["fraction"], "precision": s["precision"].get("fraction"), "fp_per_image": s["false_positives"]["per_image_mean"]}
    try:
        C.score(c, leak)
        ctl["leaking_detection_table"] = "NOT REFUSED (bug)"
    except ValueError as e:
        ctl["leaking_detection_table"] = f"refused: {e}"
    res["scorer_controls"] = ctl
    res["wall_s"] = time.perf_counter() - t0
    (out / "m1_synthetic_results.json").write_text(json.dumps(res, indent=1, sort_keys=True, default=float))
    (out / "m1_synthetic_tables.json").write_text(json.dumps(tables, sort_keys=True, default=float))


# Real stage: score the evidence already stored in the benchmark folder, with the object as the independent unit.
def real(out):
    res = {"label": "EXISTING STORED EVIDENCE, scored separately from development fixtures; no new data, no network; objects are the independent unit"}
    man = json.load(open(BENCH / "manifest.json"))
    r = json.load(open(BENCH / "results.json"))
    pairs = json.load(open(BENCH / "pairs.json"))["objects"]
    res["inputs"] = {f: sha(BENCH / f) for f in ("manifest.json", "results.json", "pairs.json", "injection_recovery.json")}
    cat = {o["id"]: (o["category"], o["split"]) for o in man["objects"]}
    assert not any(is_protected_name(n) for n in set(cat) | set(pairs))
    out_ = r["metrics"]["all"]["outcomes"]
    rows = []
    for oid, o in out_.items():
        c, sp = cat[oid]
        flagged = {"TP": True, "FN": False, "TN": False, "FP": True, "recovered": True, "no_valid_pair": None, "refused_ok": None}[o]
        label = "positive" if c in ("known_variable", "known_asteroid") else "negative"
        rows.append({"id": oid, "category": c, "split": sp, "label": label, "flagged": flagged, "outcome": o})
    mismatches = []
    for oid, pl in pairs.items():
        mine = any(abs(p["significance"]) >= 5.0 for p in pl) if pl else None
        stored = next(x for x in rows if x["id"] == oid)["flagged"]
        if mine != stored:
            mismatches.append(oid)
    res["cross_check_against_pairs_json"] = {"objects_checked": len(pairs), "mismatches": mismatches}
    for cat_name in ("known_variable", "stable_control", "low_snr", "known_asteroid", "saturated"):
        sub = [x for x in rows if x["category"] == cat_name]
        entry = {"overall": V.object_level_scores(sub), "by_split": {}}
        for sp in ("dev", "calibration", "held_out"):
            ss = [x for x in sub if x["split"] == sp]
            if ss:
                entry["by_split"][sp] = V.object_level_scores(ss)
        entry["objects"] = [{k: x[k] for k in ("id", "split", "outcome")} for x in sub]
        res.setdefault("object_level_by_category", {})[cat_name] = entry
    pool = [x for x in rows if x["category"] in ("known_variable", "known_asteroid", "stable_control", "low_snr")]
    res["object_level_combined_positives_variables_and_asteroids_vs_negatives_stable_and_low_snr"] = {
        "overall": V.object_level_scores(pool), "by_split": {sp: V.object_level_scores([x for x in pool if x["split"] == sp]) for sp in ("dev", "calibration", "held_out")}}
    res["object_level_note"] = ("known variables are positives only in the sense that variability at the observed epochs was expected; a miss may be a variable that did not vary, "
                                "so recall is a lower bound for 'detect variability', not a completeness for sources. Objects without a valid comparison are not scored.")
    # Pair significances of the stable control stars, used for the pair-level false-positive rate.
    ctrl = {o: [p["significance"] for p in pairs[o]] for o in ("p330e", "p177d", "g191b2b", "gd71", "gd153") if pairs.get(o)}
    res["stable_control_pairs"] = V.pair_level_false_positive(ctrl, 5.0)
    res["stable_control_pairs_by_split"] = {sp: V.pair_level_false_positive({o: v for o, v in ctrl.items() if cat[o][1] == sp}, 5.0)
                                            for sp in ("calibration", "held_out") if any(cat[o][1] == sp for o in ctrl)}
    inj = json.load(open(BENCH / "injection_recovery.json"))["rows"]
    semi = {"label": "SEMI-SYNTHETIC: synthetic sources injected into REAL cutouts of ONE field (development fixture, not independent real-sky validation); host epoch = unit, 20 units"}
    ep = [x for x in inj if x["group"] == "psf_epsf"]
    lv = {}
    for L in sorted({x["level"] for x in ep}):
        rows_l = [x for x in ep if x["level"] == L]
        d = [float(x["det_var"]["det"]) for x in rows_l]
        u = [x["host"] for x in rows_l]
        k, n = int(sum(d)), len(d)
        lv[str(L)] = {"k": k, "n": n, "fraction": k / n, "cp95_independent": list(E.clopper_pearson(k, n)),
                      "host_bootstrap95": E.cluster_bootstrap_interval(d, u, 2000, 0), "design_effect": E.design_effect(d, u)}
    semi["completeness_by_injected_level_detector_with_variance_map"] = lv
    zs = np.array([x["null"]["ap"][0] / x["null"]["ap"][1] for x in ep])
    hosts = [x["host"] for x in ep]
    big = [float(abs(z) >= 5) for z in zs]
    semi["real_data_null_aperture_significance"] = {"n_positions": len(zs), "rate_abs_ge_5": float(np.mean(big)), "gaussian_expectation": float(2 * __import__("scipy.stats", fromlist=["norm"]).norm.sf(5)),
                                                    "cp95_independent": list(E.clopper_pearson(int(sum(big)), len(big))), "host_bootstrap95": E.cluster_bootstrap_interval(big, hosts, 2000, 0),
                                                    "robust_sd": float(1.4826 * np.median(np.abs(zs - np.median(zs)))), "sd": float(zs.std(ddof=1))}
    res["semi_synthetic_injections_in_real_cutouts"] = semi
    (out / "m1_real_evidence.json").write_text(json.dumps(res, indent=1, sort_keys=True, default=float))


# Run the chosen stage or stages and write the checksum list of outputs and code.
def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    stage = sys.argv[sys.argv.index("--stage") + 1] if "--stage" in sys.argv else "all"
    if stage in ("synthetic", "all"):
        synthetic(out)
    if stage in ("real", "all"):
        real(out)
    sums = {p.name: sha(p) for p in sorted(out.glob("m1_*.json"))}
    code = {f: sha(HERE.parent / "hipparchus" / f) for f in ("m1_validation.py", "m1_synthetic_campaign.py", "m1_evaluation.py")}
    (out / "SHA256SUMS_m1.json").write_text(json.dumps({"files": sums, "code": code}, indent=1, sort_keys=True))


if __name__ == "__main__":
    # We run everything under the fail-closed socket guard of the test suite: a connection attempt raises, and the count is recorded.
    with SocketGuard() as guard:
        main()
    Path(sys.argv[1], "NETWORK_GUARD_m1.json").write_text(json.dumps({"connection_attempts": len(guard.attempts), "offline_env": __import__("os").environ.get("HIPPARCHUS_OFFLINE")}))
