"""Item 6 of the experiment plan (docs/EXPERIMENTS_DATA.md): the method-v2 calibration validation on 2 deep-field positions.
select  -> choose the positions from the 6 deep-field listing positions by a rule fixed here (Gaia stars RP 11-16, repository distance); writes deep_calibration_fields.json
measure -> download (cap 3 GB / 3 h) and measure the flux tables with the frozen calibration code
validate-> frozen v2.1 + statistical + floors (the calibration script's own validate, with paths redirected), same-visit null test, source confusion, comparison table
The frozen scripts (ensemble_v2.py, method_v2_calibrate.py) are imported unchanged."""
from __future__ import annotations
import json, math, shutil, sys, tempfile, time
from datetime import UTC, datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import method_v2_calibrate as mc
import deep_field_coverage as dc
import run_benchmark as rb
import run_blind_test as bt
from hipparchus import archive

ROOT = mc.ROOT
OUT = ROOT / "submission" / "experiments" / "deep_field"
FIELDS = OUT / "deep_calibration_fields.json"
CACHE = archive.DATA_DIR / "cache" / "method_v2_deep"
EPOCH_CAP = 250          # exposures per position (of ~280-350 on the best detector); 2 x 250 x 4 MB = 2.0 GB, under the 3 GB cap
MAX_BYTES = 3.0e9
MAX_SECONDS = 3 * 3600
MIN_GAIA = 55


def select():
    if FIELDS.exists():
        sys.exit("deep_calibration_fields.json exists: positions are fixed once chosen")
    OUT.mkdir(parents=True, exist_ok=True)
    cov = {r["name"]: r for r in json.loads((ROOT / "submission" / "experiments" / "coverage_check.json").read_text())["rows"]}
    cand = []
    for name, ra, dec in dc.DEEP:
        r = cov[name]
        n = mc.gaia_count(ra, dec)
        cand.append({"name": name, "ra": ra, "dec": dec, "gaia_stars_rp11_16": n, "n_best_detector": r["n_exposures_largest_detector"],
                     "detector": max(r["per_detector"], key=r["per_detector"].get), "near_repository_position": r["within_1deg_of_repository_position"]})
    ok = [c for c in cand if c["gaia_stars_rp11_16"] >= MIN_GAIA and not c["near_repository_position"]]
    chosen = []
    for field in ("NEP", "SEP"):
        pool = sorted([c for c in ok if c["name"].startswith(field)], key=lambda c: (-c["gaia_stars_rp11_16"], -c["n_best_detector"]))
        if pool:
            chosen.append(pool[0])
    FIELDS.write_text(json.dumps({"title": "Deep-field calibration positions (development data, NOT blind)", "chosen_utc": mc.now(),
        "rule": f"from the 6 deep-field listing positions: at least {MIN_GAIA} non-variable Gaia DR3 stars with RP 11-16 in the 0.10 degree cutout, none within 1 degree of a repository position; "
                "one NEP and one SEP position, the one with most Gaia stars (ties: more exposures); chosen before any cutout was downloaded",
        "cutout_deg": mc.SIZE_DEG, "epoch_cap": EPOCH_CAP, "caps": {"bytes": MAX_BYTES, "seconds": MAX_SECONDS}, "candidates": cand, "fields": chosen}, indent=1))
    print(json.dumps(chosen, indent=1))


def measure():
    import numpy as np
    spec = json.loads(FIELDS.read_text())
    add = OUT / "selection_addendum.json"
    if add.exists():
        spec["fields"] = spec["fields"] + [json.loads(add.read_text())["field"]]
    mc.CACHE = CACHE
    mc.EPOCH_CAP = EPOCH_CAP
    (OUT / "tables").mkdir(parents=True, exist_ok=True)
    t_start = time.time()
    for k, field in enumerate(spec["fields"]):
        path = OUT / "tables" / f"field_{k}.npz"
        if path.exists():
            continue
        t0 = time.time()
        t = mc._star_table(field)
        if not t["ok"]:
            print(k, "skipped:", t["reason"]); continue
        np.savez(path, **{k2: v for k2, v in t.items() if k2 not in ("ok", "obs_ids")}, obs_ids=np.array(t["obs_ids"]))
        used = sum(p.stat().st_size for p in (CACHE / "cutouts").glob("*.fits"))
        print(f"field {k}: {t['flux'].shape[0]} epochs x {t['flux'].shape[1]} stars, {used / 1e9:.2f} GB, {time.time() - t0:.0f} s", flush=True)
        if used > MAX_BYTES or time.time() - t_start > MAX_SECONDS:
            print("cap reached; stopping"); break


if __name__ == "__main__":
    cmd = sys.argv[1]
    {"select": select, "measure": measure}[cmd]()
