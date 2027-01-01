# Written by an AI coding assistant (Anthropic Claude).
"""Sensitivity of the Barnard long-baseline result (EXPERIMENTAL). Written AFTER the result was seen; it changes nothing in it.

  python sensitivity.py      writes sensitivity.json

1. leave one out: the fit of results.json repeated without one of its pictures at a time.
2. relaxed method: the pictures the fixed method could not measure (the star's core is saturated, so the smallest radius has too few pixel pairs)
   measured with the radii that do work, and the same fit repeated with them. This is not the fixed method and is not the result.
"""
import json
import math
import shutil
import tempfile
from pathlib import Path

import numpy as np

import measure as m

HERE = Path(__file__).resolve().parent


def fit_of(rows: list[dict]) -> dict:
    t = np.array([r["year"] for r in rows])
    motion, error = {}, {}
    for axis in ("east", "north"):
        _, motion[axis], error[axis], _ = m.line(t, np.array([r[axis] for r in rows]), np.array([r[f"sigma_{axis}"] for r in rows]))
    total = math.hypot(motion["east"], motion["north"])
    return {"pictures": len(rows), "span_years": round(float(t.max() - t.min()), 1), "total": round(total, 4),
            "sigma": round(math.hypot(motion["east"] * error["east"], motion["north"] * error["north"]) / total, 4)}


def leave_one_out(rows: list[dict]) -> list[dict]:
    return [{"without": r["picture"], **fit_of(rows[:i] + rows[i + 1:])} for i, r in enumerate(rows)]


fixed = json.loads((HERE / "results.json").read_text())
radii_used = {}
locked = m.measure


def relaxed(p, x, y, reach_arcsec):
    got = locked(p, x, y, reach_arcsec)
    if got is not None or reach_arcsec != 8.0:          # reference stars (reach 4) keep the fixed method
        return got
    px = m.scale_of(p["wcs"], x, y)
    found, used = [], []
    for radius in m.RADII[p["survey"]]:
        c = m.centre(p["image"], x, y, max(3.0, radius / px), max(2.0, reach_arcsec / px))
        if c is not None:
            found.append(np.array(m.tan(*p["wcs"].all_pix2world(c[0], c[1], 0))))
            used.append(radius)
    if not found:
        return None
    radii_used[p["name"]] = used
    return np.array(found if len(found) > 1 else found * 2), px


with tempfile.TemporaryDirectory() as tmp:
    for name in ("seeds.json", "gaia_references.csv"):
        shutil.copy(HERE / name, Path(tmp) / name)
    m.HERE, m.measure = Path(tmp), relaxed
    m.fit()
    more = json.loads((Path(tmp) / "results.json").read_text())

out = {"label": "EXPERIMENTAL", "written": "after the result was seen; results.json is unchanged", "gaia_total": fixed["total"]["gaia"],
       "fixed_method": {**fit_of(fixed["pictures"]), "leave_one_out": leave_one_out(fixed["pictures"])},
       "relaxed_method": {**fit_of(more["pictures"]), "radii_used_arcsec": radii_used, "left_out": more["left_out"], "leave_one_out": leave_one_out(more["pictures"])}}
(HERE / "sensitivity.json").write_text(json.dumps(out, indent=1) + "\n")
