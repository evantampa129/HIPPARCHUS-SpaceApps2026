"""Write submission/evidence/floor_pair_table.json: the eight published RW Aur pairs with sigma at no floor, the central floor and the conservative floor (EXPERIMENTAL).

    python scripts/make_floor_pair_table.py [--write]

Offline. Reads submission/evidence/rw_aur_spherex-d1.json and calibration_floor.json; the 5 sigma rule is unchanged."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from hipparchus import calibration_floor as cf  # noqa: E402

RULE = 5.0


# Combine the RW Aur run and the calibration floor into the per-pair table with and without the floor.
def build() -> dict:
    run = json.loads((cf.EVIDENCE / "rw_aur_spherex-d1.json").read_text())
    fl = json.loads((cf.EVIDENCE / cf.FLOOR_FILE).read_text())
    central, cons = fl["floor"], fl["upper_95"]
    pairs = []
    for c in run["comparisons"]:
        fa = c["flux_a"]["flux"]
        s = {k: cf.significance_with_floor(c["flux_ratio"], c["delta_flux_err"], fa, f) for k, f in (("stat", 0.0), ("central", central), ("conservative", cons))}
        pairs.append({"a": c["a"], "b": c["b"], "ratio": c["flux_ratio"], **{f"sigma_{k}": round(v, 2) for k, v in s.items()}})
    count = {k: sum(abs(p[f"sigma_{k}"]) >= RULE for p in pairs) for k in ("stat", "central", "conservative")}
    return {"label": "EXPERIMENTAL", "rule_sigma": RULE, "floor_central": central, "floor_conservative": cons, "n_control_ratios": fl["n_ratios"],
            "n_pairs": len(pairs), "n_at_or_above_rule": count, "pairs": pairs,
            "note": "The floor rests on N=6 control ratios, all from RW Aur, and is poorly constrained. The 5 sigma rule and the stored evidence are unchanged."}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--write", action="store_true")
    text = json.dumps(build(), indent=1) + "\n"
    if ap.parse_args().write:
        (cf.EVIDENCE / "floor_pair_table.json").write_text(text)
    else:
        print(text)
