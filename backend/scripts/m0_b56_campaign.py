"""M0 identifiability theory and bounded synthetic B5/B6 campaigns (SYNTHETIC; M0 stays BLOCKED).

Run:  HIPPARCHUS_OFFLINE=1 taskset -c 3 nice -n 10 python scripts/m0_b56_campaign.py <out_dir> [--stage theory|b5|b6|confound|all]

The only input is the stored fit-only summary submission/benchmark/m0_redesign_fit_only.json (per-star exposure counts and wavelength ranges, a
file of aggregate numbers; no row, no cutout, no holdout), read once and hashed. Every random draw comes from SeedSequence(seed)."""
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
from hipparchus import m0_b56_harness as H
from hipparchus import m0_b56_sim as SIM
from hipparchus import m0_identifiability_theory as T
from hipparchus.protection import is_protected_name
from socket_guard import SocketGuard

# Repository root, the input file and the fixed seed of every random draw.
REPO = HERE.parent.parent
SRC = REPO / "submission" / "benchmark" / "m0_redesign_fit_only.json"
SEED = 20261126


# SHA-256 of a file, used to record exactly which inputs and code a run read.
def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# Read the per-star exposure counts and wavelength ranges from the stored fit-only summary, checking that no protected star is in it.
def design_cfg():
    d = json.load(open(SRC))["task_A"]["per_star"]
    names = list(d)
    assert not any(is_protected_name(n) for n in names)
    return names, {"exposures_per_star": [d[s]["n_suitable"] for s in names], "lambda_range_per_star": [d[s]["wavelength_range_um"] for s in names]}


# Build the common plan dictionary that every campaign stage starts from.
def base_plan(names, cfg, **campaign):
    return {"data_source": "synthetic", "model": "B5", "fit_stars": names, "excluded_stars": "protected holdout stars (hashed in hipparchus.protection)",
            "identifiability_criteria": {"cond_limit": 30.0, "min_pairs_per_term": 10}, "seed": SEED, "split_um": 0.85,
            "split_source": "preregistered", "campaign": {"design": cfg, "budget_s": 1100, **campaign}}


# Hashes of the harness, simulator and theory modules, recorded next to the results.
def code_hashes():
    return {f: sha(HERE.parent / "hipparchus" / f) for f in ("m0_b56_harness.py", "m0_b56_sim.py", "m0_identifiability_theory.py", "m0_identifiability.py")}


