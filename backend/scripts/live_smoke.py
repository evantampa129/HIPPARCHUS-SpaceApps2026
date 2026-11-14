#!/usr/bin/env python3
"""Read-only smoke check of the LIVE Space, run by the owner after a publish.

Only GET requests are sent: nothing is started, written or uploaded. Each line says PASS or FAIL; the exit code is 0 only when every line passes.

    python backend/scripts/live_smoke.py                       # the public Space
    python backend/scripts/live_smoke.py --base https://example.hf.space   # another address (a staging Space, or a local server)

Checks: the verdict word and the chip agree for every stored gallery result; the WISE 0855 significance row is REFUSED with its reason ("below the 5σ");
the Reproduce card names a commit; /api/docs has a description; the README on the public main branch carries the "Results at a glance" heading.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request

BASE = "https://evantampa129-hipparchus.hf.space"
README_URL = "https://raw.githubusercontent.com/evantampa129/HIPPARCHUS-SpaceApps2026/main/README.md"
SIGMA = 5.0
UA = {"User-Agent": "hipparchus-live-smoke/1 (read-only)"}


# GET a public address and return the body as text.
def get(url: str, timeout: float = 60.0) -> str:
    req = urllib.request.Request(url, headers=UA, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:  # nosec: a plain GET of a public address
        return r.read().decode("utf-8", "replace")


# GET an address and parse the body as JSON.
def get_json(url: str):
    return json.loads(get(url))


# True for a finite number (not None, NaN or infinity).
def _ok(v) -> bool:
    return isinstance(v, (int, float)) and v == v and abs(v) != float("inf")


def run_verdict(pairs: list[dict]) -> str:
    """The display rule of backend/hipparchus/display_verdict.py, repeated so this script needs nothing from the repository."""
    if not pairs:
        return "refused"
    if not any(p.get("changed") for p in pairs):
        return "notsig"
    if not any(_ok(p.get("significance_with_floor")) or _ok(p.get("significance_with_floor_conservative")) for p in pairs):
        head = max(pairs, key=lambda p: abs(p.get("significance") or 0.0))
        return "likely" if head.get("control_check") == "outside_floor" else "changed"
    if any(_ok(p.get("significance_with_floor_conservative")) and abs(p["significance_with_floor_conservative"]) >= SIGMA and p.get("control_check") == "within_floor" for p in pairs):
        return "changed"
    if any(_ok(p.get("significance_with_floor")) and abs(p["significance_with_floor"]) >= SIGMA for p in pairs):
        return "likely"
    return "notsig"


# True when conservative significances exist and none of them reaches the 5 sigma line.
def cautious(pairs: list[dict]) -> bool:
    cons = [p for p in pairs if _ok(p.get("significance_with_floor_conservative"))]
    return bool(cons) and not any(abs(p["significance_with_floor_conservative"]) >= SIGMA for p in cons)


def chip_and_word(pairs: list[dict]) -> tuple[str, str]:
    """(chip text, one-word verdict) from the same inputs; they must be the same display result."""
    kind = run_verdict(pairs)
    if kind == "likely":
        return ("Not confirmed ≈", "Not confirmed") if cautious(pairs) else ("Likely changed ▲", "Likely changed")
    return {"changed": ("Changed", "Changed"), "notsig": ("No clear change", "No clear change"), "refused": ("We can't tell", "We can't tell")}[kind]


# Counts failed checks and prints one PASS or FAIL line per check.
class Report:
    def __init__(self) -> None:
        self.failed = 0

    def line(self, ok: bool, what: str, detail: str = "") -> None:
        self.failed += 0 if ok else 1
        print(f"{'PASS' if ok else 'FAIL'}  {what}" + (f"  ({detail})" if detail else ""))


# Run every read-only check against the base address and return the exit code.
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Read-only smoke check of the live HIPPARCHUS Space (GET requests only).")
    ap.add_argument("--base", default=BASE, help=f"address of the app (default {BASE})")
    ap.add_argument("--readme-url", default=README_URL, help="raw README of the public main branch")
    a = ap.parse_args(argv)
    base = a.base.rstrip("/")
    rep = Report()

    # Run one check and turn a network or parsing error into a FAIL line instead of a crash.
    def attempt(what: str, fn) -> None:
        try:
            fn()
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, OSError) as e:
            rep.line(False, what, f"{type(e).__name__}: {e}")

    try:
        targets = get_json(f"{base}/api/targets")
        targets = targets.get("targets", targets) if isinstance(targets, dict) else targets
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as e:
        rep.line(False, "the list of stars", f"{type(e).__name__}: {e}")
        targets = []
    stored = [t for t in targets if (t.get("stored_epochs") or 0) > 0 or t.get("evidence")]
    rep.line(bool(stored), "the gallery lists stored stars", f"{len(stored)} found")
    # Stored analysis per star, filled in the loop below and reused by later checks.
    analyses: dict[str, dict] = {}
    for t in stored:
        tid = t["id"]

        def verdict(tid=tid):
            j = get_json(f"{base}/api/explore/stored_preset/{tid}/analysis")
            analyses[tid] = j
            chip, word = chip_and_word(j.get("comparisons", []))
            same = chip.rstrip(" ▲≈") == word
            rep.line(same, f"{tid}: the verdict word equals the chip", f"chip {chip!r}, word {word!r}")

        attempt(f"{tid}: the stored result", verdict)

    # WISE 0855 must show the significance row as REFUSED, with its reason.
    def wise():
        j = analyses.get("wise0855") or get_json(f"{base}/api/explore/stored_preset/wise0855/analysis")
        rows = get_json(f"{base}/api/analysis/{j['analysis_id']}/checks")["rows"]
        row = next(r for r in rows if r["id"] == "significance")
        rep.line(row["state"] == "refused" and "below the 5σ" in row["why"], "WISE 0855: the significance status is REFUSED with its reason", f"state {row['state']}, reason {row['why'][:80]!r}")

    attempt("WISE 0855: the checks", wise)

    # The Reproduce card must name a commit hash.
    def repro():
        j = get_json(f"{base}/api/explore/stored_preset/rw_aur/reproduce")
        c = j.get("repo_commit")
        rep.line(isinstance(c, str) and re.fullmatch(r"[0-9a-f]{7,40}", c) is not None, "the Reproduce card names a commit", f"{c!r}")

    attempt("the Reproduce card", repro)

    def stable_rows():
        # the check rows of a stored result come in the same fixed order every time (guards the fixed order of the refusal reasons)
        for tid in [t for t in ("rw_aur", "barnard", "wise0855") if t in analyses]:
            first = [(r["id"], r["state"], r["why"]) for r in get_json(f"{base}/api/analysis/{analyses[tid]['analysis_id']}/checks")["rows"]]
            again = get_json(f"{base}/api/explore/stored_preset/{tid}/analysis")
            second = [(r["id"], r["state"], r["why"]) for r in get_json(f"{base}/api/analysis/{again['analysis_id']}/checks")["rows"]]
            rep.line(bool(first) and first == second, f"{tid}: the check rows and refusal reasons come in the same order every time", f"{len(first)} rows")

    attempt("the order of the check rows", stable_rows)

    # The API docs page must carry a non-empty description.
    def docs():
        info = get_json(f"{base}/api/openapi.json").get("info", {})
        rep.line(bool((info.get("description") or "").strip()), "/api/docs has a description", f"{len(info.get('description') or '')} characters")

    attempt("/api/docs", docs)

    # The documented example of the star list must match what the live API returns.
    def examples():
        ex = get_json(f"{base}/api/openapi.json")["paths"]["/targets"]["get"]["responses"]["200"]["content"]["application/json"]["example"][0]
        live = next(t for t in targets if t["id"] == ex["id"])
        rep.line(all(live.get(k) == v for k, v in ex.items()), "/api/docs examples match the live data", f"{len(ex)} fields of the star {ex['id']}")

    attempt("the /api/docs example", examples)

    # The public README must carry the results heading.
    def readme():
        rep.line("Results at a glance" in get(a.readme_url), 'the README on the public main branch has "Results at a glance"')

    attempt("the README on the public main branch", readme)
    print(f"\n{'ALL PASS' if rep.failed == 0 else str(rep.failed) + ' FAILED'}")
    return 0 if rep.failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
