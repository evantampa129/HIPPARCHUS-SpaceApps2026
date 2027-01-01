"""Paired evaluation of mover_search.search (v1, shipped) and mover_stack.search (v2) on the same SYNTHETIC trials.

Usage: evaluate.py dev|validation OUT.json [--trials N] [--perm N] [--noise N] [--procs N]
"""
import argparse, dataclasses, json, math, sys, time, warnings, zlib
from multiprocessing import Pool
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "mover_injection"))
import run_injection as R
from hipparchus import motion as M, mover_search as MS, mover_stack as V2, quality

warnings.simplefilter("ignore")
SEQ = []
OPT = {}
SEED = R.SEED

def make_sequence(name, items, ra, dec):
    """items: [(path, obs_id)]. Returns v1 epochs and v2 frames in the same (time) order."""
    ep = [quality.load(str(p), o, ra, dec) for p, o in items]
    fr = [V2.load(str(p), o) for p, o in items]
    order = np.argsort([e.mjd for e in ep], kind="stable")
    ep, fr = [ep[i] for i in order], [fr[i] for i in order]
    use = [e for e in ep if e.usable]
    old_ok = len(use) >= 3 and len(np.unique(M.visits([e.mjd for e in use]))) >= 3
    return {"name": name, "ep": ep, "fr": fr, "old_ok": old_ok, "frames": len(ep), "usable_v1": len(use),
            "visits_all": int(len(np.unique(M.visits([e.mjd for e in ep])))), "span_h": (ep[-1].mjd - ep[0].mjd) * 24,
            "mjd": ep[0].mjd, "field": [ra, dec]}

def dev_sequences():
    import re
    from collections import defaultdict
    from urllib.parse import unquote
    man = json.loads((R.REPO / "deploy/cutouts_manifest.json").read_text())
    by = defaultdict(list)
    for f, m in sorted(man["files"].items()):
        path = R.CACHE / f
        if not path.exists():
            continue
        c = re.search(r"center=([-\d.]+),([-\d.]+)&size=", unquote(m["url"]))
        ra, dec = float(c.group(1)), float(c.group(2))
        obs = re.search(r"level2_(\w+?)_spx", m["url"]).group(1)
        e = quality.load(str(path), obs, ra, dec)
        by[(ra, dec)].append((e.mjd, path, obs))
    out = []
    for (ra, dec), rows in sorted(by.items()):
        rows.sort()
        groups = [[rows[0]]]
        for r in rows[1:]:
            if r[0] - groups[-1][-1][0] > 2.0:
                groups.append([])
            groups[-1].append(r)
        for g in groups:
            if len(np.unique(M.visits([r[0] for r in g]))) >= 3:
                out.append(make_sequence(f"{ra:.2f}_{dec:.2f}_{g[0][0]:.1f}", [(p, o) for _, p, o in g], ra, dec))
    return out

def validation_sequences():
    man = json.loads((HERE / "validation_manifest.json").read_text())
    return [make_sequence(s["name"], [(HERE / "cache" / f["file"], f["obs_id"]) for f in s["files"]], s["ra"], s["dec"])
            for s in man["sequences"]]

def full_positions(pos, frames, ra0, dec0):
    """Positions in every frame of the linear mover that R.draw() placed on a subset of them."""
    ids = [f.obs_id for f in frames if f.obs_id in pos]
    t = np.array([f.mjd for f in frames if f.obs_id in pos])
    xi, eta = M.to_plane([pos[i][2] for i in ids], [pos[i][3] for i in ids], ra0, dec0)
    t0 = t.mean()
    cx, ce = np.polyfit((t - t0) * 24, xi, 1), np.polyfit((t - t0) * 24, eta, 1)
    out = {}
    for f in frames:
        h = (f.mjd - t0) * 24
        a, b = np.polyval(cx, h), np.polyval(ce, h)
        if np.hypot(a, b) > 600:
            continue
        ra, dec = M.from_plane(a, b, ra0, dec0)
        x, y = (float(q) for q in f.wcs.celestial.world_to_pixel_values(ra, dec))
        out[f.obs_id] = (x, y, float(ra), float(dec))
    return out

