"""EXPERIMENTAL: compare the frozen floor significance with logratio-floor-v1. Reads stored files only and changes none of them.

    cd backend && python scripts/compare_logratio_experimental.py [--out FILE.json]

1. The Gaia stable stars of the four calibration fields (submission/method_v2/tables, chosen in method_v2_validation.json): how many are
   flagged (false changes), and how many simulated steps are recovered. The steps are SIMULATED: a factor on the measured flux of a real star
   in the later half of its epochs. There is no control star in these tables, so only the floor flags are compared.
2. The stored target pairs of submission/evidence: every pair flag, control check and run verdict that differs between the two.
   The stored pairs do not keep the control star's two errors, so they are measured again from the cached cutouts (offline, never stored).
   Without the cutouts an upper bound is used and the file says so; the bound makes the control check more lenient.
"""
import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

os.environ["HIPPARCHUS_OFFLINE"] = "1"   # stored cutouts only; set before hipparchus is imported
os.environ["HIPPARCHUS_PUBLIC"] = "1"
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from hipparchus import calibration_floor as cf  # noqa: E402
from hipparchus import compare, pipeline  # noqa: E402
from hipparchus import ensemble_v2 as ev  # noqa: E402
from hipparchus import logratio_experimental as lr  # noqa: E402
from hipparchus.compare import DETECTION_SIGMA  # noqa: E402
from hipparchus.display_verdict import run_verdict  # noqa: E402

EVIDENCE = ROOT / "submission" / "evidence"
TABLES = ROOT / "submission" / "method_v2" / "tables"
FACTORS = (1.02, 1.05, 1.10, 1.20, 1.50, 2.00)
RULES = ("central", "conservative")


def star_flags(flux, err, pairs, col, floor) -> dict:
    """For one star: whether each method flags it under each floor, and whether each method can score any of its pairs."""
    out = {m: {"scored": False, "central": False, "conservative": False} for m in ("old", "new")}
    for i, j in pairs:
        fa, fb, ea, eb = (float(flux[i, col]), float(flux[j, col]), float(err[i, col]), float(err[j, col]))
        if not all(np.isfinite([fa, fb, ea, eb])) or fa <= 0:
            continue
        for rule, f in (("central", floor["floor"]), ("conservative", floor["upper_95"])):
            old = cf.significance_with_floor(fb / fa, float(np.hypot(ea, eb)), fa, f)
            for method, s in (("old", old), ("new", lr.score(fa, ea, fb, eb, f))):
                if s is not None:
                    out[method]["scored"] = True
                    out[method][rule] = out[method][rule] or abs(s) >= DETECTION_SIGMA
    return out


def calibration_fields(floor) -> dict:
    stored = json.loads((EVIDENCE / "method_v2_validation.json").read_text())
    counts = {m: {"scored": 0, "central": 0, "conservative": 0} for m in ("old", "new")}
    steps = {f"{x:.2f}": {m: {"n": 0, "scored": 0, "central": 0, "conservative": 0} for m in ("old", "new")} for x in FACTORS}
    changed = []
    for row in stored["fields"]:
        k = row["field"]
        t = np.load(TABLES / f"field_{k}.npz")
        flux, err, mjd = t["flux"], t["err"], t["mjd"]
        pairs = ev.pairs_from_times(mjd, list(range(len(mjd))))
        rows = ev.false_change_rate(*ev.log_table(flux, err), mjd, pairs)["rows"]
        late = np.arange(len(mjd)) >= len(mjd) // 2
        for s in row["stable_columns"]:
            base = star_flags(flux, err, pairs, s, floor)
            for m, v in base.items():
                for key in counts[m]:
                    counts[m][key] += int(v[key])
            diff = {key: [base["old"][key], base["new"][key]] for key in ("scored", *RULES) if base["old"][key] != base["new"][key]}
            if diff:
                changed.append({"field": k, "column": s, "old_then_new": diff})
            if rows[s]["verdict"] == "refused":       # the same subset as the stored injection test
                continue
            for x in FACTORS:
                f2 = flux.copy()
                f2[late, s] *= x
                got = star_flags(f2, err, pairs, s, floor)
                for m in ("old", "new"):
                    cell = steps[f"{x:.2f}"][m]
                    cell["n"] += 1
                    for rule in ("scored", *RULES):
                        cell[rule] += int(got[m][rule])
    # The old numbers must be the stored ones, or the comparison is not against the published method.
    want = stored["false_change"]
    assert (counts["old"]["central"], counts["old"]["conservative"]) == (want["central_floor_flagged"], want["conservative_floor_flagged"])
    for x, cell in steps.items():
        for rule in RULES:
            assert cell["old"][rule] == stored["injection_recovery_simulated"][x][rule + "_floor"]["k"], (x, rule)
    return {"stars": sum(len(r["stable_columns"]) for r in stored["fields"]), "false_change": counts, "recovery_simulated": steps, "stars_whose_flags_change": changed}


