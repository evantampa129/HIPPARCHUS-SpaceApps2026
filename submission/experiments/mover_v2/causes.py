"""Development-data diagnosis: where v1 loses each old injection trial (same seeds, same trials as mover_injection). SYNTHETIC sources."""
import dataclasses, json, math, sys, warnings
from multiprocessing import Pool
from pathlib import Path
import numpy as np
from astropy.io import fits
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "mover_injection"))
import run_injection as R
from hipparchus import motion as M, mover_search as MS, quality
warnings.simplefilter("ignore")
HERE = Path(__file__).resolve().parent

def funnel(eps, pos, vis, outlier=False):
    """Run the v1 steps and record, for the injected source, the visits surviving each stage."""
    order = np.argsort([e.mjd for e in eps], kind="stable")
    eps = [eps[i] for i in order]; vis = vis[order]
    dets = []
    for k, ep in enumerate(eps):
        dets += M.detect(ep.image, ep.variance, ep.bad, ep.wcs, ep.mjd, epoch=k, fwhm_arcsec=ep.psf_fwhm_arcsec, nsigma=5.0)
    geo, clean, det, free = set(), set(), set(), set()
    for k, ep in enumerate(eps):
        if ep.obs_id in pos:
            x, y = pos[ep.obs_id][:2]; ny, nx = ep.image.shape
            if 3 <= x <= nx - 4 and 3 <= y <= ny - 4:
                geo.add(int(vis[k]))
                xi, yi = int(round(x)), int(round(y))
                if not ep.bad[max(0, yi-1):yi+2, max(0, xi-1):xi+2].any():
                    clean.add(int(vis[k]))
    if dets:
        ra0, dec0 = R.plane_ref(eps)
        t = np.array([d.mjd for d in dets]); xi, eta = M.to_plane([d.ra for d in dets], [d.dec for d in dets], ra0, dec0)
        static = M.flag_static(t, xi, eta, MS.STATIC_RADIUS, MS.MIN_DT_STATIC)
        for n, d in enumerate(dets):
            ep = eps[d.epoch]
            if ep.obs_id in pos and math.hypot(d.x - pos[ep.obs_id][0], d.y - pos[ep.obs_id][1]) * M.pixel_scale_arcsec(ep.wcs) <= 12:
                det.add(int(vis[d.epoch]))
                if not static[n]: free.add(int(vis[d.epoch]))
    return len(geo), len(clean), len(det), len(free)

def job(args):
    s, i, j = args
    info, eps = R.SEQ[s]
    vis = M.visits([e.mjd for e in eps])
    rng = np.random.default_rng([R.SEED, 1, s, i, j])
    rows = []
    for n in range(R.TRIALS):
        pos, v, _ = R.draw(eps, vis, *R.BINS[j], rng)
        if pos is None: continue
        inj = R.inject(eps, pos, R.SNRS[i])
        g, c, d, f = funnel(inj, pos, vis)
        res = MS.search(inj)
        rec = any(R.recovered(t, eps, pos, vis) for t in res["tracks"])
        stage = "recovered" if rec else "flag_mask_at_source" if c < 3 else "below_detection" if d < 3 else "removed_as_static" if f < 3 else "linking"
        rows.append({"seq": s, "snr": R.SNRS[i], "bin": j, "trial": n, "speed": v, "stage": stage, "visits": [g, c, d, f]})
    return rows

if __name__ == "__main__":
    seqs, _ = R.load_sequences(); R.SEQ.extend(seqs)
    with Pool(3) as p:
        rows = sum(p.map(job, [(s, i, j) for s in range(len(seqs)) for i in range(5) for j in range(4)]), [])
    (HERE / "causes_dev.json").write_text(json.dumps(rows))
    from collections import Counter
    for name, sel in [("S/N 12+25", lambda r: r["snr"] >= 12), ("S/N 4+6", lambda r: r["snr"] <= 6), ("S/N 8", lambda r: r["snr"] == 8)]:
        for sub, f in [("all", lambda r: True), ("RW Aur", lambda r: r["seq"] == 0), ("WISE", lambda r: r["seq"] > 0)]:
            x = [r for r in rows if sel(r) and f(r)]
            print(name, sub, len(x), dict(Counter(r["stage"] for r in x)))
    # usable-frame gate per field
    from collections import defaultdict
    import re
    from urllib.parse import unquote
    man = json.loads((R.REPO / "deploy/cutouts_manifest.json").read_text())
    by = defaultdict(lambda: [0, 0, defaultdict(int)])
    for f, m in man["files"].items():
        path = R.CACHE / f
        if not path.exists(): continue
        c = re.search(r"center=([-\d.]+),([-\d.]+)&size=", unquote(m["url"]))
        e = quality.load(str(path), "x", float(c.group(1)), float(c.group(2)))
        a = by[(float(c.group(1)), float(c.group(2)))]; a[0] += 1; a[1] += e.usable
        for n in e.flag_counts: a[2][n] += 1
    for k, a in by.items(): print("field", k, "frames", a[0], "usable", a[1], dict(a[2]))
    # OUTLIER at the real mover (Kleopatra, development)
    d = json.loads((R.REPO / "data/manifests/example_kleopatra_d3.json").read_text())
    for e in d["exposures"]:
        ep = quality.load(str(R.CACHE / e["cache_file"]), e["obs_id"], d["ra"], d["dec"])
        x, y = (int(round(float(q))) for q in ep.wcs.celestial.world_to_pixel_values(e["horizons_ra"], e["horizons_dec"]))
        with fits.open(R.CACHE / e["cache_file"]) as h:
            bits = quality.plane_bits(h["FLAGS"].header); fl = h["FLAGS"].data[max(0, y-1):y+2, max(0, x-1):x+2]
        print("kleo", e["obs_id"], (x, y), "usable", ep.usable, {n: int(((fl & b) != 0).sum()) for n, b in bits.items() if ((fl & b) != 0).any()})