# Identifiability theory stage: practical identifiability, gradient resolution, step equivalence and alias rank on a simulated design.
def theory(cfg):
    rng = np.random.default_rng(SEED)
    des = SIM.make_design(cfg, rng)
    out = {"design": {"n_exposures": len(des["lam"]), "corr_lam_y": float(np.corrcoef(des["lam"], des["y"])[0, 1]),
                      "corr_lam_x": float(np.corrcoef(des["lam"], des["x"])[0, 1])}}
    P = {}
    for name, kw in {"B2_k_fixed": dict(model="B2", fix_k=True, floors=(2.25e-4,)), "B2_k_free": dict(model="B2", floors=(2.25e-4,)),
                     "B5_k_fixed": dict(model="B5", split_um=0.85, fix_k=True, floors=(9e-4, 2.25e-4)),
                     "B5_k_free": dict(model="B5", split_um=0.85, floors=(9e-4, 2.25e-4)),
                     "B2_k_fixed_plus_gradient": dict(model="B2", fix_k=True, floors=(2.25e-4,), gradient_terms=("y_lin", "x_lin"))}.items():
        P[name] = T.practical_identifiability(des, **kw)
    out["practical"] = P
    # floor-boundary: a floor that is truly zero has zero variance information (derivative of f^2 vs f)
    out["resolution_of_y_gradient_vs_bin_width_and_sed_bias"] = []
    stars = sorted(set(des["star"]))
    srng = np.random.default_rng(SEED + 1)
    slopes = dict(zip(stars, srng.normal(0.0, 0.5, len(stars))))
    for bw in (0.01, 0.0225, 0.05, 0.1, 0.2, 0.4):
        pr = T.practical_identifiability(des, model="B2", fix_k=True, floors=(2.25e-4,), gradient_terms=("y_lin", "x_lin"), bin_um=bw)
        mb = T.misspecification_bias(des, sed_slopes_per_um=slopes, bin_um=bw, terms=("y_lin", "x_lin"))
        out["resolution_of_y_gradient_vs_bin_width_and_sed_bias"].append({
            "bin_um": bw, "se_gY_per_1000px": pr["mean"]["crlb_se"]["y_lin"], "se_gX_per_1000px": pr["mean"]["crlb_se"]["x_lin"],
            "n_groups_with_2plus": pr["n_groups_with_2plus"], "sed_slope_sigma_per_um": 0.5,
            "bias_gY_per_1000px_from_unmodelled_sed_slope": mb["bias_per_1000px"][0], "bias_gY_in_se": mb["bias_in_se"][0]})
    ref = 0.01 * 1000 / 2040  # ID-P reference: a 1% gradient over 2040 px, per 1000 px, in percent: 0.49 %; fractional 0.0049
    out["id_p_threshold_se_per_1000px"] = 0.5 * 0.01 * 1000 / 2040
    # B5 split vs Y split
    out["step_equivalence"] = []
    for resid in (0.00077, 0.002, 0.01, 0.0):
        d2 = SIM.make_design(cfg, np.random.default_rng(SEED), resid_um=resid)
        out["step_equivalence"].append({"lambda_resid_um": resid, **T.step_equivalence(d2["lam"], d2["y"], 0.85)})
    mc = []
    for k in range(200):
        d3 = SIM.make_design(cfg, np.random.default_rng(SEED + 100 + k))
        mc.append(T.step_equivalence(d3["lam"], d3["y"], 0.85)["min_discordant_exposures"])
    out["step_equivalence_monte_carlo_200_designs"] = {"lambda_resid_um": 0.00077, "mean_discordant_exposures": float(np.mean(mc)),
                                                       "max_discordant_exposures": int(np.max(mc)), "n_exposures": len(des["lam"])}
    out["alias_rank"] = {"real_like_residual": T.spectral_slope_alias_rank(des), "exact_linear_lambda": T.spectral_slope_alias_rank(des, exact_linear=True)}
    out["alias_rank_vs_residual"] = []
    for resid in (0.00077, 0.003, 0.01, 0.03):
        d2 = SIM.make_design(cfg, np.random.default_rng(SEED), resid_um=resid)
        out["alias_rank_vs_residual"].append({"lambda_resid_um": resid, **T.spectral_slope_alias_rank(d2)})
    out["flat_likelihood_demo"] = T.flat_likelihood_demo(des)
    return out


# Plan that varies one axis (ratio, gradient, SED sigma) over a null scenario plus optional control scenarios.
def power_axis(names, cfg, axis, values, base, n_rep, controls=()):
    sc = [{"name": "null", "truth": {"f": 0.015}, "n_rep": n_rep}] + list(controls)
    p = base_plan(names, cfg, scenarios=sc, null_scenario="null", power={"axis": axis, "values": values, "base_truth": base, "n_rep": n_rep})
    return p


