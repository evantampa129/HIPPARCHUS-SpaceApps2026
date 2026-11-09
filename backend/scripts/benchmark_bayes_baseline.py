"""SYNTHETIC benchmark of the M4 Bayesian baseline (hipparchus.bayes_baseline). No SPHEREx data are used except the
descriptive demonstration on the two development-field candidates, which is labelled as such.

Everything below is simulated with a fixed seed. Synthetic places follow the model's own hypotheses, with realistic
features added on purpose: exposures shared by several pairs, per-exposure formal errors that differ by ~15 %, and a
heavy-tailed noise mode (Student t, 5 degrees of freedom, scaled to unit variance) that the Gaussian model does not
contain. Results therefore describe how the score behaves when the model is right (Gaussian) and when its noise
assumption is mildly wrong (heavy), and nothing about real SPHEREx places.

Tables:
  label_agreement  how often the label with the largest marginal likelihood is the generating hypothesis, with the true
                parameters drawn from the same priors the analysis uses (a self-consistency check, optimistic by construction;
                it is NOT an error rate or a power study, see prior_mismatch for the dependence on the truth scale);
  prior_mismatch  truth parameters drawn at k times the analysis prior scale, k in {1/3, 1, 3}: label agreement, the power of the
                tail-aware alarm on truth H2, and the exposure identification;
  false_alarm   truth H0 and truth H1 (fixed f = 0.02): how often H2 or H3 wins, or beats the rivals by a Bayes factor >= 10
                (old rule: H0 and H1; tail-aware rule: also the tail-point hypothesis HT);
  contamination heavy tails and contamination, with the old and tail-aware alarm, and the power cost of the tail-aware rule;
  rank_column   truth plain floor: the raw column log BF H2 vs H0 against the default column H2 vs the best other hypothesis;
  exposure_id   for truth H2: how often the top-weighted exposure given H2 is the true one (strict) or in its indistinguishable set;
  sensitivity   one prior at a time, same simulated places;
  epoch1        H1 versus H3 when every exposure is its own epoch (they share a likelihood);
  runtime       seconds per place against the number of pairs.

The H2 'alarm' here is a property of a simulated rule on simulated places, not an error rate of any real procedure.

Run from backend/:  python -m scripts.benchmark_bayes_baseline          Output: submission/benchmark/bayes_baseline_benchmark.json
"""

from __future__ import annotations

import json
import math
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np
from hipparchus import bayes_baseline as bb
from scipy import stats

# Output and development-field input paths, the fixed seed and the grids used by every table.
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "submission" / "benchmark" / "bayes_baseline_benchmark.json"
DEV = ROOT / "submission" / "benchmark" / "discovery_candidates.json"
SEED = 20261124
NS = (6, 12, 24, 48)
SNRS = (10.0, 40.0, 150.0)
LN10 = math.log(10.0)
LABELS = bb.HYPOTHESES + ("EXTRA_VARIANCE_H1_H3",)
F_FIXED = 0.02


# ------------------------------------------------------------------------------------------------ synthetic places

