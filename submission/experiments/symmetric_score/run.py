"""Run RULE.md once: cd backend && PYTHONPATH=$PWD python ../submission/experiments/symmetric_score/run.py"""
import json, math
from pathlib import Path
import numpy as np
from scipy import stats
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "backend" / "scripts"))
import dr4_relabel
from hipparchus import ensemble_v2 as ev2
dr4_relabel.sysrem_off()      # as the stored deep-field run did

HERE = Path(__file__).resolve().parent
SUB = HERE.parents[1]
P_LIMIT = 5.73e-7


def flag(flux, err, f):
    ok = np.isfinite(flux) & np.isfinite(err) & (err > 0)
    x, e = flux[ok], err[ok]
    if len(x) < 2:
        return None
    var = e ** 2
    for _ in range(3):
        m = np.sum(x / var) / np.sum(1 / var)
        var = e ** 2 + (f * m) ** 2
    return bool(stats.chi2.sf(np.sum((x - m) ** 2 / var), len(x) - 1) <= P_LIMIT)


def wilson(k, n):
    if not n:
        return None
    z, p = 1.96, k / n
    d = 1 + z * z / n
    mid, half = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return {"k": k, "n": n, "ci95": [round(max(0.0, mid - half), 3), round(min(1.0, mid + half), 3)]}


floors = json.loads((SUB / "evidence" / "calibration_floor.json").read_text())
F = {"statistical": 0.0, "central_floor": floors["floor"], "conservative_floor": floors["upper_95"]}
out = {"label": "EXPERIMENTAL; REAL calibration data, not blind; steps and noise SIMULATED", "sets": {}}
for name, evidence, tables in (("calibration_4_fields", "method_v2_validation.json", SUB / "method_v2" / "tables"),
                               ("deep_2_fields", "deep_field_validation.json", SUB / "experiments" / "deep_field" / "tables")):
    ev = json.loads((SUB / "evidence" / evidence).read_text())
    false = {k: [0, 0] for k in F}
    step = {f"{x:.2f}": {k: [0, 0] for k in F} for x in (1.2, 1.5, 2.0)}
    for field in ev["fields"]:
        t = np.load(tables / f"field_{field['field']}.npz")
        late = np.argsort(np.argsort(t["mjd"])) >= len(t["mjd"]) // 2
        lf, sg = ev2.log_table(t["flux"], t["err"])
        rows = ev2.false_change_rate(lf, sg, t["mjd"], ev2.pairs_from_times(t["mjd"], list(range(len(t["mjd"])))))["rows"]
        for s in field["stable_columns"]:
            for k, f in F.items():
                got = flag(t["flux"][:, s], t["err"][:, s], f)
                if got is None:
                    continue
                false[k][0] += got
                false[k][1] += 1
                for x in step if rows[s]["verdict"] != "refused" else ():
                    changed = np.where(late, t["flux"][:, s] * float(x), t["flux"][:, s])
                    step[x][k][0] += flag(changed, t["err"][:, s], f)
                    step[x][k][1] += 1
    out["sets"][name] = {"false_change": {k: wilson(*v) for k, v in false.items()}, "step_recovery": {x: {k: wilson(*v) for k, v in d.items()} for x, d in step.items()},
                         "pairwise_false_change": {k: ev["false_change"].get(f"{k}_rate") for k in F},
                         "pairwise_step_recovery": {x: {k: ev["injection_recovery_simulated"][x][k] for k in F} for x in step}}
rng = np.random.default_rng(20261228)
noise = sum(flag(100 + rng.normal(0, 1, 12), np.ones(12), 0.0) for _ in range(100000))
out["noise_only_simulated"] = wilson(int(noise), 100000)
(HERE / "result.json").write_text(json.dumps(out, indent=1) + "\n")
print(json.dumps(out))
