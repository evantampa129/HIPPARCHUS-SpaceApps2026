"""Catalogue traversal for future selections. No queries are made at import time."""
import json

END = 12 * 2**59


def prior_positions(root):
    for directory in ("control_stars", "blind_test", "blind_test_round2"):
        path = root / "submission" / directory / "targets.json"
        if path.exists():
            doc = json.loads(path.read_text())
            for row in doc["stars" if directory == "control_stars" else "targets"]:
                if row.get("gaia_source_id") is not None:
                    yield float(row["ra"]), float(row["dec"])


def candidates(query, fetch, cell, magnitude, hashes, *, lo=0, hi=END, limit=4000):
    """Scan in source order. A full window might be truncated, so never use it directly."""
    (west, east), (south, north) = cell
    bounds = (f" AND g.ra >= {west} AND g.ra < {east} AND g.dec >= {south} AND g.dec < {north}"
              f" AND g.phot_rp_mean_mag BETWEEN {magnitude[0]} AND {magnitude[1]}")
    sql = query(lo, hi).removesuffix(" ORDER BY g.source_id") + bounds + " ORDER BY g.source_id"
    rows, digest = fetch(sql)
    hashes.append(digest)
    if len(rows) < limit:
        yield from rows
        return
    if hi - lo <= 1:
        raise ValueError("Truncated single-source catalogue window")
    mid = (lo + hi) // 2
    for start, stop in ((lo, mid), (mid, hi)):
        yield from candidates(query, fetch, cell, magnitude, hashes, lo=start, hi=stop, limit=limit)


def require_coverage(cells, failure_path):
    if len(set(cells)) < 5:
        failure_path.write_text(json.dumps({"reason": "fewer than five control cells", "cells": sorted(set(cells))}) + "\n")
        raise ValueError("Insufficient control coverage. No target list written.")
