"""Harness for a PRE-REGISTERED B5 / B6 run of the M0 calibration redesign, executable on SYNTHETIC data only. M0 stays BLOCKED.

Pipeline stage: CHALLENGE (pre-registered synthetic design check of the M0 calibration floor).
Inputs : a pre-registered plan (design, scenarios, replicates, budget) and synthetic design matrices.
Outputs: a validated plan, identifiability pre-check and synthetic B5/B6 results; no real data.

B5 = a floor that depends on wavelength (a split at a declared wavelength), B6 = a gradient in the mean along detector position.
The fit-only study stopped before B5, B6 and the power simulation. This module now does five things:

  1. states, in code, the inputs a pre-registered run needs (``REQUIRED_INPUTS``, ``validate_plan``), including the synthetic
     campaign block (design, scenarios, replicates, budget) that is validated before anything runs,
  2. builds the design matrices of the floor-model terms and hands them to the identifiability diagnostics (``floor_design``,
     ``identifiability_precheck``), which needs no outcome,
  3. ``dry_run`` and ``resource_estimate``: validation, plan hash, a timed micro-benchmark and the projected wall time, refusing a
     run that would exceed the declared budget before a single replicate is simulated,
  4. ``execute`` and ``power_simulation``: seeded synthetic replicates (m0_b56_sim) analysed with B2, B5 and B6, with a manifest,
  5. nothing else: no file, cache or network access (the campaign script writes the outputs), no real or protected star.

Synthetic output is NOT real-sky evidence and never changes the M0 label.
"""

from __future__ import annotations

import hashlib
import json
import math
import platform
import time

import numpy as np
import scipy
from scipy import stats

from hipparchus import m0_b56_sim as SIM
from hipparchus import m0_identifiability as ID

SKELETON_STATUS = "SKELETON_NOT_EXECUTED"

# The inputs a pre-registered B5/B6 run needs; ``validate_plan`` checks that each one is stated and typed.
REQUIRED_INPUTS = {
    "data_source": "must be 'synthetic' in this skeleton; a real run needs a separate, reviewed implementation",
    "model": "'B5' (wavelength floor) or 'B6' (detector-position floor)",
    "split_um": "B5 only: wavelength at which the floor changes, a number fixed BEFORE the data are looked at",
    "split_source": "'preregistered' or 'exploratory'; a split suggested by the fit data must be declared 'exploratory'",
    "position_terms": "B6 only: subset of ['y_lin', 'x_lin', 'y_quad', 'x_quad'] declared in advance",
    "fit_stars": "list of fit-star ids (no holdout, no protected star)",
    "excluded_stars": "ids that must never appear (the protected holdout list is supplied by the caller)",
    "identifiability_criteria": "dict with cond_limit and min_pairs_per_term, fixed before the run",
    "exposure_columns": "wavelength_um, x_px, y_px, star, exposure_id (and, for a real run, the residual and its error)",
    "seed": "integer seed of every random draw",
    "power_simulation": "synthetic only (power_simulation()); a reviewed power simulation on the real design is still required before any real run",
    "campaign": "optional dict for execute(): design, scenarios, n_rep, budget_s, null_scenario, k_free, bin_um, redraw_design",
}
POSITION_TERMS = ("y_lin", "x_lin", "y_quad", "x_quad")
EXPOSURE_COLUMNS = ("star", "exposure_id", "wavelength_um", "x_px", "y_px")


def validate_plan(plan: dict, protected_stars=()) -> dict:
    """Raise ValueError for an incomplete or unsafe plan; return the plan otherwise. ``protected_stars`` is supplied by the
    caller (this module carries no list of holdout names)."""
    if not isinstance(plan, dict):
        raise ValueError("plan must be a dict")
    missing = [k for k in ("data_source", "model", "fit_stars", "excluded_stars", "identifiability_criteria", "seed")
               if k not in plan]
    if missing:
        raise ValueError(f"plan lacks required inputs: {missing}")
    if plan["data_source"] != "synthetic":
        raise ValueError("this skeleton only accepts data_source == 'synthetic'")
    if plan["model"] not in ("B5", "B6"):
        raise ValueError("model must be 'B5' or 'B6'")
    if not isinstance(plan["seed"], int) or isinstance(plan["seed"], bool):
        raise ValueError("seed must be an int")
    crit = plan["identifiability_criteria"]
    if not (isinstance(crit, dict) and {"cond_limit", "min_pairs_per_term"} <= set(crit)):
        raise ValueError("identifiability_criteria needs cond_limit and min_pairs_per_term")
    if plan["model"] == "B5":
        if "split_um" not in plan or not np.isfinite(float(plan["split_um"])):
            raise ValueError("B5 needs a finite split_um")
        if plan.get("split_source") not in ("preregistered", "exploratory"):
            raise ValueError("B5 needs split_source in {'preregistered', 'exploratory'}")
    else:
        terms = plan.get("position_terms")
        if not terms or any(t not in POSITION_TERMS for t in terms):
            raise ValueError(f"B6 needs position_terms drawn from {POSITION_TERMS}")
    stars, excl = set(plan["fit_stars"]), set(plan["excluded_stars"]) | set(protected_stars)
    if not stars:
        raise ValueError("fit_stars is empty")
    clash = sorted(stars & excl)
    if clash:
        raise ValueError(f"fit_stars overlap excluded/protected stars: {clash}")
    if "campaign" in plan:
        validate_campaign(plan)
    return plan