# Run the chosen stage or stages, write each result file and update the checksum list.
def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    stage = sys.argv[sys.argv.index("--stage") + 1] if "--stage" in sys.argv else "all"
    names, cfg = design_cfg()
    ch = {**code_hashes(), "m0_redesign_fit_only.json(read, aggregate numbers only)": sha(SRC)}
    written = {}

    # Write one result file and remember its hash.
    def save(name, obj):
        p = out / name
        p.write_text(json.dumps(obj, indent=1, sort_keys=True, default=float))
        written[name] = sha(p)

    if stage in ("theory", "all"):
        t0 = time.perf_counter()
        th = theory(cfg)
        th["wall_s"] = time.perf_counter() - t0
        save("m0_theory.json", th)
    # One plan per power stage: B5 step ratio, B6 gradient and the confound checks.
    plans = {
        "b5": power_axis(names, cfg, "ratio", [1.25, 1.5, 2.0, 3.0, 5.0], {"f_red": 0.015}, 200),
        "b6": power_axis(names, cfg, "g_y", [0.02, 0.05, 0.1, 0.2], {"f": 0.015}, 200,
                         [{"name": "gx_0.005", "truth": {"f": 0.015, "g_x": 0.005}, "n_rep": 200}, {"name": "gx_0.01", "truth": {"f": 0.015, "g_x": 0.01}, "n_rep": 200}]),
        "confound": power_axis(names, cfg, "sed_sigma", [0.25, 0.5, 1.0, 2.0], {"f": 0.015}, 200, [
            {"name": "tau_0.4_only", "truth": {"f": 0.015, "tau": 0.4}, "n_rep": 200}, {"name": "tau_0.8_only", "truth": {"f": 0.015, "tau": 0.8}, "n_rep": 200},
            {"name": "step_on_y_equals_step_on_lambda", "truth": {"step_axis": "y", "split_um": 0.85, "f_blue": 0.03, "f_red": 0.015}, "n_rep": 200},
            {"name": "step_on_lambda", "truth": {"step_axis": "lambda", "split_um": 0.85, "f_blue": 0.03, "f_red": 0.015}, "n_rep": 200},
            {"name": "heavy_tails_t4", "truth": {"f": 0.015, "t_df": 4}, "n_rep": 200},
            {"name": "formal_errors_2x_too_large_k0.55", "truth": {"f": 0.015, "k_true": 0.55}, "n_rep": 200}]),
    }
    # Plan with the error scale k left free, tested against formal errors that are too large.
    kf = base_plan(names, cfg, scenarios=[{"name": "null", "truth": {"f": 0.015}, "n_rep": 200},
                                          {"name": "k0.55_formal_errors_too_large", "truth": {"f": 0.015, "k_true": 0.55}, "n_rep": 200},
                                          {"name": "step_ratio_2", "truth": {"step_axis": "lambda", "split_um": 0.85, "f_blue": 0.03, "f_red": 0.015}, "n_rep": 200},
                                          {"name": "k0.55_step_ratio_2", "truth": {"step_axis": "lambda", "split_um": 0.85, "f_blue": 0.03, "f_red": 0.015, "k_true": 0.55}, "n_rep": 200}],
                   null_scenario="null", k_free=True, power={"axis": "ratio", "values": [1.5], "base_truth": {"f_red": 0.015}, "n_rep": 200})
    plans["kfree"] = kf
    for key, plan in plans.items():
        if stage not in (key, "all"):
            continue
        dr = H.dry_run(plan)
        save(f"m0_{key}_dry_run.json", dr)
        if dr["would_refuse"]:
            print(key, "REFUSED by the dry run", dr["resource_estimate"])
            continue
        res = H.power_simulation(plan, code_hashes=ch)
        res["dry_run_estimate_wall_s"] = dr["resource_estimate"]["estimated_wall_s"]
        save(f"m0_{key}_power.json", res)
        print(key, res["manifest"]["status"], round(res["manifest"]["wall_s"], 1), "s", flush=True)
    sp = out / "SHA256SUMS_m0.json"
    prev = json.loads(sp.read_text())["files"] if sp.exists() else {}
    prev.update(written)
    sp.write_text(json.dumps({"files": prev, "code": ch, "seed": SEED}, indent=1, sort_keys=True))


if __name__ == "__main__":
    # We run everything under the fail-closed socket guard of the test suite: a connection attempt raises, and the count is recorded.
    with SocketGuard() as guard:
        main()
    Path(sys.argv[1], "NETWORK_GUARD_m0.json").write_text(json.dumps({"connection_attempts": len(guard.attempts), "offline_env": __import__("os").environ.get("HIPPARCHUS_OFFLINE")}))
