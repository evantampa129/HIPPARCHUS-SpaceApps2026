"""Write submission/evidence/calibration_floor.json: the calibration floor measured from the control-star ratios of the stored comparisons (EXPERIMENTAL).

    python scripts/make_calibration_floor.py [--write]

Offline: it reads only submission/evidence/<target>_spherex-d<n>.json. Method and formula: hipparchus/calibration_floor.py.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

# Repository root; the package is put on the import path from here.
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from hipparchus import calibration_floor as cf  # noqa: E402


# Collect the control-star ratios of every stored run and estimate the calibration floor from them.
def build() -> dict:
    rows, sources = [], {}
    for name in cf.STORED_RUNS:
        raw = (cf.EVIDENCE / name).read_bytes()
        d = json.loads(raw)
        got = cf.control_rows(d["comparisons"])
        sources[name] = {"sha256": hashlib.sha256(raw).hexdigest(), "n_comparisons": len(d["comparisons"]), "n_control_ratios": len(got)}
        rows += [{"target": name.split("_spherex")[0], **r} for r in got]
    est = cf.estimate(rows)
    epochs = sorted({r["a"] for r in rows} | {r["b"] for r in rows})
    return {
        "label": "EXPERIMENTAL: a calibration floor measured from the control stars of the stored comparisons. It is reported beside the statistical significance and replaces nothing; the frozen thresholds and the frozen evidence files are unchanged.",
        "method": ("For each stored comparison with a control star: d = ratio - 1 and sigma = |d / significance| (the statistical error of the ratio, recovered from the stored values). "
                   "Model d ~ Normal(0, sigma^2 + f^2); f is the maximum-likelihood value on a grid of 0.0001 from 0 to 0.5. Interval: profile likelihood, 68 % two-sided where -2 ln L "
                   "rises by 1 and a one-sided 95 % upper limit where it rises by 2.71. With the floor, S_f = (R - 1) / sqrt(sigma_R^2 + (f R)^2)."),
        "floor": est["floor"], "interval_68": est.get("interval_68"), "upper_95": est.get("upper_95"), "n_ratios": est["n_ratios"],
        "n_distinct_epochs": len(epochs), "targets_with_control_stars": sorted({r["target"] for r in rows}),
        "caveats": ["The comparisons share epochs, so the ratios are not independent and the interval is optimistic.",
                    "Only RW Aur has control stars in the stored evidence; the floor is a measurement on that field and is not shown to hold for others.",
                    "With six ratios and statistical errors of about 9 to 10 percent for five of them, the floor is poorly constrained: the data allow anything from 0 to the upper limit."],
        "ratios": rows,
        "sources": sources,
    }


# Print the floor file, or write it next to the evidence when --write is given.
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    out = build()
    text = json.dumps(out, indent=1) + "\n"
    if ap.parse_args().write:
        (cf.EVIDENCE / cf.FLOOR_FILE).write_text(text)
    else:
        print(text)