MAX_BUDGET_S = 1200.0  # one run <= 20 min on one core (rule 5 of the wave-3 brief)
MAX_REPLICATES = 5000


# Converts a value to a float and checks it lies in the allowed range.
def _num(v, what, lo, hi):
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{what} is not a number: {v!r}") from None
    if not math.isfinite(f) or not lo <= f <= hi:
        raise ValueError(f"{what}={v!r} outside [{lo}, {hi}]")
    return f


# Checks a set of true parameter values: known keys only, each inside its allowed range.
def validate_truth(truth: dict, where: str = "truth") -> dict:
    if not isinstance(truth, dict):
        raise ValueError(f"{where} must be a dict")
    bad = sorted(set(truth) - SIM.TRUTH_KEYS)
    if bad:
        raise ValueError(f"{where} has unknown keys {bad}")
    ranges = {"f": (0, 0.2), "f_blue": (0, 0.2), "f_red": (0, 0.2), "split_um": (0.5, 5.0), "tau": (0, 3), "g_y": (-0.5, 0.5),
              "g_x": (-0.5, 0.5), "sed_mean": (-5, 5), "sed_sigma": (0, 5), "k_true": (0.1, 5), "e_median": (1e-4, 0.5),
              "e_logsd": (0, 2), "lambda_resid_um": (0, 0.05)}
    for k, (lo, hi) in ranges.items():
        if k in truth:
            _num(truth[k], f"{where}.{k}", lo, hi)
    if truth.get("t_df") is not None:
        _num(truth["t_df"], f"{where}.t_df", 2.5, 1000)
    if truth.get("step_axis") not in (None, "lambda", "y"):
        raise ValueError(f"{where}.step_axis must be None, 'lambda' or 'y'")
    if truth.get("step_axis") and not {"f_blue", "f_red", "split_um"} <= set(truth):
        raise ValueError(f"{where}: a step needs f_blue, f_red and split_um")
    return truth


def validate_campaign(plan: dict) -> dict:
    """Refuse an ill-formed synthetic campaign before any replicate is simulated."""
    c = plan["campaign"]
    if not isinstance(c, dict):
        raise ValueError("campaign must be a dict")
    d = c.get("design")
    if not (isinstance(d, dict) and {"exposures_per_star", "lambda_range_per_star"} <= set(d)):
        raise ValueError("campaign.design needs exposures_per_star and lambda_range_per_star")
    n, r = d["exposures_per_star"], d["lambda_range_per_star"]
    if not (len(n) == len(r) >= 1) or any((not isinstance(k, int)) or isinstance(k, bool) or k < 2 for k in n):
        raise ValueError("exposures_per_star must be ints >= 2, one per star, matching lambda_range_per_star")
    if len(n) != len(plan["fit_stars"]):
        raise ValueError("campaign.design must describe exactly the fit_stars of the plan")
    for lo, hi in r:
        if not (0.3 <= float(lo) < float(hi) <= 6.0):
            raise ValueError(f"bad wavelength range {lo, hi}")
    scen = c.get("scenarios", [])
    names = [s.get("name") for s in scen]
    if len(set(names)) != len(names) or any(not isinstance(k, str) or not k for k in names):
        raise ValueError("scenario names must be unique non-empty strings")
    for s in scen:
        validate_truth(s.get("truth", {}), f"scenario {s.get('name')}.truth")
        if not (isinstance(s.get("n_rep"), int) and 2 <= s["n_rep"] <= MAX_REPLICATES):
            raise ValueError(f"scenario {s.get('name')}: n_rep must be an int in [2, {MAX_REPLICATES}]")
    if c.get("null_scenario") is not None and c["null_scenario"] not in names:
        raise ValueError("null_scenario must name one of the scenarios")
    _num(c.get("budget_s", MAX_BUDGET_S), "budget_s", 1, MAX_BUDGET_S)
    _num(c.get("bin_um", 0.0225), "bin_um", 0.002, 0.2)
    if "power" in c:
        p = c["power"]
        if p.get("axis") not in ("ratio", "g_y", "g_x", "sed_sigma", "tau") or not p.get("values") or not isinstance(p.get("n_rep"), int):
            raise ValueError("power needs axis in {ratio, g_y, g_x, sed_sigma, tau}, values and an int n_rep")
        if not 2 <= p["n_rep"] <= MAX_REPLICATES:
            raise ValueError("power.n_rep out of range")
        validate_truth(p.get("base_truth", {}), "power.base_truth")
    return c


