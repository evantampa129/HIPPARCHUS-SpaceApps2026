"""POST HOC (not preregistered): completeness at S/N 12+25 by how many visits and frames see the injected mover.
Positions are re-drawn with the evaluation seeds; no search is run."""
import json, zlib, warnings
import numpy as np
import evaluate as E
from hipparchus import motion as M
warnings.simplefilter("ignore")
d = json.loads((E.HERE / "validation.json").read_text())
seqs = E.validation_sequences()
done = {(r["seq"], r["mode"], r["snr"], r["bin"], r["trial"]): r for r in d["trials"]}
rows = []
for s, q in enumerate(seqs):
    fr = q["fr"]; vis = M.visits([f.mjd for f in fr])
    for i in (3, 4):
        for j in range(4):
            for mode in ("old", "new"):
                if mode == "old" and not q["old_ok"]:
                    continue
                draw_on = [e for e in q["ep"] if e.usable] if mode == "old" else fr
                dvis = M.visits([e.mjd for e in draw_on])
                rng = np.random.default_rng([E.SEED, 1, s, i, j] if mode == "old" else [E.SEED, 11, zlib.crc32(q["name"].encode()), i, j])
                ra0, dec0 = E.R.plane_ref(draw_on)
                for n in range(5):
                    pos, v, _ = E.R.draw(draw_on, dvis, *E.R.BINS[j], rng)
                    r = done[s, mode, E.R.SNRS[i], j, n]
                    assert (pos is not None) == r["eligible"]
                    if pos is None:
                        continue
                    assert abs(v - r["speed"]) < 1e-9
                    pos = E.full_positions(pos, fr, ra0, dec0)
                    inside = [k for k, f in enumerate(fr) if f.obs_id in pos and 3 <= pos[f.obs_id][0] <= f.image.shape[1] - 4 and 3 <= pos[f.obs_id][1] <= f.image.shape[0] - 4]
                    rows.append({"mode": mode, "visits": len({int(vis[k]) for k in inside}), "frames": len(inside), "v1": r["v1"]["rec"], "v2": r["v2"]["rec"]})
out = {}
for mode in ("old", "new"):
    for name, sel in [("3 visits", lambda r: r["visits"] == 3), ("4 visits", lambda r: r["visits"] == 4), ("5+ visits", lambda r: r["visits"] >= 5),
                      ("frames<=5", lambda r: r["frames"] <= 5), ("frames 6-9", lambda r: 6 <= r["frames"] <= 9), ("frames>=10", lambda r: r["frames"] >= 10)]:
        x = [r for r in rows if r["mode"] == mode and sel(r)]
        out[f"{mode} {name}"] = {f: E.R.wilson(sum(r[f] for r in x), len(x)) for f in ("v1", "v2")}
        print(mode, name, len(x), {f: (out[f'{mode} {name}'][f]["p"], out[f'{mode} {name}'][f]["lo"], out[f'{mode} {name}'][f]["hi"]) for f in ("v1", "v2")})
(E.HERE / "posthoc_depth.json").write_text(json.dumps(out, indent=1))
