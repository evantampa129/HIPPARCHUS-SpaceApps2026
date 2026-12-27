"""Synthetic-mover injection into stored SPHEREx frames; runs hipparchus.mover_search.search unchanged. See PLAN.md. Injected sources are SYNTHETIC."""
import argparse
import dataclasses
import hashlib
import json
import math
import os
import re
import sys
import time
import warnings
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path
from urllib.parse import unquote

import numpy as np

from hipparchus import mover_search as MS
from hipparchus import motion as M
from hipparchus import quality

warnings.simplefilter("ignore")
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
CACHE = REPO / "data/cache"
SEED = 20261227
SNRS = (4, 6, 8, 12, 25)
BINS = ((1.5, 4), (4, 12), (12, 40), (40, 120))
TRIALS, N_PERM, N_NOISE = 15, 100, 50
MATCH = 12.0
SEQ = []  # filled before the pool forks


def load_sequences():
    man = json.loads((REPO / "deploy/cutouts_manifest.json").read_text())
    by = defaultdict(list)
    for f, m in sorted(man["files"].items()):
        path = CACHE / f
        if not path.exists():
            continue
        c = re.search(r"center=([-\d.]+),([-\d.]+)&size=", unquote(m["url"]))
        ra, dec = float(c.group(1)), float(c.group(2))
        assert hashlib.sha256(path.read_bytes()).hexdigest() == m["sha256"], f
        obs = re.search(r"level2_(\w+?)_spx", m["url"]).group(1)
        by[(ra, dec)].append(quality.load(str(path), obs, ra, dec))
    out, dropped = [], []
    for field, eps in sorted(by.items()):
        eps.sort(key=lambda e: e.mjd)
        groups = [[eps[0]]]
        for e in eps[1:]:
            if e.mjd - groups[-1][-1].mjd > 2.0:
                groups.append([])
            groups[-1].append(e)
        for g in groups:
            use = [e for e in g if e.usable]
            nv = len(np.unique(M.visits([e.mjd for e in use])))
            info = {"field": list(field), "mjd_start": g[0].mjd, "span_hours": (use[-1].mjd - use[0].mjd) * 24 if use else 0,
                    "frames": len(g), "usable_frames": len(use), "usable_visits": nv,
                    "has_known_mover": abs(field[0] - 201.40624) < 1e-3, "obs_ids": [e.obs_id for e in use]}
            if nv >= 3:
                assert len({e.obs_id for e in use}) == len(use)
                out.append((info, use))
            else:
                dropped.append(info)
    return out, dropped


def plane_ref(eps):
    e = eps[0]
    return tuple(float(v) for v in e.wcs.celestial.pixel_to_world_values((e.image.shape[1] - 1) / 2, (e.image.shape[0] - 1) / 2))


def draw(eps, vis, lo, hi, rng):
    """(truth positions {obs_id: (x, y)}, speed, attempts) for an eligible mover, or (None, None, 2000)."""
    ra0, dec0 = plane_ref(eps)
    for attempt in range(1, 2001):
        v = float(np.exp(rng.uniform(np.log(lo), np.log(hi))))
        pa = rng.uniform(0, 2 * np.pi)
        a = eps[rng.integers(len(eps))]
        ny, nx = a.image.shape
        ra, dec = a.wcs.celestial.pixel_to_world_values(rng.uniform(3, nx - 4), rng.uniform(3, ny - 4))
        x0, y0 = M.to_plane([float(ra)], [float(dec)], ra0, dec0)
        h = np.array([(e.mjd - a.mjd) * 24 for e in eps])
        px, py = x0[0] + v * np.cos(pa) * h, y0[0] + v * np.sin(pa) * h
        # Cheap rejection: a source over 300 arcsec from the plane centre cannot be inside a 3-arcmin frame.
        if len({int(q) for q in vis[np.hypot(px, py) <= 300]}) < 3:
            continue
        ras, decs = M.from_plane(px, py, ra0, dec0)
        pos, seen = {}, set()
        for k, e in enumerate(eps):
            # A plane position far outside the field can make the SIP inverse meaningless; screen on the sky first.
            if np.hypot(x0[0] + v * np.cos(pa) * h[k], y0[0] + v * np.sin(pa) * h[k]) > 600:
                continue
            x, y = (float(q) for q in e.wcs.celestial.world_to_pixel_values(ras[k], decs[k]))
            ny, nx = e.image.shape
            pos[e.obs_id] = (x, y, float(ras[k]), float(decs[k]))
            if 3 <= x <= nx - 4 and 3 <= y <= ny - 4:
                seen.add(int(vis[k]))
        if len(seen) >= 3:
            return pos, v, attempt
    return None, None, 2000


