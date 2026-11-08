"""Where a catalogued object is EXPECTED to be at each epoch, from a straight-line proper motion stored in the repository evidence.

Pipeline stage: CHALLENGE (expectation, not detection).
Inputs : stored SIMBAD proper motions and observation epochs (MJD).
Outputs: expected positions per epoch, labelled as predictions.

This is a prediction, not a detection. The proper motions come only from stored SIMBAD records: submission/evidence/catalog_match.json (read through position._stored_catalog) for the presets, or the
records an analysis carries itself ("_motion_records", from hipparchus/target_catalog.json, for the stored-evidence targets); nothing is invented, and an object without a stored proper motion gets no overlay.

Maths. position.propagate() moves (ra, dec) from the SIMBAD epoch (2000.0) to epoch t in Julian years with a constant tangent-plane velocity
(pmra is mu_alpha cos(delta), so it is already an east-west angular rate). The Julian epoch of a modified Julian date is 2000.0 + (MJD - 51544.5) / 365.25.
Radial velocity and parallax are ignored (parallax can reach a few hundred mas for the nearest stars here, which is far below one 6.15 arcsec pixel).
"""

from __future__ import annotations

import math
from pathlib import Path

from hipparchus import position

J2000_MJD = 51544.5
DAYS_PER_YEAR = 365.25
LABEL = "prediction from stored proper motion, not a detection"


# Julian year for a modified Julian date.
def mjd_to_year(mjd: float) -> float:
    return 2000.0 + (mjd - J2000_MJD) / DAYS_PER_YEAR


def stored_records(evidence_dir: Path | None = None) -> list[dict]:
    """The stored catalogue records that carry a proper motion: id, name, J2000 position, pm (mas/yr), evidence file."""
    return [{"id": tid, **rec} for tid, rec in position._stored_catalog(evidence_dir).items()]


def predict(rec: dict, mjd: float) -> tuple[float, float]:
    """(ra, dec) in degrees of a stored record at the epoch of a modified Julian date."""
    return position.propagate(rec["ra_j2000"], rec["dec_j2000"], rec["pm_ra"], rec["pm_dec"], position.SIMBAD_EPOCH, mjd_to_year(mjd))


def expected_shift(rec: dict, mjd_a: float, mjd_b: float) -> dict:
    """The east/north/total shift in arcsec of the object between two dates (b relative to a)."""
    # We propagate both dates from the same SIMBAD epoch, so the shift is the difference of two predictions rather than a re-derived rate.
    ra_a, dec_a = predict(rec, mjd_a)
    ra_b, dec_b = predict(rec, mjd_b)
    east, north = position.offset_arcsec(ra_a, dec_a, ra_b, dec_b)
    return {"years": (mjd_b - mjd_a) / DAYS_PER_YEAR, "east_arcsec": east, "north_arcsec": north, "total_arcsec": math.hypot(east, north)}


def overlay(epochs, grid_epoch, records: list[dict] | None = None, margin_px: float = 0.5) -> dict:
    """Predicted pixel positions of every stored object, at every epoch, on the pixel grid of grid_epoch.

    epochs: Epoch objects (mjd, date_obs, obs_id). grid_epoch: the Epoch whose WCS defines the drawing grid. An object is reported only when at
    least one of its predicted positions falls on that grid; the others are listed in `not_in_field`. Returns {"label", "objects", "not_in_field",
    "reason"}; reason is a sentence when nothing can be drawn, and None otherwise.
    """
    recs = stored_records() if records is None else records
    ny, nx = grid_epoch.image.shape
    objects, outside = [], []
    for rec in recs:
        pts = []
        for ep in epochs:
            ra, dec = predict(rec, ep.mjd)
            x, y = (float(v) for v in grid_epoch.wcs.world_to_pixel_values(ra, dec))
            # We accept a half-pixel margin and reject non-finite coordinates, because a tangent-plane projection fails far from the field centre.
            inside = bool(-margin_px <= x <= nx - 1 + margin_px and -margin_px <= y <= ny - 1 + margin_px) if math.isfinite(x + y) else False
            pts.append({"obs_id": ep.obs_id, "date_obs": ep.date_obs, "mjd": float(ep.mjd), "year": mjd_to_year(ep.mjd),
                        "ra": ra, "dec": dec, "x": x if math.isfinite(x) else None, "y": y if math.isfinite(y) else None, "in_image": inside})
        # We drop objects never predicted on the drawing grid, so the overlay cannot suggest a source in a field it does not touch.
        if not any(p["in_image"] for p in pts):
            outside.append(rec["id"])
            continue
        first, last = min(epochs, key=lambda e: e.mjd), max(epochs, key=lambda e: e.mjd)
        objects.append({"id": rec["id"], "name": rec.get("main_id") or rec["id"], "pm_ra_masyr": rec["pm_ra"], "pm_dec_masyr": rec["pm_dec"],
                        "source": rec.get("evidence", "submission/evidence/catalog_match.json"), "positions": pts,
                        "shift_first_to_last": expected_shift(rec, first.mjd, last.mjd)})
    reason = None
    if not objects:
        known = ", ".join(r["id"] for r in recs) or "none"
        reason = ("No overlay: no object with a stored proper motion is predicted inside this field. The repository stores proper motions only for: "
                  f"{known} (submission/evidence/catalog_match.json). Nothing is estimated for other objects.")
    return {"label": LABEL, "objects": objects, "not_in_field": outside, "reason": reason}
