"""Tables and pass marks from an evaluate.py output."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "mover_injection"))
from run_injection import wilson

def summarize(d):
    seqs, tr, nl = d["sequences"], d["trials"], d["nulls"]
    out = {}
    defs = {
        # old definition: v1 usable frames define sequences, eligibility; "v2use" = v2 also restricted to those frames
        "old": (lambda r: r["mode"] == "old", ("v1", "v1flag", "v2", "v2use"), lambda s: seqs[s]["old_ok"]),
        # new definition: every frame counts
        "new": (lambda r: r["mode"] == "new", ("v1", "v1flag", "v2"), lambda s: True),
    }
    for name, (sel, finders, sq) in defs.items():
        rows = [r for r in tr if sel(r) and r["eligible"]]
        res = {}
        for f in finders:
            c = lambda key, pred: wilson(sum(r[f][key] for r in rows if pred(r)), sum(1 for r in rows if pred(r)))
            null_f = "v1" if f == "v1flag" else f
            perm = [r for r in nl if r["arm"] == 2 and sq(r["seq"]) and null_f in r]
            noise = [r for r in nl if r["arm"] == 3 and sq(r["seq"]) and null_f in r]
            m = {"C1": c("rec", lambda r: r["snr"] >= 12), "C2": c("rec", lambda r: r["snr"] == 8),
                 "F1": wilson(sum(r[null_f] > 0 for r in perm), len(perm)), "F2": wilson(sum(r[null_f] > 0 for r in noise), len(noise)),
                 "F3": wilson(sum(r[f]["spur"] > 0 for r in rows), len(rows))}
            ok = {"C1": lambda p: p >= .80, "C2": lambda p: p >= .50, "F1": lambda p: p <= .05, "F2": lambda p: p <= .01, "F3": lambda p: p <= .10}
            for k in m:
                m[k]["pass"] = None if m[k]["p"] is None else bool(ok[k](m[k]["p"]))
            res[f] = {"marks": m, "by_snr": {s: c("rec", lambda r: r["snr"] == s) for s in (4, 6, 8, 12, 25)},
                      "by_snr_6arcsec": {s: c("rec6", lambda r: r["snr"] == s) for s in (4, 6, 8, 12, 25)},
                      "by_speed": {j: c("rec", lambda r: r["bin"] == j) for j in range(4)},
                      "by_seq_snr12": {seqs[s]["name"]: c("rec", lambda r: r["seq"] == s and r["snr"] >= 12) for s in range(len(seqs)) if sq(s)},
                      "perm_by_seq": {seqs[s]["name"]: sum(r[null_f] > 0 for r in perm if r["seq"] == s) for s in range(len(seqs)) if sq(s)}}
        out[name] = res
    return out

def table(out):
    fmt = lambda w: "-" if w["p"] is None else f"{w['p']:.3f} ({w['k']}/{w['n']}) [{w['lo']:.3f}, {w['hi']:.3f}]"
    for name, res in out.items():
        print(f"== {name} definition")
        for f, r in res.items():
            print(" ", f, "| " + " | ".join(f"{k} {fmt(v)} {'pass' if v['pass'] else 'FAIL'}" for k, v in r["marks"].items()))
            print("     by S/N  " + "  ".join(f"{s}: {v['p']}" for s, v in r["by_snr"].items()), "| 6 arcsec " + " ".join(f"{v['p']}" for v in r["by_snr_6arcsec"].values()))
            print("     by speed " + "  ".join(f"{s}: {v['p']} (n={v['n']})" for s, v in r["by_speed"].items()))

if __name__ == "__main__":
    out = summarize(json.loads(Path(sys.argv[1]).read_text()))
    table(out)
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(json.dumps(out, indent=1))
