"""Run RULE.md once: cd backend && PYTHONPATH=$PWD HIPPARCHUS_OFFLINE=1 python ../submission/experiments/wise_blind/run.py <cutout cache>"""
import json, math, sys, warnings
from pathlib import Path
from urllib.parse import unquote
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse.csgraph import connected_components
from scipy.sparse import coo_matrix
from hipparchus import motion as M, quality

warnings.simplefilter("ignore")
HERE, CACHE = Path(__file__).resolve().parent, Path(sys.argv[1])
RA, DEC = 133.76, -7.2424

eps = []
for meta in sorted(CACHE.glob("*.json")):
    url = unquote(json.loads(meta.read_text()).get("url", ""))
    if "center=133.76,-7.2424" in url and "D6" in url:
        eps.append(quality.load(str(meta.with_suffix(".fits")), url.split("level2_")[1].split("_spx")[0], RA, DEC))
eps.sort(key=lambda e: e.mjd)
times = np.array([e.mjd for e in eps])
cut = int(np.argmax(np.diff(times))) + 1


def sources(group):
    d = [x for e in group for x in M.detect(e.image, e.variance, e.bad, e.wcs, e.mjd, fwhm_arcsec=e.psf_fwhm_arcsec)]
    if not d:
        return []
    xi, eta = M.to_plane([x.ra for x in d], [x.dec for x in d], RA, DEC)
    pts = np.column_stack([xi, eta])
    pairs = np.array(sorted(cKDTree(pts).query_pairs(4.0))).reshape(-1, 2)
    graph = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(len(d), len(d)))
    _, label = connected_components(graph, directed=False)
    out = []
    for k in np.unique(label):
        p, t = pts[label == k], np.array([x.mjd for x, m in zip(d, label == k) if m])
        if len(p) >= 3:
            med = np.median(p, axis=0)
            se = 1.253 * p.std(axis=0, ddof=1) / math.sqrt(len(p))
            out.append({"xi": float(med[0]), "eta": float(med[1]), "se": float(np.hypot(*se)), "n": int(len(p)), "mjd": float(np.median(t))})
    return out


a, b = sources(eps[:cut]), sources(eps[cut:])
movers, matched = [], 0
for s in a:
    near = min(b, key=lambda o: math.hypot(o["xi"] - s["xi"], o["eta"] - s["eta"]), default=None)
    if near is None or math.hypot(near["xi"] - s["xi"], near["eta"] - s["eta"]) > 15:
        continue
    matched += 1
    disp, err, years = math.hypot(near["xi"] - s["xi"], near["eta"] - s["eta"]), math.hypot(s["se"], near["se"]), (near["mjd"] - s["mjd"]) / 365.25
    if disp > 3 * err and disp > 2:
        movers.append({"from_centre_arcsec": round(math.hypot(s["xi"], s["eta"]), 2), "displacement_arcsec": round(disp, 2), "error_arcsec": round(err, 2),
                       "years": round(years, 3), "rate_arcsec_yr": round(disp / years, 2), "rate_error": round(err / years, 2), "n": [s["n"], near["n"]]})
ok = len(movers) == 1 and movers[0]["from_centre_arcsec"] <= 10 and abs(movers[0]["rate_arcsec_yr"] - 8.1) <= 2 * movers[0]["rate_error"]
out = {"label": "EXPERIMENTAL", "epochs": len(eps), "group_sizes": [cut, len(eps) - cut], "sources": [len(a), len(b)], "matched": matched,
       "moving": movers, "recovered": ok}
(HERE / "result.json").write_text(json.dumps(out, indent=1) + "\n")
print(json.dumps(out, indent=1))