def plan_hash(plan: dict) -> str:
    """sha256 of the canonical JSON of the plan: the value one would register before any data are looked at."""
    return hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(",", ":"), default=list).encode()).hexdigest()


# Checks that the exposure table has every column and that the columns are whole and finite.
def _columns(exposures: dict) -> dict:
    miss = [c for c in EXPOSURE_COLUMNS if c not in exposures]
    if miss:
        raise ValueError(f"exposure table lacks columns {miss}")
    # We reject ragged or non-finite exposure tables before any design matrix is built.
    n = len(exposures["wavelength_um"])
    if any(len(exposures[c]) != n for c in EXPOSURE_COLUMNS):
        raise ValueError("exposure columns have different lengths")
    for c in ("wavelength_um", "x_px", "y_px"):
        a = np.asarray(exposures[c], float)
        if not np.all(np.isfinite(a)):
            raise ValueError(f"column {c} has NaN or inf")
    ids = list(exposures["exposure_id"])
    if len(set(ids)) != n:
        raise ValueError("duplicate exposure_id")
    return {c: np.asarray(exposures[c], float) for c in ("wavelength_um", "x_px", "y_px")}


def floor_design(plan: dict, exposures: dict) -> tuple[np.ndarray, list[str]]:
    """Design matrix of the FLOOR-model terms of the plan on the exposure table (constant term always first).

    B5: constant plus the indicator of wavelength >= split_um, plus the centred wavelength (a floor that also drifts).
    B6: constant plus the declared detector-position terms, each centred (quadratics on the centred coordinate).
    """
    validate_plan(plan)
    c = _columns(exposures)
    n = len(c["wavelength_um"])
    # We always keep the constant term first so the floor level is identifiable on its own.
    cols, names = [np.ones(n)], ["const"]
    if plan["model"] == "B5":
        lam = c["wavelength_um"]
        cols += [(lam >= float(plan["split_um"])).astype(float), lam - lam.mean()]
        names += ["lam_ge_split", "lam_centred"]
    else:
        # We centre the detector coordinates so the quadratic terms are not collinear with the constant.
        y, x = c["y_px"] - c["y_px"].mean(), c["x_px"] - c["x_px"].mean()
        avail = {"y_lin": y, "x_lin": x, "y_quad": y ** 2, "x_quad": x ** 2}
        for t in plan["position_terms"]:
            cols.append(avail[t])
            names.append(t)
    return np.column_stack(cols), names


def identifiability_precheck(plan: dict, exposures: dict) -> dict:
    """Outcome-free check of the design of the plan (no residuals involved): the identifiability report plus the plan hash.
    This is the only analysis the skeleton performs. ``executed`` stays False."""
    # We look only at the design matrix here, never at residuals, so the check cannot depend on outcomes.
    X, names = floor_design(plan, exposures)
    rep = ID.diagnose(X, names, cond_limit=float(plan["identifiability_criteria"]["cond_limit"]))
    return {"status": SKELETON_STATUS, "executed": False, "plan_sha256": plan_hash(plan), "design_report": rep,
            "label": "SYNTHETIC; design precheck only; no real-sky claim; M0 stays BLOCKED"}