def inject(eps, pos, snr):
    out = []
    for e in eps:
        if e.obs_id not in pos:
            out.append(e)
            continue
        x, y, ra, dec = pos[e.obs_id]
        ny, nx = e.image.shape
        if not (-6 <= x <= nx + 5 and -6 <= y <= ny + 5):
            out.append(e)
            continue
        fwhm = e.psf_fwhm_arcsec if np.isfinite(e.psf_fwhm_arcsec) else 9.0
        amp = M.amplitude_for_snr(e.variance, e.bad, e.wcs, x, y, snr, fwhm)
        if not math.isfinite(amp):   # source footprint entirely flagged or off the image
            out.append(e)
            continue
        out.append(dataclasses.replace(e, image=M.inject_point_source(e.image, e.wcs, ra, dec, amp, fwhm)))
    return out


def recovered(tr, eps, pos, vis):
    seps, good = [], set()
    for k, e in enumerate(eps):
        f = tr["frames"].get(e.obs_id)
        if not f or not f["detected"] or e.obs_id not in pos:
            continue
        s = math.hypot(f["x"] - pos[e.obs_id][0], f["y"] - pos[e.obs_id][1]) * M.pixel_scale_arcsec(e.wcs)
        seps.append(s)
        if s <= MATCH:
            good.add(int(vis[k]))
    return bool(seps) and float(np.median(seps)) <= MATCH and len(good) >= 3


def same_track(a, b, scale):
    d = [math.hypot(f["x"] - b["frames"][o]["x"], f["y"] - b["frames"][o]["y"]) * scale
         for o, f in a["frames"].items() if f["detected"] and o in b["frames"] and b["frames"][o]["detected"]]
    return len(d) >= 2 and float(np.median(d)) <= MATCH


def job_injection(args):
    s, i, j = args
    info, eps = SEQ[s]
    vis = M.visits([e.mjd for e in eps])
    base = info["baseline_tracks"]
    scale = M.pixel_scale_arcsec(eps[0].wcs)
    rng = np.random.default_rng([SEED, 1, s, i, j])
    rows = []
    for n in range(TRIALS):
        pos, v, attempts = draw(eps, vis, *BINS[j], rng)
        row = {"seq": s, "snr": SNRS[i], "bin": j, "trial": n, "draws": attempts, "eligible": pos is not None}
        if pos is not None:
            res = MS.search(inject(eps, pos, SNRS[i]))
            tr = res["tracks"]
            hit = [recovered(t, eps, pos, vis) for t in tr]
            row.update(speed=v, recovered=any(hit), n_tracks=len(tr),
                       spurious=sum(1 for t, h in zip(tr, hit) if not h and not any(same_track(t, b, scale) for b in base)))
        rows.append(row)
    return rows


def job_perm(s):
    info, eps = SEQ[s]
    rng = np.random.default_rng([SEED, 2, s, 0, 0])
    mjd = np.array([e.mjd for e in eps])
    return [{"seq": s, "n_tracks": len(MS.search([dataclasses.replace(e, mjd=float(t)) for e, t in zip(eps, rng.permutation(mjd))])["tracks"])}
            for _ in range(N_PERM)]


