import json, sys
import numpy as np
d = json.load(open(sys.argv[1]))
seqs = d["sequences"]  # usage: python cluster_bootstrap.py validation.json
field = [q["name"].split("_")[0] for q in seqs]
fields = sorted(set(field))
rng = np.random.default_rng(20261228)
draws = rng.integers(0, len(fields), (20000, len(fields)))
out = {"method": "resample the 12 ecliptic positions with replacement, 20000 draws, seed 20261228; 2.5 and 97.5 percentiles; POST HOC", "n_positions": len(fields)}
for mode in ("old", "new"):
    ok = lambda s: mode == "new" or seqs[s]["old_ok"]
    rows = [r for r in d["trials"] if r["mode"] == mode and r["eligible"]]
    sets = {"C1": [(r["seq"], r["v2"]["rec"]) for r in rows if r["snr"] >= 12], "C2": [(r["seq"], r["v2"]["rec"]) for r in rows if r["snr"] == 8],
            "F1": [(r["seq"], r["v2"] > 0) for r in d["nulls"] if r["arm"] == 2 and ok(r["seq"])],
            "F2": [(r["seq"], r["v2"] > 0) for r in d["nulls"] if r["arm"] == 3 and ok(r["seq"])],
            "F3": [(r["seq"], r["v2"]["spur"] > 0) for r in rows]}
    out[mode] = {}
    for key, pairs in sets.items():
        k = np.array([sum(v for s, v in pairs if field[s] == f) for f in fields], float)
        n = np.array([sum(1 for s, v in pairs if field[s] == f) for f in fields], float)
        p = k[draws].sum(1) / n[draws].sum(1)
        per = k[n > 0] / n[n > 0]
        out[mode][key] = {"k": int(k.sum()), "n": int(n.sum()), "p": round(float(k.sum() / n.sum()), 4),
                          "lo": round(float(np.percentile(p, 2.5)), 4), "hi": round(float(np.percentile(p, 97.5)), 4),
                          "positions": int((n > 0).sum()), "sequences": len({s for s, _ in pairs}), "positions_with_event": int((k > 0).sum()),
                          "worst_position": round(float(per.min() if key[0] == "C" else per.max()), 4)}
json.dump(out, sys.stdout, indent=1)
print()
