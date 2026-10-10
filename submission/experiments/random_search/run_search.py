"""Run the 30 sampled stars through the real application: resolve -> coverage -> analysis (the page's own three calls), one line per star in results.jsonl.

Run from anywhere:  python run_search.py http://127.0.0.1:18765 /path/to/data/cache_random_search
Appends to results.jsonl as each star ends. A failed call is repeated at most once; both answers are written. Nothing is fixed, tuned or hidden.
The verdict is computed exactly as frontend/src/ResultView.tsx runVerdict does; the plain labels are those of ExploreHome.tsx PLAIN_LABEL;
the plain error is frontend/src/plain.ts plainError (same regular expressions).
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
import uuid
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
BASE = sys.argv[1].rstrip("/")
CACHE = Path(sys.argv[2])
CAP = 1_800_000_000
RESULTS = HERE / "results.jsonl"
PLAIN_LABEL = {"changed": "Changed", "likely": "Likely changed", "notsig": "No clear change", "refused": "We can't tell"}


def dir_bytes(p: Path) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def plain_error(msg: str) -> dict:
    if re.search(r"rate|too many|limit|capacity|busy|429|503", msg, re.I):
        return {"what": "The server is busy or you reached a limit for now.", "next": "Wait a minute, or open a ready example below."}
    if re.search(r"IRSA|archive|502|504|timed? ?out|Failed to fetch|NetworkError", msg, re.I):
        return {"what": "The NASA photo archive did not answer.", "next": "Try again in a minute, or open a ready example below."}
    if re.search(r"resolve|not found|unknown name|no such", msg, re.I):
        return {"what": "We could not find a star with that name.", "next": "Check the spelling, or pick a star from the list."}
    return {"what": "Something went wrong.", "next": "Try again, or open a ready example below."}


def call(path: str, params: dict, timeout: float = 900.0) -> dict:
    """One GET; never raises. Returns status, the exact body text for failures, seconds."""
    t = time.time()
    try:
        r = httpx.get(BASE + path, params=params, timeout=timeout)
    except httpx.HTTPError as e:
        return {"status": None, "exception": f"{type(e).__name__}: {e}", "seconds": round(time.time() - t, 2)}
    out = {"status": r.status_code, "seconds": round(time.time() - t, 2), "retry_after": r.headers.get("retry-after")}
    try:
        out["json"] = r.json()
    except ValueError:
        out["text"] = r.text[:2000]
    if r.status_code != 200:
        out["body"] = r.text[:2000]
    return out


def api_message(c: dict) -> str:
    """The message api.ts get() would raise: detail text (or JSON of it) else 'status reason'."""
    j = c.get("json")
    if isinstance(j, dict) and j.get("detail"):
        d = j["detail"]
        return d if isinstance(d, str) else json.dumps(d)
    if c.get("exception"):
        return c["exception"]
    return f"{c.get('status')} {c.get('body', '')[:100]}"


def once_more(fn):
    first = fn()
    if first.get("status") == 200:
        return first, None
    return fn(), first


def run_verdict(comps: list[dict]) -> str:
    if not comps:
        return "refused"
    if not any(c.get("changed") for c in comps):
        return "notsig"
    head = sorted(comps, key=lambda c: -abs(c.get("significance") or 0))[0]
    return "likely" if head.get("control_check") == "outside_floor" else "changed"


def poll_progress(pid: str, stop: threading.Event, log: list):
    last = None
    while not stop.wait(1.5):
        try:
            p = httpx.get(f"{BASE}/api/progress/{pid}", timeout=10).json()
        except Exception:
            continue
        key = json.dumps(p, sort_keys=True)
        if key != last:
            last = key
            log.append({"t": round(time.time() - T0[0], 1), **p})


T0 = [0.0]


def one(star: dict) -> dict:
    q = star["typed_query"]
    rec: dict = {"group": star["group"], "cell": star["cell"], "query_typed": q, "gaia_source_id": star.get("gaia_source_id"),
                 "phot_g_mean_mag": star.get("phot_g_mean_mag"), "gal_b_deg": star.get("gal_b_deg"), "ecl_lat_deg": star.get("ecl_lat_deg"),
                 "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    cache_before = dir_bytes(CACHE)
    t_all = time.time()
    # 1. resolver (the page's findStar)
    res, res_first_fail = once_more(lambda: call("/api/explore/resolve", {"name": q}, 60))
    rec["resolve"] = {"status": res.get("status"), "seconds": res.get("seconds"), "first_attempt_failed": res_first_fail}
    if res.get("status") != 200:
        msg = api_message(res)
        shown = f'Name not found: "{q}". {msg}'
        rec.update(resolved=False, error={"http_status": res.get("status"), "exact_message": msg, "retry_after": res.get("retry_after"),
                                          "page_message": shown, "plain": plain_error(shown), "stage": "resolve"},
                   verdict=None, verdict_plain=None, seconds_total=round(time.time() - t_all, 2))
        return finish(rec, cache_before)
    j = res["json"]
    rec["resolved"] = True
    rec["resolved_name"] = j.get("oname")
    rec["resolved_ra"], rec["resolved_dec"] = j["ra"], j["dec"]
    rec["resolved_detail"] = {"resolver": j.get("resolver"), "otype": j.get("otype"), "pm_known": j.get("pm_ra_masyr") is not None,
                              "pm_ra_masyr": j.get("pm_ra_masyr"), "pm_dec_masyr": j.get("pm_dec_masyr"), "epoch": j.get("epoch"), "note": j.get("note"), "cached": j.get("cached")}
    # 2. coverage (the page's search())
    cov, cov_first_fail = once_more(lambda: call("/api/observations", {"ra": str(j["ra"]), "dec": str(j["dec"])}, 300))
    rec["coverage"] = {"status": cov.get("status"), "seconds": cov.get("seconds"), "first_attempt_failed": cov_first_fail}
    if cov.get("status") == 200:
        o = cov["json"]
        rec["n_photos_found"] = len(o["observations"])
        rec["per_detector"] = o.get("per_detector")
        rec["coverage"]["archive_status"] = o.get("archive_status")
        rec["coverage"]["errors"] = o.get("errors")
        rec["n_photos_on_detector_analysed"] = (o.get("per_detector") or {}).get("SPHEREx-D1", 0)
    else:
        msg = api_message(cov)
        rec["n_photos_found"] = None
        rec["coverage"]["exact_message"] = msg
        rec["coverage"]["body"] = cov.get("body")
        rec["coverage"]["plain"] = plain_error(msg)
    # 3. analysis (the page's analyze(): detector D1, as the form default; progress polled like the page)
    pid = uuid.uuid4().hex[:16]
    prog: list = []
    stop = threading.Event()
    T0[0] = time.time()
    th = threading.Thread(target=poll_progress, args=(pid, stop, prog), daemon=True)
    th.start()
    ana = call("/api/analyze", {"ra": str(j["ra"]), "dec": str(j["dec"]), "detector": "SPHEREx-D1", "progress_id": pid}, 1500)
    first_fail = None
    if ana.get("status") != 200:
        first_fail = {k: ana.get(k) for k in ("status", "seconds", "exception", "body", "retry_after")}
        pid = uuid.uuid4().hex[:16]
        ana = call("/api/analyze", {"ra": str(j["ra"]), "dec": str(j["dec"]), "detector": "SPHEREx-D1", "progress_id": pid}, 1500)
    stop.set()
    th.join(3)
    rec["analysis"] = {"status": ana.get("status"), "seconds": ana.get("seconds"), "first_attempt_failed": first_fail, "progress_stages_seen": prog[:60]}
    if ana.get("status") == 200:
        r = ana["json"]
        comps = r["comparisons"]
        kind = run_verdict(comps)
        head = sorted(comps, key=lambda c: -abs(c.get("significance") or 0))[0] if comps else None
        rec.update(
            detector_analysed="SPHEREx-D1", n_epochs_analysed=r["n_epochs"], n_usable_epochs=r["n_usable"], n_valid_pairs=len(comps),
            n_pairs_changed=sum(1 for c in comps if c.get("changed")), n_null_tests=len(r.get("null_tests", [])),
            epoch_cap=r.get("epoch_cap"), refused_pairs=r.get("refused_pairs"), failed_downloads=r.get("failed_downloads"), archive_status=r.get("archive_status"),
            archive_errors=r.get("archive_errors"), null_test_status=r.get("null_test_status"),
            headline_pair={"significance": head.get("significance"), "flux_ratio": head.get("flux_ratio"), "control_check": head.get("control_check"),
                           "significance_with_floor": head.get("significance_with_floor"), "barely_detected": head.get("barely_detected")} if head else None,
            epoch_flags=[{"obs_id": e.get("obs_id"), "usable": e.get("usable"), "reason": e.get("reason") or e.get("refusal") or e.get("flags")} for e in r["epochs"]][:60],
            verdict=kind, verdict_plain=PLAIN_LABEL[kind], error=None)
    else:
        msg = api_message(ana)
        rec.update(detector_analysed="SPHEREx-D1", n_epochs_analysed=None, n_usable_epochs=None, n_valid_pairs=None, verdict=None, verdict_plain=None,
                   error={"http_status": ana.get("status"), "exact_message": msg, "retry_after": ana.get("retry_after"), "stage": "analyze",
                          "page_message": msg, "plain": plain_error(msg)})
    rec["seconds_total"] = round(time.time() - t_all, 2)
    return finish(rec, cache_before)


def finish(rec: dict, cache_before: int) -> dict:
    after = dir_bytes(CACHE)
    rec["bytes_downloaded_this_star"] = after - cache_before   # growth of the new cache dir (cache hits cost 0)
    rec["cache_total_bytes_after"] = after
    rec["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with RESULTS.open("a") as fh:
        fh.write(json.dumps(rec) + "\n")
    return rec


def main() -> None:
    stars = json.loads((HERE / "sample.json").read_text())["stars"]
    done = set()
    if RESULTS.exists():
        done = {json.loads(l)["query_typed"] for l in RESULTS.read_text().splitlines() if l.strip()}
    biggest = 0
    stopped = None
    for s in stars:
        if s["typed_query"] in done:
            continue
        total = dir_bytes(CACHE)
        if total + biggest > CAP:
            stopped = {"stopped_before": s["typed_query"], "cache_bytes": total, "largest_star_bytes_so_far": biggest, "cap_bytes": CAP}
            (HERE / "stopped.json").write_text(json.dumps(stopped, indent=1))
            print("STOP: cap", stopped, flush=True)
            break
        r = one(s)
        biggest = max(biggest, r["bytes_downloaded_this_star"])
        print(f'{s["group"]:6} {s["typed_query"]:34} resolved={r.get("resolved")} photos={r.get("n_photos_found")} epochs={r.get("n_epochs_analysed")} '
              f'usable={r.get("n_usable_epochs")} pairs={r.get("n_valid_pairs")} verdict={r.get("verdict_plain")} t={r["seconds_total"]}s MB={r["bytes_downloaded_this_star"]/1e6:.1f}', flush=True)


if __name__ == "__main__":
    main()