def inject(seq, pos, snr):
    """Same image change for both finders. Returns (v1 clean, v1 with OUTLIER flags on the mover, v2)."""
    clean, flagged, v2 = [], [], []
    for e, f in zip(seq["ep"], seq["fr"]):
        add = None
        if e.obs_id in pos:
            x, y, ra, dec = pos[e.obs_id]
            ny, nx = e.image.shape
            if -6 <= x <= nx + 5 and -6 <= y <= ny + 5:
                fwhm = e.psf_fwhm_arcsec if np.isfinite(e.psf_fwhm_arcsec) else 9.0
                amp = M.amplitude_for_snr(e.variance, e.bad, e.wcs, x, y, snr, fwhm)
                if not math.isfinite(amp):
                    amp = M.amplitude_for_snr(f.variance, f.bad, f.wcs, x, y, snr, fwhm)
                if math.isfinite(amp):
                    add = M.inject_point_source(np.zeros_like(e.image), e.wcs, ra, dec, amp, fwhm)
        if add is None:
            clean.append(e); flagged.append(e); v2.append(f); continue
        clean.append(dataclasses.replace(e, image=e.image + add))
        v2.append(dataclasses.replace(f, image=f.image + add))
        # The archive flags a bright mover as OUTLIER: mark pixels where the added signal is at least 3 sigma.
        hit = add >= 3 * np.sqrt(np.where(e.variance > 0, e.variance, np.inf))
        ny, nx = e.image.shape
        yy, xx = np.mgrid[0:ny, 0:nx]
        issues = list(e.issues)
        if np.any(hit & ((xx - e.x) ** 2 + (yy - e.y) ** 2 <= quality.APERTURE_PX ** 2)):
            issues.append(quality.Issue("flagged_pixels", "reject", "simulated OUTLIER on the target"))
        flagged.append(dataclasses.replace(e, image=e.image + add, bad=e.bad | hit, issues=issues))
    return clean, flagged, v2

def run_v2(frames):
    return V2.search(frames, **OPT.get("v2_kwargs", {}))["tracks"]

def score(tracks, eps, pos, vis, base, scale):
    hit = [R.recovered(t, eps, pos, vis) for t in tracks]
    R.MATCH = 6.0
    strict = any(R.recovered(t, eps, pos, vis) for t in tracks)
    R.MATCH = 12.0
    return {"rec": any(hit), "rec6": strict, "n": len(tracks),
            "spur": sum(1 for t, h in zip(tracks, hit) if not h and not any(R.same_track(t, b, scale) for b in base))}

def job_injection(args):
    s, i, j, mode = args           # mode "old": v1 usable frames define eligibility; "new": all frames do
    seq = SEQ[s]
    frames = seq["fr"]
    vis = M.visits([f.mjd for f in frames])
    use_ids = {e.obs_id for e in seq["ep"] if e.usable}
    draw_on = [e for e in seq["ep"] if e.usable] if mode == "old" else frames
    dvis = M.visits([e.mjd for e in draw_on])
    scale = M.pixel_scale_arcsec(frames[0].wcs)
    key = zlib.crc32(seq["name"].encode())
    rng = np.random.default_rng([SEED, 1, s, i, j] if mode == "old" else [SEED, 11, key, i, j])
    ra0, dec0 = R.plane_ref(draw_on)
    rows = []
    for n in range(OPT["trials"]):
        pos, v, _ = R.draw(draw_on, dvis, *R.BINS[j], rng)
        row = {"seq": s, "mode": mode, "snr": R.SNRS[i], "bin": j, "trial": n, "eligible": pos is not None}
        if pos is not None:
            pos = full_positions(pos, frames, ra0, dec0)
            clean, flagged, v2 = inject(seq, pos, R.SNRS[i])
            row["speed"] = v
            row["v1"] = score(MS.search(clean)["tracks"], frames, pos, vis, seq["base"]["v1"], scale)
            row["v1flag"] = score(MS.search(flagged)["tracks"], frames, pos, vis, seq["base"]["v1"], scale)
            tr = run_v2(v2)
            row["v2"] = score(tr, frames, pos, vis, seq["base"]["v2"], scale)
            row["v2_tracks"] = [[t["snr"], t["loo_snr"], bool(R.recovered(t, frames, pos, vis))] for t in tr]
            if mode == "old":
                sub = [f for f in v2 if f.obs_id in use_ids]
                row["v2use"] = score(run_v2(sub), frames, pos, vis, seq["base"]["v2use"], scale)
        rows.append(row)
    return rows

def one_null(seq, ep, fr):
    use_ids = {e.obs_id for e in seq["ep"] if e.usable}
    tr = run_v2(fr)
    row = {"v1": len(MS.search(ep)["tracks"]), "v2": len(tr), "v2_tracks": [[t["snr"], t["loo_snr"]] for t in tr]}
    if seq["old_ok"]:
        row["v2use"] = len(run_v2([f for f in fr if f.obs_id in use_ids]))
    return row

