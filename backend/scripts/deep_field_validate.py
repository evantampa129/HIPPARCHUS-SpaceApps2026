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


# Pick the NEP and SEP positions by the fixed rule and write them to the fields file; refuses to run twice.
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


# Download the cutouts and write one flux table per chosen position, stopping at the byte or time cap.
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


# Command line: select, measure or validate; validate itself is run by the guard at the end of the file.
if __name__ == "__main__":
    cmd = sys.argv[1]
    {"select": select, "measure": measure, "validate": lambda: None}[cmd]()


def validate():
    """The calibration script's own validate (frozen v2.1, statistical, floors, injection-recovery) on the deep-field tables, with paths redirected so that
    submission/evidence/method_v2_validation.json is not touched; then the extra items of the plan (visits, same-visit null, source confusion, comparison table)."""
    import numpy as np
    import dr4_relabel as d4
    from hipparchus import ensemble_v2 as ev
    d4.sysrem_off()
    spec = json.loads(FIELDS.read_text())
    add = OUT / "selection_addendum.json"
    fields = spec["fields"] + ([json.loads(add.read_text())["field"]] if add.exists() else [])
    # Scratch folder layout so the calibration script writes there and leaves the repository's validation file alone.
    tmp = Path(tempfile.mkdtemp())
    (tmp / "backend").symlink_to(ROOT / "backend")
    (tmp / "submission" / "evidence").mkdir(parents=True)
    ftmp = tmp / "fields.json"
    ftmp.write_text(json.dumps({"fields": fields}))
    mc.ROOT, mc.FIELDS, mc.CACHE = tmp, ftmp, OUT
    mc.cmd_validate()
    res = json.loads((tmp / "submission" / "evidence" / "method_v2_validation.json").read_text())
    res["title"] = "Ensemble v2.1 on two deep-field calibration positions: false-change rate and injection-recovery (calibration data, NOT blind)"
    res["calibration_fields"] = "submission/experiments/deep_field/deep_calibration_fields.json + selection_addendum.json"
    res["sysrem"] = "switched off for these runs (frozen v2.1 has a shape defect in its SysRem branch, reached only with 10 or more epochs and 20 or more stars; the frozen file is not edited)"
    # Extra checks from the plan: visits, same-visit pairs and close Gaia neighbours for each position.
    extra = []
    for k, f in enumerate(fields):
        t = np.load(OUT / "tables" / f"field_{k}.npz")
        mjd = np.sort(t["mjd"])
        visits = int(1 + sum(b - a > 1.0 for a, b in zip(mjd, mjd[1:])))
        same_visit = [(i, j) for i in range(len(mjd)) for j in range(i + 1, len(mjd)) if mjd[j] - mjd[i] <= 0.5]
        rows = d4.dr4_rows(f["ra"], f["dec"], mc.SIZE_DEG * 0.9)
        pos = [(float(r["ra"]), float(r["dec"]), bt.f(r["phot_rp_mean_mag"], 99.0)) for r in rows]
        # Count measured stars that have another Gaia source within 2 pixels.
        conf = 0
        for a, d in t["sky"]:
            dist = sorted(bt.sep_deg(a, d, p[0], p[1]) * 3600 for p in pos if p[2] < 18.0)
            conf += int(len(dist) >= 2 and dist[0] <= 3.0 and dist[1] <= 2 * 6.15)     # nearest = the star itself; the next one within 2 pixels is a neighbour
        extra.append({"position": f["name"], "n_epochs_same_wavelength_group": int(len(mjd)), "n_independent_visits_in_group": visits,
                      "mjd_span_days": round(float(mjd[-1] - mjd[0]), 1), "pairs_within_0.5_day": len(same_visit),
                      "same_visit_null_test": ("not possible: the group has no two epochs from one visit (a visit's exposures sit at different wavelengths)" if not same_visit else "possible"),
                      "stars_measured": int(t["flux"].shape[1]), "stars_with_a_gaia_neighbour_within_2_pixels_rp_lt_18": conf,
                      "neighbour_note": "the star detector itself keeps only stars at least 4 pixels apart, so closer pairs are not measured at all; this counts measured stars that have a Gaia source (RP < 18) within 2 pixels"})
    res["deep_field_extras"] = extra
    res["generated_utc"] = mc.now()
    (ROOT / "submission" / "evidence" / "deep_field_validation.json").write_text(json.dumps(res, indent=1))
    shutil.rmtree(tmp)
    print(json.dumps({"false_change": res["false_change"]}, indent=1)[:1500]); print(json.dumps(extra, indent=1))


# Run validate here because it is defined after the command dispatcher above.
if __name__ == "__main__" and sys.argv[1] == "validate":
    validate()
