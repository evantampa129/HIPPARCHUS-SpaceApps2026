"""R3 step 1 (docs/DENSE_CADENCE_PLAN.md): which validity rule refuses each RW Aur pair that is 10 days apart or less? (OFFLINE, diagnostic only; EXPERIMENTAL)

    python scripts/make_short_gap_refusals.py [--write]

No rule is changed. The reason codes of the 66 pairs of usable epochs are taken two ways: from the stored refused_pairs.csv, and by running the unchanged
compare.compatibility() on the cached cutouts. The question and the success criterion were fixed in the plan before this was run."""
import argparse
import csv
import itertools
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from hipparchus import compare, cutouts, quality  # noqa: E402

EVID = ROOT / "submission" / "evidence"
MAX_GAP_DAYS = 10.0


# Find the epoch pairs that were refused for a short gap and measure what the data would have shown.
def build() -> dict:
    run = json.loads((EVID / "rw_aur_spherex-d1.json").read_text())
    ra, dec = run["ra"], run["dec"]
    ep = {e["obs_id"]: e for e in run["epochs"] if e["usable"]}
    pairs = [(a, b) for a, b in itertools.combinations(sorted(ep, key=lambda k: ep[k]["mjd"]), 2) if abs(ep[a]["mjd"] - ep[b]["mjd"]) <= MAX_GAP_DAYS]
    valid = {(c["a"], c["b"]) for c in run["comparisons"]}
    stored = {}
    for r in csv.DictReader((EVID / "refused_pairs.csv").open()):
        if r["target"] == "rw_aur":
            stored[frozenset((r["obs_id_a"], r["obs_id_b"]))] = r
    loaded = {}

    # Load one epoch's cutout from the offline cache, once.
    def load(o):
        if o not in loaded:
            c = cutouts.fetch(ep[o]["provenance"]["obs"]["access_url"], ra, dec, offline=True)
            loaded[o] = quality.load(c["path"], o, ra, dec, None)
        return loaded[o]

    rows = []
    for a, b in pairs:
        v = compare.compatibility(load(a), load(b))
        key = frozenset((a, b))
        csv_codes = sorted(stored[key]["reason_codes"].split(";")) if key in stored else []
        codes = sorted(v.codes)
        kind = "valid" if (a, b) in valid or (b, a) in valid else ("null_test" if v.kind == "null_test" else "refused" if codes else "valid")
        ratio = None
        if "wavelength_mismatch" in codes and key in stored:
            r = stored[key]; ratio = float(r["dlambda_um"]) / float(r["dlambda_limit_um"])
        rows.append({"a": a, "b": b, "gap_days": round(abs(ep[a]["mjd"] - ep[b]["mjd"]), 3), "codes_rule": codes, "codes_stored": csv_codes, "agree": codes == csv_codes, "kind": kind, "dlambda_over_limit": None if ratio is None else round(ratio, 2)})
    per_set = Counter(";".join(r["codes_rule"]) or "(none)" for r in rows)
    per_code = Counter(c for r in rows for c in r["codes_rule"])
    only = Counter(r["codes_rule"][0] for r in rows if len(r["codes_rule"]) == 1)
    ratios = [r["dlambda_over_limit"] for r in rows if r["dlambda_over_limit"] is not None]
    ok = len(rows) == 66 and all(r["agree"] for r in rows)
    return {"label": "EXPERIMENTAL", "plan": "docs/DENSE_CADENCE_PLAN.md", "step": "1: reasons for the short-gap pairs", "max_gap_days": MAX_GAP_DAYS, "no_download": True, "rules_changed": False,
            "n_pairs": len(rows), "n_refused": sum(r["kind"] == "refused" for r in rows), "n_valid_or_null": sum(r["kind"] != "refused" for r in rows),
            "per_exact_code_set": dict(per_set), "per_code_any": dict(per_code), "per_code_only": dict(only),
            "wavelength_shift_over_limit": {"n": len(ratios), "median": statistics.median(ratios) if ratios else None, "min": min(ratios) if ratios else None, "max": max(ratios) if ratios else None},
            "two_ways_agree_for_all": all(r["agree"] for r in rows), "criterion_met": ok,
            "pairs": rows}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    out = build()
    if a.write:
        (EVID / "short_gap_refusals.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "pairs"}, indent=1))