def synthetic_exposures(n_stars: int = 6, n_per_star: int = 40, seed: int = 0, rho: float = -0.998) -> dict:
    """Deterministic synthetic exposure table with the wavelength-vs-Y confound (corr ~ rho). Not derived from any real star."""
    rng = np.random.default_rng(seed)
    star, eid, lam, x, y = [], [], [], [], []
    for s in range(n_stars):
        yy = rng.uniform(0.0, 1.0, n_per_star)
        e = rng.standard_normal(n_per_star)
        e -= (e @ (yy - yy.mean())) / ((yy - yy.mean()) @ (yy - yy.mean())) * (yy - yy.mean())
        e = (e - e.mean()) / e.std()
        z = rho * (yy - yy.mean()) / yy.std() + np.sqrt(1 - rho ** 2) * e
        for k in range(n_per_star):
            star.append(f"syn_{s:02d}")
            eid.append(f"syn_{s:02d}_{k:03d}")
            lam.append(float(round(0.95 + 0.17 * z[k], 6)))
            y.append(float(round(1024.0 + 400.0 * (yy[k] - 0.5), 3)))
            x.append(float(round(rng.uniform(0.0, 2048.0), 3)))
    return {"star": star, "exposure_id": eid, "wavelength_um": lam, "x_px": x, "y_px": y}


# The campaign block of a plan, or an error if the plan has none.
def _campaign(plan):
    c = plan.get("campaign")
    if c is None:
        raise ValueError("this plan has no campaign block: nothing to execute (use identifiability_precheck for a design-only check)")
    return c


# Analysis settings of a plan with their defaults.
def _analysis_settings(plan):
    c = plan["campaign"]
    split = float(plan.get("split_um", 0.85))
    terms = list(plan.get("position_terms", ["y_lin", "x_lin"]))
    return {"split_um": split, "terms": terms, "bin_um": float(c.get("bin_um", 0.0225)), "k_free": bool(c.get("k_free", False)),
            "redraw_design": bool(c.get("redraw_design", True))}


def seconds_per_replicate(plan: dict, n: int = 4) -> float:
    """Timed micro-benchmark of ``n`` replicates of the first scenario (wall time: NOT deterministic, kept out of the plan hash)."""
    validate_plan(plan)
    c = _campaign(plan)
    truth = (c.get("scenarios") or [{"truth": {}}])[0]["truth"]
    st = _analysis_settings(plan)
    ss = np.random.SeedSequence(plan["seed"]).spawn(n)
    t0 = time.perf_counter()
    for k in range(n):
        SIM.replicate(c["design"], truth, ss[k], **st)
    return (time.perf_counter() - t0) / n


# Every scenario of a plan: the listed ones plus the generated power scenarios.
def _all_scenarios(plan):
    c = _campaign(plan)
    out = list(c.get("scenarios", []))
    if "power" in c:
        out += power_scenarios(plan)
    return out


def power_scenarios(plan: dict) -> list[dict]:
    """The scenarios of the power grid: one per value of the effect axis (the value 'ratio' means f_blue / f_red at split_um)."""
    p = _campaign(plan)["power"]
    base = dict(p.get("base_truth", {}))
    out = []
    for v in p["values"]:
        t = dict(base)
        if p["axis"] == "ratio":
            fr = float(t.get("f_red", t.get("f", 0.015)))
            t.update({"step_axis": "lambda", "f_red": fr, "f_blue": fr * float(v), "split_um": float(plan.get("split_um", 0.85))})
        else:
            t[p["axis"]] = float(v)
        out.append({"name": f"power_{p['axis']}_{v:g}", "truth": validate_truth(t), "n_rep": int(p["n_rep"])})
    return out


def resource_estimate(plan: dict, seconds_per_rep: float | None = None) -> dict:
    """Projected cost of ``execute``: replicates, fits, wall seconds (from a micro-benchmark unless given) and memory. One core."""
    validate_plan(plan)
    scen = _all_scenarios(plan)
    n_rep = int(sum(s["n_rep"] for s in scen))
    spr = float(seconds_per_rep) if seconds_per_rep is not None else seconds_per_replicate(plan)
    d = plan["campaign"]["design"]
    n = int(sum(d["exposures_per_star"]))
    budget = float(plan["campaign"].get("budget_s", MAX_BUDGET_S))
    return {"n_scenarios": len(scen), "n_replicates": n_rep, "n_fits": 3 * n_rep, "seconds_per_replicate": spr,
            "estimated_wall_s": spr * n_rep, "budget_s": budget, "fits_in_budget": spr * n_rep <= budget,
            "n_exposures": n, "memory_estimate_mb": 8.0 * n * n * 4 / 1e6 + 20.0, "cores": 1}