def exact_control_errors(run: dict) -> dict:
    """(a, b) -> the control star's two flux errors, from running the unchanged pipeline on the cached cutouts. Empty when that is not possible.
    A pair is used only if the fresh control fluxes equal the stored ones."""
    seen, real = {}, compare.photometry

    def record(*a, **k):
        r = real(*a, **k)
        seen[r["flux"]] = r["flux_err"]
        return r

    compare.photometry = record
    try:
        fresh = pipeline.analyze(run["ra"], run["dec"], run["detector"])
    except Exception as e:  # noqa: BLE001  (any failure means: use the labelled bound)
        print(f"control errors not measured: {type(e).__name__}: {e}", file=sys.stderr)
        return {}
    finally:
        compare.photometry = real
    stored = {(c["a"], c["b"]): c.get("control_star") for c in run["comparisons"]}
    out = {}
    for c in fresh["comparisons"]:
        new, old = c.get("control_star"), stored.get((c["a"], c["b"]))
        if new and old and np.allclose([new["flux_a"], new["flux_b"]], [old["flux_a"], old["flux_b"]], rtol=1e-6):
            out[(c["a"], c["b"])] = {"flux_err_a": seen[new["flux_a"]], "flux_err_b": seen[new["flux_b"]]}
    return out


def stored_pairs(floor) -> list[dict]:
    out = []
    for path in sorted(EVIDENCE.glob("*.json")):
        run = json.loads(path.read_text())
        if not isinstance(run, dict) or not isinstance(run.get("comparisons"), list) or not isinstance(run.get("epochs"), list):
            continue
        day = {e["obs_id"]: e.get("date_obs", "")[:10] for e in run["epochs"]}
        errors = exact_control_errors(run) if any(c.get("control_star") for c in run["comparisons"]) else {}
        old_pairs, new_scores, changes, bounded = [], [], [], 0
        for c in run["comparisons"]:
            if not isinstance(c.get("flux_a"), dict):
                continue
            pair = json.loads(json.dumps(c))
            cf.annotate(pair, floor)                    # the published numbers, from the published function
            ctrl = c.get("control_star")
            new = lr.pair_scores({**c, "control_star": {**ctrl, **errors.get((c["a"], c["b"]), {})}} if ctrl else c, floor)
            bounded += new.get("control_errors") == "upper bound"
            old_pairs.append(pair)
            new_scores.append(new)
            flag = lambda v: None if v is None else abs(v) >= DETECTION_SIGMA  # noqa: E731
            old = {"central": flag(pair.get("significance_with_floor")), "conservative": flag(pair.get("significance_with_floor_conservative")),
                   "control": {"within_floor": "consistent", "outside_floor": "differs"}.get(pair["control_check"], pair["control_check"])}
            now = {"central": flag(new["central"]), "conservative": flag(new["conservative"]), "control": new["control"]}
            diff = {key: [old[key], now[key]] for key in old if old[key] != now[key]}
            if diff:
                changes.append({"pair": f"{day.get(c['a'])} {c['a']} / {day.get(c['b'])} {c['b']}", "ratio": round(c["flux_ratio"], 3),
                                "snr": [round(c[k]["flux"] / c[k]["flux_err"], 1) for k in ("flux_a", "flux_b")], "old_then_new": diff})
        if old_pairs:
            out.append({"file": path.name, "pairs": len(old_pairs), "verdict_old": run_verdict(old_pairs), "verdict_new": lr.verdict(new_scores), "control_errors_bounded": bounded, "pair_changes": changes})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=None, help="also write the result as JSON here (not into submission/evidence)")
    args = ap.parse_args()
    if args.out and args.out.resolve().is_relative_to(EVIDENCE):
        sys.exit("refusing to write into submission/evidence")
    floor = cf.load()
    out = {"method": lr.METHOD_NAME, "floor_central": floor["floor"], "floor_conservative": floor["upper_95"],
           "calibration_fields": calibration_fields(floor), "stored_target_pairs": stored_pairs(floor)}
    text = json.dumps(out, indent=1, default=bool)
    print(text)
    if args.out:
        args.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