def job_noise(s):
    info, eps = SEQ[s]
    rng = np.random.default_rng([SEED, 3, s, 0, 0])
    rows = []
    for _ in range(N_NOISE):
        fake = []
        for e in eps:
            sd = np.sqrt(np.where(np.isfinite(e.variance) & (e.variance > 0), e.variance, 0.0))
            fake.append(dataclasses.replace(e, image=rng.normal(0, 1, e.image.shape) * sd))
        r = MS.search(fake)
        rows.append({"seq": s, "n_tracks": len(r["tracks"]), "n_detections": r.get("n_detections")})
    return rows


def wilson(k, n, z=1.959964):
    if n == 0:
        return {"k": 0, "n": 0, "p": None, "lo": None, "hi": None}
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return {"k": int(k), "n": int(n), "p": round(p, 4), "lo": round(max(0, c - h), 4), "hi": round(min(1, c + h), 4)}


def comp(rows, **sel):
    r = [x for x in rows if x["eligible"] and all(x[a] in (b if isinstance(b, tuple) else (b,)) for a, b in sel.items())]
    return wilson(sum(x["recovered"] for x in r), len(r))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="directory for a new run")
    out_dir = parser.parse_args().out
    out_dir.mkdir(parents=True, exist_ok=False)
    t0 = time.time()
    seqs, dropped = load_sequences()
    SEQ.extend(seqs)
    print(f"{len(SEQ)} sequences used, {len(dropped)} dropped", flush=True)
    for s, (info, eps) in enumerate(SEQ):
        r = MS.search(eps)
        info["baseline_tracks"] = r["tracks"]
        info["baseline_n_detections"] = r.get("n_detections")
        info["baseline_n_static"] = r.get("n_static")
        print(s, info["field"], f"mjd {info['mjd_start']:.2f} span {info['span_hours']:.1f} h frames {info['usable_frames']}/{info['frames']} "
              f"visits {info['usable_visits']} det {r.get('n_detections')} static {r.get('n_static')} baseline tracks {len(r['tracks'])}", flush=True)

    # secondary: the real asteroid through the shipped search (all usable frames of its group, whether or not the group passed the inclusion rule)
    d = json.loads((REPO / "data/manifests/example_kleopatra_d3.json").read_text())
    real = []
    kl = [quality.load(str(CACHE / e["cache_file"]), e["obs_id"], d["ra"], d["dec"]) for e in d["exposures"]]
    res = MS.search(kl)
    real_info = {"frames": len(kl), "usable_frames": res["n_frames"], "usable_visits": int(len(np.unique(M.visits([e.mjd for e in kl if e.usable])))),
                 "n_detections": res.get("n_detections"), "status": res["status"], "n_tracks": len(res["tracks"])}
    for _ in [0]:
        eps = [e for e in kl if e.usable]
        hor = {e["obs_id"]: (e["horizons_ra"], e["horizons_dec"]) for e in d["exposures"]}
        for tr in res["tracks"]:
            seps = []
            for e in eps:
                key = e.obs_id if e.obs_id in hor else None
                f = tr["frames"].get(e.obs_id)
                if key and f:
                    x, y = (float(q) for q in e.wcs.celestial.world_to_pixel_values(*hor[key]))
                    seps.append(math.hypot(f["x"] - x, f["y"] - y) * M.pixel_scale_arcsec(e.wcs))
            real.append({"track": tr["id"], "median_sep_arcsec": float(np.median(seps)) if seps else None, "n_frames_compared": len(seps),
                         "speed_arcsec_per_hour": tr["speed_arcsec_per_hour"]})
    print("Kleopatra (shipped search):", real_info, real, flush=True)

    ck = (out_dir / "checkpoint.jsonl").open("w")

    def run(pool, name, func, jobs):
        got = []
        for n, chunk in enumerate(pool.imap(func, jobs)):
            got += chunk
            ck.write(json.dumps({"arm": name, "rows": chunk}) + "\n")
            ck.flush()
            if n % 10 == 9:
                print(f"  {name} {n + 1}/{len(jobs)} jobs, {time.time() - t0:.0f} s", flush=True)
        print(f"{name} done {time.time() - t0:.0f} s", flush=True)
        return got

    with Pool(4) as pool:
        inj = run(pool, "injection", job_injection, [(s, i, j) for s in range(len(SEQ)) for i in range(len(SNRS)) for j in range(len(BINS))])
        perm = run(pool, "permutation", job_perm, range(len(SEQ)))
        noise = run(pool, "noise", job_noise, range(len(SEQ)))
    elig = [x for x in inj if x["eligible"]]
    hasany = lambda rows: wilson(sum(r["n_tracks"] > 0 for r in rows), len(rows))
    marks = {
        "C1": (comp(inj, snr=(12, 25)), ">=", 0.80),
        "C2": (comp(inj, snr=8), ">=", 0.50),
        "F1": (hasany(perm), "<=", 0.05),
        "F2": (hasany(noise), "<=", 0.01),
        "F3": (wilson(sum(x["spurious"] > 0 for x in elig), len(elig)), "<=", 0.10),
    }
    out = {
        "label": "SYNTHETIC injections into real stored SPHEREx frames",
        "seed": SEED, "runtime_s": None,
        "settings": {"snrs": SNRS, "speed_bins": BINS, "trials_per_cell_per_sequence": TRIALS, "n_perm": N_PERM, "n_noise": N_NOISE},
        "code_sha256": {f: hashlib.sha256((REPO / f"backend/hipparchus/{f}").read_bytes()).hexdigest() for f in ("mover_search.py", "motion.py", "quality.py")},
        "pass_marks": {k: {**v, "mark": f"{op} {m}", "pass": bool(v["p"] >= m if op == ">=" else v["p"] <= m)} for k, (v, op, m) in marks.items()},
        "completeness_all_eligible": comp(inj),
        "completeness_cells": [{"snr": s, "speed_bin": BINS[j], **comp(inj, snr=s, bin=j)} for s in SNRS for j in range(len(BINS))],
        "completeness_by_snr": [{"snr": s, **comp(inj, snr=s)} for s in SNRS],
        "completeness_by_speed": [{"speed_bin": BINS[j], **comp(inj, bin=j)} for j in range(len(BINS))],
        "geometry": [{"seq": s, "speed_bin": BINS[j],
                      "trials": sum(1 for x in inj if x["seq"] == s and x["bin"] == j),
                      "eligible": sum(1 for x in elig if x["seq"] == s and x["bin"] == j),
                      "acceptance": round(sum(1 for x in elig if x["seq"] == s and x["bin"] == j) / max(1, sum(x["draws"] for x in inj if x["seq"] == s and x["bin"] == j)), 4)}
                     for s in range(len(SEQ)) for j in range(len(BINS))],
        "sequences": [{"seq": s, **{k: v for k, v in info.items() if k != "baseline_tracks"},
                       "baseline_tracks": [{k: v for k, v in t.items() if k not in ("frames", "match")} for t in info["baseline_tracks"]],
                       "completeness_snr_ge_12": comp(inj, seq=s, snr=(12, 25)),
                       "completeness_all": comp(inj, seq=s),
                       "perm_runs_with_track": hasany([r for r in perm if r["seq"] == s]),
                       "noise_runs_with_track": hasany([r for r in noise if r["seq"] == s]),
                       "injection_trials_with_spurious": wilson(sum(x["spurious"] > 0 for x in elig if x["seq"] == s), sum(1 for x in elig if x["seq"] == s))}
                      for s, (info, _) in enumerate(SEQ)],
        "dropped_sequences": dropped,
        "null_without_known_mover": {"perm": hasany([r for r in perm if not SEQ[r["seq"]][0]["has_known_mover"]]),
                                     "noise": hasany([r for r in noise if not SEQ[r["seq"]][0]["has_known_mover"]])},
        "real_kleopatra_shipped_search": {**real_info, "tracks": real},
        "trials": inj,
    }
    out["runtime_s"] = round(time.time() - t0, 1)
    (out_dir / "results.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in ("pass_marks", "completeness_all_eligible", "completeness_by_snr", "completeness_by_speed", "null_without_known_mover", "runtime_s")}, indent=1))


if __name__ == "__main__":
    main()