def job_null(args):
    s, arm, chunk, n = args
    seq = SEQ[s]
    rng = np.random.default_rng([SEED, arm, zlib.crc32(seq["name"].encode()), chunk])
    rows = []
    mjd = np.array([e.mjd for e in seq["ep"]])
    for _ in range(n):
        if arm == 2:   # time permutation
            t = rng.permutation(mjd)
            ep = [dataclasses.replace(e, mjd=float(x)) for e, x in zip(seq["ep"], t)]
            fr = [dataclasses.replace(f, mjd=float(x)) for f, x in zip(seq["fr"], t)]
        else:          # noise only
            ep, fr = [], []
            for e, f in zip(seq["ep"], seq["fr"]):
                sd = np.sqrt(np.where(np.isfinite(e.variance) & (e.variance > 0), e.variance, 0.0))
                img = rng.normal(0, 1, e.image.shape) * sd
                ep.append(dataclasses.replace(e, image=img)); fr.append(dataclasses.replace(f, image=img))
        rows.append({"seq": s, "arm": arm, **one_null(seq, ep, fr)})
    return rows

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("set", choices=["dev", "validation"]); ap.add_argument("out")
    ap.add_argument("--trials", type=int, default=15); ap.add_argument("--perm", type=int, default=100)
    ap.add_argument("--noise", type=int, default=50); ap.add_argument("--procs", type=int, default=3)
    ap.add_argument("--threshold", type=float); ap.add_argument("--loo", type=float); ap.add_argument("--model-error", type=float)
    a = ap.parse_args()
    OPT["trials"] = a.trials
    kw = {}
    if a.threshold is not None: kw["threshold"] = a.threshold
    if a.loo is not None: kw["loo_threshold"] = a.loo
    OPT["v2_kwargs"] = kw
    if a.model_error is not None:
        assert a.set == "dev"; V2.MODEL_ERROR = a.model_error
    if a.set == "validation":
        assert not kw
    t0 = time.time()
    SEQ.extend(dev_sequences() if a.set == "dev" else validation_sequences())
    for s, q in enumerate(SEQ):
        use = {e.obs_id for e in q["ep"] if e.usable}
        q["base"] = {"v1": MS.search(q["ep"])["tracks"], "v2": run_v2(q["fr"]), "v2use": run_v2([f for f in q["fr"] if f.obs_id in use])}
        print(s, q["name"], f"frames {q['frames']} v1-usable {q['usable_v1']} visits {q['visits_all']} span {q['span_h']:.1f} h old_ok {q['old_ok']} "
              f"baseline v1 {len(q['base']['v1'])} v2 {[(t['snr'], t['loo_snr'], t['speed_arcsec_per_hour']) for t in q['base']['v2']]}", flush=True)
    inj = [(s, i, j, m) for s in range(len(SEQ)) for i in range(5) for j in range(4) for m in ("old", "new")
           if a.trials and not (m == "old" and not SEQ[s]["old_ok"])]
    nulls = []
    for s in range(len(SEQ)):
        for arm, total in ((2, a.perm), (3, a.noise)):
            nulls += [(s, arm, c // 10, min(10, total - c)) for c in range(0, total, 10)]
    ck = open(a.out + ".checkpoint.jsonl", "w")
    def go(pool, name, func, jobs):
        got = []
        for n, chunk in enumerate(pool.imap_unordered(func, jobs)):
            got += chunk
            ck.write(json.dumps({"arm": name, "rows": chunk}) + "\n"); ck.flush()
            if n % 20 == 19: print(f"  {name} {n + 1}/{len(jobs)} {time.time() - t0:.0f} s", flush=True)
        return got
    with Pool(a.procs) as pool:
        nl = go(pool, "null", job_null, nulls)
        ij = go(pool, "injection", job_injection, inj)
    ij.sort(key=lambda r: (r["seq"], r["mode"], r["snr"], r["bin"], r["trial"]))
    Path(a.out).write_text(json.dumps({
        "sequences": [{k: v for k, v in q.items() if k not in ("ep", "fr", "base")} |
                      {"baseline": {k: [{x: t[x] for x in t if x not in ("frames", "match")} for t in v] for k, v in q["base"].items()}} for q in SEQ],
        "nulls": nl, "trials": ij, "runtime_s": round(time.time() - t0, 1)}))
    print("done", round(time.time() - t0, 1), "s")

if __name__ == "__main__":
    main()