def make_graph(rng, n_pairs: int):
    """Pairs between an early set and a late set of exposures; each exposure is in about two pairs (as in the dev field)."""
    n_a = n_b = max(2, int(round(n_pairs / 2)))
    pa, pb = rng.permutation(n_a), rng.permutation(n_b)
    k = np.arange(n_pairs)
    # We shift the late-exposure index by one every time the early exposures wrap around, so no pair is repeated while
    # every exposure still appears in about n_pairs / n_exposures pairs.
    a = pa[k % n_a]
    b = pb[(k + k // n_a) % n_b]
    if len({(x, y) for x, y in zip(a, b)}) != n_pairs:      # only possible when n_pairs > n_a * n_b
        raise ValueError("too many pairs for the number of exposures")
    return [f"A{x:02d}" for x in a], [f"B{y:02d}" for y in b]


# Draw unit-scale noise of the named kind (Gaussian, heavy-tailed or contaminated).
def noise(rng, size, mode):
    if mode == "gaussian":
        return rng.standard_normal(size)
    if mode in ("heavy", "t5"):                      # Student t, 5 dof, scaled to unit variance
        return rng.standard_t(5, size) * math.sqrt(3.0 / 5.0)
    if mode == "t3":
        return rng.standard_t(3, size) * math.sqrt(1.0 / 3.0)
    if mode == "t5_unscaled":                        # formal errors describe the core only: the variance is 5/3 of the stated one
        return rng.standard_t(5, size)
    if mode == "contam5pct_5sd":                     # 5 % of the draws have five times the stated standard deviation
        return rng.standard_normal(size) * np.where(rng.random(size) < 0.05, 5.0, 1.0)
    raise ValueError(mode)


def simulate(rng, truth: str, n_pairs: int, snr: float, *, mode="gaussian", priors=bb.DEFAULT_PRIORS, epoch_size=2,
             f_fixed=None, k=1.0):
    """One synthetic place; sigma_ref = 1 so the flux unit is the typical formal error. Returns the arrays and the truth."""
    a, b = make_graph(rng, n_pairs)
    exps = sorted(set(a) | set(b))
    sig = {e: math.exp(0.15 * rng.standard_normal()) for e in exps}
    F = snr
    sd = {e: sig[e] for e in exps}
    info = {"truth": truth}
    shift = {e: 0.0 for e in exps}
    # epochs: consecutive exposures of the same side share an epoch (epoch_size of them)
    epoch = {e: f"{e[0]}{int(e[1:]) // epoch_size}" for e in exps}
    if truth == "H1":
        f = f_fixed if f_fixed is not None else k * abs(rng.standard_normal()) * priors.floor_scale
        for e in exps:
            sd[e] = math.sqrt(sig[e] ** 2 + (f * F) ** 2)
        info["f"] = f
    elif truth == "H2":
        j = exps[int(rng.integers(len(exps)))]
        delta = k * rng.standard_normal() * priors.event_scale * sig[j]      # the analysis event scale is per exposure
        shift[j] = delta
        info.update(event_exposure=j, delta=delta)
    elif truth == "H3":
        tau = k * abs(rng.standard_normal()) * priors.offset_scale
        u = {g: tau * rng.standard_normal() for g in set(epoch.values())}
        for e in exps:
            shift[e] = u[epoch[e]]
        info["tau"] = tau
    y = {e: F + shift[e] + sd[e] * noise(rng, 1, mode)[0] for e in exps}
    d = np.array([y[q] - y[p] for p, q in zip(a, b)])
    ea = np.array([sig[p] for p in a])
    eb = np.array([sig[q] for q in b])
    flux_scale = abs(float(np.median(list(y.values()))))
    return dict(a=a, b=b, d=d, ea=ea, eb=eb, flux_scale=flux_scale, epoch=epoch, info=info)


# Run the Bayesian baseline on one simulated place and return the prepared place with the result.
def analyse(sim, priors=bb.DEFAULT_PRIORS, identity_epochs=False, top_k=1):
    place = bb.PreparedPlace(sim["a"], sim["b"], sim["d"], sim["ea"], sim["eb"], sim["flux_scale"],
                             epochs=None if identity_epochs else sim["epoch"])
    return place, bb.evaluate(place, priors, top_k=top_k)


# Clopper-Pearson 95% interval for k successes in n trials.
def ci(k, n):
    lo = 0.0 if k == 0 else stats.beta.ppf(0.025, k, n - k + 1)
    hi = 1.0 if k == n else stats.beta.ppf(0.975, k + 1, n - k)
    return [float(lo), float(hi)]


# A count with its rate and interval, in the shape the output file uses.
def rate(k, n):
    return {"k": int(k), "n": int(n), "rate": k / n, "ci95_clopper_pearson": ci(k, n)}


# Random generator seeded from the global seed and the table cell, so each cell is reproducible alone.
def cell_rng(*key):
    return np.random.default_rng(np.random.SeedSequence([SEED, *key]))


# ------------------------------------------------------------------------------------------------------- tables

# Label agreement and exposure identification over noise mode, pair count and S/N.
def table_accuracy_and_ids(reps, modes=("gaussian", "heavy")):
    acc, ids = [], []
    for mi, mode in enumerate(modes):
        for ni, n in enumerate(NS):
            for si, snr in enumerate(SNRS):
                conf = {t: {h: 0 for h in LABELS} for t in bb.HYPOTHESES}
                strict = group = 0
                for ti, truth in enumerate(bb.HYPOTHESES):
                    rng = cell_rng(1, mi, ni, si, ti)
                    for _ in range(reps):
                        sim = simulate(rng, truth, n, snr, mode=mode)
                        place, res = analyse(sim)
                        conf[truth][res["top_scoring_hypothesis"]] += 1
                        if truth == "H2":
                            top = res["exposure_weight_given_H2"][0]
                            j = sim["info"]["event_exposure"]
                            strict += top["exposure"] == j
                            group += place.group_of[place.exposures.index(top["exposure"])] == place.group_of[place.exposures.index(j)]
                acc.append({"noise": mode, "n_pairs": n, "snr": snr, "reps_per_truth": reps, "confusion_truth_by_label": conf,
                            "label_agreement_by_truth": {t: conf[t][t] / reps for t in bb.HYPOTHESES}})
                ids.append({"noise": mode, "n_pairs": n, "snr": snr, "truth": "H2", "top1_strict": rate(strict, reps),
                            "top1_in_indistinguishable_set": rate(group, reps)})
    return acc, ids


def alarms(res):
    """The old rule (H2 beats H0 and H1 by 10) and the tail-aware rule (it must also beat the tail-point hypothesis HT by 10)."""
    lb, pw = res["log_bf_vs_H0"], res["log_bf_pairwise"]
    old2 = lb["H2"] > LN10 and pw["H2_vs_H1"] > LN10
    return old2, bool(old2 and pw["H2_vs_HT"] > LN10)


# How often the alarm rules fire when the truth is H0 or H1.
def table_false_alarm(reps, modes=("gaussian", "heavy")):
    out = []
    for mi, mode in enumerate(modes):
        for ni, n in enumerate(NS):
            for si, snr in enumerate(SNRS):
                for ti, truth in enumerate(("H0", "H1")):
                    rng = cell_rng(2, mi, ni, si, ti)
                    c = {"label_H2": 0, "label_H3": 0, "H2_beats_H0_H1_by_10": 0, "H2_beats_H0_H1_HT_by_10": 0,
                         "H3_beats_H0_and_H1_by_10": 0, "H2_or_H3_beats_rivals_by_10": 0}
                    for _ in range(reps):
                        sim = simulate(rng, truth, n, snr, mode=mode, f_fixed=F_FIXED if truth == "H1" else None)
                        _, res = analyse(sim)
                        lb = res["log_bf_vs_H0"]
                        w = res["top_scoring_hypothesis"]
                        a_old, a_new = alarms(res)
                        h3 = lb["H3"] > LN10 and lb["H3"] - lb["H1"] > LN10
                        c["label_H2"] += w == "H2"
                        c["label_H3"] += w == "H3"
                        c["H2_beats_H0_H1_by_10"] += a_old
                        c["H2_beats_H0_H1_HT_by_10"] += a_new
                        c["H3_beats_H0_and_H1_by_10"] += h3
                        c["H2_or_H3_beats_rivals_by_10"] += a_new or h3
                    out.append({"noise": mode, "n_pairs": n, "snr": snr, "truth": truth + (f" (f={F_FIXED})" if truth == "H1" else ""),
                                **{k: rate(v, reps) for k, v in c.items()}})
    return out


def table_prior_mismatch(reps=150, n_list=(12, 48), snr=40.0, ks=(1 / 3, 1.0, 3.0)):
    """Truth parameters drawn at k times the analysis prior scale: how much of the label agreement is a property of the prior."""
    out = []
    for ni, n in enumerate(n_list):
        for ki, k in enumerate(ks):
            row = {"n_pairs": n, "snr": snr, "k": k, "reps_per_truth": reps, "label_agreement_by_truth": {}}
            for ti, truth in enumerate(("H1", "H2", "H3")):
                rng = cell_rng(6, ni, ki, ti)
                ok = alarm = alarm_old = strict = 0
                for _ in range(reps):
                    sim = simulate(rng, truth, n, snr, k=k)
                    place, res = analyse(sim)
                    ok += res["top_scoring_hypothesis"] in ((truth, "EXTRA_VARIANCE_H1_H3") if truth != "H2" else ("H2",))
                    if truth == "H2":
                        a_old, a_new = alarms(res)
                        alarm_old += a_old
                        alarm += a_new
                        strict += res["exposure_weight_given_H2"][0]["exposure"] == sim["info"]["event_exposure"]
                row["label_agreement_by_truth"][truth] = ok / reps
                if truth == "H2":
                    row["H2_alarm_old_rule_power"] = rate(alarm_old, reps)
                    row["H2_alarm_tail_aware_power"] = rate(alarm, reps)
                    row["top1_exposure"] = rate(strict, reps)
            out.append(row)
    return out


def table_contamination(reps=200, n_list=(12, 48), snr=40.0,
                        modes=("gaussian", "t5", "t3", "contam5pct_5sd", "t5_unscaled")):
    """Truth H0 and truth H1 (f = 0.02) under contaminated noise, old and tail-aware alarm; power on truth H2 for the cost."""
    out = []
    for mi, mode in enumerate(modes):
        for ni, n in enumerate(n_list):
            row = {"noise": mode, "n_pairs": n, "snr": snr, "reps": reps}
            for ti, truth in enumerate(("H0", "H1", "H2")):
                rng = cell_rng(7, mi, ni, ti)
                a_old = a_new = 0
                for _ in range(reps):
                    sim = simulate(rng, truth, n, snr, mode=mode, f_fixed=F_FIXED if truth == "H1" else None)
                    _, res = analyse(sim)
                    o, nw = alarms(res)
                    a_old += o
                    a_new += nw
                key = {"H0": "truth_H0", "H1": "truth_H1_f0.02", "H2": "truth_H2_power"}[truth]
                row[key] = {"old_rule": rate(a_old, reps), "tail_aware_rule": rate(a_new, reps)}
            out.append(row)
    return out


def table_rank_column(reps=60, n=24):
    """Truth: a plain floor and no event. Does the ranking column grow with brightness?"""
    out = []
    for fi, f in enumerate((0.015, 0.03)):
        for si, snr in enumerate((40.0, 150.0, 400.0)):
            rng = cell_rng(8, fi, si)
            raw, best = [], []
            for _ in range(reps):
                _, res = analyse(simulate(rng, "H1", n, snr, f_fixed=f))
                raw.append(res["log_bf_vs_H0"]["H2"])
                best.append(res["log_bf_pairwise"]["H2_vs_best_other"])
            out.append({"f": f, "snr": snr, "n_pairs": n, "reps": reps,
                        "median_log_bf_h2_vs_h0": float(np.median(raw)), "share_raw_above_2.3": float(np.mean(np.array(raw) > LN10)),
                        "median_log_bf_h2_vs_best_other": float(np.median(best)),
                        "share_best_other_above_2.3": float(np.mean(np.array(best) > LN10))})
    return out


# Re-score the same simulated places with one prior changed at a time.
def table_sensitivity(reps, n=24, snr=40.0):
    grids = {"floor_scale": (0.01, 0.02, 0.05, 0.1, 0.2), "offset_scale": (1.0, 3.0, 10.0, 30.0),
             "event_scale": (3.0, 10.0, 30.0, 100.0)}
    sims = {t: [simulate(cell_rng(3, ti, r), t, n, snr) for r in range(reps)] for ti, t in enumerate(bb.HYPOTHESES)}
    rows = []
    for name, grid in grids.items():
        for val in grid:
            pri = bb.Priors(**{**asdict(bb.DEFAULT_PRIORS), name: val})
            row = {"varied": name, "value": val, "n_pairs": n, "snr": snr, "reps_per_truth": reps, "data_generated_with": "default priors"}
            for t, lst in sims.items():
                wins, lbf = [], {"H1": [], "H2": [], "H3": []}
                for sim in lst:
                    _, res = analyse(sim, pri)
                    wins.append(res["top_scoring_hypothesis"])
                    for h in lbf:
                        lbf[h].append(res["log_bf_vs_H0"][h])
                row[f"truth_{t}"] = {"label_agreement": sum(w == t for w in wins) / reps,
                                     "median_log_bf_vs_H0": {h: float(np.median(v)) for h, v in lbf.items()}}
            rows.append(row)
    return rows


# Confusion table for H1 against H3 when every exposure is its own epoch.
def table_epoch1(reps, n=24, snr=40.0):
    rng = cell_rng(4)
    conf = {t: {h: 0 for h in LABELS} for t in ("H1", "H3")}
    for t in ("H1", "H3"):
        for _ in range(reps):
            sim = simulate(rng, t, n, snr, epoch_size=1)
            _, res = analyse(sim, identity_epochs=True)
            conf[t][res["top_scoring_hypothesis"]] += 1
    return {"n_pairs": n, "snr": snr, "reps_per_truth": reps, "confusion_truth_by_label": conf,
            "note": "one exposure per epoch: H1 and H3 have the same likelihood, so their order is set by the priors alone; the label is the merged EXTRA_VARIANCE_H1_H3"}


# Seconds per place against the number of pairs.
def table_runtime():
    out = []
    for n in (6, 12, 24, 48, 96):
        sims = [simulate(cell_rng(5, n, r), "H0", n, 40.0) for r in range(20)]
        t0 = time.perf_counter()
        for s in sims:
            analyse(s)
        out.append({"n_pairs": n, "seconds_per_place": (time.perf_counter() - t0) / len(sims)})
    return out


def demonstration():
    """Descriptive only. Epochs are built from the stored mjd (three gap widths) and the project's own empirical record is
    carried next to every score, because the score by itself is not evidence of anything."""
    if not DEV.exists():
        return {"available": False}
    cands = json.loads(DEV.read_text())["candidates"]
    rows, details = [], {}
    for c in cands:
        rel = c.get("reliability", {})
        flags = {"n_flagged": c["statistic"]["n_flagged"], "n_independent_flagged": c["statistic"]["n_independent_flagged"],
                 "reliability_category": rel.get("category"), "empirical_p_numeric": rel.get("empirical_p_numeric"),
                 "empirical_p_bonferroni_adjusted": rel.get("empirical_p_bonferroni_adjusted")}
        place = bb.place_from_rows(c["measurements"], place_id=c["candidate_id"])
        res = bb.evaluate(place, top_k=3)
        rows.append(bb.feature_row(place, res, flags))
        epoch_rows = []
        for gap in (0.02, 1.0, 3.0):
            for m_label, m in (("mismatch_from_closure", None), ("mismatch_0.05_floor", bb.MISMATCH_FLOOR)):
                q = bb.place_from_rows(c["measurements"], epoch_gap_days=gap, mismatch=m, place_id=c["candidate_id"])
                r = bb.evaluate(q, top_k=1)
                lb = r["log_bf_vs_H0"]
                epoch_rows.append({"epoch_gap_days": gap, "n_epochs": q.n_epochs, "mismatch": m_label, "mismatch_used_sigma_ref": q.mismatch,
                                   "log_bf_h1": lb["H1"], "log_bf_h3": lb["H3"], "h3_minus_h1": lb["H3"] - lb["H1"],
                                   "label": r["top_scoring_hypothesis"], "h1_h3_distinguishable": r["h1_h3_distinguishable"]})
        top = res["exposure_weight_given_H2"][0]
        # event-scale range for the single-exposure reading, in units of the exposure's own formal error
        sens = bb.prior_sensitivity(place)
        details[c["candidate_id"]] = {
            "result": res, "sensitivity": sens, "epochs_from_stored_mjd": epoch_rows, "trend": bb.trend_score(place),
            "h1_flux_scale_choices": {name: bb.evaluate(bb.place_from_rows(c["measurements"], flux_scale=v), top_k=1)["log_bf_vs_H0"]["H1"]
                                      for name, v in _flux_choices(c["measurements"]).items()},
            "single_exposure_reading": {"exposure": top["exposure"], "event_z_in_own_error": top["event_z"],
                                        "chi2_H0": top["chi2_H0"], "chi2_after_one_free_delta": top["chi2_after_one_free_delta"],
                                        "max_log_likelihood_ratio": top["max_log_likelihood_ratio"],
                                        "delta_mle_over_own_formal_error": top["delta_mle_over_own_formal_error"]},
            "project_record": flags}
    return {"label": "development field, descriptive", "field": "wd_0947p857_0.1deg",
            "caveat": "The development field built the pipeline; this is not an independent benchmark and nothing here validates the score.",
            "only_stored_measurements": True, "feature_table": rows,
            "ranking_by_default_column": {"column": bb.DEFAULT_RANK_COLUMN, "order": [r["place_id"] for r in bb.rank_for_review(rows)]},
            "ranking_by_raw_h2_vs_h0_for_comparison": [r["place_id"] for r in bb.rank_for_review(rows, by="log_bf_h2_vs_h0")],
            "details": details}


# Three candidate flux scales (median, mean, max of absolute flux) from the stored measurements.
def _flux_choices(measurements):
    per = {}
    for r in measurements:
        per.setdefault(r["obs_a"], r["flux_a"])
        per.setdefault(r["obs_b"], r["flux_b"])
    v = np.abs(np.array(list(per.values())))
    return {"median_abs_flux": float(np.median(v)), "mean_abs_flux": float(v.mean()), "max_abs_flux": float(v.max())}


# Build every table and the labelled result dictionary.
def run(reps_acc=100, reps_fa=150, reps_sens=60, reps_epoch=100, reps_k=150, reps_cont=200, reps_rank=60):
    t0 = time.perf_counter()
    acc, ids = table_accuracy_and_ids(reps_acc)
    res = {"label": "SYNTHETIC benchmark of the M4 Bayesian baseline; not SPHEREx data, not validation. No number here is an error rate, "
                    "a probability or a calibrated significance.", "seed": SEED,
           "numpy": np.__version__, "default_priors": asdict(bb.DEFAULT_PRIORS),
           "pair_mismatch": "estimated from loop closure when the place has at least 3 loop dimensions, floor 0.05 sigma_ref (synthetic places have no pair mismatch: their pairs close exactly)",
           "generator": {"exposures_per_place": "about n_pairs (each exposure in ~2 pairs)", "sigma_ref": 1.0,
                         "error_spread": "lognormal 0.15", "epoch_size_H3": 2,
                         "noise_modes": "gaussian; heavy/t5 = Student t 5 dof unit variance; t3 unit variance; t5_unscaled (variance 5/3); contam5pct_5sd"},
           "label_agreement": acc, "exposure_identification": ids, "prior_mismatch_k": table_prior_mismatch(reps_k),
           "false_alarm": table_false_alarm(reps_fa), "contamination": table_contamination(reps_cont),
           "rank_column": table_rank_column(reps_rank),
           "sensitivity": table_sensitivity(reps_sens), "epoch1_h1_vs_h3": table_epoch1(reps_epoch), "runtime": table_runtime(),
           "demonstration": demonstration()}
    res["runtime_s"] = time.perf_counter() - t0
    return res


# Run the benchmark and write the output file through a temporary file.
def main():
    res = run()
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(res, indent=1, allow_nan=False, default=str) + "\n")
    tmp.replace(OUT)
    print(f"wrote {OUT} in {res['runtime_s']:.1f} s")


if __name__ == "__main__":
    main()