def dry_run(plan: dict, seconds_per_rep: float | None = None) -> dict:
    """Validate, hash, precheck the design of the plan and project the cost; simulates nothing beyond a 4-replicate timing."""
    validate_plan(plan)
    est = resource_estimate(plan, seconds_per_rep)
    c = _campaign(plan)
    rng = np.random.default_rng(plan["seed"])
    d = SIM.make_design(c["design"], rng)
    X, names = floor_design(plan, {"star": list(d["star"]), "exposure_id": [f"e{i}" for i in range(len(d["lam"]))],
                                   "wavelength_um": list(d["lam"]), "x_px": list(d["x"]), "y_px": list(d["y"])})
    rep = ID.diagnose(X, names, cond_limit=float(plan["identifiability_criteria"]["cond_limit"]))
    return {"status": "DRY_RUN", "executed": False, "plan_sha256": plan_hash(plan), "resource_estimate": est,
            "would_refuse": not est["fits_in_budget"], "design_precheck": rep,
            "scenarios": [{"name": s["name"], "n_rep": s["n_rep"]} for s in _all_scenarios(plan)]}


# Exact Clopper-Pearson interval for k successes in n trials.
def _cp(k, n, conf=0.95):
    a = 1 - conf
    # We use the exact Clopper-Pearson bounds, with the edge cases k=0 and k=n set to 0 and 1.
    lo = 0.0 if k == 0 else float(stats.beta.ppf(a / 2, k, n - k + 1))
    hi = 1.0 if k == n else float(stats.beta.ppf(1 - a / 2, k + 1, n - k))
    return [lo, hi]


# Count, rate and interval of the true values in a mask.
def _rate(mask):
    mask = np.asarray(mask, bool)
    k, n = int(mask.sum()), len(mask)
    return {"k": k, "n": n, "rate": k / n if n else None, "cp95": _cp(k, n) if n else [None, None]}


def summarise(truth: dict, reps: list[dict], null_q95_lrt: float | None) -> dict:
    """Operating characteristics of one scenario. Replicates are independent worlds, so the exact binomial interval is valid."""
    t = {**SIM.DEFAULT_TRUTH, **truth}
    lrt = np.array([r["lrt_b5"] for r in reps])
    wald = np.array([r["wald_b6"] for r in reps])
    df = reps[0]["df_b6"]
    cb, cr = np.array([r["c_blue"] for r in reps]), np.array([r["c_red"] for r in reps])
    if t.get("step_axis"):
        fb_true, fr_true = t["f_blue"], t["f_red"]
    else:
        fb_true = fr_true = t["f"]
    fb, fr = np.sqrt(cb), np.sqrt(cr)
    gam = np.array([r["gamma"] for r in reps])
    se = np.array([r["se"] for r in reps])
    g_true = np.array([t["g_y"], t["g_x"]])[: gam.shape[1]]
    # We count a replicate as covering when the true slope lies within 1.96 model standard errors.
    cover = (np.abs(gam - g_true) <= 1.96 * se).mean(axis=0)
    out = {
        "n": len(reps), "all_optimisers_converged": _rate([r["ok"] for r in reps]),
        "b5_ll_below_b2_ll_nested_violation": _rate([r["b5_lt_b2_ll"] for r in reps]),
        "b5_reject_nominal_chi2_1": _rate(lrt > stats.chi2.ppf(0.95, 1)),
        "b5_reject_null_calibrated": None if null_q95_lrt is None else _rate(lrt > null_q95_lrt),
        "b5_lrt_median": float(np.median(lrt)), "b5_lrt_q95": float(np.quantile(lrt, 0.95)),
        "b5_f_blue": {"true": fb_true, "median": float(np.median(fb)), "rel_rmse": float(np.sqrt(np.mean((fb - fb_true) ** 2)) / max(fb_true, 1e-12)),
                      "at_zero_boundary": _rate(cb < 1e-6)},
        "b5_f_red": {"true": fr_true, "median": float(np.median(fr)), "rel_rmse": float(np.sqrt(np.mean((fr - fr_true) ** 2)) / max(fr_true, 1e-12)),
                     "at_zero_boundary": _rate(cr < 1e-6)},
        "b6_reject_nominal_wald": _rate(wald > stats.chi2.ppf(0.95, df)),
        "b6_gamma_mean_per_1000px": [float(x) for x in gam.mean(axis=0)], "b6_gamma_true": [float(x) for x in g_true],
        "b6_gamma_rmse": [float(x) for x in np.sqrt(np.mean((gam - g_true) ** 2, axis=0))],
        "b6_model_se_median": [float(x) for x in np.median(se, axis=0)],
        "b6_nominal95_coverage_of_true_gamma": [float(x) for x in cover],
        "k_b2_median": float(np.median([r["k_b2"] for r in reps])),
    }
    # ID-c style criterion of the fit-only study: relative RMSE <= 0.5 of the defining floors
    out["id_c_floor_rel_rmse_le_0p5"] = bool(out["b5_f_blue"]["rel_rmse"] <= 0.5 and out["b5_f_red"]["rel_rmse"] <= 0.5)
    return out


