"""Repeatable black-box check of the public Space (the automated part of AETHENOVA-TR-2026-03 and -04).

    python backend/scripts/live_qa.py --space https://<owner>-<name>.hf.space [--out result.json] [--live-analysis]

It uses only the public HTTP API, with the preset targets (never charged against the live budget) and at most ONE small non-preset analysis when
--live-analysis is given. No protected holdout names are used. It compares what the Space returns with the stored evidence files in
submission/evidence/ and exits 1 if any check fails.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVID = ROOT / "submission" / "evidence"
# Every check of this run, written to the output file at the end.
RESULTS: list[dict] = []


# GET one path of the Space API and return status, headers, body and elapsed seconds, also for HTTP errors.
def get(base, path, timeout=180):
    req = urllib.request.Request(base + path, headers={"User-Agent": "hipparchus-live-qa"})
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            return r.status, dict(r.headers), body, time.monotonic() - t0
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read(), time.monotonic() - t0


# Parse a JSON body, or return None when it is not JSON.
def js(body):
    try:
        return json.loads(body)
    except ValueError:
        return None


# Record and print one pass or fail line.
def check(cid, what, ok, observed):
    RESULTS.append({"id": cid, "check": what, "pass": bool(ok), "observed": observed})
    print(("PASS " if ok else "FAIL ") + f"{cid}  {what}: {observed}")


# Read one stored evidence file.
def stored(name):
    return json.loads((EVID / name).read_text())


# Preset targets: stored evidence file, position, and data release.
PRESETS = {"rw_aur": ("rw_aur_spherex-d1.json", 76.956, 30.401, "SPHEREx-D1"),
           "barnard": ("barnard_spherex-d6.json", 269.4463, 4.7667, "SPHEREx-D6"),
           "wise0855": ("wise0855_spherex-d6.json", 133.76, -7.2424, "SPHEREx-D6")}


# Run the checks against the Space and exit 1 if any fails.
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--space", required=True)
    ap.add_argument("--out")
    ap.add_argument("--live-analysis", action="store_true", help="run one small non-preset analysis (counts against the live budget)")
    a = ap.parse_args()
    base = a.space.rstrip("/") + "/api"

    st, _, b, _ = get(base, "/health")
    check("TC-00", "health", st == 200 and (js(b) or {}).get("status") == "ok", js(b))
    st, _, b, _ = get(base, "/targets")
    t = js(b) or []
    check("TC-00b", "the three presets are listed first", [x["id"] for x in t[:3]] == ["rw_aur", "barnard", "wise0855"], [x["id"] for x in t])

    # TC-03/04/05, comparison with the stored evidence: every preset runs on all stored epochs and matches the published counts.
    seen = {}
    for tid, (fname, ra, dec, det) in PRESETS.items():
        ev = stored(fname)
        st, _, b, dt = get(base, f"/analyze?ra={ra}&dec={dec}&detector={det}")
        r = js(b) or {}
        seen[tid] = r
        sig = [abs(c["significance"]) for c in r.get("comparisons", []) if c.get("significance") is not None]
        sig0 = [abs(c["significance"]) for c in ev["comparisons"] if c.get("significance") is not None]
        same = (st == 200 and r.get("n_epochs") == ev["n_epochs"] and r.get("n_usable") == ev["n_usable"]
                and len(r.get("comparisons", [])) == len(ev["comparisons"])
                and sum(1 for c in r.get("comparisons", []) if c.get("changed")) == sum(1 for c in ev["comparisons"] if c.get("changed")))
        close = (max(sig, default=0) == 0 and max(sig0, default=0) == 0) or (sig and abs(max(sig) - max(sig0)) <= 1e-6 * max(sig0))
        check(f"TC-{tid}", "preset equals the stored evidence (epochs, usable, valid pairs, changed, largest significance)", same and close,
              {"status": st, "seconds": round(dt, 2), "n_epochs": r.get("n_epochs"), "n_usable": r.get("n_usable"), "n_comparisons": len(r.get("comparisons", [])),
               "n_changed": sum(1 for c in r.get("comparisons", []) if c.get("changed")), "max_abs_significance": round(max(sig, default=0), 3),
               "stored": {"n_epochs": ev["n_epochs"], "n_usable": ev["n_usable"], "n_comparisons": len(ev["comparisons"]), "max_abs_significance": round(max(sig0, default=0), 3)}})

    # Every number the live preset returns against the public numbers table (docs/NUMBERS.md, section 2).
    names = {"rw_aur": "RW Aurigae", "barnard": "Barnard's Star", "wise0855": "WISE 0855"}
    rows = {}
    for line in (ROOT / "docs" / "NUMBERS.txt").read_text().splitlines():
        c = [x.strip() for x in line.strip("|").split("|")]
        if len(c) >= 3 and c[0] in names.values():
            rows[(c[0], c[1])] = c[2]
    for tid, r in seen.items():
        n = names[tid]
        sig = max((abs(c["significance"]) for c in r.get("comparisons", []) if c.get("significance") is not None), default=None)
        want = {"epochs": str(r.get("n_epochs")), "usable epochs": str(r.get("n_usable")), "pairs compared": str(len(r.get("comparisons", []))),
                "pairs flagged changed": str(sum(1 for c in r.get("comparisons", []) if c.get("changed")))}
        bad = {k: (rows.get((n, k)), v) for k, v in want.items() if rows.get((n, k)) != v}
        if sig is not None:
            shown = rows.get((n, "largest significance"), "")
            digits = 0 if shown.rstrip("σ").replace(".", "").isdigit() and "." not in shown else 2
            if shown != f"{sig:.{digits}f}σ":
                bad["largest significance"] = (shown, f"{sig:.{digits}f}σ")
        check(f"TC-numbers-{tid}", "the live preset equals the numbers table (docs/NUMBERS.txt)", not bad, bad or want)
    rw = seen["rw_aur"]
    ratio = max((c.get("flux_ratio") or 0) for c in rw.get("comparisons", []))
    ref = max((c.get("flux_ratio") or 0) for c in stored("rw_aur_spherex-d1.json")["comparisons"])
    check("TC-03b", "RW Aur largest flux ratio equals the stored value", abs(ratio - ref) <= 1e-6 * ref, {"live": round(ratio, 4), "stored": round(ref, 4)})
    check("TC-04b", "Barnard is refused end to end (0 usable, 0 pairs)", seen["barnard"].get("n_usable") == 0 and not seen["barnard"].get("comparisons"), {"usable": seen["barnard"].get("n_usable")})
    check("TC-18", "the null test is reported as not possible, with a reason, and never as a pass", all((r.get("null_test_status") or {}).get("possible") is False and (r["null_test_status"].get("reason") or "").strip() and r["null_test_status"].get("ran") == 0 for r in seen.values()),
          {k: {"possible": (v.get("null_test_status") or {}).get("possible"), "ran": (v.get("null_test_status") or {}).get("ran")} for k, v in seen.items()})

    # TC-17: cached results do not count against the rate limit.
    codes = [get(base, f"/analyze?ra=76.956&dec=30.401&detector=SPHEREx-D1")[0] for _ in range(12)]
    check("TC-17", "twelve repeated preset requests in a row are never refused (cached results are free)", set(codes) == {200}, codes)

    # TC-07 invalid input
    bad = {q: get(base, f"/analyze?{q}&detector=SPHEREx-D1")[0] for q in ("ra=400&dec=0", "ra=-5&dec=0", "ra=10&dec=95", "ra=abc&dec=0")}
    check("TC-07", "invalid coordinates are rejected with HTTP 422", set(bad.values()) == {422}, bad)

    # TC-06/09 coordinate parsing and the Read-as line
    p = js(get(base, "/position?ra=08h55m10.831s&dec=-07:14:42.5")[2]) or {}
    check("TC-06", "sexagesimal input parses", abs(p.get("ra", 0) - 133.7951) < 1e-3 and abs(p.get("dec", 0) + 7.2451) < 1e-3, {"ra": p.get("ra"), "dec": p.get("dec")})
    check("TC-09", "the Read-as line carries both the input and the propagated position, labelled", "ra_read_as" in p and "propagation" in p, sorted(p)[:8])

    # TC-10: resolver proper motion
    rs = js(get(base, "/explore/resolve?name=Vega")[2]) or {}
    check("TC-10", "the name resolver returns the proper motion and the 2026.0 position", rs.get("pm_ra_masyr") is not None and rs.get("epoch") == 2026.0, {k: rs.get(k) for k in ("pm_ra_masyr", "pm_dec_masyr", "epoch")})

    # TC-13/14/15: data files present
    for path, tc in (("/candidates", "TC-13"), ("/evidence", "TC-14")):
        s, _, bb, _ = get(base, path)
        check(tc, f"{path} answers 200 with data", s == 200 and bool(js(bb)), s)
    s, _, bb, _ = get(base, f"/analysis/{rw.get('analysis_id')}/evidence.json")
    check("TC-15", "the evidence JSON of an analysis loads", s == 200, s)
    for case in ("rw_aur", "barnard", "wise0855"):
        s, _, _, _ = get(base, f"/report/{case}.html")
        check(f"TC-15-{case}", f"/report/{case}.html loads", s == 200, s)
    s, _, bb, _ = get(base, "/reproduce/rw_aur.zip")
    check("TC-15-zip", "a reproduction bundle downloads", s == 200 and bb[:2] == b"PK", s)

    # TC-02/12 refusal reasons and trust map for the RW Aur analysis
    s, _, bb, _ = get(base, f"/explore/trust_map/{rw.get('analysis_id')}")
    tm = js(bb) or {}
    check("TC-02", "the trust map of RW Aur answers", s == 200 and bool(tm), s)
    s, _, bb, _ = get(base, "/robustness/rw_aur")
    rb = js(bb) or {}
    run = rb.get("run")
    check("TC-04c", "the robustness table names the run it was computed on (AN-04)", s == 200 and bool(run) and "precomputed" in (rb.get("source") or ""), {"source": rb.get("source"), "run": run})
    fl = rb.get("floors") or {}
    cf = (rw.get("calibration_floor") or {}).get("floor")
    check("TC-05", "one floor definition (NF-01): the robustness panel shows the current floors (2.3% central, 10.0% conservative) and not the retired 12.5% field-star floor",
          "systematic_floor" not in rb and abs((fl.get("central") or 0) - 0.023) < 0.001 and abs((fl.get("conservative") or 0) - 0.10) < 0.002
          and (cf is None or abs(fl.get("central", 0) - cf) < 1e-9),
          {"robustness_floors": fl, "calibration_floor_of_the_analysis": cf})

    # TC-20: no motion track is requested without evidence; the target list says so
    nm = {x["id"]: x.get("has_motion_track") for x in t}
    check("TC-20", "has_motion_track is false for RW Aur and true for Barnard and WISE 0855", nm.get("rw_aur") is False and nm.get("barnard") and nm.get("wise0855"), nm)

    if a.live_analysis:
        # One small non-preset analysis, within the live budget: the strongest brightness-stable star the resolver already gave (Vega).
        ra, dec = rs.get("ra"), rs.get("dec")
        obs = js(get(base, f"/observations?ra={ra}&dec={dec}")[2]) or {}
        per = obs.get("per_detector") or {}
        det = max(per, key=per.get) if per else None
        if det:
            s, h, bb, dt = get(base, f"/analyze?ra={ra}&dec={dec}&detector={det}&limit=8", timeout=300)
            r = js(bb) or {}
            check("TC-live", "one small live analysis (limit 8) runs or is refused with a clear message", s in (200, 429, 503),
                  {"detector": det, "status": s, "seconds": round(dt, 1), "n_epochs": r.get("n_epochs"), "n_comparisons": len(r.get("comparisons", [])), "detail": (r.get("detail") if s != 200 else None), "retry_after": h.get("retry-after")})
        else:
            check("TC-live", "an observation listing was returned for the resolved position", False, per)

    out = {"space": a.space, "date": time.strftime("%Y-%m-%d"), "results": RESULTS}
    if a.out:
        Path(a.out).write_text(json.dumps(out, indent=1))
    bad = [r for r in RESULTS if not r["pass"]]
    print(f"\n{len(RESULTS) - len(bad)} of {len(RESULTS)} checks passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
