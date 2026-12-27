"""One command: regenerate the headline numbers from the repository and the stored cutouts, and diff them against headline_expected.json.

    cd backend && python scripts/reproduce_headline.py            # or, from the repository root: ./reproduce.sh
    python scripts/reproduce_headline.py --cache DIR              # cutouts elsewhere (default data/cache); nothing is ever downloaded

What it does. It runs the real pipeline again (hipparchus.pipeline.analyze) on the three preset stars from the stored cutouts, with the archive
switched off (HIPPARCHUS_OFFLINE=1), builds the 8-pair floor table from that fresh RW Aur run and the stored calibration floor, evaluates every
claim of hipparchus/claims.py that depends on those four files, and compares the printed value with the one in
scripts/headline_expected.json (the versioned expected values). One line per number: PASS or FAIL. Claims that need another script (validation, injection tests, ASAS-SN, Kleopatra, the
benchmark) are listed as NOT RECOMPUTED here with the script that regenerates them; they are never counted as passes.
Exit code 0 only if every recomputed number matches. Passing is engineering verification of the stored pipeline, not independent acceptance.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

# Stored-only: no archive query, and the tracked listings in data/manifests are used, so a fresh checkout works. Set before hipparchus is imported.
os.environ["HIPPARCHUS_OFFLINE"] = "1"
os.environ["HIPPARCHUS_PUBLIC"] = "1"

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
EXPECTED = ROOT / "backend" / "scripts" / "headline_expected.json"

FRESH = {"rw_aur_spherex-d1.json", "barnard_spherex-d6.json", "wise0855_spherex-d6.json", "floor_pair_table.json"}
HOW = {"validation.json": "scripts/reproduce_validation.py", "robustness.json": "scripts/reproduce_robustness.py", "robustness_current_floor.json": "scripts/reproduce_robustness.py --current-floor", "motion_check.json": "scripts/reproduce_motion.py",
       "wise0855_position_check.json": "scripts/reproduce_evidence.py (position check)", "refused_pairs.csv": "scripts/reproduce_evidence.py",
       "external_check_rw_aur.json": "scripts/make_external_check.py (network)", "injection_completeness.json": "scripts/reproduce_native_injections.py",
       "calibration_followup_result.json": "follow-up scripts"}


def shown_table(path: Path | None = None) -> dict[str, str]:
    """claim id -> the expected printed value, from scripts/headline_expected.json."""
    return json.loads((path or EXPECTED).read_text())["shown"]


# Stop before the slow part, with the fix, when there is no cutout at all to run on.
def require_cutouts(cache: Path | None) -> None:
    where = Path(cache or os.environ.get("HIPPARCHUS_CACHE_DIR") or ROOT / "data" / "cache")
    if not any(where.rglob("*.fits")):
        sys.exit(f"FAIL: no cutouts in {where}. Fetch them first, from the project root: "
                 "python backend/scripts/fetch_cutouts.py deploy/cutouts_manifest.json data/cache")


# Recompute the headline evidence from the cache, returning it with its timing.
def fresh_evidence(cache: Path | None) -> tuple[dict, float]:
    if cache is not None:
        os.environ["HIPPARCHUS_CACHE_DIR"] = str(cache)
    from hipparchus import calibration_floor as cf
    from hipparchus.api import TARGETS, _config, _public
    from hipparchus.pipeline import analyze
    out, t0 = {}, time.time()
    for t in TARGETS:
        r = analyze(t["ra"], t["dec"], t["detector"])
        r["target"], r["config"] = t, _config()
        out[f"{t['id']}_{t['detector'].lower()}.json"] = json.loads(json.dumps(_public(r)))
        n = out[f"{t['id']}_{t['detector'].lower()}.json"]["n_epochs"]
        print(f"  re-ran {t['name']}: {n} epochs", flush=True)
        if n == 0:
            sys.exit(f"FAIL: no epochs for {t['name']}: the stored listing or the cutouts in data/cache are missing (from the project root run python backend/scripts/fetch_cutouts.py deploy/cutouts_manifest.json data/cache).")
    run = out["rw_aur_spherex-d1.json"]
    fl = json.loads((cf.EVIDENCE / cf.FLOOR_FILE).read_text())
    pairs = [{k: round(cf.significance_with_floor(c["flux_ratio"], c["delta_flux_err"], c["flux_a"]["flux"], f), 2) for k, f in
              (("stat", 0.0), ("central", fl["floor"]), ("conservative", fl["upper_95"]))} for c in run["comparisons"]]
    out["floor_pair_table.json"] = {"floor_central": fl["floor"], "floor_conservative": fl["upper_95"], "n_control_ratios": fl["n_ratios"], "n_pairs": len(pairs),
                                    "n_at_or_above_rule": {k: sum(abs(p[k]) >= 5.0 for p in pairs) for k in ("stat", "central", "conservative")}}
    return out, time.time() - t0


# Compare the recomputed headline numbers with the published ones and report any difference.
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, default=None)
    ap.add_argument("--expected", type=Path, default=None, help="compare with this file instead of scripts/headline_expected.json (used by the test)")
    args = ap.parse_args()
    require_cutouts(args.cache)
    start = time.time()
    from hipparchus import claims
    from hipparchus import calibration_floor as cf
    shown = shown_table(args.expected)
    print("HIPPARCHUS headline reproduction (offline, stored cutouts)")
    ev, secs = fresh_evidence(args.cache)
    print(f"pipeline re-run: {secs:.0f} s\n")
    real_load = claims._load
    results, skipped = [], []
    for cid, _status, fname, get, fmt, *_ in claims.SPEC:
        if fname not in FRESH:
            skipped.append((cid, HOW.get(fname, "no script recorded")))
            continue
        # claims.py reads the evidence by file name; hand it the fresh in-memory run instead of the stored one
        claims._load = lambda n, _ev=ev, _real=real_load: _ev[n] if n in _ev else _real(n)
        try:
            got = fmt(get(claims._load(fname)))
        finally:
            claims._load = real_load
        want = shown.get(cid)
        results.append((cid, want, got, want == got))
    w = max(len(r[0]) for r in results)
    for cid, want, got, ok in results:
        print(f"{'PASS' if ok else 'FAIL'}  {cid:<{w}}  expected: {want!s:<10}  regenerated: {got}")
    print("\nNOT RECOMPUTED by this command (other scripts): " + str(len(skipped)))
    for cid, how in skipped:
        print(f"  --    {cid:<{w}}  {how}")
    npass = sum(r[3] for r in results)
    print(f"\n{npass} of {len(results)} recomputed numbers match the expected values. Total run time {time.time() - start:.0f} s.")
    return 0 if npass == len(results) and results else 1


if __name__ == "__main__":
    sys.exit(main())