# Runs the scenarios of a plan within the time budget and collects the results with the code hashes.
def _run(plan: dict, scenarios: list[dict], code_hashes: dict | None, kind: str) -> dict:
    c = _campaign(plan)
    st = _analysis_settings(plan)
    budget = float(c.get("budget_s", MAX_BUDGET_S))
    root = np.random.SeedSequence(plan["seed"])
    children = root.spawn(len(scenarios))
    t_start = time.perf_counter()
    raw, timing = {}, {}
    fixed = SIM.make_design(c["design"], np.random.default_rng(root.spawn(1)[0])) if not st["redraw_design"] else None
    for sc, cs in zip(scenarios, children):
        seeds = cs.spawn(sc["n_rep"])
        t0 = time.perf_counter()
        reps = []
        for ss in seeds:
            if time.perf_counter() - t_start > budget:
                break
            reps.append(SIM.replicate(c["design"], sc["truth"], ss, fixed_design=fixed, **st))
        raw[sc["name"]] = reps
        timing[sc["name"]] = {"replicates_done": len(reps), "replicates_planned": sc["n_rep"], "wall_s": time.perf_counter() - t0}
    wall = time.perf_counter() - t_start
    null_q = None
    nn = c.get("null_scenario")
    if nn and len(raw[nn]) >= 20:
        null_q = float(np.quantile([r["lrt_b5"] for r in raw[nn]], 0.95))
    res = {}
    for sc in scenarios:
        reps = raw[sc["name"]]
        res[sc["name"]] = {"truth": sc["truth"], "completed": timing[sc["name"]]["replicates_done"] == sc["n_rep"],
                           "summary": summarise(sc["truth"], reps, null_q) if len(reps) >= 2 else None}
    manifest = {"kind": kind, "status": "EXECUTED_SYNTHETIC" if all(v["completed"] for v in res.values()) else "TRUNCATED_BY_BUDGET",
                "plan_sha256": plan_hash(plan), "seed": plan["seed"], "seed_scheme": "SeedSequence(seed).spawn(scenario).spawn(replicate)",
                "analysis_settings": st, "n_scenarios": len(scenarios), "n_replicates_planned": int(sum(s["n_rep"] for s in scenarios)),
                "n_replicates_done": int(sum(v["replicates_done"] for v in timing.values())), "wall_s": wall, "budget_s": budget,
                "timing": timing, "null_q95_lrt_b5": null_q, "code_sha256": code_hashes or {},
                "environment": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__},
                "label": "SYNTHETIC; no real star, no holdout; not real-sky evidence; M0 stays BLOCKED"}
    return {"manifest": manifest, "scenarios": res}


def execute(plan: dict, *, code_hashes: dict | None = None) -> dict:
    """Run the explicit scenarios of plan['campaign'] (seeded, bounded by budget_s) and return manifest + per-scenario summaries.
    The function refuses a plan whose projected cost exceeds the budget only through ``dry_run``; execution itself stops at the
    budget and says so (status TRUNCATED_BY_BUDGET) instead of silently reporting partial replicates as complete."""
    validate_plan(plan)
    sc = list(_campaign(plan).get("scenarios", []))
    if not sc:
        raise ValueError("campaign.scenarios is empty")
    return _run(plan, sc, code_hashes, "execute")


def power_simulation(plan: dict, *, code_hashes: dict | None = None) -> dict:
    """Power / type-I curves of B5 and B6 on the effect grid campaign.power, plus the explicit scenarios as controls (the null
    scenario of the campaign calibrates the B5 likelihood-ratio threshold)."""
    validate_plan(plan)
    c = _campaign(plan)
    if "power" not in c:
        raise ValueError("campaign.power is missing")
    scen = list(c.get("scenarios", [])) + power_scenarios(plan)
    out = _run(plan, scen, code_hashes, "power_simulation")
    out["power_axis"] = c["power"]["axis"]
    return out
