"""Pick the control stars for the error floor by the rule in docs/CONTROL_STARS_SELECTION_RULE.md. Reads the Gaia catalogue only.

    python scripts/select_control_stars.py selftest   # synthetic rows, no network
    python scripts/select_control_stars.py select     # writes submission/control_stars/targets.json once (needs the network, no cutouts)
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "scripts"))

N_STARS = 24
RP_RANGE = (9.0, 13.0)
B_MIN = 10.0
RUWE_MAX = 1.4
CELLS = [(a, d) for d in ((-60, -20), (-20, 20), (20, 60)) for a in ((0, 90), (90, 180), (180, 270), (270, 360))]
OUT = ROOT / "submission" / "control_stars"
TARGETS = OUT / "targets.json"


def cell_of(ra: float, dec: float) -> int | None:
    # index of the sky cell holding the position, or None outside the 12 cells
    for k, ((a0, a1), (d0, d1)) in enumerate(CELLS):
        if a0 <= ra % 360 < a1 and d0 <= dec < d1:
            return k
    return None


def pick(rows: list[dict], n: int = N_STARS) -> list[dict]:
    """Round robin over the cells, source_id ascending inside each cell; the rule's steps 3 and 4."""
    by_cell: dict[int, list[dict]] = {}
    for r in sorted(rows, key=lambda r: int(r["source_id"])):
        k = cell_of(float(r["ra"]), float(r["dec"]))
        if k is not None:
            by_cell.setdefault(k, []).append(r)
    chosen: list[dict] = []
    depth = 0
    while len(chosen) < n and any(len(v) > depth for v in by_cell.values()):
        for k in sorted(by_cell):
            if len(by_cell[k]) > depth and len(chosen) < n:
                chosen.append(by_cell[k][depth])
        depth += 1
    return chosen


# Check that the choice does not depend on the order of the catalogue answer.
def selftest() -> None:
    rows = [{"source_id": str(1000 - i), "ra": str((i * 37) % 360), "dec": str(-50 + (i * 11) % 100)} for i in range(200)]
    a, b = pick(rows), pick(list(reversed(rows)))
    assert a == b, "the choice must not depend on the order of the catalogue answer"
    assert len(a) == N_STARS and len({r["source_id"] for r in a}) == N_STARS
    per = {}
    for r in a:
        per[cell_of(float(r["ra"]), float(r["dec"]))] = per.get(cell_of(float(r["ra"]), float(r["dec"])), 0) + 1
    assert max(per.values()) - min(per.values()) <= 1 or len(per) < len(CELLS)
    print("selftest ok")


# Draw the control stars from the Gaia catalogue by the committed rule and write the list.
def cmd_select() -> None:
    import run_blind_test as bt  # round 1 helpers: Gaia TAP, position guard

    if TARGETS.exists():
        sys.exit("targets.json already exists: the list is fixed once drawn")
    from control_windows import candidates, prior_positions

    excl = bt.measured_positions() + list(prior_positions(ROOT))
    chosen, shas, seen = [], [], 0

    def query(lo, hi):
        return bt.ADQL_STABLE.format(lo=lo, hi=hi)

    streams = [candidates(query, bt.tap, cell, RP_RANGE, shas, limit=3000) for cell in CELLS]
    while streams and len(chosen) < N_STARS:
        for stream in streams.copy():
            r = next(stream, None)
            if r is None:
                streams.remove(stream)
                continue
            seen += 1
            ra, dec = bt.propagate(r)
            if any(bt.sep_deg(ra, dec, a, b) <= bt.EXCLUDE_DEG for a, b in excl) or bt.private_check(ra, dec) == "protected":
                continue
            if bt.isolated(r):
                chosen.append({"gaia_source_id": int(r["source_id"]), "ra": float(r["ra"]), "dec": float(r["dec"]),
                               "phot_g_mean_mag": bt.f(r["phot_g_mean_mag"]), "phot_rp_mean_mag": bt.f(r["phot_rp_mean_mag"])})
                if len(chosen) == N_STARS:
                    break
    if len(chosen) != N_STARS:
        sys.exit("Not enough isolated control stars")
    OUT.mkdir(parents=True, exist_ok=True)
    TARGETS.write_text(json.dumps({"rule": "docs/CONTROL_STARS_SELECTION_RULE.md", "catalogue_answers_sha256": shas,
                                   "rows_read": seen, "stars": chosen}, indent=1))
    print(hashlib.sha256(TARGETS.read_bytes()).hexdigest(), len(chosen))


if __name__ == "__main__":
    {"selftest": selftest, "select": cmd_select}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
